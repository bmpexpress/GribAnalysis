$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$zipName = 'Nightjar-Stage3-v0.3.0-update.zip'
$zipPath = Join-Path $PSScriptRoot $zipName
if (-not (Test-Path $zipPath -PathType Leaf)) {
    throw "Update archive not found beside this script: $zipName"
}
if (-not (Test-Path (Join-Path $PSScriptRoot 'src\nightjar_weather\server.py'))) {
    throw 'Run this script from the existing GribAnalysis repository root.'
}

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backupRoot = Join-Path $PSScriptRoot "_stage3_backup_$stamp"
$tempRoot = Join-Path ([System.IO.Path]::GetTempPath()) "nightjar-stage3-$stamp"
New-Item -ItemType Directory -Path $backupRoot -Force | Out-Null
New-Item -ItemType Directory -Path $tempRoot -Force | Out-Null

try {
    Expand-Archive -LiteralPath $zipPath -DestinationPath $tempRoot -Force
    $manifest = Join-Path $tempRoot 'STAGE3_UPDATE_FILES.txt'
    if (-not (Test-Path $manifest)) { throw 'Update manifest is missing.' }
    $relativeFiles = Get-Content $manifest | Where-Object { $_ -and -not $_.StartsWith('#') }
    foreach ($relative in $relativeFiles) {
        $source = Join-Path $tempRoot $relative
        $destination = Join-Path $PSScriptRoot $relative
        if (-not (Test-Path $source -PathType Leaf)) { throw "Archive file missing: $relative" }
        if (Test-Path $destination -PathType Leaf) {
            $backup = Join-Path $backupRoot $relative
            New-Item -ItemType Directory -Path (Split-Path $backup) -Force | Out-Null
            Copy-Item -LiteralPath $destination -Destination $backup -Force
        }
        New-Item -ItemType Directory -Path (Split-Path $destination) -Force | Out-Null
        Copy-Item -LiteralPath $source -Destination $destination -Force
    }

    $env:PYTHONPATH = Join-Path $PWD 'src'
    python -m unittest discover -s tests -v
    if ($LASTEXITCODE -ne 0) { throw 'Tests failed after applying v0.3.0. Restore files from the backup folder.' }
    Write-Host "Nightjar Weather v0.3.0 applied successfully. Backup: $backupRoot" -ForegroundColor Green
    Write-Host "Launch with: .\run.ps1" -ForegroundColor Green
}
finally {
    Remove-Item -LiteralPath $tempRoot -Recurse -Force -ErrorAction SilentlyContinue
}
