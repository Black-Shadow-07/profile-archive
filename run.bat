@echo off
cd /d "%~dp0"
if not exist venv python -m venv venv
venv\Scripts\python -m pip install -q -r requirements.txt
if errorlevel 1 (
  echo.
  echo Package install FAILED - see the message above.
  pause
  exit /b 1
)
start "" cmd /c "timeout /t 4 >nul & start http://127.0.0.1:5000"
venv\Scripts\python app.py
pause
