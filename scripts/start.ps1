$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
$env:Path = @($env:Path, [Environment]::GetEnvironmentVariable('Path', 'Machine'), [Environment]::GetEnvironmentVariable('Path', 'User')) -join ';'
if (-not (Test-Path -LiteralPath $venvPython -PathType Leaf)) {
    throw 'Run scripts/setup.ps1 once before starting EvolutionX.'
}
if (-not (Get-Command node.exe -ErrorAction SilentlyContinue)) {
    throw 'Node.js LTS is required for the web console.'
}
Push-Location -LiteralPath $projectRoot
try {
    & $venvPython -m scripts.start
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
