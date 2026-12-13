# Road Object Detector

Detect road objects in videos with YOLO, optionally geotag detections, and
create an HTML map report plus CSV and GeoJSON exports.

## Requirements

- Python 3.10–3.12 is recommended.
- `best.pt` is the trained model used by the app and is included in this repo.
- Tesseract OCR is optional. It is used to read GPS coordinates printed on a
  video; install the Tesseract program separately if you need that feature.
- ExifTool is optional and is used to read GPS metadata embedded in videos.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

On Windows, run `start_app.bat`, or start Streamlit directly:

```powershell
python -m streamlit run app.py
```

For command-line video processing:

```powershell
python detect_video.py path\to\video.mp4
```

Detection tuning is available with `--conf`, `--class-conf`,
`--dedupe-containment-threshold`, and `--dedupe-iou-threshold`. The default
class-specific cutoffs are `Garbage on Public Place=0.28` and `Tree=0.20`;
other classes use the global `--conf` value. The global confidence is the
minimum passed to YOLO, so a lower per-class cutoff cannot recover detections
that YOLO already discarded. Same-class boxes are merged when containment is
over 0.8 or IoU is over 0.6 by default.

Override class cutoffs with a comma-separated `--class-conf` argument, for
example `--class-conf "Garbage on Public Place=0.30,Tree=0.22"`. Detection
counts are estimates, not audited object counts. The model rarely detects
Person and missed Traffic sign and Broken Road Sign in the sample clip.

The app and command-line tool write the annotated video, HTML report, CSV, and
GeoJSON beside the input video. These outputs and local sample videos are
intentionally ignored by Git.

If FFmpeg is installed, annotated videos are re-encoded as H.264. Otherwise,
the app keeps the OpenCV `mp4v` output and reports that FFmpeg was unavailable.

## Location sources

The detector can use a GPX track, a supplied route, GPS embedded in a video,
or coordinates read from the video overlay. Mapillary lookup is also available
when a `MAPILLARY_TOKEN` is configured.

## Privacy and local files

Do not commit videos, generated reports, saved place pins, credentials, or
additional model weights. `.gitignore` excludes these local files; `best.pt`
is the only model weight intentionally tracked.
