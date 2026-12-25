param([string]$Name='baseline')
$ErrorActionPreference='Stop'
$root='D:\App Window\MOSS OCR Studio'
$server=Join-Path $root 'data\runtimes\llama-cpp\b13435-cpu\llama-server.exe'
$gguf=Join-Path $root 'data\models\paddleocr-vl-1.8-gguf\PaddleOCR-VL-1.8-GGUF.gguf'
$mmproj=Join-Path $root 'data\models\paddleocr-vl-1.8-gguf\PaddleOCR-VL-1.8-GGUF-mmproj.gguf'
$log=Join-Path $root "work\mem-variant-$Name.log"; $errlog="$log.err"
if(Test-Path $log){Remove-Item $log -Force}; if(Test-Path $errlog){Remove-Item $errlog -Force}
$listener=[System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback,0); $listener.Start(); $port=([System.Net.IPEndPoint]$listener.LocalEndpoint).Port; $listener.Stop()
$argList=@('-m',$gguf,'--mmproj',$mmproj,'--special','--temp','0','--threads','4','-ngl','0','--no-mmproj-offload','--host','127.0.0.1','--port',"$port")
if($Name -eq 'baseline'){ $argList+=@('--ctx-size','4096') }
elseif($Name -eq 'p1'){ $argList+=@('--ctx-size','4096','--parallel','1') }
elseif($Name -eq 'p1ctx2048'){ $argList+=@('--ctx-size','2048','--parallel','1') }
elseif($Name -eq 'p1batch'){ $argList+=@('--ctx-size','4096','--parallel','1','--batch-size','512','--ubatch-size','256') }
elseif($Name -eq 'p1nommap'){ $argList+=@('--ctx-size','4096','--parallel','1','--no-mmap') }
elseif($Name -eq 'p1kvq8'){ $argList+=@('--ctx-size','4096','--parallel','1','--batch-size','512','--ubatch-size','256','--cache-type-k','q8_0','--cache-type-v','q8_0') }
elseif($Name -eq 'p1img512'){ $argList+=@('--ctx-size','4096','--parallel','1','--image-max-tokens','512') }
$argString=($argList | ForEach-Object { '"' + $_ + '"' }) -join ' '
# Use cmd start? Start-Process with argument list string
$p=Start-Process -FilePath $server -ArgumentList $argString -WorkingDirectory (Split-Path $server) -PassThru -RedirectStandardOutput $log -RedirectStandardError $errlog -WindowStyle Hidden
$deadline=(Get-Date).AddSeconds(45); $healthy=$false
while((Get-Date) -lt $deadline -and -not $p.HasExited){
  Start-Sleep -Milliseconds 500
  $code = & curl.exe --max-time 1 --silent --output NUL --write-out '%{http_code}' "http://127.0.0.1:$port/health" 2>$null
  if($code -eq '200'){$healthy=$true;break}
}
if(-not $healthy){ Write-Output "variant=$Name healthy=False exited=$($p.HasExited)"; if(Test-Path $log){Get-Content $log -Tail 15}; if(Test-Path $errlog){Get-Content $errlog -Tail 15 -ErrorAction SilentlyContinue}; if(-not $p.HasExited){$p.Kill()}; exit 1 }
$p.Refresh(); $ws1=$p.WorkingSet64; $os=Get-CimInstance Win32_OperatingSystem; $free1=$os.FreePhysicalMemory*1KB
Start-Sleep -Seconds 2
$p.Refresh(); $ws2=$p.WorkingSet64; $priv2=$p.PrivateMemorySize64; $peak=$p.PeakWorkingSet64; $peakPriv=$p.PeakPagedMemorySize64
$os=Get-CimInstance Win32_OperatingSystem; $free2=$os.FreePhysicalMemory*1KB
Write-Output ("variant={0} healthy={1} WS_MB={2:N1} PRIV_MB={3:N1} PEAK_WS_MB={4:N1} PeakPriv_MB={5:N1} FreeAfterGB={6:N2} systemFreeDeltaGB={7:N2}" -f $Name,$healthy,($ws2/1MB),($priv2/1MB),($peak/1MB),($peakPriv/1MB),($free2/1GB),(($free1-$free2)/1GB))
try { if(-not $p.HasExited){$p.Kill(); $p.WaitForExit(5000)} } catch {}
