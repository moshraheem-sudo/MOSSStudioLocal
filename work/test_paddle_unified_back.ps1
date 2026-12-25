$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'paddle_ui_common.ps1')
$rootDir = Split-Path $PSScriptRoot -Parent
$fixtures = Join-Path $rootDir 'work\pdf-fixtures'
$pdf = (Get-ChildItem $fixtures -Filter 'native-eight-pages.pdf' | Select-Object -First 1).FullName
function Wait-ButtonEnabled([string]$name, [int]$timeoutSeconds = 60) {
    $deadline = (Get-Date).AddSeconds($timeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        $btn = Find-UiButton $name (Get-AppRoot)
        if ($null -ne $btn -and $btn.Current.IsEnabled) { return $true }
        Start-Sleep -Milliseconds 500
    }
    return $false
}
# 1. Open document in the main workspace via the main visible Open File button
$openMain = Find-UiButton 'Open File' (Get-AppRoot)
Write-Output ("main_open_button_present=" + ($null -ne $openMain))
if ($null -eq $openMain) { throw 'Main Open File button missing' }
Invoke-UiButton 'Open File'
Complete-FileDialog $pdf
$mainLoaded = Wait-UiText 'native-eight-pages\.pdf' 25
Write-Output "main_loaded=$mainLoaded"
Write-Output ("main_loaded_shot=" + (Save-AppShot 'main-loaded-pdf.png'))
# 2. Enter PaddleOCR-VL; document must be picked up automatically without reimport
Invoke-UiButton 'Open PaddleOCR-VL Workspace'
$autoDoc = Wait-UiText 'Document: native-eight-pages\.pdf' 20
$pageOk = Wait-UiText '(^|\|\| )1 / 8( \|\||$)' 20
Write-Output "paddle_auto_document=$autoDoc page=$pageOk"
$recogReady = Wait-ButtonEnabled 'Run PaddleOCR-VL recognition' 90
Write-Output "paddle_recognize_enabled=$recogReady"
Write-Output ("paddle_existing_doc_shot=" + (Save-AppShot 'paddle-existing-doc.png'))
Write-StatusTexts
# 3. Back must preserve document in main workspace
Invoke-UiButton 'Back'
Start-Sleep -Milliseconds 800
$mainAgain = Wait-UiText 'native-eight-pages\.pdf' 10
$pageAgain = Wait-UiText '(^|\|\| )1 / 8( \|\||$)' 10
$openMain2 = Find-UiButton 'Open File' (Get-AppRoot)
Write-Output ("back_main_preserved=$mainAgain page_preserved=$pageAgain main_open_visible=$($null -ne $openMain2 -and $openMain2.Current.IsOffscreen -eq $false)")
Write-Output ("back_main_shot=" + (Save-AppShot 'main-after-back.png'))
# 4. Re-enter PaddleOCR-VL; document must still be there without reimport
Invoke-UiButton 'Open PaddleOCR-VL Workspace'
$autoDoc2 = Wait-UiText 'Document: native-eight-pages\.pdf' 20
$pageOk2 = Wait-UiText '(^|\|\| )1 / 8( \|\||$)' 20
$recogReady2 = Wait-ButtonEnabled 'Run PaddleOCR-VL recognition' 90
Write-Output "reenter_document=$autoDoc2 page=$pageOk2 recognize_enabled=$recogReady2"
Write-Output ("reenter_shot=" + (Save-AppShot 'paddle-reentered-doc.png'))
Write-StatusTexts
