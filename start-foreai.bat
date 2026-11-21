@echo off
rem Starts ForeAI on the default ports and opens the coach page.
rem Monitor setting: <this PC's LAN IP>:921   Browser: http://127.0.0.1:8765
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Install Python 3.10 or newer, then try again.
  pause
  exit /b 1
)

start "ForeAI server" cmd /k python app.py
timeout /t 3 /nobreak >nul
start "" http://127.0.0.1:8765
