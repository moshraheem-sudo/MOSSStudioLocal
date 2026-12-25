$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'paddle_ui_common.ps1')
$rootDir = Split-Path $PSScriptRoot -Parent
$fixtures = Join-Path $rootDir 'work\pdf-fixtures'
$jpg = (Get-ChildItem $fixtures -Filter 'ocr-sample.jpg' | Select-Object -First 1).FullName

function Get-PaddleProcs {
    $appPid = (Get-AppProcess).Id
    $all = Get-CimInstance Win32_Process | Where-Object {
        $_.Name -in @('llama-server.exe','python.exe','moss-ocr-studio.exe')
    }
    $rows = @()
    foreach ($pr in $all) {
        if ($pr.Name -eq 'python.exe' -and $pr.ExecutablePath -notlike '*MOSS OCR Studio*') { continue }
        $rows += ("{0}({1}) parent={2} WS={3:N0}MB" -f $pr.Name, $pr.ProcessId, $pr.ParentProcessId, ($pr.WorkingSetSize/1MB))
    }
    return ($rows -join '; ')
}
function Get-Snap([string]$label) {
    $os = Get-CimInstance Win32_OperatingSystem
    $app = Get-Process Moss.Native -ErrorAction SilentlyContinue | Sort-Object StartTime -Descending | Select-Object -First 1
    Write-Output ("SNAP {0} appWS={1:N1}MB appPriv={2:N1}MB freeRAM={3:F2}GB freeCommit={4:F2}GB procs=[{5}]" -f $label, (($app.WorkingSet64)/1MB), (($app.PrivateMemorySize64)/1MB), ($os.FreePhysicalMemory/1MB), ($os.FreeVirtualMemory/1MB), (Get-PaddleProcs))
}

Get-Snap 'before_workspace'
Invoke-UiButton 'Open PaddleOCR-VL Workspace'
Start-Sleep -Milliseconds 1200
Write-Output ("empty_state_title=" + (Wait-UiText 'Open, drop, or paste a document' 10))
$engineTexts = (Get-UiTextNames) | Where-Object { $_ -match '^Engine:' }
Write-Output ("engine_before_doc=" + ($engineTexts -join ' / '))
Start-Sleep -Seconds 2
Get-Snap 'workspace_open_idle'
Invoke-UiButton 'Open PDF or Image Empty State'
Complete-FileDialog $jpg
if (-not (Wait-UiText 'Document: ocr-sample\.jpg' 25)) { throw 'doc missing' }
if (-not (Wait-UiText 'Preview ready\. Click Recognize' 25)) { throw 'preview-ready status missing' }
$recog = Find-UiButton 'Run PaddleOCR-VL recognition' (Get-AppRoot)
Write-Output ("recognize_enabled_immediately=" + ($null -ne $recog -and $recog.Current.IsEnabled))
Start-Sleep -Seconds 3
Write-Output ("still_lazy_procs=[" + (Get-PaddleProcs) + "]")
$engineTexts2 = (Get-UiTextNames) | Where-Object { $_ -match '^Engine:' }
Write-Output ("engine_after_preview=" + ($engineTexts2 -join ' / '))
Write-StatusTexts
Get-Snap 'document_preview_lazy'
Write-Output ("preview_shot=" + (Save-AppShot 'adaptive-lazy-preview.png'))
