$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'paddle_ui_common.ps1')
Add-Type -AssemblyName System.Windows.Forms
$rootDir = Split-Path $PSScriptRoot -Parent
$fixtures = Join-Path $rootDir 'work\pdf-fixtures'
$outDir = Join-Path $rootDir 'work\test-output'
New-Item -ItemType Directory -Path $outDir -Force | Out-Null
$jpg = (Get-ChildItem -LiteralPath $fixtures -Filter 'ocr-sample.jpg' | Select-Object -First 1).FullName
[System.Windows.Forms.Clipboard]::SetText('MOSS adaptive test clipboard - no image')

function Get-EngineProcs {
    $rows = @()
    $all = Get-CimInstance Win32_Process | Where-Object { $_.Name -in @('Moss.Native.exe','moss-ocr-studio.exe','llama-server.exe','python.exe') }
    foreach ($pr in $all) {
        if ($pr.Name -eq 'python.exe' -and $pr.ExecutablePath -notlike '*MOSS OCR Studio*') { continue }
        $rows += [pscustomobject]@{ Name=$pr.Name; Pid=[int]$pr.ProcessId; Parent=[int]$pr.ParentProcessId; Ws=[math]::Round($pr.WorkingSetSize/1MB,1); Priv=[math]::Round($pr.PrivatePageCount/1MB,1) }
    }
    return $rows
}
function Get-MemSnap {
    $procs = Get-EngineProcs
    $ws = ($procs | Measure-Object -Property Ws -Sum).Sum
    $priv = ($procs | Measure-Object -Property Priv -Sum).Sum
    $os = Get-CimInstance Win32_OperatingSystem
    $desc = ($procs | ForEach-Object { "{0}({1})={2}MB" -f $_.Name,$_.Pid,$_.Ws }) -join ', '
    return [pscustomobject]@{ Ws=[math]::Round([double]$ws,1); Priv=[math]::Round([double]$priv,1); FreeRam=[math]::Round($os.FreePhysicalMemory/1MB,2); FreeCommit=[math]::Round($os.FreeVirtualMemory/1MB,2); Desc=$desc; Procs=$procs }
}
function Write-Snap([string]$label) {
    $s = Get-MemSnap
    Write-Output ("SNAP {0}: combinedWS={1}MB combinedPriv={2}MB freeRAM={3}GB freeCommit={4}GB procs=[{5}]" -f $label,$s.Ws,$s.Priv,$s.FreeRam,$s.FreeCommit,$s.Desc)
    return $s
}
function Get-PaddleProcTokens {
    return (Get-EngineProcs | Where-Object { $_.Name -in @('llama-server.exe','python.exe','moss-ocr-studio.exe') } | ForEach-Object { "{0}:{1}" -f $_.Name,$_.Pid }) -join ','
}
function Wait-EngineIdle {
    $deadline = (Get-Date).AddSeconds(20)
    while ((Get-Date) -lt $deadline) {
        $names = (Get-UiTextNames) -join ' || '
        if ($names -match 'Engine: Ready') { return $true }
        Start-Sleep -Milliseconds 500
    }
    return $false
}
function Wait-Finish([int]$timeoutSeconds, [scriptblock]$onTick = $null) {
    $deadline = (Get-Date).AddSeconds($timeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        if ($onTick) { & $onTick }
        $joined = ((Get-UiTextNames) -join ' || ')
        if ($joined -match 'finished on page') { return 'finished' }
        if ($joined -match 'Progress: Recognition failed') { return 'failed' }
        if ($joined -match 'Progress: Cancelled') { return 'cancelled' }
        Start-Sleep -Milliseconds 500
    }
    return 'timeout'
}

$telemetryPath = Join-Path $rootDir 'data\paddle-vl\memory-telemetry.jsonl'
$telemetryBefore = if (Test-Path $telemetryPath) { (Get-Content $telemetryPath).Count } else { 0 }
Write-Snap 'fresh_main_before_workspace'
Invoke-UiButton 'Open PaddleOCR-VL Workspace'
if (-not (Wait-UiText 'Open, drop, or paste a document' 15)) { throw 'empty state missing' }
Start-Sleep -Seconds 2
Write-Snap 'workspace_open_no_engine'
Write-Output ("lazy_workspace_procs=[" + (Get-PaddleProcTokens) + "]")
if ((Get-PaddleProcTokens) -match 'llama-server|python\.exe') { throw 'Engine started on workspace entry' }

Invoke-UiButton 'Open PDF or Image Empty State'
Complete-FileDialog $jpg
if (-not (Wait-UiText 'Document: ocr-sample\.jpg' 25)) { throw 'jpg document not shown' }
if (-not (Wait-UiText 'Preview ready\. Click Recognize' 25)) { throw 'preview status missing' }
$recog = Find-UiButton 'Run PaddleOCR-VL recognition' (Get-AppRoot)
Write-Output ("recognize_enabled_before_engine=" + ($null -ne $recog -and $recog.Current.IsEnabled))
Start-Sleep -Seconds 3
$s = Write-Snap 'document_preview_lazy'
Write-Output ("lazy_preview_procs=[" + (Get-PaddleProcTokens) + "]")
if ((Get-PaddleProcTokens) -match 'llama-server|python\.exe') { throw 'Engine started before Recognize' }
Write-Output ("shot_lazy=" + (Save-AppShot 'adaptive-preview-lazy.png'))

# First recognition: engine starts automatically on Recognize.
$state = @{ PeakWs=0.0; PeakPriv=0.0; MinFree=999.0; MinCommit=999.0; StartedSeen=$false }
$tick = {
    $m = Get-MemSnap
    if ($m.Ws -gt $state.PeakWs) { $state.PeakWs = $m.Ws }
    if ($m.Priv -gt $state.PeakPriv) { $state.PeakPriv = $m.Priv }
    if ($m.FreeRam -lt $state.MinFree) { $state.MinFree = $m.FreeRam }
    if ($m.FreeCommit -lt $state.MinCommit) { $state.MinCommit = $m.FreeCommit }
    $names = (Get-UiTextNames) -join ' || '
    if (-not $state.StartedSeen -and $names -match 'Engine: Ready') {
        $state.StartedSeen = $true
        Write-Output ("MILESTONE engine_ready: combinedWS={0}MB freeRAM={1}GB procs=[{2}]" -f $m.Ws,$m.FreeRam,$m.Desc)
    }
}
Write-Output 'RECOGNIZE_1 click'
Invoke-UiButton 'Run PaddleOCR-VL recognition'
$result1 = Wait-Finish 360 $tick
$s = Write-Snap 'after_recognition_1'
Write-Output ("RECOGNIZE_1 result={0} peakWS={1}MB peakPriv={2}MB minFreeRAM={3}GB minFreeCommit={4}GB" -f $result1,$state.PeakWs,$state.PeakPriv,$state.MinFree,$state.MinCommit)
Write-Output ("RECOGNIZE_1 finished_text=" + (((Get-UiTextNames) | Where-Object { $_ -match 'finished on page|Recognition failed|needs about|not enough' }) -join ' || '))
Write-Output ("shot_recognized=" + (Save-AppShot 'adaptive-recognized-1.png'))

# Warm reuse: same engine processes must serve the second click.
$pidsBeforeWarm = Get-PaddleProcTokens
$engineStartedBefore = (Get-Content $telemetryPath | Select-String '"EventName":"engine_started"').Count
$result2 = 'skipped'
if ($result1 -eq 'finished') {
    Write-Output 'RECOGNIZE_2 click (warm reuse)'
    Invoke-UiButton 'Run PaddleOCR-VL recognition'
    $result2 = Wait-Finish 300
    $pidsAfterWarm = Get-PaddleProcTokens
    $engineStartedAfter = (Get-Content $telemetryPath | Select-String '"EventName":"engine_started"').Count
    Write-Output ("RECOGNIZE_2 result={0} pids_same={1} engine_started_delta={2}" -f $result2,($pidsBeforeWarm -eq $pidsAfterWarm),($engineStartedAfter-$engineStartedBefore))
} else { Write-Output 'RECOGNIZE_2 skipped' }

# Crash recovery: kill the llama.cpp server while idle, then click Recognize (no manual Restart Engine).
$result3 = 'skipped'
if ($result2 -eq 'finished') {
    $llama = Get-EngineProcs | Where-Object { $_.Name -eq 'llama-server.exe' } | Select-Object -First 1
    Write-Output ("CRASH_SIM kill llama-server pid=" + $llama.Pid)
    Stop-Process -Id $llama.Pid -Force
    $stoppedShown = Wait-UiText 'stopped unexpectedly|paused to protect' 12
    Write-Output ("CRASH_SIM stopped_notice_shown=" + $stoppedShown)
    Write-Output ("CRASH_SIM status_after_crash=" + (((Get-UiTextNames) | Where-Object { $_ -match 'Engine:|Preview|Recognize|stopped unexpectedly|paused to protect' }) -join ' || '))
    Write-Snap 'after_crash_idle'
    $recogBtn = Find-UiButton 'Run PaddleOCR-VL recognition' (Get-AppRoot)
    Write-Output ("CRASH_SIM recognize_enabled_after_crash=" + ($null -ne $recogBtn -and $recogBtn.Current.IsEnabled))
    Write-Output 'RECOGNIZE_3 click (automatic recovery)'
    Invoke-UiButton 'Run PaddleOCR-VL recognition'
    $result3 = Wait-Finish 420
    $newLlama = Get-EngineProcs | Where-Object { $_.Name -eq 'llama-server.exe' } | Select-Object -First 1
    Write-Output ("RECOGNIZE_3 result={0} new_llama_pid={1} old_llama_pid={2} restarted={3}" -f $result3,$newLlama.Pid,$llama.Pid,($newLlama.Pid -ne $llama.Pid))
    Write-Output ("RECOGNIZE_3 finished_text=" + (((Get-UiTextNames) | Where-Object { $_ -match 'finished on page|Recognition failed|needs about' }) -join ' || '))
    Write-Output ("shot_recovered=" + (Save-AppShot 'adaptive-recovered.png'))
} else { Write-Output 'RECOGNIZE_3 skipped' }

# Back must unload the engine and preserve the document in the main workspace.
if ($result1 -eq 'finished') {
    Invoke-UiButton 'Back'
    Start-Sleep -Milliseconds 1500
    Write-Output ("BACK procs_after_back=[" + (Get-PaddleProcTokens) + "]")
    Write-Snap 'after_back'
    $mainPreserved = Wait-UiText 'ocr-sample\.jpg' 10
    Write-Output ("BACK main_preserved=" + $mainPreserved)
    Invoke-UiButton 'Open PaddleOCR-VL Workspace'
    $autoDoc = Wait-UiText 'Document: ocr-sample\.jpg' 20
    Start-Sleep -Seconds 2
    $engineTexts = ((Get-UiTextNames) | Where-Object { $_ -match '^Engine:' }) -join ' / '
    Write-Output ("REENTER auto_doc={0} engine={1} procs=[{2}]" -f $autoDoc,$engineTexts,(Get-PaddleProcTokens))
    Write-Output ("shot_reenter=" + (Save-AppShot 'adaptive-reenter.png'))
}

Start-Sleep -Milliseconds 500
$newLines = if (Test-Path $telemetryPath) { Get-Content $telemetryPath | Select-Object -Skip $telemetryBefore } else { @() }
Write-Output '--- telemetry events ---'
foreach ($line in $newLines) {
    try {
        $j = $line | ConvertFrom-Json
        $procText = ($j.Processes | Where-Object { $_.Running } | ForEach-Object { "{0}={1}MB" -f $_.Role,[math]::Round($_.WorkingSetBytes/1MB) }) -join '+'
        Write-Output ("TELEMETRY {0} {1} combinedWS={2}MB peakWS={3}MB freeRAM={4}GB freeCommit={5}GB procs=[{6}] elapsed={7} outcome={8}" -f $j.TimestampUtc,$j.EventName,[math]::Round($j.CombinedWorkingSetBytes/1MB),[math]::Round($j.CombinedPeakWorkingSetBytes/1MB),[math]::Round($j.AvailablePhysicalBytes/1GB,2),[math]::Round($j.AvailableCommitBytes/1GB,2),$procText,$j.ElapsedSeconds,$j.Outcome)
    } catch { Write-Output ("TELEMETRY_RAW " + $line.Substring(0,[Math]::Min(200,$line.Length))) }
}
