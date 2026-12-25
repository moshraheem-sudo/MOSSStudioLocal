$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root 'native-wpf\Moss.Native\bin\Release\net8.0-windows\win-x64\Moss.Native.exe'
$out = Join-Path $PSScriptRoot 'ui-shots'
New-Item -ItemType Directory -Force -Path $out | Out-Null
$settings = Join-Path $root 'data\ui-settings.json'
$backup = Join-Path $PSScriptRoot 'ui-settings.backup.json'
if (Test-Path -LiteralPath $settings) { Copy-Item -LiteralPath $settings -Destination $backup -Force }
Set-Content -LiteralPath $settings -Value '{"default_engine":1,"editor_font_size":10}' -Encoding ASCII

Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class WinCap2 {
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hWnd, IntPtr hdcBlt, uint nFlags);
    public delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr lParam);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr hWnd, StringBuilder sb, int max);
    [DllImport("user32.dll")] public static extern IntPtr GetDlgItem(IntPtr hDlg, int nIDDlgItem);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr FindWindowEx(IntPtr parent, IntPtr childAfter, string cls, string title);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern bool SetWindowText(IntPtr hWnd, string text);
    [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder sb, int max);
    [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr parent, EnumProc cb, IntPtr lParam);
    public static string WindowText(IntPtr h) { var sb = new StringBuilder(512); GetWindowText(h, sb, 512); return sb.ToString(); }
    public static string ChildTexts(IntPtr h) {
        var sb = new StringBuilder();
        EnumChildWindows(h, (c, l) => { var t = new StringBuilder(512); GetWindowText(c, t, 512); if (t.Length > 0) sb.Append(t.ToString()).Append(" | "); return true; }, IntPtr.Zero);
        return sb.ToString();
    }
    [DllImport("user32.dll")] public static extern int GetDlgCtrlID(IntPtr hWnd);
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
        if (edit == IntPtr.Zero) {
            IntPtr combo = GetDlgItem(dlg, 1148);
            if (combo != IntPtr.Zero) edit = FindWindowEx(combo, IntPtr.Zero, "Edit", null);
        }
        if (edit == IntPtr.Zero) return false;
        SendMessage(edit, 0x000C, IntPtr.Zero, IntPtr.Zero);
        foreach (char ch in path) SendMessage(edit, 0x0102, (IntPtr)ch, IntPtr.Zero);
        IntPtr btn = GetDlgItem(dlg, 1);
        if (btn == IntPtr.Zero) return false;
        SendMessage(btn, 0x00F5, IntPtr.Zero, IntPtr.Zero);
        return true;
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

function Capture-Window([IntPtr]$hwnd, [string]$name) {
    $r = New-Object WinCap2+RECT
    [void][WinCap2]::GetWindowRect($hwnd, [ref]$r)
    $w = [Math]::Max(1, $r.Right - $r.Left)
    $h = [Math]::Max(1, $r.Bottom - $r.Top)
    $bmp = New-Object System.Drawing.Bitmap $w, $h
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $hdc = $g.GetHdc()
    $ok = [WinCap2]::PrintWindow($hwnd, $hdc, 2)
    $g.ReleaseHdc($hdc); $g.Dispose()
    $path = Join-Path $out ($name + '.png')
    $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
    return [ordered]@{ file = $path; width = $w; height = $h; printWindow = $ok; bytes = (Get-Item $path).Length }
}

function Find-El([System.Windows.Automation.AutomationElement]$rootEl, [string]$name, [System.Windows.Automation.ControlType]$type) {
    $cond = New-Object System.Windows.Automation.AndCondition(
        (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, $name)),
        (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, $type)))
    return $rootEl.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $cond)
}

function Find-Contains([System.Windows.Automation.AutomationElement]$rootEl, [string]$text, [System.Windows.Automation.ControlType]$type) {
    $cond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, $type)
    $all = $rootEl.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)
    foreach ($el in $all) { if ($el.Current.Name -like "*$text*") { return $el } }
    return $null
}

function Invoke-El([System.Windows.Automation.AutomationElement]$el, [string]$label) {
    if ($null -eq $el) { throw "Element not found: $label" }
    $el.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
}

function Set-DialogPath([IntPtr]$mainHwnd, [int]$procId, [string]$path) {
    $h = [IntPtr]::Zero
    $deadline = (Get-Date).AddSeconds(15)
    while ((Get-Date) -lt $deadline) {
        $h = [WinCap2]::FindDialog([uint32]$procId)
        if ($h -ne [IntPtr]::Zero) { break }
        Start-Sleep -Milliseconds 400
    }
    if ($h -eq [IntPtr]::Zero) { throw 'File dialog not found' }
    $filled = $false
    $deadline2 = (Get-Date).AddSeconds(12)
    while ((Get-Date) -lt $deadline2) {
        Start-Sleep -Milliseconds 500
        if ([WinCap2]::FillDialog($h, $path)) { $filled = $true; break }
    }
    if (-not $filled) { throw 'File dialog controls not found' }
    Start-Sleep -Milliseconds 1200
}

function Wait-Text([System.Windows.Automation.AutomationElement]$rootEl, [string]$needle, [int]$seconds) {
    $deadline = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $deadline) {
        $el = Find-Contains $rootEl $needle ([System.Windows.Automation.ControlType]::Text)
        if ($null -ne $el) { return $el.Current.Name }
        Start-Sleep -Milliseconds 1000
    }
    return $null
}

$result = [ordered]@{ exe = $exe; steps = @(); errors = @(); notes = @() }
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
    Start-Sleep -Seconds 7
    $rootEl = [System.Windows.Automation.AutomationElement]::FromHandle($hwnd)

    Invoke-El (Find-El $rootEl 'Open File' ([System.Windows.Automation.ControlType]::Button)) 'Open File'
    Set-DialogPath $hwnd $proc.Id (Join-Path $root 'data\corpus\ar-scan.pdf')
    Start-Sleep -Seconds 6
    $result.steps += Capture-Window $hwnd '10-main-pdf-loaded'

    Invoke-El (Find-El $rootEl 'Extract Text' ([System.Windows.Automation.ControlType]::Button)) 'Extract Text'
    Start-Sleep -Seconds 20
    $result.steps += Capture-Window $hwnd '11-main-ocr-result'

    $fileMenu = Find-El $rootEl 'File' ([System.Windows.Automation.ControlType]::MenuItem)
    $fileMenu.GetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern).Expand()
    Start-Sleep -Milliseconds 500
    $spdfItem = Find-Contains $rootEl 'Export Searchable PDF' ([System.Windows.Automation.ControlType]::MenuItem)
    Invoke-El $spdfItem 'Export Searchable PDF menu item'
    Start-Sleep -Milliseconds 800
    $dlg = [WinCap2]::FindDialog([uint32]$proc.Id)
    if ($dlg -ne [IntPtr]::Zero) {
        $result.notes += "spdf-dialog: " + [WinCap2]::WindowText($dlg) + " :: " + [WinCap2]::ChildTexts($dlg)
        $result.steps += Capture-Window $dlg '12b-spdf-dialog'
    }
    Start-Sleep -Seconds 2
    $result.steps += Capture-Window $hwnd '12-searchable-pdf-workspace'
    Invoke-El (Find-El $rootEl 'Back' ([System.Windows.Automation.ControlType]::Button)) 'Back from Searchable PDF'
    Start-Sleep -Seconds 1

    Invoke-El (Find-El $rootEl 'Open PaddleOCR-VL Workspace' ([System.Windows.Automation.ControlType]::Button)) 'Open PaddleOCR-VL Workspace'
    $ready = Wait-Text $rootEl 'Local engine ready' 150
    $result.notes += "paddle-ready: $ready"
    if ($null -eq $ready) {
        $status = Find-Contains $rootEl 'Engine' ([System.Windows.Automation.ControlType]::Text)
        if ($null -ne $status) { $result.notes += "paddle-status: $($status.Current.Name)" }
    }
    Start-Sleep -Seconds 1
    $result.steps += Capture-Window $hwnd '13-paddle-vl-ready'
    if ($null -ne $ready) {
        Invoke-El (Find-El $rootEl 'Open PDF or Image in PaddleOCR-VL' ([System.Windows.Automation.ControlType]::Button)) 'Open in PaddleOCR-VL'
        Set-DialogPath $hwnd $proc.Id (Join-Path $root 'work\pdf-fixtures\english-offline.png')
        Start-Sleep -Seconds 6
        $result.steps += Capture-Window $hwnd '14-paddle-vl-image-loaded'
        Invoke-El (Find-El $rootEl 'Run PaddleOCR-VL recognition' ([System.Windows.Automation.ControlType]::Button)) 'Recognize'
        $done = Wait-Text $rootEl 'finished in' 180
        if ($null -eq $done) { $done = Wait-Text $rootEl 'failed' 5 }
        $result.notes += "paddle-recognize: $done"
        Start-Sleep -Seconds 2
        $result.steps += Capture-Window $hwnd '15-paddle-vl-result'
    }
    Invoke-El (Find-El $rootEl 'Back' ([System.Windows.Automation.ControlType]::Button)) 'Back from Paddle'
    Start-Sleep -Seconds 1
    $result.steps += Capture-Window $hwnd '16-main-after-paddle-back'
} catch {
    $result.errors += $_.Exception.Message
} finally {
    if ($proc -and -not $proc.HasExited) { try { Stop-Process -Id $proc.Id -Force } catch {} ; Start-Sleep -Milliseconds 500 }
    if (Test-Path -LiteralPath $backup) { Copy-Item -LiteralPath $backup -Destination $settings -Force }
    $result | ConvertTo-Json -Depth 6 | Set-Content -Path (Join-Path $PSScriptRoot 'ui-capture-doc.json') -Encoding UTF8
    $result | ConvertTo-Json -Depth 6
}
