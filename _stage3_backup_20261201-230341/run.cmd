@echo off
setlocal
cd /d "%~dp0"
set "PYTHONPATH=%CD%\src"
where py >nul 2>nul
if errorlevel 1 (
  echo Python 3.11 or later is required. Install the ARM64 edition from python.org.
  pause
  exit /b 1
)
py -3.12 -m nightjar_weather %*
if errorlevel 1 py -3 -m nightjar_weather %*
pause
