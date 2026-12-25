param(
    [ValidateSet('native','llama-cpp','vllm','sglang','fastdeploy')]
    [string]$Backend = 'native',
    [string]$ServerUrl = '',
    [string]$ModelPath = '',
    [string]$DataRoot = '',
    [ValidateRange(1024,65535)]
    [int]$Port = 8780
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$upstream = Join-Path $PSScriptRoot 'upstream'
if (-not $DataRoot) { $DataRoot = $env:MOSS_DATA_DIR }
if (-not $DataRoot) {
    $storageFile = Join-Path $root 'storage.txt'
    if (Test-Path -LiteralPath $storageFile) { $DataRoot = (Get-Content -LiteralPath $storageFile -Raw).Trim() }
}
if (-not $DataRoot) { $DataRoot = Join-Path $root 'data' }
$DataRoot = [System.IO.Path]::GetFullPath($DataRoot)
$python = Join-Path $DataRoot 'runtimes\paddle-vl-py312\python.exe'
if (-not (Test-Path -LiteralPath $python)) { $python = Join-Path $DataRoot 'runtimes\paddle-vl-py312\Scripts\python.exe' }
if (-not (Test-Path -LiteralPath $python)) {
    throw "Isolated Python 3.12 environment missing: $python. See integration/paddle-vl/README.md."
}
$version = & $python -c 'import sys; print(sys.version_info[0], sys.version_info[1], sep=chr(46))'
if ($LASTEXITCODE -ne 0 -or $version -ne '3.12') { throw "Expected Python 3.12; found $version" }
& $python -c 'import paddleocr, paddle, fastapi, pypdfium2, PIL'
if ($LASTEXITCODE -ne 0) { throw 'PaddleOCR-VL dependencies are missing from the isolated environment.' }
if ($Backend -eq 'native') {
    if (-not $ModelPath) { $ModelPath = Join-Path $DataRoot 'models\paddleocr-vl-1.8' }
    if (-not (Test-Path -LiteralPath $ModelPath -PathType Container)) { throw "Native model is not installed: $ModelPath" }
} elseif (-not $ServerUrl) {
    throw "The $Backend backend requires an explicit local server URL."
}
$env:PADDLEOCR_VL_BACKEND = $Backend
$env:PADDLEOCR_WEB_HOST = '127.0.0.1'
$env:PADDLEOCR_WEB_PORT = [string]$Port
$env:PADDLEOCR_PRELOAD = '0'
$env:PADDLEOCR_WEB_DATA = Join-Path $DataRoot 'paddle-vl\sessions'
$env:PADDLEOCR_VENDOR_DIR = Join-Path $upstream 'vendor'
$env:PADDLEOCR_LAYOUT_MODEL_PATH = Join-Path $DataRoot 'models\pp-doclayoutv4'
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:PADDLE_HOME = Join-Path $DataRoot 'paddle-vl\paddle-cache'
$env:HF_HOME = Join-Path $DataRoot 'paddle-vl\huggingface-cache'
$env:XDG_CACHE_HOME = Join-Path $DataRoot 'paddle-vl\cache'
$env:TMP = Join-Path $DataRoot 'paddle-vl\tmp'
$env:TEMP = $env:TMP
$env:PYTHONDONTWRITEBYTECODE = '1'
if ($ModelPath) { $env:PADDLEOCR_MODEL_PATH = (Resolve-Path -LiteralPath $ModelPath).Path }
if (-not (Test-Path -LiteralPath $env:PADDLEOCR_LAYOUT_MODEL_PATH -PathType Container)) { throw "Layout model is not installed: $env:PADDLEOCR_LAYOUT_MODEL_PATH" }
if ($ServerUrl) { $env:PADDLEOCR_VL_URL = $ServerUrl }
foreach ($path in @($env:PADDLEOCR_WEB_DATA,$env:PADDLE_HOME,$env:HF_HOME,$env:XDG_CACHE_HOME,$env:TMP)) {
    New-Item -ItemType Directory -Path $path -Force | Out-Null
}
Write-Host "PaddleOCR-VL workbench: http://127.0.0.1:$Port"
Push-Location $upstream
try {
    & $python run.py --backend $Backend --host 127.0.0.1 --port $Port --no-preload
    exit $LASTEXITCODE
} finally { Pop-Location }
