$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'paddle_ui_common.ps1')
$rootDir = Split-Path $PSScriptRoot -Parent
$fixtures = Join-Path $rootDir 'work\pdf-fixtures'
$outDir = Join-Path $rootDir 'work\test-output'
New-Item -ItemType Directory -Path $outDir -Force | Out-Null
function Wait-ButtonEnabled([string]$name, [int]$timeoutSeconds = 45) {
    $deadline = (Get-Date).AddSeconds($timeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        $btn = Find-UiButton $name (Get-AppRoot)
        if ($null -ne $btn -and $btn.Current.IsEnabled) { return $true }
        Start-Sleep -Milliseconds 500
    }
    return $false
}
$jpg = (Get-ChildItem $fixtures -Filter 'ocr-sample.jpg' | Select-Object -First 1).FullName
Write-Output "opening=$jpg"
Invoke-UiButton 'Open PDF or Image in PaddleOCR-VL'
Complete-FileDialog $jpg
if (-not (Wait-UiText 'Document: ocr-sample\.jpg' 25)) { throw 'jpg document not shown' }
if (-not (Wait-ButtonEnabled 'Run PaddleOCR-VL recognition' 45)) { throw 'Recognize button not enabled' }
Write-Output 'recognize_click'
Invoke-UiButton 'Run PaddleOCR-VL recognition'
$deadline = (Get-Date).AddSeconds(360)
$finished = $false
$lastLog = Get-Date
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Milliseconds 700
    $joined = ((Get-UiTextNames) -join ' || ')
    if ($joined -match 'finished on page|Recognition failed|Recognition cancelled') { $finished = $true; break }
    if (((Get-Date) - $lastLog).TotalSeconds -ge 15) {
        $prog = ([regex]::Matches($joined, 'Progress: [^|]+') | ForEach-Object { $_.Value }) -join ' / '
        $rec = ([regex]::Matches($joined, 'Running [^|]+') | ForEach-Object { $_.Value }) -join ' / '
        Write-Output ("waiting: " + $prog + " " + $rec)
        $lastLog = Get-Date
    }
}
Write-Output "finished=$finished"
Write-StatusTexts
Write-Output ("recog_shot=" + (Save-AppShot 'paddle-recognized.png'))
if (-not $finished) { throw 'Recognition did not finish in time' }
Start-Sleep -Milliseconds 500
$copyBtn = Find-UiButton 'Copy PaddleOCR-VL result' (Get-AppRoot)
Write-Output ("copy_enabled=" + $copyBtn.Current.IsEnabled)
if ($copyBtn.Current.IsEnabled) {
    Invoke-UiButton 'Copy PaddleOCR-VL result'
    Start-Sleep -Milliseconds 500
    $clip = [System.Windows.Forms.Clipboard]::GetText()
    Write-Output ("clipboard_length=" + $clip.Length)
    Write-Output ("clipboard_head=" + ($clip.Substring(0, [Math]::Min(250, $clip.Length)) -replace "`r?`n", ' / '))
} else {
    Write-Output 'copy_skipped_no_result'
}
$exportPath = Join-Path $outDir 'paddle-recognition.md'
if (Test-Path $exportPath) { Remove-Item $exportPath -Force }
$exportBtn = Find-UiButton 'Export PaddleOCR-VL result' (Get-AppRoot)
Write-Output ("export_enabled=" + $exportBtn.Current.IsEnabled)
if ($exportBtn.Current.IsEnabled) {
    Invoke-UiButton 'Export PaddleOCR-VL result'
    Complete-FileDialog $exportPath
    Start-Sleep -Seconds 2
    if (Test-Path $exportPath) {
        $saved = Get-Content -Raw -Encoding UTF8 $exportPath
        Write-Output ("export_exists=True length=" + $saved.Length)
        Write-Output ("export_head=" + ($saved.Substring(0, [Math]::Min(250, $saved.Length)) -replace "`r?`n", ' / '))
    } else {
        Write-Output 'export_exists=False'
    }
} else {
    Write-Output 'export_skipped_no_result'
}
Write-Output ("after_export_shot=" + (Save-AppShot 'paddle-exported.png'))
