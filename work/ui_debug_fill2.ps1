$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root 'native-wpf\Moss.Native\bin\Release\net8.0-windows\win-x64\Moss.Native.exe'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class DlgTest2 {
    public delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr parent, EnumProc cb, IntPtr lParam);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr hWnd, StringBuilder sb, int max);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, StringBuilder sb, int max);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern bool SetWindowText(IntPtr hWnd, string text);
    [DllImport("user32.dll")] public static extern int GetDlgCtrlID(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam);
    [DllImport("user32.dll")] public static extern IntPtr GetParent(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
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
$h = [DlgTest2]::FindDialog([uint32]$proc.Id)
$editH = [DlgTest2]::FindChild($h, 'Edit', 1148)
$openH = [DlgTest2]::FindChild($h, 'Button', 1)
Write-Output "dlg=$h edit=$editH open=$openH"
$path = Join-Path $root 'data\corpus\ar-scan.pdf'
[void][DlgTest2]::SetForegroundWindow($h)
[void][DlgTest2]::SendMessage($editH, 0x000C, [IntPtr]::Zero, [IntPtr]::Zero)
foreach ($ch in $path.ToCharArray()) { [void][DlgTest2]::SendMessage($editH, 0x0102, [IntPtr][int]$ch, [IntPtr]::Zero) }
$ok = $true
$sb = New-Object System.Text.StringBuilder 512
[void][DlgTest2]::GetWindowText($editH, $sb, 512)
Write-Output "SetWindowText=$ok text='$($sb.ToString())'"
$parent = [DlgTest2]::GetParent($editH)
$grand = [DlgTest2]::GetParent($parent)
Write-Output "parent=$parent grand=$grand"
[void][DlgTest2]::SendMessage($parent, 0x0111, [IntPtr]((0x0300 -shl 16) -bor 1148), $editH)
Start-Sleep -Milliseconds 500
[void][DlgTest2]::SendMessage($h, 0x0111, [IntPtr]1, $openH)
[void][DlgTest2]::SendMessage($openH, 0x00F5, [IntPtr]::Zero, [IntPtr]::Zero)
Start-Sleep -Seconds 5
$h2 = [DlgTest2]::FindDialog([uint32]$proc.Id)
Write-Output "dlg after=$h2"
$shots = Join-Path $PSScriptRoot 'ui-debug-after-fill.png'
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class Cap3 {
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hWnd, IntPtr hdcBlt, uint nFlags);
}
"@
$r = New-Object Cap3+RECT
[void][Cap3]::GetWindowRect($proc.MainWindowHandle, [ref]$r)
$bmp = New-Object System.Drawing.Bitmap ([Math]::Max(1, $r.Right - $r.Left)), ([Math]::Max(1, $r.Bottom - $r.Top))
$g = [System.Drawing.Graphics]::FromImage($bmp); $hdc = $g.GetHdc()
[void][Cap3]::PrintWindow($proc.MainWindowHandle, $hdc, 2); $g.ReleaseHdc($hdc); $g.Dispose()
$bmp.Save($shots, [System.Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
Write-Output "shot=$shots"
if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force }
