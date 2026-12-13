$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $root '.venv312\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Run install.bat first to create the isolated Python 3.12 environment.' }
$env:MOSS_STUDIO_DATA_DIR = 'D:\MOSSStudioLocal\data'
$env:MOSS_STUDIO_CACHE_DIR = 'D:\MOSSStudioLocal\cache'
$env:PIP_CACHE_DIR = Join-Path $env:MOSS_STUDIO_CACHE_DIR 'pip'
$env:TEMP = Join-Path $env:MOSS_STUDIO_CACHE_DIR 'tmp'
$env:TMP = $env:TEMP
$env:PYTHONPYCACHEPREFIX = Join-Path $env:MOSS_STUDIO_CACHE_DIR 'pycache'
& $python (Join-Path $PSScriptRoot 'install_engine.py') --backend cuda
if ($LASTEXITCODE -ne 0) { throw "CUDA runtime installation failed with exit code $LASTEXITCODE." }
