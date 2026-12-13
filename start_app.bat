@echo off
cd /d "%~dp0"
echo Starting Road Object Detector... your browser will open in a moment.
python -m streamlit run app.py --server.maxUploadSize 2000 --browser.gatherUsageStats false
pause
