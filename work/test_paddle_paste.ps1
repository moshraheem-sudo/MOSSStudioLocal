$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'paddle_ui_common.ps1')
$fixtures = Join-Path (Split-Path $PSScriptRoot -Parent) 'work\pdf-fixtures'
$png = (Get-ChildItem $fixtures -Filter 'mixed-offline.png' | Select-Object -First 1).FullName
$img = [System.Drawing.Image]::FromFile($png)
try {
    [System.Windows.Forms.Clipboard]::SetImage($img)
} finally {
    $img.Dispose()
}
Start-Sleep -Milliseconds 500
Write-Output ("clipboard_has_image=" + [System.Windows.Forms.Clipboard]::ContainsImage())
Invoke-UiButton 'Paste image into PaddleOCR-VL'
$docOk = Wait-UiText 'Document: Clipboard image' 25
Write-Output "document_status=$docOk"
$pageOk = Wait-UiText '(^|\|\| )1 / 1( \|\||$)' 25
Write-Output "page_label=$pageOk"
$deadline = (Get-Date).AddSeconds(45)
$recogReady = $false
while ((Get-Date) -lt $deadline) {
    $btn = Find-UiButton 'Run PaddleOCR-VL recognition' (Get-AppRoot)
    if ($null -ne $btn -and $btn.Current.IsEnabled) { $recogReady = $true; break }
    Start-Sleep -Milliseconds 500
}
Write-Output "recognize_enabled=$recogReady"
Write-Output ("shot=" + (Save-AppShot 'paddle-paste.png'))
Write-StatusTexts
