$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$env:PYTHONPATH = Join-Path $PWD 'src'
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) { throw "Python 3.11 or later is required. Install the correct edition from python.org." }
python -m nightjar_weather
