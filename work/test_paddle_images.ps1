$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'paddle_ui_common.ps1')
$fixtures = Join-Path (Split-Path $PSScriptRoot -Parent) 'work\pdf-fixtures'
function Wait-ButtonEnabled([string]$name, [int]$timeoutSeconds = 45) {
    $deadline = (Get-Date).AddSeconds($timeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        $root = Get-AppRoot
        $btn = Find-UiButton $name $root
        if ($null -ne $btn -and $btn.Current.IsEnabled) { return $true }
        Start-Sleep -Milliseconds 500
    }
    return $false
}
function Open-ViaWorkspaceButton([string]$path, [string]$expectedName, [string]$shotName) {
    Write-Output "opening=$expectedName"
    Invoke-UiButton 'Open PDF or Image in PaddleOCR-VL'
    Complete-FileDialog $path
    $escaped = [regex]::Escape($expectedName)
    $docOk = Wait-UiText ("Document: " + $escaped) 25
    $pageOk = Wait-UiText '(^|\|\| )1 / [0-9]+( \|\||$)' 25
    $recogReady = Wait-ButtonEnabled 'Run PaddleOCR-VL recognition' 45
    Write-Output "  document=$docOk page=$pageOk recognize_enabled=$recogReady"
    Write-Output ("  shot=" + (Save-AppShot $shotName))
    Write-StatusTexts
}
$png = (Get-ChildItem $fixtures -Filter 'arabic-offline.png' | Select-Object -First 1).FullName
$jpg = (Get-ChildItem $fixtures -Filter 'ocr-sample.jpg' | Select-Object -First 1).FullName
$arabicPdf = (Get-ChildItem $fixtures -Filter '*.pdf' | Where-Object { $_.Length -eq 7241 } | Select-Object -First 1).FullName
Open-ViaWorkspaceButton $png 'arabic-offline.png' 'paddle-png.png'
Open-ViaWorkspaceButton $jpg 'ocr-sample.jpg' 'paddle-jpg.png'
Open-ViaWorkspaceButton $arabicPdf ([System.IO.Path]::GetFileName($arabicPdf)) 'paddle-arabic-pdf.png'
