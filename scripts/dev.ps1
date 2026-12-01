$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $venvPython -PathType Leaf)) {
    throw 'Run scripts/setup.ps1 to create the project virtual environment.'
}

Push-Location -LiteralPath $projectRoot
try {
    & $venvPython -m backend.app.simulation.demo @args
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
