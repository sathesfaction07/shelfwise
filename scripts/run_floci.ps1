# Runs Shelfwise with a local AI through Floci. -CheckOnly stops after the check.
param([switch]$CheckOnly)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
$env:AWS_MODE = "floci"
if (-not $env:AWS_ENDPOINT_URL) { $env:AWS_ENDPOINT_URL = "http://localhost:4566" }
$env:PYTHONUTF8 = "1"
$python = if (Test-Path .venv\Scripts\python.exe) { ".venv\Scripts\python.exe" } else { "python" }
& $python scripts\check_floci.py
if ($LASTEXITCODE -ne 0) { throw "The local AI did not answer as it should; see docs/FLOCI.md." }
if (-not $CheckOnly) { & $python app.py }
