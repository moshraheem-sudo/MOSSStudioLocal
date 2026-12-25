Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms
if (-not ('PaddleUiBridge' -as [type])) {
Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class PaddleUiBridge {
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
    [DllImport("user32.dll", CharSet=CharSet.Unicode, EntryPoint="SendMessageW")] public static extern IntPtr SendMessageText(IntPtr hWnd, uint msg, IntPtr wParam, string lParam);
    [DllImport("user32.dll", EntryPoint="SendMessageW")] public static extern IntPtr SendMessage(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr SendMessageChar(IntPtr hWnd, uint msg, IntPtr wParam, char lParam);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int X, int Y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint dwFlags, uint dx, uint dy, uint dwData, UIntPtr dwExtraInfo);
    [DllImport("user32.dll")] public static extern void keybd_event(byte bVk, byte bScan, uint dwFlags, UIntPtr dwExtraInfo);
    public static void KeyCombo(byte modifier, byte key) {
        keybd_event(modifier, 0, 0, UIntPtr.Zero);
        System.Threading.Thread.Sleep(50);
        keybd_event(key, 0, 0, UIntPtr.Zero);
        System.Threading.Thread.Sleep(50);
        keybd_event(key, 0, 2, UIntPtr.Zero);
        keybd_event(modifier, 0, 2, UIntPtr.Zero);
        System.Threading.Thread.Sleep(100);
    }
    public static bool FocusAndPasteIntoEdit(IntPtr dlg) {
        IntPtr edit = FindEdit(dlg);
        if (edit == IntPtr.Zero) return false;
        SetForegroundWindow(dlg);
        System.Threading.Thread.Sleep(150);
        RECT r; if (!GetWindowRect(edit, out r)) return false;
        SetCursorPos((r.Left + r.Right) / 2, (r.Top + r.Bottom) / 2);
        System.Threading.Thread.Sleep(150);
        mouse_event(0x0002, 0, 0, 0, UIntPtr.Zero);
        mouse_event(0x0004, 0, 0, 0, UIntPtr.Zero);
        System.Threading.Thread.Sleep(200);
        KeyCombo(0x11, 0x41);
        KeyCombo(0x11, 0x56);
        System.Threading.Thread.Sleep(400);
        return true;
    }
    public static bool SaveEditText(IntPtr dlg, string path) {
        IntPtr edit = FindEdit(dlg);
        if (edit == IntPtr.Zero) return false;
        SendMessage(edit, 0x000C, IntPtr.Zero, IntPtr.Zero);
        SendMessageText(edit, 0x000C, IntPtr.Zero, path);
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
    public static IntPtr FindEdit(IntPtr dlg) {
        IntPtr found = IntPtr.Zero;
        EnumChildWindows(dlg, (h, l) => {
            var c = new StringBuilder(64); GetClassName(h, c, 64);
            int id = GetDlgCtrlID(h);
            if ((id == 1148 || id == 1001) && c.ToString() == "Edit") { found = h; return false; }
            return true;
        }, IntPtr.Zero);
        return found;
    }
    public static bool FillDialog(IntPtr dlg, string path) {
        IntPtr edit = FindEdit(dlg);
        if (edit == IntPtr.Zero) return false;
        SendMessage(edit, 0x000C, IntPtr.Zero, IntPtr.Zero);
        SendMessageText(edit, 0x000C, IntPtr.Zero, path);
        IntPtr btn = GetDlgItem(dlg, 1);
        if (btn == IntPtr.Zero) return false;
        SendMessage(btn, 0x00F5, IntPtr.Zero, IntPtr.Zero);
        return true;
    }
    public static bool ClickDialogButton(IntPtr dlg, int id) {
        IntPtr btn = GetDlgItem(dlg, id);
        if (btn == IntPtr.Zero) return false;
        SendMessage(btn, 0x00F5, IntPtr.Zero, IntPtr.Zero);
        return true;
    }
}
"@
}
[void][PaddleUiBridge]::SetProcessDPIAware()

function Get-AppProcess {
    $p = Get-Process Moss.Native -ErrorAction Stop | Sort-Object StartTime -Descending | Select-Object -First 1
    return $p
}
function Get-AppRoot {
    $p = Get-AppProcess
    return [System.Windows.Automation.AutomationElement]::FromHandle($p.MainWindowHandle)
}
function Find-UiButton([string]$name, $root = $null) {
    if ($null -eq $root) { $root = Get-AppRoot }
    $cond = New-Object System.Windows.Automation.AndCondition(
        (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, $name)),
        (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)))
    return $root.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $cond)
}
function Invoke-UiButton([string]$name, $root = $null) {
    $btn = Find-UiButton $name $root
    if ($null -eq $btn) { throw "Button not found: $name" }
    $btn.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
}
function Get-UiTextNames {
    $root = Get-AppRoot
    $all = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
    $names = @()
    foreach ($el in $all) {
        if ($el.Current.ControlType.ProgrammaticName -match 'Text' -and $el.Current.Name) { $names += $el.Current.Name }
    }
    return $names
}
function Get-AllUiNames {
    $root = Get-AppRoot
    $all = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
    $names = @()
    foreach ($el in $all) {
        if ($el.Current.Name) { $names += ($el.Current.ControlType.ProgrammaticName + '|' + $el.Current.Name + '|' + $el.Current.IsEnabled) }
    }
    return $names
}
function Save-AppShot([string]$fileName) {
    $p = Get-AppProcess
    $hwnd = $p.MainWindowHandle
    $r = New-Object PaddleUiBridge+RECT
    [void][PaddleUiBridge]::GetWindowRect($hwnd, [ref]$r)
    $bmp = New-Object System.Drawing.Bitmap ([Math]::Max(1, $r.Right - $r.Left)), ([Math]::Max(1, $r.Bottom - $r.Top))
    $g = [System.Drawing.Graphics]::FromImage($bmp); $hdc = $g.GetHdc()
    [void][PaddleUiBridge]::PrintWindow($hwnd, $hdc, 2); $g.ReleaseHdc($hdc); $g.Dispose()
    $out = Join-Path $PSScriptRoot ('ui-shots\' + $fileName)
    $bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
    return $out
}
function Wait-ForFileDialog([uint32]$procId, [int]$timeoutSeconds = 12) {
    $deadline = (Get-Date).AddSeconds($timeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        $h = [PaddleUiBridge]::FindDialog($procId)
        if ($h -ne [IntPtr]::Zero) { return $h }
        Start-Sleep -Milliseconds 200
    }
    return [IntPtr]::Zero
}
function Complete-FileDialog([string]$path, [int]$timeoutSeconds = 12) {
    $p = Get-AppProcess
    $h = Wait-ForFileDialog ([uint32]$p.Id) $timeoutSeconds
    if ($h -eq [IntPtr]::Zero) { throw 'File dialog did not appear' }
    $deadline = (Get-Date).AddSeconds(10)
    $ok = $false
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Milliseconds 350
        if ([PaddleUiBridge]::FillDialog($h, $path)) { $ok = $true; break }
    }
    if (-not $ok) { throw 'Could not fill file dialog' }
    Start-Sleep -Milliseconds 600
    $remaining = [PaddleUiBridge]::FindDialog([uint32]$p.Id)
    if ($remaining -ne [IntPtr]::Zero) {
        throw "File dialog still open after fill: $remaining"
    }
}
function Complete-SaveDialogTyped([string]$path, [int]$timeoutSeconds = 12) {
    $p = Get-AppProcess
    $h = Wait-ForFileDialog ([uint32]$p.Id) $timeoutSeconds
    if ($h -eq [IntPtr]::Zero) { throw 'Save dialog did not appear' }
    [System.Windows.Forms.Clipboard]::SetText($path)
    Start-Sleep -Milliseconds 400
    $focused = $false
    $deadline = (Get-Date).AddSeconds(10)
    while ((Get-Date) -lt $deadline) {
        if ([PaddleUiBridge]::FocusAndPasteIntoEdit($h)) { $focused = $true; break }
        Start-Sleep -Milliseconds 350
    }
    if (-not $focused) { throw 'Could not focus save dialog edit' }
    Start-Sleep -Milliseconds 400
    [void][PaddleUiBridge]::ClickDialogButton($h, 1)
    Start-Sleep -Milliseconds 800
    $remaining = [PaddleUiBridge]::FindDialog([uint32]$p.Id)
    if ($remaining -ne [IntPtr]::Zero) {
        # Possibly an overwrite confirmation dialog appeared; press Yes (ID 6) if present.
        [void][PaddleUiBridge]::ClickDialogButton($remaining, 6)
        Start-Sleep -Milliseconds 600
    }
}
function Wait-UiText([string]$pattern, [int]$timeoutSeconds = 20) {
    $deadline = (Get-Date).AddSeconds($timeoutSeconds)
    $last = ''
    while ((Get-Date) -lt $deadline) {
        $texts = Get-UiTextNames
        $joined = ($texts -join ' || ')
        $last = $joined
        if ($joined -match $pattern) { return $true }
        Start-Sleep -Milliseconds 400
    }
    Write-Output ("WAIT_TIMEOUT pattern=" + $pattern)
    Write-Output ("LAST_TEXTS_TAIL=" + (($last -split ' \|\| ') | Select-Object -Last 12 | Out-String))
    return $false
}
function Write-StatusTexts {
    $texts = Get-UiTextNames
    Write-Output '--- status-ish texts ---'
    foreach ($t in $texts) {
        if ($t -match '^(Workspace:|Engine:|Document:|Progress:|Loaded|Open|Starting|Engine |Recognition|Running|Document Parsing|Plain OCR|Spotting|Formula|Table|Chart|Result|Page |No document|There|Copy|Export|Paste|Preview|The |Could not|Finish|File not)') {
            Write-Output ("  " + $t)
        }
    }
}
