$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root 'native-wpf\Moss.Native\bin\Release\net8.0-windows\win-x64\Moss.Native.exe'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class DlgTest {
    public delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr parent, EnumProc cb, IntPtr lParam);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr hWnd, StringBuilder sb, int max);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, StringBuilder sb, int max);
    [DllImport("user32.dll")] public static extern int GetDlgCtrlID(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern IntPtr GetDlgItem(IntPtr hDlg, int nIDDlgItem);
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
    public static IntPtr FindChild(IntPtr dlg, string cls, int id) {
        IntPtr found = IntPtr.Zero;
        EnumChildWindows(dlg, (h, l) => {
            var c = new StringBuilder(64); GetClassName(h, c, 64);
            if (c.ToString() == cls && GetDlgCtrlID(h) == id) { found = h; return false; }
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
$h = [DlgTest]::FindDialog([uint32]$proc.Id)
Write-Output "dlg=$h"
$editH = [DlgTest]::FindChild($h, 'Edit', 1148)
$openH = [DlgTest]::FindChild($h, 'Button', 1)
$cancelH = [DlgTest]::FindChild($h, 'Button', 2)
Write-Output "edit=$editH open=$openH cancel=$cancelH"
$editEl = [System.Windows.Automation.AutomationElement]::FromHandle($editH)
Write-Output "edit type: $($editEl.Current.ControlType.ProgrammaticName) patterns: $(($editEl.GetSupportedPatterns() | ForEach-Object { $_.ProgrammaticName }) -join ',')"
try {
    $editEl.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).SetValue((Join-Path $root 'data\corpus\ar-scan.pdf'))
    Write-Output 'value set'
} catch { Write-Output "setvalue err: $($_.Exception.Message)" }
Start-Sleep -Seconds 1
$openEl = [System.Windows.Automation.AutomationElement]::FromHandle($openH)
Write-Output "open type: $($openEl.Current.ControlType.ProgrammaticName) patterns: $(($openEl.GetSupportedPatterns() | ForEach-Object { $_.ProgrammaticName }) -join ',')"
try {
    $openEl.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
    Write-Output 'invoked open'
} catch { Write-Output "invoke err: $($_.Exception.Message)" }
Start-Sleep -Seconds 4
$h2 = [DlgTest]::FindDialog([uint32]$proc.Id)
Write-Output "dlg after=$h2"
$proc.Refresh()
Write-Output "title=$($proc.MainWindowTitle)"
if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force }
