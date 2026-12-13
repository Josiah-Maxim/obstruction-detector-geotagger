"""ROADS API adapter for the existing obstruction-detector-geotagger project.

Place this `backend/` directory beside the original app.py, detect_video.py,
and best.pt files. This adapter calls the original detection engine directly;
it does not reimplement YOLO, tracking, GPS parsing, or report generation.

Run from the repository root:
    python -m pip install -r backend/requirements.txt
    uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import os
import shutil
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

# Keep the original repository root on the import path so we can use its
# existing detect_video.py module without moving or rewriting it.
REPO_ROOT = Path(__file__).resolve().parents[1]
import sys
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import detect_video as dv  # noqa: E402

WEIGHTS = REPO_ROOT / "best.pt"
JOBS_ROOT = REPO_ROOT / "roads_jobs"
JOBS_ROOT.mkdir(exist_ok=True)
MAX_UPLOAD_BYTES = int(os.getenv("ROADS_MAX_UPLOAD_BYTES", str(2 * 1024 * 1024 * 1024)))
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"}

app = FastAPI(title="ROADS API", version="0.1.0")

origins = [
    item.strip()
    for item in os.getenv(
        "ROADS_FRONTEND_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if item.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

# The original model is loaded once. One worker avoids simultaneous calls
# against the same Ultralytics model instance in this starter implementation.
@lru_cache(maxsize=1)
def get_model():
    if not WEIGHTS.is_file():
        raise FileNotFoundError(f"Trained model not found: {WEIGHTS}")
    return dv.YOLO(str(WEIGHTS))


jobs: dict[str, dict[str, Any]] = {}
jobs_lock = threading.RLock()
executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="roads-detection")


def _set_job(job_id: str, **updates: Any) -> None:
    with jobs_lock:
        if job_id in jobs:
            jobs[job_id].update(updates)


def _run_detection(
    job_id: str,
    video_path: Path,
    gps_mode: str,
    gpx_path: Path | None,
    route: str | None,
    gps_offset: float,
    conf: float,
    min_hits: int,
    stride: int,
) -> None:
    try:
        _set_job(job_id, status="running", progress=0, message="Loading YOLO model")
        model = get_model()

        # Start from the exact argument defaults defined by the original CLI.
        # Then apply the same user-facing settings exposed by app.py.
        args = dv.build_parser().parse_args([])
        args.conf = conf
        args.min_hits = min_hits
        args.stride = stride
        args.show = False
        args.open_report = False
        args.no_prompt = True
        args.hud = True
        args.gpx = str(gpx_path) if gps_mode == "gpx" and gpx_path else None
        args.route = route if gps_mode == "route" else None
        args.gps_offset = gps_offset
        args.progress_cb = lambda done, total: _set_job(
            job_id,
            progress=(min(99, int(done * 100 / total)) if total else 0),
            message=f"Analysing video: frame {done} of {total}" if total else "Analysing video",
        )

        # This is the actual hand-off to your groupmate's existing engine.
        result = dv.process_video(model, str(video_path), args, dv.DetectionLog())

        artifact_paths = {
            "annotated_video": Path(result["annotated_video"]),
            "report": Path(result["report"]),
            "csv": Path(result["csv"]),
            "geojson": Path(result["geojson"]),
        }
        public_result = {
            "total": result["total"],
            "geotagged": result["geotagged"],
            "duration": result["duration"],
            "counts": result["counts"],
            "gps": result["gps"],
            "settings": {"confidence": conf, "min_hits": min_hits, "frame_stride": stride},
            "artifacts": {
                name: f"/api/detection-jobs/{job_id}/artifacts/{name}"
                for name, path in artifact_paths.items()
                if path.is_file()
            },
        }
        _set_job(
            job_id,
            status="completed",
            progress=100,
            message="Detection completed",
            result=public_result,
            artifact_paths=artifact_paths,
        )
    except Exception as exc:  # surfaced as a job error for the frontend
        _set_job(job_id, status="failed", message=str(exc), error_type=type(exc).__name__)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "project": "ROADS",
        "original_engine": "detect_video.py",
        "model_file_present": WEIGHTS.is_file(),
        "model_file": WEIGHTS.name,
    }


@app.post("/api/detection-jobs", status_code=202)
async def create_detection_job(
    video: UploadFile = File(...),
    gps_mode: str = Form("auto"),
    gpx_file: UploadFile | None = File(None),
    route: str | None = Form(None),
    gps_offset: float = Form(0.0),
    confidence: float = Form(0.15),
    min_hits: int = Form(5),
    frame_stride: int = Form(1),
):
    """Upload road footage and queue it for the original detection engine.

    gps_mode supports:
      - auto: original embedded-GPS then video-overlay OCR flow
      - gpx: use the uploaded GPX track
      - route: use semicolon-separated lat,lon points in travel order

    The original engine does not expose a true 'disable all GPS detection'
    mode: in auto mode it will still try embedded metadata and overlay OCR.
    """
    suffix = Path(video.filename or "video.mp4").suffix.lower()
    if suffix not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(400, "Unsupported video extension")
    if gps_mode not in {"auto", "gpx", "route"}:
        raise HTTPException(400, "gps_mode must be auto, gpx, or route")
    if gps_mode == "gpx" and gpx_file is None:
        raise HTTPException(400, "Upload a GPX file when gps_mode is 'gpx'")
    if gps_mode == "route" and not (route or "").strip():
        raise HTTPException(400, "Provide route coordinates when gps_mode is 'route'")
    if not 0.05 <= confidence <= 0.90:
        raise HTTPException(400, "confidence must be between 0.05 and 0.90")
    if not 1 <= min_hits <= 30:
        raise HTTPException(400, "min_hits must be between 1 and 30")
    if not 1 <= frame_stride <= 5:
        raise HTTPException(400, "frame_stride must be between 1 and 5")
    if not WEIGHTS.is_file():
        raise HTTPException(503, "best.pt is missing from the original repository root")

    job_id = str(uuid.uuid4())
    job_dir = JOBS_ROOT / job_id
    job_dir.mkdir(parents=True, exist_ok=False)
    safe_video_name = Path(video.filename or f"video{suffix}").name
    video_path = job_dir / safe_video_name

    total_bytes = 0
    try:
        with video_path.open("wb") as out:
            while chunk := await video.read(1024 * 1024):
                total_bytes += len(chunk)
                if total_bytes > MAX_UPLOAD_BYTES:
                    raise HTTPException(413, "Video exceeds the configured upload limit")
                out.write(chunk)
    except Exception:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise
    finally:
        await video.close()

    gpx_path: Path | None = None
    if gps_mode == "gpx" and gpx_file is not None:
        gpx_name = Path(gpx_file.filename or "route.gpx").name
        if Path(gpx_name).suffix.lower() != ".gpx":
            shutil.rmtree(job_dir, ignore_errors=True)
            raise HTTPException(400, "The GPS track must be a .gpx file")
        gpx_path = job_dir / gpx_name
        with gpx_path.open("wb") as out:
            shutil.copyfileobj(gpx_file.file, out)
        await gpx_file.close()

    with jobs_lock:
        jobs[job_id] = {
            "id": job_id,
            "status": "queued",
            "progress": 0,
            "message": "Waiting for the detection worker",
            "result": None,
            "artifact_paths": {},
        }

    executor.submit(
        _run_detection,
        job_id,
        video_path,
        gps_mode,
        gpx_path,
        route.strip() if route else None,
        gps_offset,
        confidence,
        min_hits,
        frame_stride,
    )
    return {"job_id": job_id, "status": "queued", "status_url": f"/api/detection-jobs/{job_id}"}


@app.get("/api/detection-jobs/{job_id}")
def get_detection_job(job_id: str):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(404, "Detection job not found on this API instance")
        # Do not expose server filesystem paths to the browser.
        return {key: value for key, value in job.items() if key != "artifact_paths"}


@app.get("/api/detection-jobs/{job_id}/artifacts/{artifact_name}")
def download_artifact(job_id: str, artifact_name: str):
    allowed = {"annotated_video", "report", "csv", "geojson"}
    if artifact_name not in allowed:
        raise HTTPException(404, "Unknown artifact")
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(404, "Detection job not found")
        path = job.get("artifact_paths", {}).get(artifact_name)
    if not path or not Path(path).is_file():
        raise HTTPException(404, "Artifact is not available yet")
    return FileResponse(path, filename=Path(path).name)
