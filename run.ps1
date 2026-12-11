param([switch]$Demo)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$p = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $p)) { throw 'Run setup.ps1 first.' }
if ($Demo) { & $p -m scripts.run_demo }
else { & $p -m uvicorn main:app --host 127.0.0.1 --port 8000 }
exit $LASTEXITCODE
