# ROADS Frontend

React + Vite frontend for the Roadside Obstruction Analysis System.

## Requirements

- Node.js 20 LTS or newer
- npm
- The ROADS Python API from the repository root for video and image detection

## Install and run

From the `frontend` directory:

```powershell
npm install
Copy-Item .env.example .env
npm run dev
```

Open the Vite URL shown in the terminal (normally `http://localhost:5173`).

## Run the Python API

In a second PowerShell window, from the repository root:

```powershell
python -m pip install -r requirements.txt
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

The frontend reads `VITE_API_BASE_URL` from `.env`. The default is `http://127.0.0.1:8000`.

## Current integration status

Connected to the API adapter routes that exist in this repository:

- `GET /api/health`
- `POST /api/detection-jobs`
- `GET /api/detection-jobs/{job_id}`
- `GET /api/detection-jobs/{job_id}/artifacts/{artifact_name}`

The detection workspace accepts videos and JPG/JPEG, PNG, or WebP images through
the same upload control. Jobs return the annotated media, HTML report, CSV, and
GeoJSON artifacts. Images with embedded GPS metadata are geotagged through
ExifTool; GPX or route input can also be used, with its first coordinate applied
to a still image.

## Features in this frontend build

- Public landing page, About, Services, FAQ, Contact, and public map pages
- OpenStreetMap base map (public obstruction overlays are not connected yet)
- Government sign-in screen and clearly labelled operations preview
- Video/image detection workspace wired to the existing FastAPI adapter
- Dark/light mode, text resizing, read-aloud, keyboard focus styles, responsive layout, and reduced-motion support

## Important current limitations

This is a frontend implementation and integration starter, not a production-ready government system.

- Government authentication and server-side role permissions are not implemented in the current backend. The sign-in form intentionally does not authenticate users; the operations dashboard is marked as a preview.
- A public report API, moderation/publishing workflow, persistent database, saved job history, user management, and review queue are not implemented yet.
- The map currently shows an OpenStreetMap base layer only. It deliberately does not display fabricated obstruction markers or sample statistics.
- The current FastAPI job tracker is in memory, supports one processing worker, and loses job status after an API restart. Use only for local development until a durable queue/storage and access controls are implemented.
- Do not expose raw video or generated artifacts to public users without authentication, authorization, retention rules, and privacy review (including face and license-plate handling where applicable).

## Build check

```powershell
npm run build
```
