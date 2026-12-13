# Uploading the ROADS frontend to GitHub

Target repository: `jrpogi07/ROADS`  
Target branch: `feature/roads-frontend`

This package contains the new `frontend/` directory only. It does not contain or replace the original Python detector, model weights, FastAPI adapter, or backend dependencies.

## Upload through GitHub's website

1. Download and extract `ROADS-frontend-v1.zip` on Windows.
2. Open `https://github.com/jrpogi07/ROADS/tree/feature/roads-frontend`.
3. Make sure the branch selector says `feature/roads-frontend`.
4. Open the `frontend` folder if it exists. The repository currently has `frontend/src/lib/roadsApi.ts`, so preserve that path.
5. Use **Add file → Upload files** (or the empty-folder upload link if GitHub displays one) and upload the files and subfolders from the extracted `frontend/` directory into the repository's `frontend/` directory.
6. Review the file paths before committing. They should begin with `frontend/`, for example `frontend/package.json` and `frontend/src/App.tsx`.
7. Commit to `feature/roads-frontend`, not `main`.

If GitHub's browser uploader does not allow the existing `frontend/src/lib/roadsApi.ts` to be replaced cleanly, open that file on the branch and use the pencil icon to replace its contents with the version in this package, or use GitHub Desktop / VS Code source control instead.

## Run on Windows

Install Node.js 20 LTS or newer from https://nodejs.org/.

Open PowerShell in the repository's `frontend` folder, then run:

```powershell
npm install
Copy-Item .env.example .env
npm run dev
```

In a second PowerShell window, open the repository root, activate the same Python virtual environment used for the detector, and start the API:

```powershell
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Open the Vite URL shown in the first terminal, normally `http://localhost:5173`.

## What is connected and what is not

The Detection Workspace calls the existing FastAPI routes:

- `GET /api/health`
- `POST /api/detection-jobs`
- `GET /api/detection-jobs/{job_id}`
- `GET /api/detection-jobs/{job_id}/artifacts/{artifact_name}`

The public map renders OpenStreetMap tiles as a base map. Public obstruction data is not connected because the repository does not yet expose a reviewed-public-report API.

Government sign-in is a non-authenticating preview. Government authentication, role-based permissions, report moderation/publishing, persistent job history, and database storage are not implemented in the current backend. Do not use this build for live government operations or expose raw footage publicly.

## Validation note

The TypeScript/TSX files were syntax-transpiled with the installed TypeScript compiler. Full `npm run build` and browser testing still need to be run after `npm install` in your local environment.
