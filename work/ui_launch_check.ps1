$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root 'native-wpf\Moss.Native\bin\Release\net8.0-windows\win-x64\Moss.Native.exe'
$shot = Join-Path $PSScriptRoot 'ui-launch-check.png'
$result = [ordered]@{ exe = $exe; exists = (Test-Path -LiteralPath $exe) }
$proc = $null
try {
    $proc = Start-Process -FilePath $exe -WorkingDirectory (Split-Path $exe) -PassThru
    Start-Sleep -Seconds 12
    $proc.Refresh()
    $result.started = $true
    $result.pid = $proc.Id
    $result.hasExited = $proc.HasExited
    $result.mainWindowTitle = $proc.MainWindowTitle
    $result.responded = $proc.Responding
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing
    $bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bmp = New-Object System.Drawing.Bitmap $bounds.Width, $bounds.Height
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
    $bmp.Save($shot, [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
    $result.screenshot = $shot
    $result.screenshotBytes = (Get-Item $shot).Length
} catch {
    $result.error = $_.Exception.Message
} finally {
    if ($proc -and -not $proc.HasExited) {
        try { Stop-Process -Id $proc.Id -Force } catch {}
        Start-Sleep -Milliseconds 500
    }
    $result | ConvertTo-Json -Depth 4 | Set-Content -Path (Join-Path $PSScriptRoot 'ui-launch-check.json') -Encoding UTF8
    $result | ConvertTo-Json -Depth 4
}
