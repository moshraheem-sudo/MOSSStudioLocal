$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$tempRoot = Join-Path $env:TEMP ('moss-reloc-ocr-' + [Guid]::NewGuid().ToString('N').Substring(0, 8))
$report = [ordered]@{ testRoot = $tempRoot; errors = @() }
try {
    Copy-Item -LiteralPath (Join-Path $root 'data\runtimes\ocrgraft-py312') -Destination (Join-Path $tempRoot 'ocrgraft-py312') -Recurse
    $py = Join-Path $tempRoot 'ocrgraft-py312\python.exe'
    $txt = Join-Path $root 'integration\ocrgraft\test-outputs\v2\ar.txt'
    $inPdf = Join-Path $root 'data\corpus\ar-scan.pdf'
    $outPdf = Join-Path $tempRoot 'ar-reloc-located.pdf'
    $env:PYTHONUTF8 = '1'
    $env:MOSS_DATA_DIR = Join-Path $root 'data'
    $env:MOSS_TESSERACT_EXE = Join-Path $root 'data\runtimes\tesseract\tesseract.exe'
    $env:MOSS_TESSDATA_PREFIX = Join-Path $root 'data\models\Tesseract\tessdata'
    $env:PYTHONPATH = Join-Path $root 'integration\ocrgraft'
    $mod = & $py -c "import ocrgraft, moss_arabic_locator; print(ocrgraft.__file__); print(moss_arabic_locator.__file__)"
    $report.module = $mod
    $cli = & $py -c "import sys; from ocrgraft.cli import main; sys.argv = sys.argv[1:]; main()" ocrgraft $inPdf $outPdf --no-fill --locator moss_arabic_locator:locate_arabic_eng --text $txt 2>&1
    $report.exit = $LASTEXITCODE
    $report.output = ($cli | Out-String).Trim()
    $report.outputExists = Test-Path -LiteralPath $outPdf
    if ($report.outputExists) { $report.outputBytes = (Get-Item -LiteralPath $outPdf).Length }
} catch {
    $report.errors += $_.Exception.Message
} finally {
    try { if (Test-Path -LiteralPath $tempRoot) { Remove-Item -LiteralPath $tempRoot -Recurse -Force } } catch { $report.errors += "cleanup: $($_.Exception.Message)" }
    $report | ConvertTo-Json -Depth 6 | Set-Content -Path (Join-Path $PSScriptRoot 'relocation-ocrgraft.json') -Encoding UTF8
    $report | ConvertTo-Json -Depth 6
}
