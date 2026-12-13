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

The app and command-line tool write the annotated video, HTML report, CSV, and
GeoJSON beside the input video. These outputs and local sample videos are
intentionally ignored by Git.

## Location sources

The detector can use a GPX track, a supplied route, GPS embedded in a video,
or coordinates read from the video overlay. Mapillary lookup is also available
when a `MAPILLARY_TOKEN` is configured.

## Privacy and local files

Do not commit videos, generated reports, saved place pins, credentials, or
additional model weights. `.gitignore` excludes these local files; `best.pt`
is the only model weight intentionally tracked.
