# Road Object Detector

Detect road objects in videos or still images with YOLO, optionally geotag
detections, and create an HTML map report plus CSV and GeoJSON exports.

## Requirements

- Python 3.10–3.12 is recommended.
- `best.pt` is the trained model used by the app and is included in this repo.
- Tesseract OCR is optional. It is used to read GPS coordinates printed on a
  video; install the Tesseract program separately if you need that feature.
- ExifTool is optional and is used to read GPS metadata embedded in videos and
  still images.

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

FFmpeg is optional. When it is installed and on `PATH`, annotated videos are
re-encoded as H.264 for browser playback. Without it, the video remains in
OpenCV `mp4v` format and the app prints a fallback note. On Windows, verify the
package ID with `winget search --name FFmpeg`, then install, for example, with
`winget install --id Gyan.FFmpeg.Essentials --exact`.

## Web app (API + React frontend)

The `frontend/` was imported from
[jrpogi07/ROADS](https://github.com/jrpogi07/ROADS), branch
`feature/roads-frontend`. Start the API from the repository root in one
PowerShell window:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt -r backend/requirements.txt
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

In a second PowerShell window, from the repository root:

```powershell
Set-Location frontend
npm ci
Copy-Item .env.example .env
npm run dev
```

Open [http://localhost:5173](http://localhost:5173). The Detection Workspace
accepts videos and JPG/JPEG, PNG, or WebP images in the same upload area.
Tesseract and ExifTool are optional; automatic reading of printed video GPS
coordinates needs Tesseract, while embedded image GPS needs ExifTool on the API
machine. Jobs are held in memory and are lost when the API restarts, and a
single media file is processed at a time. The web app
has no backend authentication; do not expose it publicly or use it for
restricted government data. The Government Access screen has a frontend-only
gallery-walk demo login, which is not a security boundary and must not be used
as a permanent production authentication mechanism. A government deployment
requires backend authentication, securely hashed passwords, server-managed
sessions, and role-based authorization. The existing government dashboard
preview remains accessible; `/government/detection` requires the demo login.

## Location sources

The detector can use a GPX track, a supplied route, GPS embedded in a video or
image, or coordinates read from the video overlay. For still images, GPX/route
input uses its first coordinate because images have no video timeline.
Mapillary lookup is also available when a `MAPILLARY_TOKEN` is configured.

## Privacy and local files

Do not commit videos, generated reports, saved place pins, credentials, or
additional model weights. `.gitignore` excludes these local files; `best.pt`
is the only model weight intentionally tracked.
