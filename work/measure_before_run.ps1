$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'paddle_ui_common.ps1')
$rootDir=Split-Path $PSScriptRoot -Parent
$fixtures=Join-Path $rootDir 'work\pdf-fixtures'
$jpg=(Get-ChildItem $fixtures -Filter 'ocr-sample.jpg' | Select-Object -First 1).FullName
function Get-EngineSnapshot {
  $procs=Get-CimInstance Win32_Process | Where-Object { $_.Name -in @('Moss.Native.exe','moss-ocr-studio.exe','llama-server.exe','python.exe') -and ($_.Name -ne 'python.exe' -or $_.ExecutablePath -like '*MOSS OCR Studio*') }
  $ws=0;$priv=0;$rows=@()
  foreach($pr in $procs){ $ws+=$pr.WorkingSetSize; $priv+=$pr.PrivatePageCount; $rows += ("{0}({1})={2:N1}MB" -f $pr.Name,$pr.ProcessId,($pr.WorkingSetSize/1MB)) }
  $os=Get-CimInstance Win32_OperatingSystem
  [pscustomobject]@{ Time=(Get-Date).ToString('HH:mm:ss'); WS_MB=[math]::Round($ws/1MB,1); Priv_MB=[math]::Round($priv/1MB,1); FreeGB=[math]::Round($os.FreePhysicalMemory/1MB,2); CommitFreeGB=[math]::Round($os.FreeVirtualMemory/1MB,2); Procs=($rows -join ', ') }
}
function Write-Snap([string]$label){ $s=Get-EngineSnapshot; Write-Output ("MEASURE {0} WS_MB={1} PRIV_MB={2} FreeGB={3} CommitFreeGB={4} Procs={5}" -f $label,$s.WS_MB,$s.Priv_MB,$s.FreeGB,$s.CommitFreeGB,$s.Procs) }
Write-Snap 'before_workspace'
Invoke-UiButton 'Open PaddleOCR-VL Workspace'
Start-Sleep -Milliseconds 800
Invoke-UiButton 'Open PDF or Image Empty State'
Complete-FileDialog $jpg
if(-not (Wait-UiText 'Document: ocr-sample\.jpg' 25)){ throw 'doc missing' }
$deadline=(Get-Date).AddSeconds(90)
while((Get-Date) -lt $deadline){
  $t=(Get-UiTextNames) -join ' || '
  if($t -match 'Engine: Ready' -and -not ($t -match 'Engine: Starting')){break}
  Start-Sleep -Milliseconds 700
}
Write-Snap 'workspace_engine_ready'
# wait session ready (Recognize enabled)
$deadline=(Get-Date).AddSeconds(60)
while((Get-Date) -lt $deadline){ $b=Find-UiButton 'Run PaddleOCR-VL recognition' (Get-AppRoot); if($null -ne $b -and $b.Current.IsEnabled){break}; Start-Sleep -Milliseconds 500 }
Write-Snap 'session_ready'
Invoke-UiButton 'Run PaddleOCR-VL recognition'
$deadline=(Get-Date).AddSeconds(300); $peakWS=0;$peakPriv=0;$minFree=999;$finished=$false
while((Get-Date) -lt $deadline){
  $s=Get-EngineSnapshot
  if($s.WS_MB -gt $peakWS){$peakWS=$s.WS_MB}; if($s.Priv_MB -gt $peakPriv){$peakPriv=$s.Priv_MB}; if($s.FreeGB -lt $minFree){$minFree=$s.FreeGB}
  $joined=((Get-UiTextNames) -join ' || ')
  if($joined -match 'finished on page|Recognition failed'){ $finished=$true; break }
  Start-Sleep -Milliseconds 500
}
$s=Get-EngineSnapshot
Write-Output ("MEASURE recognize_peak PeakWS_MB={0} PeakPriv_MB={1} MinFreeGB={2}" -f $peakWS,$peakPriv,$minFree)
Write-Snap 'after_recognize'
$texts=Get-UiTextNames
$resultLine=$texts | Where-Object { $_ -match 'finished on page' } | Select-Object -First 1
Write-Output ("RECOGNITION_RESULT={0}" -f $resultLine)
Write-Output ("SHOT=" + (Save-AppShot 'before-memory-recognized.png'))
