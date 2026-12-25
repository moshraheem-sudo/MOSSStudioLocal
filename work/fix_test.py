from pathlib import Path
p=Path(r"D:\App Window\MOSS OCR Studio\work\test_adaptive_paddle.ps1")
s=p.read_text(encoding="utf-8")
s=s.replace("""$peakWs = 0.0; $peakPriv = 0.0; $minFree = 999.0; $minCommit = 999.0; $startedSeen = $false
$tick = {
    $m = Get-MemSnap
    if ($m.Ws -gt $peakWs) { $script:peakWs = $m.Ws }
    if ($m.Priv -gt $peakPriv) { $script:peakPriv = $m.Priv }
    if ($m.FreeRam -lt $minFree) { $script:minFree = $m.FreeRam }
    if ($m.FreeCommit -lt $minCommit) { $script:minCommit = $m.FreeCommit }
    $names = (Get-UiTextNames) -join ' || '
    if (-not $script:startedSeen -and $names -match 'Engine: Ready') {
        $script:startedSeen = $true
        Write-Output ("MILESTONE engine_ready: combinedWS={0}MB freeRAM={1}GB procs=[{2}]" -f $m.Ws,$m.FreeRam,$m.Desc)
    }
}""","""$state = @{ PeakWs=0.0; PeakPriv=0.0; MinFree=999.0; MinCommit=999.0; StartedSeen=$false }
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
}""")
s=s.replace("""Write-Output ("RECOGNIZE_1 result={0} peakWS={1}MB peakPriv={2}MB minFreeRAM={3}GB minFreeCommit={4}GB" -f $result1,$peakWs,$peakPriv,$minFree,$minCommit)""","""Write-Output ("RECOGNIZE_1 result={0} peakWS={1}MB peakPriv={2}MB minFreeRAM={3}GB minFreeCommit={4}GB" -f $result1,$state.PeakWs,$state.PeakPriv,$state.MinFree,$state.MinCommit)""")
p.write_text(s,encoding="utf-8")
print('ok')
