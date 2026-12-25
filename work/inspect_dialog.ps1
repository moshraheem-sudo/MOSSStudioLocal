$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class DlgInspect {
    public delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr parent, EnumProc cb, IntPtr lParam);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr hWnd, StringBuilder sb, int max);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, StringBuilder sb, int max);
    [DllImport("user32.dll")] public static extern int GetDlgCtrlID(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam);
    public static string Describe(uint target) {
        var sb = new StringBuilder();
        EnumWindows((h, l) => {
            uint pid; GetWindowThreadProcessId(h, out pid);
            if (pid == target && IsWindowVisible(h)) {
                var c = new StringBuilder(64); GetClassName(h, c, 64);
                var t = new StringBuilder(256); GetWindowText(h, t, 256);
                sb.AppendLine("TOP " + h + " class=" + c + " text=" + t + " id=" + GetDlgCtrlID(h));
                EnumChildWindows(h, (ch, cl) => {
                    var cc = new StringBuilder(64); GetClassName(ch, cc, 64);
                    var ct = new StringBuilder(256); GetWindowText(ch, ct, 256);
                    sb.AppendLine("  CHILD " + ch + " class=" + cc + " id=" + GetDlgCtrlID(ch) + " text=" + ct);
                    return true;
                }, IntPtr.Zero);
            }
            return true;
        }, IntPtr.Zero);
        return sb.ToString();
    }
}
"@
$p = Get-Process Moss.Native | Select-Object -First 1
Write-Output ([DlgInspect]::Describe([uint32]$p.Id))
$root = [System.Windows.Automation.AutomationElement]::FromHandle($p.MainWindowHandle)
$all = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
foreach ($el in $all) {
    if ($el.Current.ControlType.ProgrammaticName -match 'Edit|ComboBox' -and $el.Current.Name) { Write-Output ("UIA " + $el.Current.ControlType.ProgrammaticName + " name='" + $el.Current.Name + "' value='" + $el.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value + "'") }
}
