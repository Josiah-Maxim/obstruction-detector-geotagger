@echo off
setlocal
cd /d "%~dp0"
set "PYTHON=python"
if exist "%~dp0.venv\Scripts\python.exe" set "PYTHON=%~dp0.venv\Scripts\python.exe"

"%PYTHON%" -m streamlit --version >nul 2>&1
if errorlevel 1 (
    echo Python or Streamlit is unavailable for "%PYTHON%".
    echo Create the .venv and install dependencies with:
    echo   python -m venv .venv
    echo   .venv\Scripts\python.exe -m pip install -r requirements.txt
    pause
    exit /b 1
)

echo Starting Road Object Detector...
"%PYTHON%" -m streamlit run app.py --server.maxUploadSize 2000 --browser.gatherUsageStats false
set "APP_EXIT_CODE=%ERRORLEVEL%"
if not "%APP_EXIT_CODE%"=="0" echo Streamlit exited with code %APP_EXIT_CODE%.
pause
exit /b %APP_EXIT_CODE%
