$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root 'native-wpf\Moss.Native\bin\Release\net8.0-windows\win-x64\Moss.Native.exe'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class DlgFind {
    public delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr lParam);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr hWnd, StringBuilder sb, int max);
    [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr parent, EnumProc cb, IntPtr lParam);
    [DllImport("user32.dll")] public static extern int GetDlgCtrlID(IntPtr hWnd);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, StringBuilder sb, int max);
    public static System.Collections.Generic.List<string> Children(IntPtr parent) {
        var res = new System.Collections.Generic.List<string>();
        EnumChildWindows(parent, (h, l) => {
            var c = new StringBuilder(128); GetClassName(h, c, 128);
            var t = new StringBuilder(256); GetWindowText(h, t, 256);
            res.Add(h.ToInt64() + "|id=" + GetDlgCtrlID(h) + "|" + c + "|" + t);
            return true;
        }, IntPtr.Zero);
        return res;
    }
    public static IntPtr FindDialog(uint target) {
        IntPtr found = IntPtr.Zero;
        EnumWindows((h, l) => {
            uint pid; GetWindowThreadProcessId(h, out pid);
            if (pid == target && IsWindowVisible(h)) {
                var c = new StringBuilder(64); GetClassName(h, c, 64);
                if (c.ToString() == "#32770") { found = h; return false; }
            }
            return true;
        }, IntPtr.Zero);
        return found;
    }
}
"@
$proc = Start-Process -FilePath $exe -WorkingDirectory $root -PassThru
Start-Sleep -Seconds 8
$proc.Refresh()
$rootEl = [System.Windows.Automation.AutomationElement]::FromHandle($proc.MainWindowHandle)
$cond = New-Object System.Windows.Automation.AndCondition(
    (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, 'Open File')),
    (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)))
$btn = $rootEl.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $cond)
$btn.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
Start-Sleep -Seconds 3
$h = [DlgFind]::FindDialog([uint32]$proc.Id)
Write-Output "dialog hwnd: $h"
foreach ($line in [DlgFind]::Children($h)) { Write-Output "child: $line" }
$dialog = [System.Windows.Automation.AutomationElement]::FromHandle($h)
$all = $dialog.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
Write-Output "descendants: $($all.Count)"
foreach ($el in $all) {
    $ct = $el.Current.ControlType.ProgrammaticName
    $vp = $el.GetSupportedPatterns() | ForEach-Object { $_.ProgrammaticName }
    Write-Output ("{0} | id='{1}' | name='{2}' | enabled={3} | patterns={4}" -f $ct, $el.Current.AutomationId, $el.Current.Name, $el.Current.IsEnabled, ($vp -join ','))
}
if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force }
