param([string]$Path)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class FillOp {
    public delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr parent, EnumProc cb, IntPtr lParam);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr hWnd, StringBuilder sb, int max);
    [DllImport("user32.dll")] public static extern int GetDlgCtrlID(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern IntPtr GetDlgItem(IntPtr hDlg, int nIDDlgItem);
    [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam);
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
    public static IntPtr FindEdit(IntPtr dlg) {
        IntPtr found = IntPtr.Zero;
        EnumChildWindows(dlg, (h, l) => {
            var c = new StringBuilder(64); GetClassName(h, c, 64);
            if (GetDlgCtrlID(h) == 1148 && c.ToString() == "Edit") { found = h; return false; }
            return true;
        }, IntPtr.Zero);
        return found;
    }
    public static bool FillDialog(IntPtr dlg, string path) {
        IntPtr edit = FindEdit(dlg);
        if (edit == IntPtr.Zero) return false;
        SendMessage(edit, 0x000C, IntPtr.Zero, IntPtr.Zero);
        foreach (char ch in path) SendMessage(edit, 0x0102, (IntPtr)ch, IntPtr.Zero);
        IntPtr btn = GetDlgItem(dlg, 1);
        if (btn == IntPtr.Zero) return false;
        SendMessage(btn, 0x00F5, IntPtr.Zero, IntPtr.Zero);
        return true;
    }
}
"@
$p = Get-Process Moss.Native -ErrorAction Stop | Select-Object -First 1
$h = [IntPtr]::Zero
$deadline = (Get-Date).AddSeconds(5)
while ((Get-Date) -lt $deadline) {
    $h = [FillOp]::FindDialog([uint32]$p.Id)
    if ($h -ne [IntPtr]::Zero) { break }
    Start-Sleep -Milliseconds 300
}
if ($h -eq [IntPtr]::Zero) { throw 'No file dialog open' }
$filled = $false
$deadline2 = (Get-Date).AddSeconds(8)
while ((Get-Date) -lt $deadline2) {
    Start-Sleep -Milliseconds 400
    if ([FillOp]::FillDialog($h, $Path)) { $filled = $true; break }
}
Write-Output "filled=$filled dialog=$h"
Start-Sleep -Seconds 6
$root = [System.Windows.Automation.AutomationElement]::FromHandle($p.MainWindowHandle)
$all = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
foreach ($el in $all) {
    if ($el.Current.ControlType.ProgrammaticName -match 'Text' -and $el.Current.Name -match 'Loaded|Upload|engine|Open|failed|ready|Starting|Recognize|page') {
        Write-Output ("TEXT: " + $el.Current.Name)
    }
}
$dlg2 = [FillOp]::FindDialog([uint32]$p.Id)
Write-Output "dialog_after=$dlg2"
