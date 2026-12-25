param(
    [Parameter(Mandatory=$true)][string]$Path,
    [int]$TargetX = 600,
    [int]$TargetY = 500,
    [int]$MoveDelayMs = 1200,
    [int]$LifetimeSeconds = 20
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class DragSrcNative {
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int X, int Y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint dwFlags, uint dx, uint dy, uint dwData, UIntPtr dwExtraInfo);
    [DllImport("user32.dll")] public static extern bool GetCursorPos(out POINT p);
    [DllImport("user32.dll")] public static extern IntPtr WindowFromPoint(POINT p);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr hWnd, System.Text.StringBuilder sb, int max);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, System.Text.StringBuilder sb, int max);
    [StructLayout(LayoutKind.Sequential)] public struct POINT { public int X; public int Y; }
}
"@
[void][DragSrcNative]::SetProcessDPIAware()
$trace = Join-Path $PSScriptRoot 'drag_source_trace.txt'
if (Test-Path $trace) { Remove-Item $trace -Force }
function Log([string]$text) { [System.IO.File]::AppendAllText($trace, ("[{0:HH:mm:ss.fff}] {1}`n" -f (Get-Date), $text)) }
Log "helper_start path=$Path target=$TargetX,$TargetY delay=$MoveDelayMs"
$form = New-Object System.Windows.Forms.Form
$form.Text = 'Paddle drag source'
$form.StartPosition = [System.Windows.Forms.FormStartPosition]::Manual
$form.Location = New-Object System.Drawing.Point(10, 10)
$form.Size = New-Object System.Drawing.Size(210, 90)
$form.TopMost = $true
$form.ShowInTaskbar = $false
$label = New-Object System.Windows.Forms.Label
$label.Text = 'Drag document here'
$label.Dock = [System.Windows.Forms.DockStyle]::Fill
$label.TextAlign = [System.Drawing.ContentAlignment]::MiddleCenter
$label.BackColor = [System.Drawing.Color]::FromArgb(255, 210, 230, 255)
$form.Controls.Add($label)

$script:dragged = $false
$script:startX = 0; $script:startY = 0
$script:targetX = $TargetX; $script:targetY = $TargetY
$script:step = 0; $script:phase = 0; $script:moves = 25

$autoStart = New-Object System.Windows.Forms.Timer
$autoStart.Interval = $MoveDelayMs
$autoStart.Add_Tick({
    $autoStart.Stop()
    [void][DragSrcNative]::SetForegroundWindow($form.Handle)
    $b = $form.Bounds
    $pt = New-Object DragSrcNative+POINT
    $pt.X = $b.Left + ($b.Width / 2); $pt.Y = $b.Top + ($b.Height / 2)
    $hit = [DragSrcNative]::WindowFromPoint($pt)
    $hc = New-Object System.Text.StringBuilder 128; [void][DragSrcNative]::GetClassName($hit, $hc, 128)
    $ht = New-Object System.Text.StringBuilder 128; [void][DragSrcNative]::GetWindowText($hit, $ht, 128)
    Log ("auto_start_click bounds=$($b.Left),$($b.Top),$($b.Width),$($b.Height) point=$($pt.X),$($pt.Y) formHandle=$($form.Handle) hit=$hit class=$hc title=$ht")
    [void][DragSrcNative]::SetCursorPos($pt.X, $pt.Y)
    Start-Sleep -Milliseconds 200
    $cur = New-Object DragSrcNative+POINT
    [void][DragSrcNative]::GetCursorPos([ref]$cur)
    Log ("cursor_after_set=$($cur.X),$($cur.Y)")
    [DragSrcNative]::mouse_event(0x0002, 0, 0, 0, [UIntPtr]::Zero)
})

$moveTimer = New-Object System.Windows.Forms.Timer
$moveTimer.Interval = 70
$moveTimer.Add_Tick({
    try {
        if ($script:phase -eq 0) {
            $p = New-Object DragSrcNative+POINT
            [void][DragSrcNative]::GetCursorPos([ref]$p)
            $script:startX = $p.X; $script:startY = $p.Y
            Log "moving from $($script:startX),$($script:startY) to $($script:targetX),$($script:targetY)"
            $script:phase = 1; $script:step = 1
            return
        }
        if ($script:phase -eq 1) {
            if ($script:step -le $script:moves) {
                $x = [int]($script:startX + ($script:targetX - $script:startX) * $script:step / [double]$script:moves)
                $y = [int]($script:startY + ($script:targetY - $script:startY) * $script:step / [double]$script:moves)
                [void][DragSrcNative]::SetCursorPos($x, $y)
                $script:step++
            } else {
                $script:phase = 2; $script:step = 0
            }
            return
        }
        if ($script:phase -eq 2) {
            $script:step++
            if ($script:step -ge 4) {
                Log "mouse_up"
                [DragSrcNative]::mouse_event(0x0004, 0, 0, 0, [UIntPtr]::Zero)
                $moveTimer.Stop()
                $script:phase = 3
            }
        }
    } catch {
        Log ("timer_error " + $_.Exception.Message)
    }
})

$lifetime = New-Object System.Windows.Forms.Timer
$lifetime.Interval = $LifetimeSeconds * 1000
$lifetime.Add_Tick({ $lifetime.Stop(); Log 'lifetime_timeout'; $form.Close() })

$dragged = $false
$onDown = {
    param($sender, $e)
    if ($e.Button -ne [System.Windows.Forms.MouseButtons]::Left -or $script:dragged) { return }
    $script:dragged = $true
    Log 'mouse_down_start_dodragdrop'
    try {
        $moveTimer.Start()
        $files = [string[]]@($Path)
        $data = New-Object System.Windows.Forms.DataObject
        $data.SetData([System.Windows.Forms.DataFormats]::FileDrop, $files)
        $result = $form.DoDragDrop($data, [System.Windows.Forms.DragDropEffects]::Copy)
        Log ("dodragdrop_result=" + $result)
    } catch {
        Log ("dodragdrop_error " + $_.Exception.ToString())
    } finally {
        $moveTimer.Stop()
        $lifetime.Stop()
        $form.Close()
    }
}
$form.Add_MouseDown($onDown)
$label.Add_MouseDown($onDown)
$form.Add_Shown({
    Log 'form_shown'
    $form.Activate()
    $lifetime.Start()
    $autoStart.Start()
})
[void]$form.ShowDialog()
Log 'form_closed'
