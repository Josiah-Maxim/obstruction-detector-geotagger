import json
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

import backend.main as api


class EmptyModel:
    names = {}

    def predict(self, **_kwargs):
        return [SimpleNamespace(boxes=[])]


class SingleDetectionModel:
    names = {0: "Road Obstruction", 1: "Tree"}

    def predict(self, **_kwargs):
        boxes = []
        for class_id, coordinates, confidence in (
            (0, [8, 8, 32, 32], 0.85),
            (0, [9, 9, 31, 31], 0.75),
            (1, [38, 8, 55, 32], 0.19),
        ):
            boxes.append(SimpleNamespace(
                cls=np.array([class_id]),
                id=None,
                xyxy=np.array([coordinates]),
                conf=np.array([confidence]),
            ))
        return [SimpleNamespace(boxes=boxes)]


@pytest.fixture
def api_client(tmp_path, monkeypatch):
    jobs_root = tmp_path / "roads_jobs"
    jobs_root.mkdir()
    weights = tmp_path / "fake-best.pt"
    weights.write_bytes(b"fake weights; get_model is replaced in this test")
    monkeypatch.setattr(api, "JOBS_ROOT", jobs_root)
    monkeypatch.setattr(api, "WEIGHTS", weights)
    monkeypatch.setattr(api, "get_model", lambda: EmptyModel())
    with api.jobs_lock:
        api.jobs.clear()
    with TestClient(api.app) as client:
        yield client
    with api.jobs_lock:
        api.jobs.clear()


@pytest.fixture
def sample_video(tmp_path):
    path = tmp_path / "sample.mp4"
    writer = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        5.0,
        (64, 48),
    )
    assert writer.isOpened(), "OpenCV could not create the synthetic test video"
    for shade in (45, 120, 200):
        writer.write(np.full((48, 64, 3), shade, dtype=np.uint8))
    writer.release()
    assert path.is_file() and path.stat().st_size > 0
    return path


@pytest.fixture
def sample_image(tmp_path):
    path = tmp_path / "sample.jpg"
    assert cv2.imwrite(str(path), np.full((48, 64, 3), 120, dtype=np.uint8))
    return path


def _upload(path: Path, filename: str | None = None):
    return {
        "video": (
            filename or path.name,
            path.read_bytes(),
            "video/mp4",
        )
    }


def _wait_for_job(client: TestClient, job_id: str):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        response = client.get(f"/api/detection-jobs/{job_id}")
        assert response.status_code == 200
        job = response.json()
        if job["status"] in {"completed", "failed"}:
            return job
        time.sleep(0.05)
    raise AssertionError("Detection job did not finish within 20 seconds")


def test_health_reports_optional_tool_availability(api_client, monkeypatch):
    monkeypatch.setattr(api.dv, "_setup_tesseract", lambda: (object(), ""))
    monkeypatch.setattr(
        api.shutil,
        "which",
        lambda name: r"C:\Tools\exiftool.exe" if name == "exiftool" else None,
    )

    response = api_client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["project"] == "ROADS"
    assert body["model_file_present"] is True
    assert body["tesseract_available"] is True
    assert body["exiftool_available"] is True


def test_health_handles_optional_tool_detection_errors(api_client, monkeypatch):
    def fail_setup():
        raise RuntimeError("unavailable")

    def fail_which(_name):
        raise RuntimeError("unavailable")

    monkeypatch.setattr(api.dv, "_setup_tesseract", fail_setup)
    monkeypatch.setattr(api.shutil, "which", fail_which)

    body = api_client.get("/api/health").json()

    assert body["tesseract_available"] is False
    assert body["exiftool_available"] is False


def test_image_gps_reader_parses_exiftool_coordinates(tmp_path, monkeypatch):
    monkeypatch.setattr(api.shutil, "which", lambda _name: "exiftool")
    monkeypatch.setattr(
        api.subprocess,
        "run",
        lambda *_args, **_kwargs: SimpleNamespace(
            stdout='[{"GPSLatitude": 14.5995, "GPSLongitude": 120.9842}]'
        ),
    )

    coordinates, note = api._read_image_gps(tmp_path / "photo.jpg")

    assert coordinates == (14.5995, 120.9842)
    assert note == ""


@pytest.mark.parametrize(
    ("filename", "data", "expected_message"),
    [
        ("bad.txt", {"gps_mode": "auto"}, "Unsupported video extension"),
        ("road.mp4", {"gps_mode": "gpx"}, "Upload a GPX file"),
        ("road.mp4", {"gps_mode": "route"}, "Provide route coordinates"),
        ("road.mp4", {"gps_mode": "auto", "confidence": "0.95"}, "confidence must"),
    ],
)
def test_job_validation_errors(api_client, filename, data, expected_message):
    response = api_client.post(
        "/api/detection-jobs",
        data=data,
        files={"video": (filename, b"not a video", "video/mp4")},
    )

    assert response.status_code == 400
    assert expected_message in response.text


def test_route_job_completes_and_serves_all_artifacts(api_client, sample_video):
    response = api_client.post(
        "/api/detection-jobs",
        data={
            "gps_mode": "route",
            "route": "14.5995,120.9842;14.6001,120.9850",
        },
        files=_upload(sample_video, "road.mp4"),
    )

    assert response.status_code == 202
    job = _wait_for_job(api_client, response.json()["job_id"])

    assert job["status"] == "completed", job
    assert job["result"]["total"] == 0
    assert job["result"]["geotagged"] == 0
    assert job["result"]["gps"]["method"] == "Manual route (approximate)"
    assert job["result"]["video_playable"] is True
    for artifact in ("annotated_video", "report", "csv", "geojson"):
        download = api_client.get(
            f"/api/detection-jobs/{job['id']}/artifacts/{artifact}"
        )
        assert download.status_code == 200, artifact
        assert download.content
        if artifact in {"annotated_video", "report"}:
            assert download.headers["content-disposition"].startswith("inline;")
    with api.jobs_lock:
        encoded_video = api.jobs[job["id"]]["artifact_paths"]["annotated_video"]
    probe = subprocess.run(
        [
            api.imageio_ffmpeg.get_ffmpeg_exe(),
            "-hide_banner",
            "-i",
            str(encoded_video),
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
    )
    assert probe.returncode == 0
    assert "video: h264" in probe.stderr.lower()
    assert "yuv420p" in probe.stderr.lower()
    geojson = api_client.get(
        f"/api/detection-jobs/{job['id']}/artifacts/geojson"
    ).json()
    assert geojson == {"type": "FeatureCollection", "features": []}


def test_image_job_returns_annotated_image_and_geotagged_exports(
    api_client, sample_image, monkeypatch
):
    monkeypatch.setattr(api, "get_model", lambda: SingleDetectionModel())
    response = api_client.post(
        "/api/detection-jobs",
        data={"gps_mode": "route", "route": "14.5995,120.9842"},
        files={
            "video": (
                "road.jpg",
                sample_image.read_bytes(),
                "image/jpeg",
            )
        },
    )

    assert response.status_code == 202
    job = _wait_for_job(api_client, response.json()["job_id"])

    assert job["status"] == "completed", job
    result = job["result"]
    assert result["media_type"] == "image"
    assert result["video_playable"] is False
    assert result["total"] == 1
    assert result["geotagged"] == 1
    assert result["counts"] == {"Road Obstruction": 1}
    for artifact in ("annotated_image", "report", "csv", "geojson"):
        download = api_client.get(
            f"/api/detection-jobs/{job['id']}/artifacts/{artifact}"
        )
        assert download.status_code == 200, artifact
        assert download.content
    annotated = api_client.get(
        f"/api/detection-jobs/{job['id']}/artifacts/annotated_image"
    )
    assert annotated.headers["content-type"] == "image/jpeg"
    geojson = api_client.get(
        f"/api/detection-jobs/{job['id']}/artifacts/geojson"
    ).json()
    assert geojson["features"][0]["geometry"]["coordinates"] == [
        120.9842,
        14.5995,
    ]
    assert geojson["features"][0]["properties"]["class"] == "Road Obstruction"


def test_failed_job_does_not_return_server_paths(api_client, tmp_path):
    response = api_client.post(
        "/api/detection-jobs",
        data={"gps_mode": "auto"},
        files={"video": ("corrupt.mp4", b"not a playable video", "video/mp4")},
    )

    assert response.status_code == 202
    job = _wait_for_job(api_client, response.json()["job_id"])

    assert job["status"] == "failed"
    assert job["error_type"] == "ValueError"
    assert job["message"] == "Detection job failed. Check the API server logs for details."
    assert str(tmp_path) not in json.dumps(job)
    assert "roads_jobs" not in json.dumps(job)


def test_video_encoding_failure_falls_back_to_original(tmp_path, monkeypatch):
    source = tmp_path / "annotated.mp4"
    source.write_bytes(b"original video")

    def fail_get_exe():
        raise RuntimeError("ffmpeg is unavailable")

    monkeypatch.setattr(api.imageio_ffmpeg, "get_ffmpeg_exe", fail_get_exe)

    result, playable = api._encode_annotated_video(source)

    assert result == source
    assert playable is False
    assert source.read_bytes() == b"original video"
