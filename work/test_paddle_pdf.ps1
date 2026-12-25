$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'paddle_ui_common.ps1')
$pdf = (Get-ChildItem (Join-Path (Split-Path $PSScriptRoot -Parent) 'work\pdf-fixtures') -Filter 'native-eight-pages.pdf' | Select-Object -First 1).FullName
Write-Output "pdf=$pdf"
Invoke-UiButton 'Open PaddleOCR-VL Workspace'
Start-Sleep -Milliseconds 800
Write-Output ("empty_shot=" + (Save-AppShot 'paddle-empty-state-v2.png'))
Invoke-UiButton 'Open PDF or Image Empty State'
Complete-FileDialog $pdf
$ok = Wait-UiText 'Document: native-eight-pages\.pdf' 20
Write-Output "document_status=$ok"
$okPage = Wait-UiText '(^|\|\| )1 / 8( \|\||$)' 20
Write-Output "page1=$okPage"
Write-Output ("page1_shot=" + (Save-AppShot 'paddle-pdf-page1.png'))
Write-StatusTexts
Invoke-UiButton 'Next page'
$ok2 = Wait-UiText '(^|\|\| )2 / 8( \|\||$)' 20
Write-Output "page2=$ok2"
Write-Output ("page2_shot=" + (Save-AppShot 'paddle-pdf-page2.png'))
Invoke-UiButton 'Next page'
$ok3 = Wait-UiText '(^|\|\| )3 / 8( \|\||$)' 20
Write-Output "page3=$ok3"
Invoke-UiButton 'Previous page'
$okBack = Wait-UiText '(^|\|\| )2 / 8( \|\||$)' 20
Write-Output "page_back=$okBack"
Write-StatusTexts
$root = Get-AppRoot
$openBtn = Find-UiButton 'Open PDF or Image in PaddleOCR-VL' $root
$recogBtn = Find-UiButton 'Run PaddleOCR-VL recognition' $root
Write-Output ("open_enabled=" + $openBtn.Current.IsEnabled + " recognize_enabled=" + $recogBtn.Current.IsEnabled)
