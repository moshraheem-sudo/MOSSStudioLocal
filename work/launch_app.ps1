$exe = 'D:\App Window\MOSS OCR Studio\native-wpf\Moss.Native\bin\Release\net8.0-windows\win-x64\Moss.Native.exe'
$work = 'D:\App Window\MOSS OCR Studio'
$p = Start-Process -FilePath $exe -WorkingDirectory $work -PassThru
Start-Sleep -Seconds 8
$p.Refresh()
Write-Output ('PID=' + $p.Id)
Write-Output ('Title=' + $p.MainWindowTitle)
Write-Output ('Responding=' + $p.Responding)
Write-Output ('Exited=' + $p.HasExited)
