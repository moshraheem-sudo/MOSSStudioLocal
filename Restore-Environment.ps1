<#
.SYNOPSIS
  Recreate the MOSS Studio Local development environment (.venv312) reproducibly.

.DESCRIPTION
  - Requires CPython 3.12 (64-bit). Finds it via the Windows py launcher (py -3.12)
    or %LOCALAPPDATA%\Programs\Python\Python312\python.exe.
  - Creates .venv312 inside the project folder (keep the project on drive D:).
  - All caches default to D:\MOSSStudioLocal\cache (override with -CacheRoot).
  - Installs the exact pinned versions from requirements-lock.txt.
  - Does NOT download models or engines. See RECOVERY-GUIDE.md for the full flow.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\Restore-Environment.ps1
#>
[CmdletBinding()]
param(
    [string]$ProjectRoot = $PSScriptRoot,
    [string]$CacheRoot = "D:\MOSSStudioLocal\cache",
    [switch]$Recreate
)
$ErrorActionPreference = "Stop"

$venvPath = Join-Path $ProjectRoot ".venv312"
$lockFile = Join-Path $ProjectRoot "requirements-lock.txt"
$venvPy   = Join-Path $venvPath "Scripts\python.exe"

if (-not (Test-Path $lockFile)) { throw "requirements-lock.txt not found in $ProjectRoot" }
if ($ProjectRoot -notlike "D:\*") {
    Write-Warning "Project is not on drive D:. Development installations are kept on D: by convention (data root D:\MOSSStudioLocal\data). Continuing anyway."
}

# --- find Python 3.12 -------------------------------------------------------
$baseExe = $null
if (Get-Command py -ErrorAction SilentlyContinue) {
    $resolved = & py -3.12 -c "import sys; print(sys.executable)" 2>$null
    if ($LASTEXITCODE -eq 0 -and $resolved) { $baseExe = ($resolved | Select-Object -Last 1).Trim() }
}
if (-not $baseExe) {
    $candidate = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
    if (Test-Path $candidate) { $baseExe = $candidate }
}
if (-not $baseExe) {
    throw "Python 3.12 (64-bit) not found. Install it from https://www.python.org/downloads/release/python-31215/ (or any 3.12.x) and re-run."
}
& $baseExe -c "import platform; assert platform.machine()=='AMD64', platform.machine()" 2>$null
if ($LASTEXITCODE -ne 0) { throw "Python 3.12 found but is not 64-bit AMD64." }
Write-Host "Base Python: $(& $baseExe --version)  ($baseExe)"

# --- caches on D: ------------------------------------------------------------
$env:PIP_CACHE_DIR = Join-Path $CacheRoot "pip"
$env:TEMP = Join-Path $CacheRoot "tmp"
$env:TMP = $env:TEMP
$env:PYTHONPYCACHEPREFIX = Join-Path $CacheRoot "pycache"
foreach ($d in @($env:PIP_CACHE_DIR, $env:TEMP, $env:PYTHONPYCACHEPREFIX)) {
    New-Item -ItemType Directory -Force -Path $d | Out-Null
}

# --- create venv --------------------------------------------------------------
if ($Recreate -and (Test-Path $venvPath)) {
    Write-Host "Removing existing .venv312 (-Recreate)..."
    Remove-Item $venvPath -Recurse -Force
}
if (-not (Test-Path $venvPy)) {
    Write-Host "Creating venv at $venvPath ..."
    & $baseExe -m venv $venvPath
    if ($LASTEXITCODE -ne 0) { throw "venv creation failed." }
} else {
    Write-Host "Reusing existing venv at $venvPath (use -Recreate to rebuild)."
}

# --- install exact lock ---------------------------------------------------------
Write-Host "Upgrading pip (lock was generated with pip 26.3)..."
& $venvPy -m pip install --upgrade pip
Write-Host "Installing pinned dependencies from requirements-lock.txt ..."
& $venvPy -m pip install -r $lockFile
if ($LASTEXITCODE -ne 0) { throw "pip install failed. Check network/PyPI access and re-run." }

# --- verify ---------------------------------------------------------------------
Write-Host "Verifying imports and key versions..."
& $venvPy -c "import PySide6, PyInstaller, onnxruntime, cryptography, sys; print('python', sys.version.split()[0]); print('PySide6', PySide6.__version__); print('PyInstaller', PyInstaller.__version__); print('onnxruntime', onnxruntime.__version__); print('cryptography', cryptography.__version__)"
if ($LASTEXITCODE -ne 0) { throw "Verification imports failed." }

Write-Host ""
Write-Host "Environment ready: $venvPath"
Write-Host "Next steps (see RECOVERY-GUIDE.md):"
Write-Host "  1) .venv312\Scripts\python.exe app.py        (launch from source)"
Write-Host "  2) install_cuda.bat                          (optional CUDA engine, NVIDIA only)"
Write-Host "  3) In-app: download one model family from the catalog (no weights are bundled)."
