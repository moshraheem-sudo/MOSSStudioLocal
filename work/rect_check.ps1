. (Join-Path $PSScriptRoot 'paddle_ui_common.ps1')
$p = Get-AppProcess
Write-Output ("pid=" + $p.Id + " hwnd=" + $p.MainWindowHandle)
$r = New-Object PaddleUiBridge+RECT
$ok = [PaddleUiBridge]::GetWindowRect($p.MainWindowHandle, [ref]$r)
Write-Output ("ok=" + $ok + " L=" + $r.Left + " T=" + $r.Top + " R=" + $r.Right + " B=" + $r.Bottom)
$rx = [int]($r.Left + ($r.Right - $r.Left) * 0.30)
Write-Output ("computed=" + $rx)
