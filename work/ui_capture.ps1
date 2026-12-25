$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root 'native-wpf\Moss.Native\bin\Release\net8.0-windows\win-x64\Moss.Native.exe'
$out = Join-Path $PSScriptRoot 'ui-shots'
New-Item -ItemType Directory -Force -Path $out | Out-Null
$settings = Join-Path $root 'data\ui-settings.json'
$backup = Join-Path $PSScriptRoot 'ui-settings.backup.json'
if (Test-Path -LiteralPath $settings) { Copy-Item -LiteralPath $settings -Destination $backup -Force }

Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class WinCap {
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hWnd, IntPtr hdcBlt, uint nFlags);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
}
"@

function Capture-Window([IntPtr]$hwnd, [string]$name) {
    $r = New-Object WinCap+RECT
    [void][WinCap]::GetWindowRect($hwnd, [ref]$r)
    $w = [Math]::Max(1, $r.Right - $r.Left)
    $h = [Math]::Max(1, $r.Bottom - $r.Top)
    $bmp = New-Object System.Drawing.Bitmap $w, $h
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $hdc = $g.GetHdc()
    $ok = [WinCap]::PrintWindow($hwnd, $hdc, 2)
    $g.ReleaseHdc($hdc)
    $g.Dispose()
    $path = Join-Path $out ($name + '.png')
    $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
    return [ordered]@{ file = $path; width = $w; height = $h; printWindow = $ok; bytes = (Get-Item $path).Length }
}

function Find-El([System.Windows.Automation.AutomationElement]$rootEl, [string]$name, [System.Windows.Automation.ControlType]$type) {
    $cond = New-Object System.Windows.Automation.AndCondition(
        (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, $name)),
        (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, $type)))
    return $rootEl.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $cond)
}

function Invoke-El([System.Windows.Automation.AutomationElement]$el, [string]$label) {
    if ($null -eq $el) { throw "Element not found: $label" }
    $p = $el.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
    $p.Invoke()
}

$result = [ordered]@{ exe = $exe; steps = @(); errors = @() }
$proc = $null
try {
    $proc = Start-Process -FilePath $exe -WorkingDirectory $root -PassThru
    $deadline = (Get-Date).AddSeconds(40)
    while ((Get-Date) -lt $deadline) {
        $proc.Refresh()
        if ($proc.HasExited) { throw "App exited early with code $($proc.ExitCode)" }
        if ($proc.MainWindowHandle -ne [IntPtr]::Zero) { break }
        Start-Sleep -Milliseconds 500
    }
    $hwnd = $proc.MainWindowHandle
    if ($hwnd -eq [IntPtr]::Zero) { throw 'Main window handle not found' }
    $result.pid = $proc.Id
    $result.title = $proc.MainWindowTitle
    Start-Sleep -Seconds 7
    $rootEl = [System.Windows.Automation.AutomationElement]::FromHandle($hwnd)
    $result.steps += Capture-Window $hwnd '01-main-dark-ltr'

    Invoke-El (Find-El $rootEl 'Open Model Manager' ([System.Windows.Automation.ControlType]::Button)) 'Open Model Manager'
    Start-Sleep -Seconds 3
    $result.steps += Capture-Window $hwnd '02-model-manager'
    $back = Find-El $rootEl 'Back' ([System.Windows.Automation.ControlType]::Button)
    Invoke-El $back 'Back'
    Start-Sleep -Seconds 1
    $result.steps += Capture-Window $hwnd '03-main-after-back'

    Invoke-El (Find-El $rootEl 'Open PaddleOCR-VL Workspace' ([System.Windows.Automation.ControlType]::Button)) 'Open PaddleOCR-VL Workspace'
    Start-Sleep -Seconds 5
    $result.steps += Capture-Window $hwnd '04-paddle-vl-workspace'
    Invoke-El (Find-El $rootEl 'Back' ([System.Windows.Automation.ControlType]::Button)) 'Back from Paddle'
    Start-Sleep -Seconds 1

    $settingsItem = Find-El $rootEl 'Settings' ([System.Windows.Automation.ControlType]::MenuItem)
    Invoke-El $settingsItem 'Settings menu'
    Start-Sleep -Seconds 2
    $result.steps += Capture-Window $hwnd '05-settings-dark-ltr'
    Invoke-El (Find-El $rootEl 'Light theme' ([System.Windows.Automation.ControlType]::Button)) 'Light theme'
    Start-Sleep -Seconds 1
    $result.steps += Capture-Window $hwnd '06-settings-light'
    $rtl = Find-El $rootEl 'Right-to-left interface navigation (Arabic layout)' ([System.Windows.Automation.ControlType]::CheckBox)
    if ($null -ne $rtl) {
        $tp = $rtl.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern)
        $tp.Toggle()
    }
    Start-Sleep -Seconds 1
    $result.steps += Capture-Window $hwnd '07-settings-light-rtl'
    Invoke-El (Find-El $rootEl 'Back' ([System.Windows.Automation.ControlType]::Button)) 'Back from Settings'
    Start-Sleep -Seconds 1
    $result.steps += Capture-Window $hwnd '08-main-light-rtl'

    [void][WinCap]::ShowWindow($hwnd, 3)
    Start-Sleep -Seconds 2
    $result.steps += Capture-Window $hwnd '09-main-maximized-light-rtl'
    [void][WinCap]::ShowWindow($hwnd, 9)
    Start-Sleep -Seconds 1
} catch {
    $result.errors += $_.Exception.Message
} finally {
    if ($proc -and -not $proc.HasExited) { try { Stop-Process -Id $proc.Id -Force } catch {} ; Start-Sleep -Milliseconds 500 }
    if (Test-Path -LiteralPath $backup) { Copy-Item -LiteralPath $backup -Destination $settings -Force }
    $result | ConvertTo-Json -Depth 6 | Set-Content -Path (Join-Path $PSScriptRoot 'ui-capture.json') -Encoding UTF8
    $result | ConvertTo-Json -Depth 6
}
