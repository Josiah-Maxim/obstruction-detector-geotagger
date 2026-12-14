"""ROADS API adapter for the existing obstruction-detector-geotagger project.

Place this `backend/` directory beside the original app.py, detect_video.py,
and best.pt files. This adapter calls the original detection engine directly;
it does not reimplement YOLO, tracking, GPS parsing, or report generation.

Run from the repository root:
    python -m pip install -r backend/requirements.txt
    uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import threading
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Any

import cv2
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
import imageio_ffmpeg  # noqa: E402

WEIGHTS = REPO_ROOT / "best.pt"
JOBS_ROOT = REPO_ROOT / "roads_jobs"
JOBS_ROOT.mkdir(exist_ok=True)
MAX_UPLOAD_BYTES = int(os.getenv("ROADS_MAX_UPLOAD_BYTES", str(2 * 1024 * 1024 * 1024)))
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"}
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

app = FastAPI(title="ROADS API", version="0.1.0")
logger = logging.getLogger(__name__)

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


def _encode_annotated_video(source: Path) -> tuple[Path, bool]:
    encoded = source.with_name(f"{source.stem}_web.mp4")
    try:
        command = [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostdin",
            "-y",
            "-i",
            str(source),
            "-an",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-crf",
            "23",
            "-preset",
            "veryfast",
            str(encoded),
        ]
        subprocess.run(command, check=True, capture_output=True, text=True)
        if not encoded.is_file() or encoded.stat().st_size == 0:
            raise RuntimeError("FFmpeg did not create an encoded video")
        return encoded, True
    except Exception:
        logger.exception("Could not encode annotated video for browser playback")
        try:
            encoded.unlink(missing_ok=True)
        except OSError:
            logger.exception("Could not remove partial browser video output")
        return source, False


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
        _set_job(job_id, progress=99, message="Encoding video for web")
        annotated_video, video_playable = _encode_annotated_video(
            Path(result["annotated_video"])
        )

        artifact_paths = {
            "annotated_video": annotated_video,
            "report": Path(result["report"]),
            "csv": Path(result["csv"]),
            "geojson": Path(result["geojson"]),
        }
        public_result = {
            "media_type": "video",
            "total": result["total"],
            "geotagged": result["geotagged"],
            "duration": result["duration"],
            "counts": result["counts"],
            "gps": result["gps"],
            "video_playable": video_playable,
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
    except Exception as exc:
        logger.exception("Detection job %s failed", job_id)
        _set_job(
            job_id,
            status="failed",
            message="Detection job failed. Check the API server logs for details.",
            error_type=type(exc).__name__,
        )


def _read_image_gps(image_path: Path) -> tuple[tuple[float, float] | None, str]:
    exiftool = shutil.which("exiftool")
    if not exiftool:
        return None, "ExifTool is not installed, so embedded image GPS could not be read."
    try:
        metadata = subprocess.run(
            [
                exiftool,
                "-json",
                "-n",
                "-GPSLatitude",
                "-GPSLongitude",
                str(image_path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        entries = json.loads(metadata.stdout)
        if not entries:
            return None, "The image contains no embedded GPS coordinates."
        latitude = float(entries[0].get("GPSLatitude"))
        longitude = float(entries[0].get("GPSLongitude"))
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            return None, "The image contains invalid GPS coordinates."
        if latitude == 0 and longitude == 0:
            return None, "The image contains no usable embedded GPS coordinates."
        return (latitude, longitude), ""
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError) as exc:
        logger.warning("Could not read GPS metadata from %s: %s", image_path.name, exc)
        return None, "Embedded image GPS could not be read."


def _image_location(
    gps_mode: str,
    image_path: Path,
    gpx_path: Path | None,
    route: str | None,
) -> tuple[tuple[float, float] | None, dict[str, Any]]:
    if gps_mode == "route" and route:
        latitude, longitude = dv.parse_route(route)[0]
        return (latitude, longitude), {
            "method": "Manual image location (approximate)",
            "note": "The first provided route coordinate is used for this still image.",
            "approximate": True,
        }
    if gps_mode == "gpx" and gpx_path:
        track = dv.GPSTrack.from_gpx(gpx_path)
        latitude, longitude = track.pts[0][1:]
        return (latitude, longitude), {
            "method": "GPX track start (approximate)",
            "note": "The image has no matched capture time, so the first GPX track coordinate is used.",
            "approximate": True,
        }

    coordinates, note = _read_image_gps(image_path)
    if coordinates:
        return coordinates, {
            "method": "Embedded image GPS",
            "note": "Coordinates were read from the image metadata.",
            "approximate": False,
        }
    return None, {
        "method": "None",
        "note": note + " Upload an image with GPS metadata or provide a route coordinate.",
        "approximate": True,
    }


def _run_image_detection(
    job_id: str,
    image_path: Path,
    gps_mode: str,
    gpx_path: Path | None,
    route: str | None,
    conf: float,
    min_hits: int,
    stride: int,
) -> None:
    try:
        _set_job(job_id, status="running", progress=0, message="Loading YOLO model")
        model = get_model()
        args = dv.build_parser().parse_args([])
        args.conf = conf
        args.min_hits = min_hits
        args.stride = stride
        args.show = False
        args.open_report = False

        frame = cv2.imread(str(image_path))
        if frame is None:
            raise ValueError(f"Unable to open image: {image_path.name}")

        _set_job(job_id, progress=35, message="Analysing image")
        result = dv.infer(model, frame, args, track=False)
        raw_detections = [dv.box_info(model, box) for box in result.boxes]
        detections, _filtered = dv.filter_detections_by_class_conf(
            raw_detections, conf, getattr(args, "class_conf", None)
        )
        detections, _deduplicated = dv.merge_duplicate_detections(
            detections,
            getattr(
                args,
                "dedupe_containment_threshold",
                dv.DEFAULT_DEDUPE_CONTAINMENT_THRESHOLD,
            ),
            getattr(args, "dedupe_iou_threshold", dv.DEFAULT_DEDUPE_IOU_THRESHOLD),
        )

        coordinates, gps_info = _image_location(
            gps_mode, image_path, gpx_path, route
        )
        latitude, longitude = coordinates if coordinates else (None, None)
        log = dv.DetectionLog()
        counts: Counter[str] = Counter()
        for detection in detections:
            counts[detection["class"]] += 1
            log.add(
                frame=frame,
                info=detection,
                source=image_path.name,
                frame_no=0,
                time_s="",
                lat=latitude,
                lon=longitude,
                **{key: value for key, value in detection.items() if key != "class_id"},
            )
        for row in log.rows:
            row["frame"] = row.pop("frame_no", "")

        annotated = image_path.with_name(f"{image_path.stem}_detected.jpg")
        dv.draw_detection_boxes(frame, detections, model.names)
        if not cv2.imwrite(str(annotated), frame):
            raise RuntimeError("Could not write the annotated image")

        base = image_path.with_name(image_path.stem)
        log.save(base)
        report = image_path.with_name(f"{image_path.stem}_report.html")
        dv.write_report(
            report,
            kind="image",
            title=image_path.stem,
            source=image_path.name,
            gps_info=gps_info,
            route=[[latitude, longitude]] if coordinates else [],
            log=log,
        )
        artifact_paths = {
            "annotated_image": annotated,
            "report": report,
            "csv": base.with_name(f"{base.name}_detections.csv"),
            "geojson": base.with_name(f"{base.name}_detections.geojson"),
        }
        public_result = {
            "media_type": "image",
            "total": len(log.rows),
            "geotagged": sum(1 for row in log.rows if row.get("lat") is not None),
            "duration": 0,
            "counts": dict(counts),
            "gps": gps_info,
            "video_playable": False,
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
    except Exception as exc:
        logger.exception("Image detection job %s failed", job_id)
        _set_job(
            job_id,
            status="failed",
            message="Detection job failed. Check the API server logs for details.",
            error_type=type(exc).__name__,
        )


@app.get("/api/health")
def health():
    try:
        tesseract_available = bool(dv._setup_tesseract()[0])
    except Exception:
        logger.exception("Could not determine whether Tesseract is available")
        tesseract_available = False
    try:
        exiftool_available = shutil.which("exiftool") is not None
    except Exception:
        logger.exception("Could not determine whether ExifTool is available")
        exiftool_available = False
    return {
        "status": "ok",
        "project": "ROADS",
        "original_engine": "detect_video.py",
        "model_file_present": WEIGHTS.is_file(),
        "model_file": WEIGHTS.name,
        "tesseract_available": tesseract_available,
        "exiftool_available": exiftool_available,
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
    """Upload a video or image and queue it for the original detection engine.

    gps_mode supports:
      - auto: embedded media GPS and, for videos, video-overlay OCR
      - gpx: use the uploaded GPX track
      - route: use semicolon-separated lat,lon points in travel order

    Still images use embedded GPS automatically or the first supplied GPX/route
    coordinate because they have no video timeline.

    The original engine does not expose a true 'disable all GPS detection'
    mode: in auto mode it will still try embedded metadata and overlay OCR.
    """
    suffix = Path(video.filename or "video.mp4").suffix.lower()
    is_image = suffix in ALLOWED_IMAGE_EXTENSIONS
    if suffix not in ALLOWED_VIDEO_EXTENSIONS | ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(400, "Unsupported video extension or image type")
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
    safe_upload_name = Path(video.filename or f"upload{suffix}").name
    upload_path = job_dir / safe_upload_name

    total_bytes = 0
    try:
        with upload_path.open("wb") as out:
            while chunk := await video.read(1024 * 1024):
                total_bytes += len(chunk)
                if total_bytes > MAX_UPLOAD_BYTES:
                    raise HTTPException(413, "Upload exceeds the configured size limit")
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

    detection_runner = _run_image_detection if is_image else _run_detection
    detection_args = (
        (job_id, upload_path, gps_mode, gpx_path, route.strip() if route else None,
         confidence, min_hits, frame_stride)
        if is_image
        else (job_id, upload_path, gps_mode, gpx_path, route.strip() if route else None,
              gps_offset, confidence, min_hits, frame_stride)
    )
    executor.submit(detection_runner, *detection_args)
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
    allowed = {"annotated_video", "annotated_image", "report", "csv", "geojson"}
    if artifact_name not in allowed:
        raise HTTPException(404, "Unknown artifact")
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(404, "Detection job not found")
        path = job.get("artifact_paths", {}).get(artifact_name)
    if not path or not Path(path).is_file():
        raise HTTPException(404, "Artifact is not available yet")
    if artifact_name in {"annotated_video", "annotated_image", "report"}:
        media_type = {
            "annotated_video": "video/mp4",
            "annotated_image": "image/jpeg",
            "report": "text/html",
        }[artifact_name]
        return FileResponse(
            path,
            filename=Path(path).name,
            media_type=media_type,
            content_disposition_type="inline",
        )
    return FileResponse(path, filename=Path(path).name)
