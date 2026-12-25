$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'paddle_ui_common.ps1')
Add-Type -AssemblyName System.Windows.Forms
[System.Windows.Forms.Clipboard]::SetText('no image here')
$jpg='D:\App Window\MOSS OCR Studio\work\pdf-fixtures\ocr-sample.jpg'
Write-Output ("jpg exists=" + (Test-Path -LiteralPath $jpg))
$p=Get-AppProcess
$existing=[PaddleUiBridge]::FindDialog([uint32]$p.Id)
Write-Output ("existing_dialog=" + $existing)
if($existing -ne [IntPtr]::Zero){
  $edit=[PaddleUiBridge]::FindEdit($existing)
  Write-Output ("existing_edit=" + $edit)
  if($edit -ne [IntPtr]::Zero){ [PaddleUiBridge]::FillDialog($existing,$jpg) | Out-Null }
  Start-Sleep -Milliseconds 800
} else {
  Invoke-UiButton 'Open PDF or Image in PaddleOCR-VL'
  Start-Sleep -Milliseconds 800
  $h=[PaddleUiBridge]::FindDialog([uint32]$p.Id)
  Write-Output ("dialog=" + $h)
  if($h -ne [IntPtr]::Zero){
    $edit=[PaddleUiBridge]::FindEdit($h)
    Write-Output ("edit=" + $edit)
    if($edit -ne [IntPtr]::Zero){ [PaddleUiBridge]::FillDialog($h,$jpg) | Out-Null }
    Start-Sleep -Milliseconds 800
  }
}
Get-UiTextNames | Where-Object { $_ -match 'Document:|Loaded|error|failed|not found' } | Select-Object -First 15
