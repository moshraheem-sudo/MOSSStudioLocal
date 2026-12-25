# Sequential automated acceptance-test script for all 6 PaddleOCR-VL-1.8 modes.
# Saves individual JSON results under integration/paddle-vl/results/ so completed tests
# are skipped on resume. Enforces adaptive RAM checks before each probe.
param(
    [string]$InputImage = "work\corpus\ar-p1.png",
    [int]$Port = 8783,
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$python = Join-Path $root "datauntimes\paddle-vl-py312\python.exe"
if (-not (Test-Path -LiteralPath $python)) { $python = Join-Path $root "datauntimes\paddle-vl-py312\Scripts\python.exe" }
$probe = Join-Path $PSScriptRoot "probe_direct_mode.py"
$parseProbe = Join-Path $PSScriptRoot "probe_parse.py"
$img = Join-Path $root $InputImage
$resultsDir = Join-Path $PSScriptRoot "results"
New-Item -ItemType Directory -Path $resultsDir -Force | Out-Null

if (-not (Test-Path -LiteralPath $python)) { throw "Python 3.12 runtime missing: $python" }
if (-not (Test-Path -LiteralPath $img)) { throw "Input image missing: $img" }

$imgHash = (Get-FileHash -LiteralPath $img -Algorithm SHA256).Hash.ToLowerInvariant()
$directTasks = @("ocr", "spotting", "formula", "table", "chart")
foreach ($task in $directTasks) {
    $outFile = Join-Path $resultsDir "$task.json"
    if ((Test-Path -LiteralPath $outFile) -and (-not $Force)) {
        try {
            $cached = Get-Content -LiteralPath $outFile -Raw -Encoding UTF8 | ConvertFrom-Json
            $hasValidText = $cached.PSObject.Properties["output"] -and -not [string]::IsNullOrWhiteSpace([string]$cached.output)
            $modeOk = if ($task -eq "spotting") {
                $cached.output -match "<\|LOC_\d+\|>"
            } else {
                $hasValidText
            }
            $statusOk = $cached.status -in @("PASS", "INFERENCE_OK_UNVERIFIED")
            if ($statusOk -and $cached.task -eq $task -and $cached.input_sha256 -eq $imgHash -and $modeOk) {
                Write-Host "=== Skipping validated cached mode: $task ($outFile) ==="
                continue
            }
        } catch {
            Write-Host "Invalid cached result for '$task'; re-running..."
        }
    }
    Write-Host "=== Testing direct mode: $task ==="
    $resultFile = Join-Path $PSScriptRoot "probe-$task-result.json"
    if (Test-Path -LiteralPath $resultFile) { Remove-Item -LiteralPath $resultFile -Force }
    $output = & $python $probe --task $task --input $img --port $Port
    $code = $LASTEXITCODE
    if (Test-Path -LiteralPath $resultFile) {
        Copy-Item -LiteralPath $resultFile -Destination $outFile -Force
        Write-Host "Saved result: $outFile"
    } else {
        Write-Host "Probe did not write $resultFile"
    }
    if ($code -ne 0) {
        Write-Host "Stopped at mode '$task' (exit code $code) — adaptive RAM gate or runtime error."
        Write-Host $output
        exit $code
    }
}

# 6th mode: Document Parsing via PP-DocLayoutV4 + PaddleOCR-VL-1.8 workbench pipeline
$parseOut = Join-Path $resultsDir "parse.json"
$skipParse = $false
if ((Test-Path -LiteralPath $parseOut) -and (-not $Force)) {
    try {
        $cached = Get-Content -LiteralPath $parseOut -Raw -Encoding UTF8 | ConvertFrom-Json
        $regions = if ($cached.PSObject.Properties["regions"] -and $cached.regions) { @($cached.regions).Count } else { 0 }
        if ($cached.status -eq "PASS" -and $cached.task -eq "parse" -and $cached.input_sha256 -eq $imgHash -and
            $regions -gt 0 -and -not [string]::IsNullOrWhiteSpace([string]$cached.text)) {
            Write-Host "=== Skipping validated cached mode: parse ($parseOut) ==="
            $skipParse = $true
        }
    } catch {
        Write-Host "Invalid cached parse result; re-running..."
    }
}
if (-not $skipParse) {
    Write-Host "=== Testing mode: parse (PP-DocLayoutV4 + PaddleOCR-VL-1.8) ==="
    $parseResult = Join-Path $PSScriptRoot "probe-parse-result.json"
    if (Test-Path -LiteralPath $parseResult) { Remove-Item -LiteralPath $parseResult -Force }
    $output = & $python $parseProbe --input $img
    $code = $LASTEXITCODE
    if (Test-Path -LiteralPath $parseResult) {
        Copy-Item -LiteralPath $parseResult -Destination $parseOut -Force
        Write-Host "Saved result: $parseOut"
    }
    if ($code -ne 0) {
        Write-Host "Document Parsing probe exited with code $code — adaptive RAM gate or runtime error."
        Write-Host $output
        exit $code
    }
}

Write-Host "Acceptance test run finished. Results directory: $resultsDir"
