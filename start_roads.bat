@echo off
setlocal
cd /d "%~dp0"
set "PYTHON=python"
if exist "%~dp0.venv\Scripts\python.exe" set "PYTHON=%~dp0.venv\Scripts\python.exe"

"%PYTHON%" -c "import fastapi, uvicorn" >nul 2>&1
if errorlevel 1 (
    echo The API packages are missing for "%PYTHON%". Install them with:
    echo   "%PYTHON%" -m pip install -r requirements.txt
    echo   "%PYTHON%" -m pip install -r backend\requirements.txt
    pause
    exit /b 1
)

where npm >nul 2>&1
if errorlevel 1 (
    echo Node.js was not found. Install Node.js 20 LTS from https://nodejs.org and try again.
    pause
    exit /b 1
)

if not exist "%~dp0frontend\node_modules" (
    echo Installing frontend packages, this happens only once...
    pushd "%~dp0frontend"
    call npm ci
    popd
)

echo Starting the ROADS API and frontend in two new windows...
start "ROADS API" cmd /k ""%PYTHON%" -m uvicorn backend.main:app --port 8000"
start "ROADS Frontend" /d "%~dp0frontend" cmd /k "npm run dev"

timeout /t 8 /nobreak >nul
start "" http://localhost:5173/government/detection
endlocal