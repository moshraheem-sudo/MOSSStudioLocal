$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$zip = Join-Path $root 'distribution\MOSS-OCR-Studio-1.0.0-Portable.zip'
$out = Join-Path $PSScriptRoot 'ui-shots'
New-Item -ItemType Directory -Force -Path $out | Out-Null
$tempRoot = Join-Path $env:TEMP ('moss-portable-' + [Guid]::NewGuid().ToString('N').Substring(0, 8))
$report = [ordered]@{ zip = $zip; sha256 = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant(); zipBytes = (Get-Item -LiteralPath $zip).Length; testRoot = $tempRoot; errors = @(); notes = @() }
$proc = $null
try {
    New-Item -ItemType Directory -Force -Path $tempRoot | Out-Null
    Write-Output "Extracting $zip ..."
    & 'C:\Program Files\7-Zip\7z.exe' x $zip "-o$tempRoot" -y | Out-Null
    $app = Join-Path $tempRoot 'MOSS-OCR-Studio-1.0.0-Portable'
    $exe = Join-Path $app 'Moss.Native.exe'
    $report.appDir = $app
    $report.exeExists = Test-Path -LiteralPath $exe
    $report.dataResolves = Test-Path -LiteralPath (Join-Path $app 'data\models\ocria-nano\manifest.json')

    Add-Type -AssemblyName UIAutomationClient
    Add-Type -AssemblyName UIAutomationTypes
    Add-Type -AssemblyName System.Drawing
    Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class PV {
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hWnd, IntPtr hdcBlt, uint nFlags);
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
    function Capture([IntPtr]$hwnd, [string]$name) {
        $r = New-Object PV+RECT
        [void][PV]::GetWindowRect($hwnd, [ref]$r)
        $bmp = New-Object System.Drawing.Bitmap ([Math]::Max(1, $r.Right - $r.Left)), ([Math]::Max(1, $r.Bottom - $r.Top))
        $g = [System.Drawing.Graphics]::FromImage($bmp); $hdc = $g.GetHdc()
        [void][PV]::PrintWindow($hwnd, $hdc, 2); $g.ReleaseHdc($hdc); $g.Dispose()
        $p = Join-Path $out ($name + '.png'); $bmp.Save($p, [System.Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
        return $p
    }
    function FindEl($rootEl, [string]$name, $type) {
        $cond = New-Object System.Windows.Automation.AndCondition(
            (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, $name)),
            (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, $type)))
        return $rootEl.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $cond)
    }
    function FindContains($rootEl, [string]$text, $type) {
        $cond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, $type)
        $all = $rootEl.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)
        foreach ($el in $all) { if ($el.Current.Name -like "*$text*") { return $el } }
        return $null
    }

    $proc = Start-Process -FilePath $exe -WorkingDirectory $tempRoot -PassThru
    $deadline = (Get-Date).AddSeconds(40)
    while ((Get-Date) -lt $deadline) {
        $proc.Refresh()
        if ($proc.HasExited) { throw "Portable app exited early: $($proc.ExitCode)" }
        if ($proc.MainWindowHandle -ne [IntPtr]::Zero) { break }
        Start-Sleep -Milliseconds 500
    }
    $hwnd = $proc.MainWindowHandle
    if ($hwnd -eq [IntPtr]::Zero) { throw 'Portable main window not found' }
    $report.windowTitle = $proc.MainWindowTitle
    Start-Sleep -Seconds 9
    $rootEl = [System.Windows.Automation.AutomationElement]::FromHandle($hwnd)
    $status = FindContains $rootEl 'Model integrity' ([System.Windows.Automation.ControlType]::Text)
    if ($null -ne $status) { $report.notes += "main-status: $($status.Current.Name)" }
    $report.stepMain = Capture $hwnd '19-portable-extracted-main'

    $openBtn = FindEl $rootEl 'Open File' ([System.Windows.Automation.ControlType]::Button)
    $openBtn.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
    $h = [IntPtr]::Zero
    $deadline2 = (Get-Date).AddSeconds(15)
    while ((Get-Date) -lt $deadline2) {
        $h = [PV]::FindDialog([uint32]$proc.Id)
        if ($h -ne [IntPtr]::Zero) { break }
        Start-Sleep -Milliseconds 400
    }
    if ($h -eq [IntPtr]::Zero) { throw 'Open dialog not found in portable app' }
    $filled = $false
    $deadline3 = (Get-Date).AddSeconds(12)
    while ((Get-Date) -lt $deadline3) {
        Start-Sleep -Milliseconds 500
        if ([PV]::FillDialog($h, (Join-Path $app 'data\corpus\ar-scan.pdf'))) { $filled = $true; break }
    }
    if (-not $filled) { throw 'Could not fill portable Open dialog' }
    Start-Sleep -Seconds 7
    $extractBtn = FindEl $rootEl 'Extract Text' ([System.Windows.Automation.ControlType]::Button)
    $extractBtn.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
    $done = $null
    $deadline4 = (Get-Date).AddSeconds(90)
    while ((Get-Date) -lt $deadline4) {
        $el = FindContains $rootEl 'Extraction complete' ([System.Windows.Automation.ControlType]::Text)
        if ($null -ne $el) { $done = $el.Current.Name; break }
        Start-Sleep -Milliseconds 1000
    }
    $report.notes += "portable-ocr: $done"
    $report.stepOcr = Capture $hwnd '20-portable-extracted-ocr'
    $report.ocrWorked = $null -ne $done
} catch {
    $report.errors += $_.Exception.Message
} finally {
    if ($proc -and -not $proc.HasExited) { try { Stop-Process -Id $proc.Id -Force } catch {}; Start-Sleep -Milliseconds 500 }
    # Relocated ocrgraft runtime from the extracted ZIP
    try {
        $rpy = Join-Path $tempRoot 'MOSS-OCR-Studio-1.0.0-Portable\data\runtimes\ocrgraft-py312\python.exe'
        $rppy = Join-Path $tempRoot 'MOSS-OCR-Studio-1.0.0-Portable\data\runtimes\paddle-vl-py312\python.exe'
        $report.extractedOcrgraftImport = (& $rpy -c "import ocrgraft, sys; print(sys.prefix)" 2>&1 | Out-String).Trim()
        $report.extractedPaddleImport = (& $rppy -c "import paddleocr, fastapi, uvicorn, sys; print(sys.prefix)" 2>&1 | Out-String).Trim()
    } catch { $report.errors += "runtime-check: $($_.Exception.Message)" }
    try { if (Test-Path -LiteralPath $tempRoot) { Remove-Item -LiteralPath $tempRoot -Recurse -Force } } catch { $report.errors += "cleanup: $($_.Exception.Message)" }
    $report | ConvertTo-Json -Depth 6 | Set-Content -Path (Join-Path $PSScriptRoot 'portable-verify.json') -Encoding UTF8
    $report | ConvertTo-Json -Depth 6
}
