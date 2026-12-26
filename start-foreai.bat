@echo off
rem Starts ForeAI on this PC. Keep Uneekor VIEW open while you hit shots.
cd /d "%~dp0"

set "EXE=desktop\build\bin\ForeAI.exe"
if not exist "%EXE%" (
  where wails >nul 2>nul
  if errorlevel 1 (
    echo ForeAI has not been built, and the Wails tool was not found.
    echo Install Go, then run: go install github.com/wailsapp/wails/v2/cmd/wails@latest
    pause
    exit /b 1
  )
  pushd desktop
  wails build
  popd
)

start "" "%EXE%"
