param([string]$Path, [string]$ShotName = 'workspace-import-manual.png')
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms
Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class WsManual {
    public delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hWnd, IntPtr hdcBlt, uint nFlags);
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr parent, EnumProc cb, IntPtr lParam);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr hWnd, StringBuilder sb, int max);
    [DllImport("user32.dll")] public static extern int GetDlgCtrlID(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern IntPtr GetDlgItem(IntPtr hDlg, int nIDDlgItem);
    [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int X, int Y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint dwFlags, uint dx, uint dy, uint dwData, UIntPtr dwExtraInfo);
    [DllImport("user32.dll")] public static extern void keybd_event(byte bVk, byte bScan, uint dwFlags, UIntPtr dwExtraInfo);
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
    public static void KeyCombo(byte modifier, byte key) {
        keybd_event(modifier, 0, 0, UIntPtr.Zero);
        System.Threading.Thread.Sleep(60);
        keybd_event(key, 0, 0, UIntPtr.Zero);
        System.Threading.Thread.Sleep(60);
        keybd_event(key, 0, 2, UIntPtr.Zero);
        keybd_event(modifier, 0, 2, UIntPtr.Zero);
        System.Threading.Thread.Sleep(120);
    }
    public static bool SelectFile(IntPtr dlg) {
        IntPtr edit = FindEdit(dlg);
        if (edit == IntPtr.Zero) return false;
        SetForegroundWindow(dlg);
        System.Threading.Thread.Sleep(300);
        RECT r; GetWindowRect(edit, out r);
        SetCursorPos((r.Left + r.Right) / 2, (r.Top + r.Bottom) / 2);
        System.Threading.Thread.Sleep(200);
        mouse_event(2, 0, 0, 0, UIntPtr.Zero);
        mouse_event(4, 0, 0, 0, UIntPtr.Zero);
        System.Threading.Thread.Sleep(250);
        KeyCombo(0x11, 0x41);
        KeyCombo(0x11, 0x56);
        System.Threading.Thread.Sleep(600);
        return true;
    }
    public static bool ClickOpen(IntPtr dlg) {
        IntPtr btn = GetDlgItem(dlg, 1);
        if (btn == IntPtr.Zero) return false;
        SendMessage(btn, 0x00F5, IntPtr.Zero, IntPtr.Zero);
        return true;
    }
}
"@
[void][WsManual]::SetProcessDPIAware()
[System.Windows.Forms.Clipboard]::SetText($Path)
$p = Get-Process Moss.Native -ErrorAction Stop | Select-Object -First 1
$hwnd = $p.MainWindowHandle
$root = [System.Windows.Automation.AutomationElement]::FromHandle($hwnd)
function FindBtn($name) {
    $cond = New-Object System.Windows.Automation.AndCondition(
        (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, $name)),
        (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)))
    return $root.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $cond)
}
$btn = FindBtn 'Open PDF or Image in PaddleOCR-VL'
if ($null -eq $btn) { throw 'Workspace Open button not found' }
$btn.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
$h = [IntPtr]::Zero
$deadline = (Get-Date).AddSeconds(10)
while ((Get-Date) -lt $deadline) {
    $h = [WsManual]::FindDialog([uint32]$p.Id)
    if ($h -ne [IntPtr]::Zero) { break }
    Start-Sleep -Milliseconds 300
}
Write-Output "dialog=$h"
if ($h -eq [IntPtr]::Zero) { throw 'Open dialog did not appear' }
$selected = [WsManual]::SelectFile($h)
Write-Output "selected=$selected"
Start-Sleep -Milliseconds 500
Write-Output ("open_click=" + [WsManual]::ClickOpen($h))
Start-Sleep -Seconds 8
Write-Output ('dialog_after=' + [WsManual]::FindDialog([uint32]$p.Id))
$all = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
$texts = @()
foreach ($el in $all) { if ($el.Current.ControlType.ProgrammaticName -match 'Text' -and $el.Current.Name) { $texts += $el.Current.Name } }
Write-Output ('status_tail=' + (($texts | Select-Object -Last 8) -join ' || '))
$r = New-Object WsManual+RECT
[void][WsManual]::GetWindowRect($hwnd, [ref]$r)
$bmp = New-Object System.Drawing.Bitmap ([Math]::Max(1, $r.Right - $r.Left)), ([Math]::Max(1, $r.Bottom - $r.Top))
$g = [System.Drawing.Graphics]::FromImage($bmp); $hdc = $g.GetHdc()
[void][WsManual]::PrintWindow($hwnd, $hdc, 2); $g.ReleaseHdc($hdc); $g.Dispose()
$out = Join-Path $PSScriptRoot ('ui-shots\' + $ShotName)
$bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
Write-Output "shot=$out"
