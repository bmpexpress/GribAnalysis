@echo off
setlocal
cd /d "%~dp0"
rem Keep the launcher identical to the tested PowerShell workflow:
rem   $env:PYTHONPATH = Join-Path $PWD 'src'
rem   python -m nightjar_weather
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1" %*
pause
