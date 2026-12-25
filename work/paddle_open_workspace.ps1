param([string]$ShotName = 'paddle-empty-state.png', [int]$WaitSeconds = 3)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class PaddleCap {
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hWnd, IntPtr hdcBlt, uint nFlags);
}
"@
[void][PaddleCap]::SetProcessDPIAware()
$p = Get-Process Moss.Native -ErrorAction Stop | Select-Object -First 1
$hwnd = $p.MainWindowHandle
$root = [System.Windows.Automation.AutomationElement]::FromHandle($hwnd)
function FindBtn($name) {
    $cond = New-Object System.Windows.Automation.AndCondition(
        (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, $name)),
        (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)))
    return $root.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $cond)
}
$btn = FindBtn 'Open PaddleOCR-VL Workspace'
if ($null -eq $btn) { throw 'Open PaddleOCR-VL Workspace button not found' }
$btn.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
Start-Sleep -Seconds $WaitSeconds
$all = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
Write-Output '--- controls ---'
foreach ($el in $all) {
    $ct = $el.Current.ControlType.ProgrammaticName
    if ($ct -match 'Button|Text' -and $el.Current.Name) {
        Write-Output ("$ct | name='$($el.Current.Name)' | enabled=$($el.Current.IsEnabled) | offscreen=$($el.Current.IsOffscreen)")
    }
}
$r = New-Object PaddleCap+RECT
[void][PaddleCap]::GetWindowRect($hwnd, [ref]$r)
$bmp = New-Object System.Drawing.Bitmap ([Math]::Max(1, $r.Right - $r.Left)), ([Math]::Max(1, $r.Bottom - $r.Top))
$g = [System.Drawing.Graphics]::FromImage($bmp); $hdc = $g.GetHdc()
[void][PaddleCap]::PrintWindow($hwnd, $hdc, 2); $g.ReleaseHdc($hdc); $g.Dispose()
$out = Join-Path $PSScriptRoot ('ui-shots\' + $ShotName)
$bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
Write-Output "shot=$out"
