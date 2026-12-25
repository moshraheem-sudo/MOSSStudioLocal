$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'paddle_ui_common.ps1')
$rootDir = Split-Path $PSScriptRoot -Parent
$outDir = Join-Path $rootDir 'work\test-output'
New-Item -ItemType Directory -Path $outDir -Force | Out-Null
$root = Get-AppRoot
$copyBtn = Find-UiButton 'Copy PaddleOCR-VL result' $root
$exportBtn = Find-UiButton 'Export PaddleOCR-VL result' $root
Write-Output ("copy_enabled=" + $copyBtn.Current.IsEnabled + " export_enabled=" + $exportBtn.Current.IsEnabled)
if ($copyBtn.Current.IsEnabled) {
    Invoke-UiButton 'Copy PaddleOCR-VL result'
    Start-Sleep -Milliseconds 500
    $clip = [System.Windows.Forms.Clipboard]::GetText()
    Write-Output ("clipboard_length=" + $clip.Length)
    Write-Output ("clipboard_text=" + ($clip -replace "`r?`n", ' / '))
}
$exportPath = Join-Path $outDir 'paddle-recognition.md'
if (Test-Path $exportPath) { Remove-Item $exportPath -Force }
if ($exportBtn.Current.IsEnabled) {
    Invoke-UiButton 'Export PaddleOCR-VL result'
    Complete-FileDialog $exportPath
    Start-Sleep -Seconds 2
    if (Test-Path $exportPath) {
        $saved = Get-Content -Raw -Encoding UTF8 $exportPath
        Write-Output ("export_exists=True length=" + $saved.Length)
        Write-Output ("export_text=" + ($saved -replace "`r?`n", ' / '))
    } else { Write-Output 'export_exists=False' }
}
Write-Output ("shot=" + (Save-AppShot 'paddle-exported.png'))
Write-StatusTexts
