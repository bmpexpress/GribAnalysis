$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$env:PYTHONPATH = Join-Path $PSScriptRoot "src"
$python = Get-Command py -ErrorAction SilentlyContinue
if (-not $python) { throw "Python 3.11 or later is required. Install the ARM64 edition from python.org." }
py -3.12 -m nightjar_weather
