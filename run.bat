@echo off
title Food Rescue
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo Python is not installed or not in PATH.
  echo Install it from https://www.python.org/downloads/  and tick "Add Python to PATH".
  pause
  exit /b
)

if not exist venv (
  echo Creating virtual environment...
  python -m venv venv
)
call venv\Scripts\activate

echo Installing requirements...
pip install -r requirements.txt

echo Preparing demo data...
python seed_data.py

REM open the browser 4 seconds from now (server needs a moment to start)
start "" cmd /c "timeout /t 4 >nul & start http://127.0.0.1:5000"

echo.
echo Starting Food Rescue... keep this window open. Press Ctrl+C to stop.
python app.py
pause
