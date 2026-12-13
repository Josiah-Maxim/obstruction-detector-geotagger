#!/usr/bin/env python3
"""
YOLO detection on any video, geotagged, with an easy-to-read map report.

HOW IT FINDS WHERE EACH DETECTION HAPPENED (tried in this order)
  1. --gpx FILE      GPX track recorded while filming (phone GPS apps, Strava...)
  2. --route ...     Your own route, e.g. "13.75,121.05; 13.76,121.06" (or a text
                     file with one "lat,lon" per line). Assumes constant speed,
                     so positions are APPROXIMATE.
  3. Automatic       GPS stored inside the video (GoPro, GPS dashcams, some
                     phones). Needs ExifTool: https://exiftool.org
  If none of these work, the script asks you for a GPX/route at the end of the
  video check (only when run in a terminal).

WHAT YOU GET (next to the video)
  <video>_detected.mp4       annotated video with live coordinates on screen
  <video>_report.html        open in any browser: map, route, photos, table
  <video>_detections.csv     spreadsheet of every detection
  <video>_detections.geojson for QGIS / geojson.io / Google Earth

INPUT: paste a video path or URL (YouTube etc. via yt-dlp), or press Enter to browse.
OPTIONAL: Mapillary street-level images as an extra source (--lat/--lon).

SETUP
  pip install ultralytics opencv-python requests yt-dlp
  ExifTool (only for automatic GPS from the video file): https://exiftool.org
  Mapillary token (only for Mapillary mode): set MAPILLARY_TOKEN=MLY|...

EXAMPLES
  python detect_video.py
  python detect_video.py "C:\\videos\\drive.mp4"
  python detect_video.py drive.mp4 --gpx drive.gpx
  python detect_video.py drive.mp4 --route "13.7565,121.0583; 13.7610,121.0650"
  python detect_video.py --lat 13.7565 --lon 121.0583 --radius 300
"""

import argparse
import base64
import bisect
import csv
import json
import math
import os
import re
import shutil
import subprocess
import sys
import webbrowser
from collections import Counter
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
import requests
from ultralytics import YOLO

# ---------------- DEFAULT SETTINGS ----------------
WEIGHTS = Path(__file__).resolve().parent / "best.pt"
CONF = 0.15
IMGSZ = 640
DEFAULT_CLASS_CONF_THRESHOLDS = {
    "Garbage on Public Place": 0.28,
    "Tree": 0.20,
}
DEFAULT_DEDUPE_CONTAINMENT_THRESHOLD = 0.8
DEFAULT_DEDUPE_IOU_THRESHOLD = 0.6
MAPILLARY_API = "https://graph.mapillary.com"
MAX_RADIUS_M = 500
MAX_THUMBS = 400  # keeps the HTML report a reasonable size
# --------------------------------------------------


def parse_class_conf_overrides(value):
    """Parse comma-separated class=threshold pairs."""
    overrides = {}
    if not value.strip():
        return overrides
    for entry in value.split(","):
        class_name, separator, raw_threshold = entry.partition("=")
        class_name = class_name.strip()
        if not separator or not class_name:
            raise argparse.ArgumentTypeError(
                f"Expected Class=threshold in --class-conf entry {entry!r}."
            )
        if class_name in overrides:
            raise argparse.ArgumentTypeError(
                f"Class {class_name!r} appears more than once in --class-conf."
            )
        try:
            threshold = float(raw_threshold.strip())
        except ValueError as exc:
            raise argparse.ArgumentTypeError(
                f"Invalid confidence threshold in --class-conf entry {entry!r}."
            ) from exc
        if not math.isfinite(threshold) or not 0.0 <= threshold <= 1.0:
            raise argparse.ArgumentTypeError(
                f"Confidence threshold for {class_name!r} must be between 0 and 1."
            )
        overrides[class_name] = threshold
    return overrides


def parse_unit_interval(value):
    try:
        threshold = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Threshold must be a number between 0 and 1.") from exc
    if not math.isfinite(threshold) or not 0.0 <= threshold <= 1.0:
        raise argparse.ArgumentTypeError("Threshold must be a number between 0 and 1.")
    return threshold


CSV_FIELDS = [
    "source", "frame", "time_s", "class", "confidence", "track_id",
    "lat", "lon", "x1", "y1", "x2", "y2",
    "mapillary_id", "mapillary_url", "captured_at",
]


# =====================================================================
#  Input helpers
# =====================================================================
def clean_input(text: str) -> str:
    """Strip whitespace and the quotes Windows adds with 'Copy as path'."""
    return text.strip().strip('"').strip("'").strip()


def is_url(text: str) -> bool:
    return bool(re.match(r"^https?://", text, re.IGNORECASE))


def browse_for_video() -> str:
    from tkinter import Tk, filedialog

    root = Tk()
    root.withdraw()
    path = filedialog.askopenfilename(
        title="Select a video",
        filetypes=[
            ("Video files", "*.mp4 *.avi *.mov *.mkv *.webm *.flv *.wmv *.m4v *.ts"),
            ("All files", "*.*"),
        ],
    )
    root.destroy()
    return path


def download_video(url: str) -> str:
    try:
        import yt_dlp
    except ImportError:
        raise SystemExit("URL input needs yt-dlp:  pip install yt-dlp")

    out_dir = Path(__file__).resolve().parent / "downloads"
    out_dir.mkdir(exist_ok=True)
    opts = {
        "format": "mp4/bestvideo[ext=mp4]+bestaudio/best",
        "outtmpl": str(out_dir / "%(title).80s.%(ext)s"),
        "merge_output_format": "mp4",
        "noplaylist": True,
    }
    print(f"Downloading video from {url} ...")
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        return ydl.prepare_filename(info)


def parse_latlon(text: str):
    nums = re.findall(r"-?\d+(?:\.\d+)?", text)
    if len(nums) < 2:
        raise ValueError(f"Could not read coordinates from: {text!r} (use: 13.7565, 121.0583)")
    lat, lon = float(nums[0]), float(nums[1])
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError(f"Coordinates out of range: {lat}, {lon}")
    return lat, lon


def interactive_prompt(args):
    print("\nPaste a video path or URL, type 'm' for Mapillary images,")
    print("or press Enter to browse for a file.")
    answer = clean_input(input("> "))

    if answer.lower() in ("m", "mapillary"):
        args.lat, args.lon = parse_latlon(input("Paste location (lat, lon): "))
        r = clean_input(input(f"Search radius in metres [{args.radius:.0f}]: "))
        if r:
            args.radius = float(r)
        return None
    if not answer:
        answer = browse_for_video()
    return answer or None


# =====================================================================
#  GPS: where was the camera at each moment of the video?
# =====================================================================
def haversine_m(lat1, lon1, lat2, lon2):
    r = 6_371_000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


class GPSTrack:
    """Camera position over video time. points = [(seconds, lat, lon), ...]"""

    def __init__(self, points, method, note, approximate=False):
        self.pts = sorted(points)
        self.t = [p[0] for p in self.pts]
        self.method = method
        self.note = note
        self.approximate = approximate

    @property
    def label(self):
        return self.method

    def at(self, t):
        if len(self.pts) == 1:
            return self.pts[0][1], self.pts[0][2]
        if t < self.t[0] - 1 or t > self.t[-1] + 1:
            return None, None
        t = min(max(t, self.t[0]), self.t[-1])
        i = bisect.bisect_right(self.t, t)
        if i >= len(self.pts):
            return self.pts[-1][1], self.pts[-1][2]
        (t1, la1, lo1), (t2, la2, lo2) = self.pts[i - 1], self.pts[i]
        f = 0 if t2 == t1 else (t - t1) / (t2 - t1)
        return la1 + (la2 - la1) * f, lo1 + (lo2 - lo1) * f

    def line(self, max_points=1500):
        step = max(1, len(self.pts) // max_points)
        pts = self.pts[::step]
        if pts[-1] != self.pts[-1]:
            pts.append(self.pts[-1])
        return [[round(p[1], 6), round(p[2], 6)] for p in pts]

    # ---- constructors ------------------------------------------------
    @classmethod
    def from_gpx(cls, path, offset=0.0):
        import xml.etree.ElementTree as ET

        root = ET.parse(path).getroot()
        raw = []
        for el in root.iter():
            if el.tag.endswith("trkpt"):
                time_el = next((c for c in el if c.tag.endswith("time")), None)
                if time_el is None or not time_el.text:
                    continue
                ts = datetime.fromisoformat(time_el.text.strip().replace("Z", "+00:00"))
                raw.append((ts, float(el.attrib["lat"]), float(el.attrib["lon"])))
        if len(raw) < 2:
            raise ValueError("GPX needs at least 2 track points with timestamps.")
        raw.sort(key=lambda p: p[0])
        t0 = raw[0][0]
        pts = [((ts - t0).total_seconds() - offset, la, lo) for ts, la, lo in raw]
        return cls(
            pts, "GPX track",
            "Positions come from your GPX track, matched to the video by time. "
            "If markers look shifted along the road, adjust --gps-offset.",
        )

    @classmethod
    def from_route(cls, points, duration):
        if len(points) == 1:
            la, lo = points[0]
            return cls(
                [(0.0, la, lo)], "Manual location (approximate)",
                "APPROXIMATE: you entered a single location, so every detection "
                "shares it. Enter a start and end point (or more) to spread "
                "detections along the route.",
                approximate=True,
            )
        if len(points) < 2:
            raise ValueError("Enter at least one location as: lat, lon")
        if duration <= 0:
            raise ValueError("Video duration unknown, cannot spread a route over it.")
        cum = [0.0]
        for a, b in zip(points, points[1:]):
            cum.append(cum[-1] + haversine_m(a[0], a[1], b[0], b[1]))
        total = cum[-1] or 1.0
        pts = [(d / total * duration, la, lo) for d, (la, lo) in zip(cum, points)]
        return cls(
            pts, "Manual route (approximate)",
            "APPROXIMATE: positions are estimated by assuming the camera moved at "
            "constant speed along the route you provided. Add more waypoints for "
            "better accuracy.",
            approximate=True,
        )


def parse_route(text):
    p = Path(text)
    if p.is_file():
        chunks = [l for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    else:
        chunks = [c for c in re.split(r"[;\n]", text) if c.strip()]
    return [parse_latlon(c) for c in chunks]


def _parse_exif_dt(s):
    s = s.strip().rstrip("Z")
    for fmt in ("%Y:%m:%d %H:%M:%S.%f", "%Y:%m:%d %H:%M:%S"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    return None


def read_embedded_gps(video_path, duration, offset=0.0):
    """Read GPS stored inside the video with ExifTool. Returns (GPSTrack|None, reason)."""
    exe = shutil.which("exiftool")
    if not exe:
        return None, "ExifTool is not installed (https://exiftool.org)"

    def run(fmt):
        out = subprocess.run(
            [exe, "-ee", "-n", "-p", fmt, str(video_path)],
            capture_output=True, text=True, errors="ignore",
        ).stdout
        return [l.strip() for l in out.splitlines() if l.strip()]

    def valid(lat, lon):
        return not (lat == 0 and lon == 0) and abs(lat) <= 90 and abs(lon) <= 180

    # (a) timestamped GPS samples (GoPro, many dashcams)
    samples = []
    for line in run("$GPSDateTime|$GPSLatitude|$GPSLongitude"):
        parts = line.split("|")
        if len(parts) != 3:
            continue
        dt = _parse_exif_dt(parts[0])
        try:
            lat, lon = float(parts[1]), float(parts[2])
        except ValueError:
            continue
        if dt and valid(lat, lon):
            samples.append((dt, lat, lon))
    if len(samples) >= 2:
        samples.sort(key=lambda s: s[0])
        t0 = samples[0][0]
        pts = [((d - t0).total_seconds() - offset, la, lo) for d, la, lo in samples]
        if pts[-1][0] > pts[0][0]:
            return GPSTrack(
                pts, "GPS embedded in video",
                "Positions come from GPS data recorded inside the video file.",
            ), ""

    # (b) coordinates without timestamps -> spread evenly over the video
    coords = []
    for line in run("$GPSLatitude|$GPSLongitude"):
        parts = line.split("|")
        try:
            lat, lon = float(parts[0]), float(parts[1])
        except (ValueError, IndexError):
            continue
        if valid(lat, lon):
            coords.append((lat, lon))
    if not coords:  # (c) single combined position tag (phones)
        for line in run("$GPSPosition"):
            try:
                lat, lon = parse_latlon(line)
            except ValueError:
                continue
            if valid(lat, lon):
                coords.append((lat, lon))

    if len(coords) >= 2 and duration > 0:
        n = len(coords)
        pts = [(i / (n - 1) * duration, la, lo) for i, (la, lo) in enumerate(coords)]
        return GPSTrack(
            pts, "GPS embedded in video (no timestamps)",
            "APPROXIMATE: the video has GPS points without timestamps, so they were "
            "spread evenly over the video's length.",
            approximate=True,
        ), ""
    if len(coords) == 1:
        la, lo = coords[0]
        return GPSTrack(
            [(0.0, la, lo)], "Single location from video",
            "APPROXIMATE: the video only stores ONE location, so every detection "
            "shares it. Use --gpx or --route for per-detection positions.",
            approximate=True,
        ), ""
    return None, "no GPS data found inside the video"


# =====================================================================
#  GPS printed on the video picture (e.g. the "GPS Map Camera" app) -> OCR
#  (overlay-ocr v2)
# =====================================================================
_OVERLAY_NUM = r"(\d(?:\s?\d){0,2})\s*[.,]\s*(\d{4,8})"
_OVERLAY_RE = re.compile(
    r"Lat\w{0,3}\D{0,3}" + _OVERLAY_NUM + r"\D{0,14}?L[oa]ng\w{0,3}\D{0,3}" + _OVERLAY_NUM,
    re.IGNORECASE | re.DOTALL,
)
_OVERLAY_CACHE = {}


def _setup_tesseract():
    "Return (pytesseract module or None, reason)."
    try:
        import pytesseract
    except ImportError:
        return None, "pytesseract is not installed (pip install pytesseract)"
    executable = shutil.which("tesseract")
    if executable:
        pytesseract.pytesseract.tesseract_cmd = executable
    else:
        for p in (r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                  r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"):
            if Path(p).exists():
                pytesseract.pytesseract.tesseract_cmd = p
                break
        else:
            return None, ("Tesseract OCR is not installed "
                          "(https://github.com/UB-Mannheim/tesseract/wiki)")
    return pytesseract, ""


def _parse_overlay(text):
    m = _OVERLAY_RE.search(text)
    if not m:
        return None
    a, b, c, d = (g.replace(" ", "") for g in m.groups())
    lat, lon = float(a + "." + b), float(c + "." + d)
    if abs(lat) > 90 or abs(lon) > 180 or (lat == 0 and lon == 0):
        return None
    return lat, lon


def _overlay_full_read(pyt, frame):
    "Search the bottom of the frame for the Lat/Long text. Returns (value, box|None)."
    h, w = frame.shape[:2]
    y_off = int(h * 0.55)
    gray = cv2.cvtColor(frame[y_off:, :], cv2.COLOR_BGR2GRAY)
    s = 2.0 if w < 1500 else 1.0
    big = 255 - cv2.resize(gray, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
    d = pyt.image_to_data(big, config="--psm 11", output_type=pyt.Output.DICT)
    v = _parse_overlay(" ".join(t for t in d["text"] if t.strip()))
    box = None
    if v:  # remember where the text is, so later frames only need a tiny area
        for k, t in enumerate(d["text"]):
            if re.match(r"(?i)^lat\w{0,3}$", t.strip()):
                x, y, ht = d["left"][k] / s, d["top"][k] / s + y_off, d["height"][k] / s
                box = (int(x - ht * 0.8), int(y - ht * 0.8), int(x + ht * 26), int(y + ht * 2.0))
                break
    return v, box


def _overlay_fast_read(pyt, frame, box):
    "Read only the small area where the text was found before."
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = box
    x1, y1, x2, y2 = max(0, x1), max(0, y1), min(w, x2), min(h, y2)
    if x2 - x1 < 20 or y2 - y1 < 8:
        return None
    g = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
    g = cv2.resize(g, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
    _, b = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    if b.mean() < 127:
        b = 255 - b
    b = cv2.copyMakeBorder(b, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
    return _parse_overlay(pyt.image_to_string(b, config="--psm 6"))


def read_overlay_gps(video_path, duration, offset=0.0, samples_per_s=0.5, max_samples=40):
    "Read 'Lat ... Long ...' text printed on the video. Returns (GPSTrack|None, reason)."
    try:
        st = Path(video_path).stat()
        key = (str(video_path), st.st_size, st.st_mtime)
    except OSError:
        key = None
    if key is not None and key in _OVERLAY_CACHE:
        return _OVERLAY_CACHE[key]
    result = _read_overlay_gps(video_path, samples_per_s, max_samples)
    if key is not None:
        _OVERLAY_CACHE[key] = result
    return result


def _read_overlay_gps(video_path, samples_per_s, max_samples):
    pyt, why = _setup_tesseract()
    if pyt is None:
        return None, why

    cap = cv2.VideoCapture(str(video_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if total <= 0:
        cap.release()
        return None, "could not read the video"
    secs = total / fps
    n = max(3, min(max_samples, int(round(secs * samples_per_s))))
    idxs = [min(total - 1, int((k + 0.5) * total / n)) for k in range(n)]

    pts, misses, box = [], 0, None
    for i in idxs:
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ok, frame = cap.read()
        if not ok:
            continue
        v = _overlay_fast_read(pyt, frame, box) if box else None
        if v is None:
            try:
                v, b2 = _overlay_full_read(pyt, frame)
            except Exception as e:  # Tesseract failed to run
                cap.release()
                return None, f"OCR failed: {e}"
            if b2:
                box = b2
        if v:
            pts.append((i / fps, v[0], v[1]))
        elif not pts:
            misses += 1
            if misses >= 4:  # no coordinates printed on this video: stop early
                break
    cap.release()

    if not pts:
        return None, "no coordinates found in the text printed on the video"

    # drop misread values: far from the median of their neighbours
    clean = []
    for k, (t, la, lo) in enumerate(pts):
        near = pts[max(0, k - 2): k + 3]
        mla = sorted(p[1] for p in near)[len(near) // 2]
        mlo = sorted(p[2] for p in near)[len(near) // 2]
        if haversine_m(la, lo, mla, mlo) <= 300:
            clean.append((t, la, lo))
    if not clean:
        return None, "the coordinates printed on the video could not be read reliably"

    if len(clean) == 1:
        t, la, lo = clean[0]
        return GPSTrack(
            [(0.0, la, lo)], "Single location read from video text",
            "APPROXIMATE: only one position could be read from the text printed on the "
            "video, so every detection shares it.",
            approximate=True,
        ), ""

    # hold the first/last position at the very start/end of the video
    clean.insert(0, (0.0, clean[0][1], clean[0][2]))
    clean.append((max(secs, clean[-1][0]), clean[-1][1], clean[-1][2]))
    return GPSTrack(
        clean, "GPS read from text printed on the video (OCR)",
        "APPROXIMATE: positions were read from coordinates printed on the video "
        "(about one reading every two seconds) and interpolated between readings. "
        "Check a few pins on the map.",
        approximate=True,
    ), ""


def resolve_gps(video_path, args, duration):
    """Pick the best available GPS source for this video."""
    try:
        if args.gpx:
            return GPSTrack.from_gpx(args.gpx, args.gps_offset)
        if args.route:
            return GPSTrack.from_route(parse_route(args.route), duration)
    except (ValueError, OSError) as e:
        print(f"Could not use the GPS source you gave: {e}")

    track, why = read_embedded_gps(video_path, duration, args.gps_offset)
    if track:
        return track
    print(f"No automatic GPS: {why}.")

    if getattr(args, "overlay_ocr", True):
        track, why2 = read_overlay_gps(video_path, duration)
        if track:
            return track
        print(f"No GPS text found on the video: {why2}.")

    if sys.stdin.isatty() and not args.no_prompt:
        print("To geotag this video, paste ONE of:")
        print("  - the path to a .gpx file")
        print("  - ONE location:  13.7565,121.0583")
        print("  - or a route:    13.7565,121.0583; 13.7610,121.0650   (start; ...; end)")
        ans = clean_input(input("Press Enter to skip > "))
        if ans:
            try:
                if ans.lower().endswith(".gpx") and Path(ans).is_file():
                    return GPSTrack.from_gpx(ans, args.gps_offset)
                return GPSTrack.from_route(parse_route(ans), duration)
            except (ValueError, OSError) as e:
                print(f"Could not use that: {e}")
    print("Continuing WITHOUT geotags (detections will not appear on the map).")
    return None


# =====================================================================
#  Detection log -> CSV, GeoJSON, thumbnails
# =====================================================================
def make_thumb(frame, info, pad=0.15, max_w=180):
    h, w = frame.shape[:2]
    bw, bh = info["x2"] - info["x1"], info["y2"] - info["y1"]
    x1 = max(0, int(info["x1"] - bw * pad))
    y1 = max(0, int(info["y1"] - bh * pad))
    x2 = min(w, int(info["x2"] + bw * pad))
    y2 = min(h, int(info["y2"] + bh * pad))
    crop = frame[y1:y2, x1:x2]
    if crop.size == 0:
        return None
    if crop.shape[1] > max_w:
        s = max_w / crop.shape[1]
        crop = cv2.resize(crop, (max_w, max(1, int(crop.shape[0] * s))))
    ok, buf = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 70])
    if not ok:
        return None
    return "data:image/jpeg;base64," + base64.b64encode(buf).decode()


class DetectionLog:
    def __init__(self):
        self.rows = []
        self.thumbs = 0

    def add(self, frame=None, info=None, **row):
        if frame is not None and info is not None and self.thumbs < MAX_THUMBS:
            t = make_thumb(frame, info)
            if t:
                row["_thumb"] = t
                self.thumbs += 1
        self.rows.append(row)

    def save(self, base: Path):
        csv_path = base.with_name(base.name + "_detections.csv")
        geo_path = base.with_name(base.name + "_detections.geojson")

        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
            w.writeheader()
            for r in self.rows:
                w.writerow({k: r.get(k, "") for k in CSV_FIELDS})

        features = []
        for r in self.rows:
            if r.get("lat") in (None, "") or r.get("lon") in (None, ""):
                continue
            props = {k: v for k, v in r.items()
                     if k not in ("lat", "lon") and not k.startswith("_")}
            features.append({
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]},
                "properties": props,
            })
        with open(geo_path, "w", encoding="utf-8") as f:
            json.dump({"type": "FeatureCollection", "features": features}, f, indent=2)

        print(f"Spreadsheet (CSV): {csv_path}")
        print(f"GeoJSON          : {geo_path}  ({len(features)} geotagged)")


# =====================================================================
#  HTML report
# =====================================================================
REPORT_TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Detection report</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<style>
 *{box-sizing:border-box} body{margin:0;font:15px/1.45 system-ui,Segoe UI,Roboto,sans-serif;color:#1c2330;background:#f4f6f9}
 header{padding:22px 28px;background:#1c2b44;color:#fff} header h1{margin:0 0 4px;font-size:22px}
 header p{margin:0;opacity:.8;font-size:13px;word-break:break-all}
 .wrap{max-width:1300px;margin:0 auto;padding:18px 20px 40px}
 .cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin-bottom:14px}
 .card{background:#fff;border-radius:10px;padding:12px 16px;box-shadow:0 1px 3px rgba(0,0,0,.08)}
 .card small{display:block;color:#6b7686;font-size:12px;text-transform:uppercase;letter-spacing:.04em}
 .card b{font-size:20px}
 .notice{padding:11px 16px;border-radius:8px;margin-bottom:14px;background:#e8f1fd;border-left:4px solid #3b7ddd}
 .notice.warn{background:#fff4e0;border-color:#e69a1a}
 .grid{display:grid;grid-template-columns:260px 1fr;gap:14px}
 @media(max-width:800px){.grid{grid-template-columns:1fr}}
 .panel{background:#fff;border-radius:10px;padding:14px 16px;box-shadow:0 1px 3px rgba(0,0,0,.08)}
 .panel h2,.sec h2{margin:0 0 10px;font-size:15px}
 .leg{display:flex;align-items:center;gap:8px;padding:6px 0;cursor:pointer;border-bottom:1px solid #eef1f5}
 .dot{width:13px;height:13px;border-radius:50%;flex:none;border:2px solid #fff;box-shadow:0 0 0 1px #0003}
 .leg span.n{margin-left:auto;font-weight:600}
 #map{height:520px;border-radius:10px;box-shadow:0 1px 3px rgba(0,0,0,.08)}
 .sec{margin-top:18px}.tw{overflow:auto;background:#fff;border-radius:10px;box-shadow:0 1px 3px rgba(0,0,0,.08)}
 table{border-collapse:collapse;width:100%;font-size:14px}
 th,td{padding:8px 12px;text-align:left;border-bottom:1px solid #eef1f5;white-space:nowrap}
 th{background:#f0f3f8;position:sticky;top:0} td img{height:44px;border-radius:4px;vertical-align:middle}
 a{color:#1b66c9}.hint{color:#6b7686;font-size:13px;margin:6px 0 0}
 .pop img{max-width:170px;display:block;margin:4px 0;border-radius:4px}
</style></head><body>
<header><h1 id="title"></h1><p id="sub"></p></header>
<div class="wrap">
 <div class="cards" id="cards"></div>
 <div class="notice" id="gpsnote"></div>
 <div class="grid">
  <div class="panel"><h2>What was found</h2><div id="legend"></div>
   <p class="hint">Tick or untick a type to show or hide it on the map and table.</p></div>
  <div id="map"></div>
 </div>
 <div class="sec"><h2>All detections</h2>
  <div class="tw"><table><thead><tr><th>#</th><th>Photo</th><th id="thWhen">Time</th><th>Type</th>
  <th>Confidence</th><th>Location</th><th>Map link</th></tr></thead><tbody id="rows"></tbody></table></div></div>
</div>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
const D = __DATA__;
const PAL=["#e6194b","#3cb44b","#4363d8","#f58231","#911eb4","#00a3a3","#9a6324","#c2185b","#6b8e00","#000075"];
const esc=s=>String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt=s=>{if(s==null)return "—";const m=Math.floor(s/60),x=Math.floor(s%60);return m+":"+String(x).padStart(2,"0")};
const classes=[...new Set(D.detections.map(d=>d.class))].sort();
const color={};classes.forEach((c,i)=>color[c]=PAL[i%PAL.length]);
const geo=D.detections.filter(d=>d.lat!=null&&d.lon!=null);
const isVideo=D.kind==="video";

document.title="Detection report - "+D.title;
document.getElementById("title").textContent=D.title;
document.getElementById("sub").textContent=D.source;
if(!isVideo)document.getElementById("thWhen").textContent="Photo date";

const cards=[
 ["Total detections",D.detections.length],
 ["Placed on map",geo.length+" of "+D.detections.length],
 isVideo?["Video length",fmt(D.duration)]:["Images checked",D.images],
 ["Location source",D.gps.method]
];
document.getElementById("cards").innerHTML=cards.map(c=>`<div class="card"><small>${esc(c[0])}</small><b>${esc(c[1])}</b></div>`).join("");
const note=document.getElementById("gpsnote");
note.textContent=D.gps.note;
if(D.gps.approximate||!geo.length)note.classList.add("warn");

let map=null;const groups={};
if(geo.length||D.route.length>1){
 map=L.map("map");
 L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",{maxZoom:19,attribution:"&copy; OpenStreetMap contributors"}).addTo(map);
 const bounds=[];
 if(D.route.length>1){L.polyline(D.route,{color:"#3b7ddd",weight:4,opacity:.55}).addTo(map);D.route.forEach(p=>bounds.push(p));
  L.circleMarker(D.route[0],{radius:6,color:"#0a0",fillColor:"#0c0",fillOpacity:1}).bindTooltip("Start").addTo(map);
  L.circleMarker(D.route[D.route.length-1],{radius:6,color:"#a00",fillColor:"#e00",fillOpacity:1}).bindTooltip("End").addTo(map);}
 classes.forEach(c=>groups[c]=L.layerGroup().addTo(map));
 geo.forEach(d=>{
  const when=isVideo?("Video time "+fmt(d.time)):(d.captured?("Photo taken "+esc(d.captured)):"");
  let h=`<div class="pop"><b>${esc(d.class)}</b> (${Math.round(d.conf*100)}%)`;
  if(d.thumb)h+=`<img src="${d.thumb}">`;
  h+=`<br>${when}<br>${d.lat.toFixed(5)}, ${d.lon.toFixed(5)}<br><a target="_blank" rel="noopener" href="https://www.google.com/maps?q=${d.lat},${d.lon}">Open in Google Maps</a>`;
  if(d.mapillary_url)h+=` · <a target="_blank" rel="noopener" href="${esc(d.mapillary_url)}">Mapillary photo</a>`;
  h+="</div>";
  L.circleMarker([d.lat,d.lon],{radius:8,color:"#fff",weight:2,fillColor:color[d.class],fillOpacity:.95}).bindPopup(h).addTo(groups[d.class]);
  bounds.push([d.lat,d.lon]);
 });
 if(bounds.length)map.fitBounds(bounds,{padding:[30,30],maxZoom:18});
}else{
 document.getElementById("map").outerHTML='<div class="panel" style="display:flex;align-items:center;justify-content:center;color:#6b7686;min-height:200px;text-align:center">No location data, so there is nothing to show on a map.<br>Re-run with --gpx or --route to place detections.</div>';
}

const counts={};D.detections.forEach(d=>counts[d.class]=(counts[d.class]||0)+1);
const legend=document.getElementById("legend");
if(!classes.length)legend.textContent="Nothing was detected.";
classes.forEach(c=>{
 const l=document.createElement("label");l.className="leg";
 l.innerHTML=`<input type="checkbox" checked><span class="dot" style="background:${color[c]}"></span><span>${esc(c)}</span><span class="n">${counts[c]}</span>`;
 l.querySelector("input").onchange=e=>{
  if(map)e.target.checked?map.addLayer(groups[c]):map.removeLayer(groups[c]);
  document.querySelectorAll('tr[data-c="'+CSS.escape(c)+'"]').forEach(r=>r.style.display=e.target.checked?"":"none");
 };
 legend.appendChild(l);
});

const tb=document.getElementById("rows");
D.detections.forEach((d,i)=>{
 const tr=document.createElement("tr");tr.dataset.c=d.class;
 const loc=d.lat!=null?`${d.lat.toFixed(5)}, ${d.lon.toFixed(5)}`:"—";
 const link=d.lat!=null?`<a target="_blank" rel="noopener" href="https://www.google.com/maps?q=${d.lat},${d.lon}">Google Maps</a>`:"—";
 const when=isVideo?fmt(d.time):(d.captured?esc(d.captured):"—");
 tr.innerHTML=`<td>${i+1}</td><td>${d.thumb?`<img src="${d.thumb}">`:""}</td><td>${when}</td>
  <td><span class="dot" style="display:inline-block;vertical-align:middle;background:${color[d.class]}"></span> ${esc(d.class)}</td>
  <td>${Math.round(d.conf*100)}%</td><td>${loc}</td><td>${link}</td>`;
 tb.appendChild(tr);
});
</script></body></html>
"""


def write_report(path: Path, *, kind, title, source, gps_info, route, log,
                 duration=0.0, images=0):
    detections = []
    for r in log.rows:
        t = r.get("time_s")
        detections.append({
            "class": r["class"],
            "conf": r["confidence"],
            "time": t if isinstance(t, (int, float)) else None,
            "lat": r.get("lat") if r.get("lat") not in ("", None) else None,
            "lon": r.get("lon") if r.get("lon") not in ("", None) else None,
            "thumb": r.get("_thumb"),
            "captured": r.get("captured_at") or None,
            "mapillary_url": r.get("mapillary_url") or None,
        })
    data = {
        "kind": kind, "title": title, "source": source, "duration": duration,
        "images": images, "gps": gps_info, "route": route, "detections": detections,
    }
    payload = json.dumps(data).replace("</", "<\\/")
    path.write_text(REPORT_TEMPLATE.replace("__DATA__", payload), encoding="utf-8")
    print(f"Visual report    : {path}   <-- open this one")


def open_report(path: Path, args):
    if args.open_report:
        try:
            webbrowser.open(path.resolve().as_uri())
        except Exception:
            pass


# =====================================================================
#  YOLO helpers
# =====================================================================
def infer(model, frame, args, track):
    if track:
        return model.track(
            source=frame, persist=True, conf=args.conf,
            imgsz=args.imgsz, verbose=False,
        )[0]
    return model.predict(
        source=frame, conf=args.conf, imgsz=args.imgsz, verbose=False
    )[0]


def box_info(model, box):
    cls_id = int(box.cls[0])
    tid = int(box.id[0]) if getattr(box, "id", None) is not None else None
    x1, y1, x2, y2 = [round(float(v), 1) for v in box.xyxy[0]]
    return {
        "class_id": cls_id,
        "class": model.names[cls_id],
        "confidence": round(float(box.conf[0]), 3),
        "track_id": tid,
        "x1": x1, "y1": y1, "x2": x2, "y2": y2,
    }


_PREVIEW_OK = True


def show_preview(title, img):
    """Show a preview window. Returns True if the user pressed Q.
    If this OpenCV build has no window support, preview is switched off
    and processing continues normally."""
    global _PREVIEW_OK
    if not _PREVIEW_OK:
        return False
    try:
        cv2.imshow(title, img)
        return (cv2.waitKey(1) & 0xFF) == ord("q")
    except cv2.error:
        _PREVIEW_OK = False
        print("\nPreview window not available (OpenCV was installed without window "
              "support). Continuing without preview.")
        print("To fix: pip uninstall -y opencv-python opencv-python-headless "
              "&& pip install opencv-python\n")
        return False


def close_previews():
    try:
        cv2.destroyAllWindows()
    except cv2.error:
        pass


def draw_hud(img, lat, lon, approximate):
    h = img.shape[0]
    scale = max(0.5, h / 1200)
    txt = f"{'~' if approximate else ''}{lat:.5f}, {lon:.5f}"
    font = cv2.FONT_HERSHEY_SIMPLEX
    (tw, th), base = cv2.getTextSize(txt, font, scale, 2)
    x, y = 12, h - 14
    cv2.rectangle(img, (x - 6, y - th - 8), (x + tw + 6, y + base + 4), (0, 0, 0), -1)
    cv2.putText(img, txt, (x, y), font, scale, (255, 255, 255), 2, cv2.LINE_AA)


# =====================================================================
#  VIDEO MODE
# =====================================================================
# =====================================================================
#  Simple tracker (used for counting unique objects)
# =====================================================================
def _iou(a, b):
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def _containment(a, b):
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    smaller_area = min(area_a, area_b)
    return inter / smaller_area if smaller_area > 0 else 0.0


def filter_detections_by_class_conf(detections, global_conf, class_conf=None):
    thresholds = dict(DEFAULT_CLASS_CONF_THRESHOLDS)
    thresholds.update(class_conf or {})
    kept = [
        detection for detection in detections
        if detection["confidence"] >= max(
            global_conf, thresholds.get(detection["class"], global_conf)
        )
    ]
    return kept, len(detections) - len(kept)


def merge_duplicate_detections(
    detections,
    containment_threshold=DEFAULT_DEDUPE_CONTAINMENT_THRESHOLD,
    iou_threshold=DEFAULT_DEDUPE_IOU_THRESHOLD,
):
    """Keep the highest-confidence same-class box from each overlapping group."""
    ranked = sorted(
        enumerate(detections),
        key=lambda item: (-item[1]["confidence"], item[0]),
    )
    kept = []
    for index, detection in ranked:
        box = (detection["x1"], detection["y1"], detection["x2"], detection["y2"])
        duplicate = False
        for _kept_index, other in kept:
            if detection["class_id"] != other["class_id"]:
                continue
            other_box = (other["x1"], other["y1"], other["x2"], other["y2"])
            if (_containment(box, other_box) > containment_threshold
                    or _iou(box, other_box) > iou_threshold):
                duplicate = True
                break
        if not duplicate:
            kept.append((index, detection))
    kept.sort(key=lambda item: item[0])
    return [detection for _index, detection in kept], len(detections) - len(kept)


def validate_class_conf_overrides(model, args):
    overrides = getattr(args, "class_conf", {})
    if not overrides:
        return
    names = model.names.values() if isinstance(model.names, dict) else model.names
    unknown = sorted(set(overrides) - set(names))
    if unknown:
        raise ValueError(
            f"Unknown class name(s) in --class-conf: {', '.join(unknown)}. "
            f"Model classes: {', '.join(str(name) for name in names)}"
        )


class SimpleTracker:
    """Gives every detection a track_id by matching it to an object of the SAME
    class seen recently. Unlike YOLO's tracker it keeps low-confidence boxes, and it
    predicts motion, so an object that blinks out for a second or two and comes back
    keeps its old ID (and is not counted twice).

    max_age : processed frames an object may vanish and still be recognised
    iou_thr : minimum overlap with the PREDICTED box to call it the same object
    """

    def __init__(self, iou_thr=0.10, max_age=36, frame_w=1920, frame_h=1080):
        self.iou_thr = iou_thr
        self.max_age = max_age
        self.w = float(frame_w)
        self.h = float(frame_h)
        self.tracks = {}
        self.next_id = 1

    # -- helpers -----------------------------------------------------
    def _predicted(self, t, steps):
        dx, dy = t["vx"] * steps, t["vy"] * steps
        x1, y1, x2, y2 = t["box"]
        return (x1 + dx, y1 + dy, x2 + dx, y2 + dy)

    def _gate(self, t, box):
        """Distance between where the track should be and the detection, scaled so
        that a value below 1.0 means 'close enough to be the same object'."""
        px1, py1, px2, py2 = self._predicted(t, t["missed"] + 1)
        wt, ht = px2 - px1, py2 - py1
        wd, hd = box[2] - box[0], box[3] - box[1]
        ratio = max(wd * hd, 1.0) / max(wt * ht, 1.0)
        if ratio < 0.25 or ratio > 4.0:  # very different size -> different object
            return None
        growth = 1.0 + 0.15 * t["missed"]
        gx = min(max(0.5 * (wt + wd), 0.015 * self.w) * growth, 0.15 * self.w)
        gy = min(max(0.5 * (ht + hd), 0.03 * self.h) * growth, 0.20 * self.h)
        dx = (box[0] + box[2]) / 2 - (px1 + px2) / 2
        dy = (box[1] + box[3]) / 2 - (py1 + py2) / 2
        return (dx / gx) ** 2 + (dy / gy) ** 2

    def _match(self, tid, d, box):
        t = self.tracks[tid]
        k = t["missed"] + 1
        ocx, ocy = (t["box"][0] + t["box"][2]) / 2, (t["box"][1] + t["box"][3]) / 2
        ncx, ncy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        t["vx"] = 0.5 * t["vx"] + 0.5 * (ncx - ocx) / k
        t["vy"] = 0.5 * t["vy"] + 0.5 * (ncy - ocy) / k
        t["box"] = box
        t["missed"] = 0
        t["hits"] += 1
        t["conf"] = d["confidence"]
        d["track_id"] = tid

    # -- main step ---------------------------------------------------
    def update(self, dets):
        boxes = [(d["x1"], d["y1"], d["x2"], d["y2"]) for d in dets]
        used_t, used_d = set(), set()

        # pass 1: overlap with the place the object is expected to be
        pairs = []
        for tid, t in self.tracks.items():
            pb = self._predicted(t, t["missed"] + 1)
            for di, d in enumerate(dets):
                if d["class_id"] != t["cls"]:
                    continue
                iou = _iou(pb, boxes[di])
                if iou >= self.iou_thr:
                    pairs.append((iou, tid, di))
        pairs.sort(reverse=True)
        for _, tid, di in pairs:
            if tid in used_t or di in used_d:
                continue
            used_t.add(tid)
            used_d.add(di)
            self._match(tid, dets[di], boxes[di])

        # pass 2: nearby and similar size (thin poles move fast between frames)
        pairs = []
        for tid, t in self.tracks.items():
            if tid in used_t:
                continue
            for di, d in enumerate(dets):
                if di in used_d or d["class_id"] != t["cls"]:
                    continue
                s = self._gate(t, boxes[di])
                if s is not None and s < 1.0:
                    pairs.append((-s, tid, di))
        pairs.sort(reverse=True)
        for _, tid, di in pairs:
            if tid in used_t or di in used_d:
                continue
            used_t.add(tid)
            used_d.add(di)
            self._match(tid, dets[di], boxes[di])

        # anything left over is a new object
        created = set()
        for di, d in enumerate(dets):
            if di in used_d:
                continue
            tid = self.next_id
            self.next_id += 1
            self.tracks[tid] = {
                "cls": d["class_id"], "box": boxes[di], "missed": 0, "hits": 1,
                "vx": 0.0, "vy": 0.0, "conf": d["confidence"],
            }
            d["track_id"] = tid
            created.add(tid)

        # forget objects that have been gone too long
        for tid in list(self.tracks):
            if tid in used_t or tid in created:
                continue
            self.tracks[tid]["missed"] += 1
            if self.tracks[tid]["missed"] > self.max_age:
                del self.tracks[tid]
        return dets

    def confirmed(self, min_hits, hold):
        """Objects that count (seen >= min_hits frames) and were seen at most
        `hold` frames ago. Boxes of briefly-missing objects are extrapolated."""
        out = []
        for tid, t in self.tracks.items():
            if t["hits"] < min_hits or t["missed"] > hold:
                continue
            box = t["box"] if t["missed"] == 0 else self._predicted(t, t["missed"])
            out.append((tid, t["cls"], box, t["conf"]))
        return out


_PALETTE = [(60, 76, 231), (113, 204, 46), (219, 152, 52), (15, 196, 241),
            (182, 89, 155), (156, 188, 26), (34, 126, 230), (96, 174, 39)]


def draw_tracks(img, items, names):
    """Draw object boxes and class labels, including track IDs when available."""
    h = img.shape[0]
    thick = max(2, int(h / 540))
    fs = max(0.5, h / 1400)
    font = cv2.FONT_HERSHEY_SIMPLEX
    for tid, cls, box, conf in items:
        color = _PALETTE[cls % len(_PALETTE)]
        x1, y1, x2, y2 = [int(v) for v in box]
        cv2.rectangle(img, (x1, y1), (x2, y2), color, thick)
        label = str(names.get(cls, cls))
        if tid is not None:
            label += f" #{tid}"
        label += f" {conf:.2f}"
        (tw, th), base = cv2.getTextSize(label, font, fs, 2)
        ty = y1 if y1 - th - base - 4 >= 0 else y1 + th + base + 4
        cv2.rectangle(img, (x1, ty - th - base - 4), (x1 + tw + 6, ty), color, -1)
        cv2.putText(img, label, (x1 + 3, ty - base - 2), font, fs,
                    (255, 255, 255), 2, cv2.LINE_AA)


def draw_detection_boxes(img, detections, names):
    items = [
        (
            detection["track_id"],
            detection["class_id"],
            (detection["x1"], detection["y1"], detection["x2"], detection["y2"]),
            detection["confidence"],
        )
        for detection in detections
    ]
    draw_tracks(img, items, names)


def reencode_annotated_video(path):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        print("ffmpeg not found; keeping annotated video in mp4v format.")
        return

    encoded_path = path.with_name(path.stem + "_h264.tmp.mp4")
    try:
        result = subprocess.run(
            [
                ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(path), "-c:v", "libx264", "-preset", "fast",
                "-crf", "23", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                str(encoded_path),
            ],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            detail = result.stderr.strip() or "ffmpeg returned a non-zero exit code"
            raise RuntimeError(f"Could not encode annotated video as H.264: {detail}")
        if not encoded_path.is_file() or encoded_path.stat().st_size == 0:
            raise RuntimeError("ffmpeg did not create an H.264 output video.")
        os.replace(encoded_path, path)
    finally:
        if encoded_path.exists():
            encoded_path.unlink()
    print("Annotated video encoded as H.264.")


def process_video(model, video_path, args, log):
    validate_class_conf_overrides(model, args)
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError(f"Unable to open video: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps <= 0 or math.isnan(fps):
        fps = 30
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    duration = total / fps if total > 0 else 0.0

    vp = Path(video_path)
    print(f"\nVideo: {vp.name}  ({width}x{height} @ {fps:.1f} fps, {duration:.0f}s)")
    gps = resolve_gps(video_path, args, duration)
    if gps:
        print(f"Location source: {gps.method}")

    out_path = vp.with_name(vp.stem + "_detected.mp4")
    writer = cv2.VideoWriter(
        str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height)
    )
    if not writer.isOpened():
        cap.release()
        raise RuntimeError("Unable to create output video.")

    track = not args.no_track
    use_own = track and getattr(args, "tracker", "own") == "own"
    use_yolo_tracker = track and not use_own
    _stride = max(1, args.stride)
    gap_frames = max(3, int(round(getattr(args, "track_gap", 1.5) * fps / _stride)))
    hold_frames = min(gap_frames, max(2, int(round(0.4 * fps / _stride))))
    own_tracker = (SimpleTracker(max_age=gap_frames, frame_w=width, frame_h=height)
                   if use_own else None)
    draw_tracked = use_own and getattr(args, "draw", "tracked") == "tracked"
    if use_yolo_tracker:
        model.predictor = None  # fresh tracker for every video
    progress_cb = getattr(args, "progress_cb", None)
    counts, hits = Counter(), Counter()
    removed_by_class_threshold = 0
    merged_duplicate_boxes = 0
    untracked = 0
    last_boxes_info, frame_no = None, 0
    print("Press Q in the video window to stop." if args.show else "Running without preview.")

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            t = frame_no / fps
            lat, lon = gps.at(t) if gps else (None, None)

            if frame_no % args.stride == 0:
                result = infer(model, frame, args, use_yolo_tracker)
                raw_boxes_info = [box_info(model, b) for b in result.boxes]
                boxes_info, removed = filter_detections_by_class_conf(
                    raw_boxes_info, args.conf, getattr(args, "class_conf", None)
                )
                removed_by_class_threshold += removed
                boxes_info, removed = merge_duplicate_detections(
                    boxes_info,
                    getattr(args, "dedupe_containment_threshold",
                            DEFAULT_DEDUPE_CONTAINMENT_THRESHOLD),
                    getattr(args, "dedupe_iou_threshold",
                            DEFAULT_DEDUPE_IOU_THRESHOLD),
                )
                merged_duplicate_boxes += removed
                last_boxes_info = boxes_info
                if use_own:
                    own_tracker.update(boxes_info)
                for info in boxes_info:
                    key = (info["class_id"], info["track_id"])
                    if track:
                        # Count an object once, only after the tracker has followed it
                        # for --min-hits frames (filters flickering false detections).
                        if info["track_id"] is None:
                            untracked += 1
                            continue
                        hits[key] += 1
                        if hits[key] != args.min_hits:
                            continue
                    counts[info["class"]] += 1
                    log.add(
                        frame=frame, info=info,
                        source=vp.name, frame_no=frame_no, time_s=round(t, 2),
                        lat=lat, lon=lon,
                        **{k: v for k, v in info.items() if k != "class_id"},
                    )
                if draw_tracked:
                    annotated = frame.copy()
                    draw_tracks(annotated,
                                own_tracker.confirmed(args.min_hits, hold_frames),
                                model.names)
                else:
                    annotated = frame.copy()
                    draw_detection_boxes(annotated, boxes_info, model.names)
            elif last_boxes_info is not None:
                if draw_tracked:
                    annotated = frame.copy()
                    draw_tracks(annotated,
                                own_tracker.confirmed(args.min_hits, hold_frames),
                                model.names)
                else:
                    annotated = frame.copy()
                    draw_detection_boxes(annotated, last_boxes_info, model.names)
            else:
                annotated = frame

            if gps and args.hud and lat is not None:
                draw_hud(annotated, lat, lon, gps.approximate)

            writer.write(annotated)

            if args.show and show_preview("YOLO Video Detection", annotated):
                print("Stopped by user.")
                break

            frame_no += 1
            if progress_cb and frame_no % 5 == 0:
                progress_cb(frame_no, total)
            if frame_no % 60 == 0:
                msg = f"Frame {frame_no}"
                if total > 0:
                    msg += f"/{total} ({frame_no / total * 100:.1f}%)"
                print(msg)
    finally:
        cap.release()
        writer.release()
        close_previews()

    reencode_annotated_video(out_path)

    for r in log.rows:  # CSV column is called "frame"
        r["frame"] = r.pop("frame_no", "")

    if track and untracked and not counts:
        print("\nNOTE: the tracker gave no object IDs, so nothing was counted. "
              "Re-run with --no-track.")
    label = "unique objects" if track else "detections (per frame)"
    print(f"\n===== RESULTS: {label} =====")
    print(f"Frames processed: {frame_no}")
    if counts:
        for name, n in counts.most_common():
            print(f"  {name}: {n}")
    else:
        print("  Nothing detected.")
    print(f"Removed by class confidence thresholds: {removed_by_class_threshold}")
    print(f"Duplicate boxes merged: {merged_duplicate_boxes}")
    geotagged = sum(1 for r in log.rows if r.get("lat") is not None)
    print(f"Geotagged: {geotagged} of {len(log.rows)}")
    print(f"\nAnnotated video  : {out_path}")

    base = vp.with_name(vp.stem)
    log.save(base)
    gps_info = (
        {"method": gps.method, "note": gps.note, "approximate": gps.approximate}
        if gps else
        {"method": "None", "approximate": True,
         "note": "No GPS data was available for this video, so detections are listed "
                 "but cannot be placed on a map. Re-run with --gpx or --route."}
    )
    report = vp.with_name(vp.stem + "_report.html")
    write_report(
        report, kind="video", title=vp.stem, source=str(vp), gps_info=gps_info,
        route=gps.line() if gps else [], log=log, duration=frame_no / fps,
    )
    open_report(report, args)
    return {
        "annotated_video": out_path, "report": report,
        "csv": base.with_name(base.name + "_detections.csv"),
        "geojson": base.with_name(base.name + "_detections.geojson"),
        "counts": dict(counts), "total": len(log.rows), "geotagged": geotagged,
        "removed_by_class_threshold": removed_by_class_threshold,
        "merged_duplicate_boxes": merged_duplicate_boxes,
        "gps": gps_info, "duration": frame_no / fps,
    }


# =====================================================================
#  MAPILLARY MODE (optional extra source)
# =====================================================================
def mapillary_search(token, lat, lon, radius_m, limit, include_pano=False):
    if radius_m > MAX_RADIUS_M:
        print(f"Radius capped to {MAX_RADIUS_M} m (Mapillary bbox limit).")
        radius_m = MAX_RADIUS_M

    dlat = radius_m / 111_320
    dlon = radius_m / (111_320 * max(math.cos(math.radians(lat)), 0.01))
    params = {
        "bbox": f"{lon - dlon},{lat - dlat},{lon + dlon},{lat + dlat}",
        "fields": "id,geometry,captured_at,compass_angle,is_pano,thumb_2048_url",
        "limit": min(limit * 2, 2000),
    }
    r = requests.get(f"{MAPILLARY_API}/images", params=params,
                     headers={"Authorization": f"OAuth {token}"}, timeout=30)
    if r.status_code == 401 or (r.status_code == 400 and "token" in r.text.lower()):
        raise SystemExit("Mapillary rejected the token. Check MAPILLARY_TOKEN.")
    r.raise_for_status()

    data = r.json().get("data", [])
    if not include_pano:
        data = [d for d in data if not d.get("is_pano")]
    return [d for d in data if d.get("thumb_2048_url")][:limit]


def process_mapillary(model, args, log):
    validate_class_conf_overrides(model, args)
    token = args.mapillary_token or os.environ.get("MAPILLARY_TOKEN")
    if not token:
        token = clean_input(input("Paste your Mapillary client token (MLY|...): "))
    if not token:
        raise SystemExit("A Mapillary token is required for Mapillary mode.")

    print(f"\nSearching Mapillary near {args.lat}, {args.lon} (r={args.radius:.0f} m)...")
    images = mapillary_search(token, args.lat, args.lon, args.radius, args.limit, args.pano)
    if not images:
        print("No Mapillary images found here. Try a bigger radius or another location.")
        return
    print(f"Found {len(images)} images.")

    out_dir = Path(__file__).resolve().parent / "mapillary_output" / f"{args.lat:.5f}_{args.lon:.5f}"
    out_dir.mkdir(parents=True, exist_ok=True)

    counts, checked = Counter(), 0
    removed_by_class_threshold = 0
    merged_duplicate_boxes = 0
    for i, img in enumerate(images, 1):
        mid = img["id"]
        try:
            resp = requests.get(img["thumb_2048_url"], timeout=30)
            resp.raise_for_status()
            frame = cv2.imdecode(np.frombuffer(resp.content, np.uint8), cv2.IMREAD_COLOR)
        except requests.RequestException as e:
            print(f"  [{i}/{len(images)}] download failed for {mid}: {e}")
            continue
        if frame is None:
            continue
        checked += 1

        result = infer(model, frame, args, track=False)
        ilon, ilat = img["geometry"]["coordinates"]
        cap_ms = img.get("captured_at")
        when = datetime.fromtimestamp(cap_ms / 1000).strftime("%Y-%m-%d") if cap_ms else ""

        raw_boxes_info = [box_info(model, box) for box in result.boxes]
        boxes_info, removed = filter_detections_by_class_conf(
            raw_boxes_info, args.conf, getattr(args, "class_conf", None)
        )
        removed_by_class_threshold += removed
        boxes_info, removed = merge_duplicate_detections(
            boxes_info,
            getattr(args, "dedupe_containment_threshold",
                    DEFAULT_DEDUPE_CONTAINMENT_THRESHOLD),
            getattr(args, "dedupe_iou_threshold",
                    DEFAULT_DEDUPE_IOU_THRESHOLD),
        )
        merged_duplicate_boxes += removed

        for info in boxes_info:
            counts[info["class"]] += 1
            log.add(
                frame=frame, info=info,
                source=f"mapillary:{mid}", time_s="", lat=ilat, lon=ilon,
                mapillary_id=mid,
                mapillary_url=f"https://www.mapillary.com/app/?pKey={mid}",
                captured_at=when,
                **{k: v for k, v in info.items() if k != "class_id"},
            )

        annotated = frame.copy()
        draw_detection_boxes(annotated, boxes_info, model.names)
        cv2.imwrite(str(out_dir / f"{mid}.jpg"), annotated)
        print(f"  [{i}/{len(images)}] {mid}: {len(boxes_info)} detections")

        if args.show and show_preview("YOLO on Mapillary images (Q to stop)", annotated):
            print("Stopped by user.")
            break

    close_previews()
    print("\n===== RESULTS: Mapillary =====")
    if counts:
        for name, n in counts.most_common():
            print(f"  {name}: {n}")
    else:
        print("  Nothing detected.")
    print(f"Removed by class confidence thresholds: {removed_by_class_threshold}")
    print(f"Duplicate boxes merged: {merged_duplicate_boxes}")
    print(f"\nAnnotated images : {out_dir}")
    base = out_dir / "mapillary"
    log.save(base)
    report = out_dir / "mapillary_report.html"
    write_report(
        report, kind="mapillary", title=f"Mapillary near {args.lat:.4f}, {args.lon:.4f}",
        source=f"{checked} Mapillary images within {args.radius:.0f} m", log=log,
        gps_info={"method": "Mapillary photo locations", "approximate": False,
                  "note": "Each marker is the spot where the Mapillary photo was taken. "
                          "Imagery: Mapillary, CC BY-SA 4.0."},
        route=[], images=checked,
    )
    open_report(report, args)


# =====================================================================
#  MAIN
# =====================================================================
def build_parser():
    p = argparse.ArgumentParser(description="Geotagged YOLO detection for videos")
    p.add_argument("source", nargs="?", help="video path or URL (omit to be prompted)")
    p.add_argument("--weights", default=str(WEIGHTS))
    p.add_argument("--conf", type=float, default=CONF)
    class_defaults = ", ".join(
        f"{name}={threshold:.2f}"
        for name, threshold in DEFAULT_CLASS_CONF_THRESHOLDS.items()
    )
    p.add_argument(
        "--class-conf", type=parse_class_conf_overrides, default={},
        metavar="CLASS=THRESHOLD,...",
        help=f"class-specific confidence cutoffs (defaults: {class_defaults}); "
             "for example: --class-conf \"Garbage on Public Place=0.40,Person=0.10\"",
    )
    p.add_argument(
        "--dedupe-containment-threshold", "--dedupe-containment",
        dest="dedupe_containment_threshold", type=parse_unit_interval,
        default=DEFAULT_DEDUPE_CONTAINMENT_THRESHOLD,
        help="merge same-class boxes when smaller-box containment exceeds this value "
             "(default 0.8)",
    )
    p.add_argument(
        "--dedupe-iou-threshold", "--dedupe-iou",
        dest="dedupe_iou_threshold", type=parse_unit_interval,
        default=DEFAULT_DEDUPE_IOU_THRESHOLD,
        help="merge same-class boxes when IoU exceeds this value (default 0.6)",
    )
    p.add_argument("--imgsz", type=int, default=IMGSZ)
    p.add_argument("--stride", type=int, default=1, help="run YOLO on every Nth frame")
    p.add_argument("--no-show", dest="show", action="store_false", help="hide preview window")
    p.add_argument("--no-track", action="store_true", help="count per frame, not unique objects")
    p.add_argument("--min-hits", type=int, default=5,
                   help="frames an object must be tracked before it is counted (default 5)")
    p.add_argument("--no-overlay-ocr", dest="overlay_ocr", action="store_false",
                   help="do not try to read GPS coordinates printed on the video picture")
    p.add_argument("--track-gap", type=float, default=1.5,
                   help="seconds an object may disappear and still count as the same one (default 1.5)")
    p.add_argument("--draw", choices=["tracked", "raw"], default="tracked",
                   help="'tracked' draws only counted objects (steady); 'raw' draws every raw detection")
    p.add_argument("--tracker", choices=["own", "yolo"], default="own",
                   help="how objects are matched between frames for counting: "
                        "'own' (default, counts low-confidence objects too) or "
                        "'yolo' (the built-in tracker)")
    p.add_argument("--no-hud", dest="hud", action="store_false", help="don't print coordinates on the video")
    p.add_argument("--no-open", dest="open_report", action="store_false", help="don't open the report automatically")
    p.add_argument("--no-prompt", action="store_true", help="never ask for GPS input")
    # geotagging
    p.add_argument("--gpx", help="GPX file recorded while filming")
    p.add_argument("--route", help='route "lat,lon; lat,lon; ..." or a text file, one lat,lon per line')
    p.add_argument("--gps-offset", "--gpx-offset", dest="gps_offset", type=float, default=0.0,
                   help="seconds the video starts after the first GPS point")
    # mapillary (optional)
    p.add_argument("--lat", type=float)
    p.add_argument("--lon", type=float)
    p.add_argument("--radius", type=float, default=200, help="metres (max 500)")
    p.add_argument("--limit", type=int, default=30, help="max Mapillary images")
    p.add_argument("--pano", action="store_true", help="include 360 panoramas")
    p.add_argument("--mapillary-token")
    return p


def main():
    args = build_parser().parse_args()
    args.stride = max(1, args.stride)

    weights = Path(args.weights)
    if not weights.exists():
        raise FileNotFoundError(f"{weights} was not found!")
    print("Loading YOLO model...")
    model = YOLO(str(weights))
    print("Model loaded. Classes:", model.names)

    log = DetectionLog()
    mapillary_mode = args.lat is not None and args.lon is not None
    source = clean_input(args.source) if args.source else None

    if not mapillary_mode and not source:
        source = interactive_prompt(args)
        mapillary_mode = args.lat is not None and args.lon is not None

    if mapillary_mode:
        process_mapillary(model, args, log)
        return

    if not source:
        print("No video selected.")
        return
    if is_url(source):
        source = download_video(source)
    if not Path(source).exists():
        raise FileNotFoundError(f"Video not found: {source}")

    process_video(model, source, args, log)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nInterrupted.")
        sys.exit(1)