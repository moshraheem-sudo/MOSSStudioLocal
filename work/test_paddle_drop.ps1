$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'paddle_ui_common.ps1')
$rootDir = Split-Path $PSScriptRoot -Parent
$fixtures = Join-Path $rootDir 'work\pdf-fixtures'
$pdf = (Get-ChildItem $fixtures -Filter 'scanned-ar-en-fixed.pdf' | Select-Object -First 1).FullName
$p = Get-AppProcess
$r = New-Object PaddleUiBridge+RECT
[void][PaddleUiBridge]::GetWindowRect($p.MainWindowHandle, [ref]$r)
$targetX = [int]($r.Left + ($r.Right - $r.Left) * 0.30)
$targetY = [int]($r.Top + ($r.Bottom - $r.Top) * 0.50)
Write-Output "target=$targetX,$targetY path=$pdf"
$outLog = Join-Path $PSScriptRoot 'drag_source_output.txt'
$errLog = Join-Path $PSScriptRoot 'drag_source_error.txt'
$trace = Join-Path $PSScriptRoot 'drag_source_trace.txt'
foreach ($f in @($outLog,$errLog,$trace)) { if (Test-Path $f) { Remove-Item $f -Force } }
$srcScript = Join-Path $PSScriptRoot 'drag_source.ps1'
$args = @('-NoProfile','-STA','-ExecutionPolicy','Bypass','-File',"`"$srcScript`"",'-Path',"`"$pdf`"",'-TargetX',$targetX,'-TargetY',$targetY)
$src = Start-Process -FilePath 'powershell.exe' -ArgumentList $args -PassThru -RedirectStandardOutput $outLog -RedirectStandardError $errLog
$deadline = (Get-Date).AddSeconds(25)
while ((Get-Date) -lt $deadline -and -not $src.HasExited) { Start-Sleep -Milliseconds 300 }
if (-not $src.HasExited) { $src.Kill() }
Start-Sleep -Milliseconds 600
Write-Output '--- drag trace ---'
if (Test-Path $trace) { Get-Content $trace }
Write-Output '--- drag stdout ---'
if (Test-Path $outLog) { Get-Content $outLog }
Write-Output '--- drag stderr ---'
if (Test-Path $errLog) { Get-Content $errLog }
Write-Output '--- app status after drop ---'
$docOk = Wait-UiText 'Document: scanned-ar-en-fixed\.pdf' 15
Write-Output "document_status=$docOk"
Write-Output ("shot=" + (Save-AppShot 'paddle-drop.png'))
Write-StatusTexts
$deadline = (Get-Date).AddSeconds(45)
$recogReady = $false
while ((Get-Date) -lt $deadline) {
    $btn = Find-UiButton 'Run PaddleOCR-VL recognition' (Get-AppRoot)
    if ($null -ne $btn -and $btn.Current.IsEnabled) { $recogReady = $true; break }
    Start-Sleep -Milliseconds 500
}
Write-Output "recognize_enabled=$recogReady"
