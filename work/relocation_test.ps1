$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$tempRoot = Join-Path $env:TEMP ('moss-reloc-' + [Guid]::NewGuid().ToString('N').Substring(0, 8))
$report = [ordered]@{ testRoot = $tempRoot; ocrgraft = [ordered]@{}; paddle = [ordered]@{}; errors = @() }
try {
    New-Item -ItemType Directory -Force -Path $tempRoot | Out-Null
    Write-Output "Copying runtimes to $tempRoot ..."
    Copy-Item -LiteralPath (Join-Path $root 'data\runtimes\ocrgraft-py312') -Destination (Join-Path $tempRoot 'ocrgraft-py312') -Recurse
    Copy-Item -LiteralPath (Join-Path $root 'data\runtimes\paddle-vl-py312') -Destination (Join-Path $tempRoot 'paddle-vl-py312') -Recurse

    # --- ocrgraft relocated execution ---
    $py = Join-Path $tempRoot 'ocrgraft-py312\python.exe'
    $txt = Join-Path $root 'integration\ocrgraft\test-outputs\v2\ar.txt'
    $inPdf = Join-Path $root 'data\corpus\ar-scan.pdf'
    $outPdf = Join-Path $tempRoot 'ar-reloc.pdf'
    $env:PYTHONUTF8 = '1'
    $env:MOSS_DATA_DIR = Join-Path $root 'data'
    $mod = & $py -c "import ocrgraft, sys; print(ocrgraft.__file__); print(sys.prefix)"
    $report.ocrgraft.module = $mod
    $cli = & $py -c "import sys; from ocrgraft.cli import main; sys.argv = sys.argv[1:]; main()" ocrgraft $inPdf $outPdf --no-fill --text $txt 2>&1
    $report.ocrgraft.exit = $LASTEXITCODE
    $report.ocrgraft.output = ($cli | Out-String).Trim()
    $report.ocrgraft.outputExists = Test-Path -LiteralPath $outPdf
    if ($report.ocrgraft.outputExists) { $report.ocrgraft.outputBytes = (Get-Item -LiteralPath $outPdf).Length }

    # --- PaddleOCR-VL relocated imports + workbench health ---
    $ppy = Join-Path $tempRoot 'paddle-vl-py312\python.exe'
    $imp = & $ppy -c "import sys, paddleocr, fastapi, uvicorn, pypdfium2; print(paddleocr.__file__); print(sys.prefix)" 2>&1
    $report.paddle.exit = $LASTEXITCODE
    $report.paddle.imports = ($imp | Out-String).Trim()

    $env:PADDLEOCR_VL_BACKEND = 'llama-cpp'
    $env:PADDLEOCR_VL_URL = 'http://127.0.0.1:1/v1'
    $env:PADDLEOCR_LAYOUT_MODEL_PATH = Join-Path $root 'data\models\pp-doclayoutv4'
    $env:PADDLEOCR_PRELOAD = '0'
    $env:PADDLEOCR_WEB_DATA = Join-Path $tempRoot 'webdata\sessions'
    $env:PADDLEOCR_VENDOR_DIR = Join-Path $root 'integration\paddle-vl\upstream\vendor'
    $env:PADDLE_HOME = Join-Path $tempRoot 'webdata\paddle-cache'
    $env:HF_HOME = Join-Path $tempRoot 'webdata\hf-cache'
    $env:XDG_CACHE_HOME = Join-Path $tempRoot 'webdata\cache'
    $env:HF_HUB_OFFLINE = '1'
    $env:TRANSFORMERS_OFFLINE = '1'
    $env:PADDLE_PDX_MODEL_SOURCE = 'huggingface'
    $env:PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK = 'True'
    $env:OMP_NUM_THREADS = '2'
    foreach ($d in @($env:PADDLEOCR_WEB_DATA, $env:PADDLE_HOME, $env:HF_HOME, $env:XDG_CACHE_HOME)) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
    $upstream = Join-Path $root 'integration\paddle-vl\upstream'
    $log = Join-Path $tempRoot 'workbench.log'
    $errLog = Join-Path $tempRoot 'workbench.err.log'
    $port = 8791
    $proc = Start-Process -FilePath $ppy -ArgumentList @('-m', 'uvicorn', 'app:app', '--host', '127.0.0.1', '--port', "$port") -WorkingDirectory $upstream -PassThru -WindowStyle Hidden -RedirectStandardOutput $log -RedirectStandardError $errLog
    $healthy = $null
    $deadline = (Get-Date).AddSeconds(40)
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Milliseconds 1000
        if ($proc.HasExited) { break }
        try {
            $resp = Invoke-WebRequest -Uri "http://127.0.0.1:$port/api/health" -UseBasicParsing -TimeoutSec 2
            if ($resp.StatusCode -eq 200) { $healthy = $resp.Content; break }
        } catch {}
    }
    $report.paddle.workbenchHealthy = $healthy
    $report.paddle.workbenchExited = $proc.HasExited
    if (-not $proc.HasExited) { try { Stop-Process -Id $proc.Id -Force } catch {} }
    if (Test-Path -LiteralPath $errLog) { $report.paddle.stderrTail = ((Get-Content -LiteralPath $errLog -Tail 8) | Out-String).Trim() }
} catch {
    $report.errors += $_.Exception.Message
} finally {
    try { if (Test-Path -LiteralPath $tempRoot) { Remove-Item -LiteralPath $tempRoot -Recurse -Force } } catch { $report.errors += "cleanup: $($_.Exception.Message)" }
    $report | ConvertTo-Json -Depth 6 | Set-Content -Path (Join-Path $PSScriptRoot 'relocation-test.json') -Encoding UTF8
    $report | ConvertTo-Json -Depth 6
}
