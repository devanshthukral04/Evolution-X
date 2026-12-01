$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $projectRoot '.venv\Scripts\python.exe'

Push-Location -LiteralPath $projectRoot
try {
    $env:Path = @(
        $env:Path
        [Environment]::GetEnvironmentVariable('Path', 'Machine')
        [Environment]::GetEnvironmentVariable('Path', 'User')
    ) -join ';'
    foreach ($tool in @('node.exe', 'npm.cmd')) {
        $command = Get-Command $tool -ErrorAction SilentlyContinue
        if ($null -eq $command) {
            Write-Host "$tool was not found on PATH."
        }
        else {
            $version = & $command.Source --version
            Write-Host "$tool $version"
        }
    }

    if (-not (Test-Path -LiteralPath $venvPython -PathType Leaf)) {
        $bootstrap = Get-Command python.exe -ErrorAction SilentlyContinue
        $launcherArgs = @()
        if ($null -eq $bootstrap) {
            $bootstrap = Get-Command py.exe -ErrorAction SilentlyContinue
            $launcherArgs = @('-3')
        }
        if ($null -eq $bootstrap) {
            throw 'Python 3.11 or newer must be available as python.exe or py.exe on PATH.'
        }
        & $bootstrap.Source @launcherArgs --version
        if ($LASTEXITCODE -ne 0) {
            $bootstrap = Get-Command py.exe -ErrorAction SilentlyContinue
            $launcherArgs = @('-3')
            if ($null -eq $bootstrap) { throw 'Python on PATH could not be started.' }
        }
        & $bootstrap.Source @launcherArgs -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the project virtual environment.' }
    }

    & $venvPython --version
    if ($LASTEXITCODE -ne 0) { throw 'Could not start the project virtual environment.' }
    & $venvPython -c 'import sys; sys.exit(sys.version_info < (3, 11))'
    if ($LASTEXITCODE -ne 0) { throw 'The project virtual environment requires Python 3.11 or newer.' }
    & $venvPython -m pip --isolated --require-virtualenv install -r backend/requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Could not install dependencies into .venv.' }
    & $venvPython -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'Installed Python dependencies conflict.' }
    & $venvPython -c 'import fastapi, httpx2, neat, pydantic, pytest, sqlalchemy, uvicorn, websockets; import backend.app.main, backend.app.training.trainer'
    if ($LASTEXITCODE -ne 0) { throw 'A dependency or backend module could not be imported.' }
    if (Get-Command npm.cmd -ErrorAction SilentlyContinue) {
        & npm.cmd --prefix frontend ci --no-fund
        if ($LASTEXITCODE -ne 0) { throw 'Could not install the locked frontend dependencies.' }
    }
    else {
        Write-Warning 'Node.js LTS and npm are required for the web console. The headless Python tools are ready.'
    }
    Write-Host 'EvolutionX setup complete.'
}
finally {
    Pop-Location
}
