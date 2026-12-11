param([switch]$LocalOnly)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$envPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$versionCheck = 'import sys; raise SystemExit(0 if (3,11)<=sys.version_info[:2]<=(3,13) else 1)'
$healthy = $false
if (Test-Path $envPython) {
    & $envPython -c $versionCheck
    $healthy = ($LASTEXITCODE -eq 0)
}
if (-not $healthy) {
    if (Test-Path '.venv') {
        $backup = '.venv-broken-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
        Rename-Item -Path '.venv' -NewName $backup
        Write-Host "Old environment moved to $backup; source code unchanged."
    }
    $created = $false
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($ver in @('-3.11','-3.12','-3.13')) {
            & py $ver -c $versionCheck
            if ($LASTEXITCODE -eq 0) {
                & py $ver -m venv .venv
                if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed.' }
                $created = $true; break
            }
        }
    }
    if (-not $created -and (Get-Command python -ErrorAction SilentlyContinue)) {
        & python -c $versionCheck
        if ($LASTEXITCODE -eq 0) {
            & python -m venv .venv
            if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed.' }
            $created = $true
        }
    }
    if (-not $created) { throw 'Install Python 3.11, 3.12, or 3.13, then open a new terminal.' }
}
& $envPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw 'pip update failed. Check internet and Python installation.' }
$requirements = if ($LocalOnly) { 'requirements-local.txt' } else { 'requirements.txt' }
& $envPython -m pip install -r $requirements
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Review the pip error above.' }
& $envPython -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Dependency conflicts found.' }
if (-not (Test-Path '.env')) { Copy-Item '.env.example' '.env' }
foreach ($board in @('wearable','anchor')) {
    $target = Join-Path $PSScriptRoot "firmware\$board\secrets.h"
    if (-not (Test-Path $target)) { Copy-Item "firmware\$board\secrets.example.h" $target }
}
Write-Host 'Setup complete. Existing credentials were not overwritten.'
Write-Host 'Offline demo: .\.venv\Scripts\python.exe -m scripts.run_demo'
Write-Host 'Live server: .\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000'
