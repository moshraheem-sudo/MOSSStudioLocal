using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Http;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;

namespace Moss.Native;

public enum PaddleVlHostStopReason
{
    MemoryReserve,
    ProcessExited
}

public sealed class PaddleVlProcessExitException : InvalidOperationException
{
    public string Role { get; }
    public int ExitCode { get; }

    public PaddleVlProcessExitException(string role, int exitCode)
        : base($"PaddleOCR-VL {role} process exited ({exitCode}).")
    {
        Role = role;
        ExitCode = exitCode;
    }
}

/// <summary>
/// Owns only the optional PaddleOCR-VL workbench processes. The engine is started
/// lazily by explicit recognition, reuses one session across pages, unloads on
/// stop/workspace exit, and is monitored against the adaptive memory reserves.
/// </summary>
public sealed class PaddleVlWorkbenchHost : IDisposable
{
    const string GgufHash = "01583c92c074f87c87b6b79f40097848fdc79c752eb312dd77dfed4af61414ac";
    const string ProjectorHash = "7562bdda11508e21e988791409a01b2e65a7e7dd97d8ecd5baec475ec76ab567";
    const string LayoutHash = "7d05848c1c8639b11c550b3579c46050079489d1dceb236e84c373ba29cbcc8b";
    const string NativeHash = "f81de9c1db9fa5efcc0e7b330ae139303293706c071bbaeea2b0e8cd21c66b61";
    static readonly Process CurrentProcess = Process.GetCurrentProcess();

    readonly HttpClient _http = new() { Timeout = TimeSpan.FromSeconds(3) };
    readonly SemaphoreSlim _startGate = new(1, 1);
    readonly object _stateLock = new();
    Process? _server;
    Process? _web;
    System.Threading.Timer? _memoryTimer;
    ComputeBackend? _activeBackend;
    PaddleVlRuntimePlan? _activePlan;
    Uri? _webUrl;
    PaddleVlMemoryReport? _lastMemoryReport;
    MemoryDecision? _lastMemoryDecision;
    int _sessionSerial;
    int _criticalTicks;

    /// <summary>Called once before a lazy start so inactive main-window OCR engines release memory.</summary>
    public Func<CancellationToken, Task>? ReleaseInactiveEnginesAsync { get; set; }

    /// <summary>When true, the next start uses lowest-memory settings (context 2048, batch 128/64).</summary>
    public bool LowMemoryMode { get; set; }

    /// <summary>Informational progress lines for the workspace/status bar.</summary>
    public event Action<string>? StatusChanged;

    /// <summary>Raised when the background monitor stops the engine because of memory or a process exit.</summary>
    public event Action<PaddleVlHostStopReason, string>? Stopped;

    public ComputeBackend? ActiveBackend
    {
        get { lock (_stateLock) return _activeBackend; }
    }

    public PaddleVlRuntimePlan? ActivePlan
    {
        get { lock (_stateLock) return _activePlan; }
    }

    public PaddleVlMemoryReport? LastMemoryReport
    {
        get { lock (_stateLock) return _lastMemoryReport; }
    }

    public MemoryDecision? LastMemoryDecision
    {
        get { lock (_stateLock) return _lastMemoryDecision; }
    }

    public bool IsRunning
    {
        get
        {
            lock (_stateLock)
            {
                if (_webUrl is null || _activeBackend is null || _web is null) return false;
                try
                {
                    if (_web.HasExited) return false;
                    if (_activeBackend != ComputeBackend.NativeCpu && _server is not null && _server.HasExited) return false;
                    return true;
                }
                catch { return false; }
            }
        }
    }

    static string? FindWorkbenchSource()
    {
        var packaged = Path.Combine(AppContext.BaseDirectory, "PaddleVL", "app.py");
        if (File.Exists(packaged)) return Path.GetDirectoryName(packaged);
        for (var dir = new DirectoryInfo(AppContext.BaseDirectory); dir is not null; dir = dir.Parent)
        {
            var p = Path.Combine(dir.FullName, "integration", "paddle-vl", "upstream", "app.py");
            if (File.Exists(p)) return Path.GetDirectoryName(p);
        }
        return null;
    }

    public async Task<Uri> StartAsync(ComputeBackend requested, CancellationToken token)
    {
        await _startGate.WaitAsync(token);
        try
        {
            var backend = HardwareBackend.ResolveBackend(requested);
            if (IsRunning && ActiveBackend == backend)
                return _webUrl!;
            StopCore(recordStop: true);

            var data = ModelRegistry.DataDirectory;
            var source = FindWorkbenchSource();
            var runtimeDir = Path.Combine(data, "runtimes", "paddle-vl-py312");
            var python = Path.Combine(runtimeDir, "python.exe");
            if (!File.Exists(python)) python = Path.Combine(runtimeDir, "Scripts", "python.exe");
            var layout = PaddleVlEngine.LayoutDirectory;
            if (source is null)
                throw new FileNotFoundException("PaddleOCR-VL workbench source is missing from this installation.");
            if (!File.Exists(python))
                throw new FileNotFoundException("The optional PaddleOCR-VL Python 3.12 runtime is not installed.", python);
            await VerifyHashAsync(Path.Combine(layout, "inference.pdiparams"), LayoutHash, token);

            string? serverPath = null;
            if (backend == ComputeBackend.NativeCpu)
            {
                var weights = Path.Combine(data, "models", "paddleocr-vl-1.8", "model.safetensors");
                await VerifyHashAsync(weights, NativeHash, token);
            }
            else
            {
                await VerifyHashAsync(PaddleVlEngine.GgufModelPath, GgufHash, token);
                await VerifyHashAsync(PaddleVlEngine.VisionProjectorPath, ProjectorHash, token);
                serverPath = HardwareBackend.FindLlamaServer(backend)
                    ?? throw new FileNotFoundException($"Install the optional llama.cpp {backend} runtime.");
            }

            // Release inactive neural OCR engines before measuring free memory.
            if (ReleaseInactiveEnginesAsync is not null)
            {
                try { await ReleaseInactiveEnginesAsync(token); }
                catch (OperationCanceledException) { throw; }
                catch (Exception ex) { App.LogError("PaddleVL.ReleaseInactiveEngines", ex); }
                await Task.Delay(250, token);
            }

            var hw = HardwareBackend.Detect();
            var plan = PaddleVlMemoryPolicy.BuildPlan(backend, hw, LowMemoryMode);
            var baseline = new[] { PaddleVlMemoryTelemetry.SampleProcess("app", CurrentProcess) };
            var startupDecision = MemoryAdmission.Decide(MemoryReadings.FromHardware(hw), plan.StandingPhysicalBytes,
                LowMemoryMode ? MemoryMode.Aggressive : MemoryMode.Balanced, engine: "PaddleOCR-VL");
            lock (_stateLock) _lastMemoryDecision = startupDecision;
            if (startupDecision.Tier == MemoryTier.Red || (startupDecision.Tier == MemoryTier.Orange && !LowMemoryMode))
            {
                var requirement = PaddleVlMemoryPolicy.StartupRequirement(plan, hw);
                Record("startup_rejected_memory", hw, plan, baseline, outcome: "rejected", note: startupDecision.Message + " · " + PaddleVlMemoryPolicy.DescribePlan(plan, hw));
                throw new PaddleVlMemoryException(requirement, startupDecision.Message);
            }
            if (startupDecision.Tier != MemoryTier.Green)
                StatusChanged?.Invoke(startupDecision.Message + " " + string.Join(", ", MemoryAdmission.TopMemoryProcesses(3)));

            var webPort = FreePort();
            var serverPort = backend == ComputeBackend.NativeCpu ? 0 : FreePort();
            var cache = Path.Combine(data, "paddle-vl");
            foreach (var folder in new[] { "sessions", "paddle-cache", "huggingface-cache", "cache", "tmp", "logs" })
                Directory.CreateDirectory(Path.Combine(cache, folder));

            try
            {
                if (serverPath is not null)
                {
                    var server = NewProcess(serverPath, Path.GetDirectoryName(serverPath)!);
                    // Shared builder: guarantees --special so <|LOC_n|> tokens reach Spotting output.
                    foreach (var arg in PaddleVlEngine.BuildLlamaServerArgs("127.0.0.1", serverPort, plan,
                        hw.RecommendedCpuThreads))
                        server.ArgumentList.Add(arg);
                    var started = StartProcess(server, Path.Combine(cache, "logs", $"llama-server-{serverPort}.log"));
                    lock (_stateLock) _server = started;
                    StatusChanged?.Invoke("Loading PaddleOCR-VL model in llama.cpp…");
                    await WaitForHealthAsync(new Uri($"http://127.0.0.1:{serverPort}/health"), started, "llama.cpp",
                        TimeSpan.FromMinutes(3), token);
                }

                var web = NewProcess(python, source);
                foreach (var arg in new[] { "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port",
                    webPort.ToString(System.Globalization.CultureInfo.InvariantCulture) }) web.ArgumentList.Add(arg);
                web.Environment["PADDLEOCR_VL_BACKEND"] = backend == ComputeBackend.NativeCpu ? "native" : "llama-cpp";
                if (serverPath is not null) web.Environment["PADDLEOCR_VL_URL"] = $"http://127.0.0.1:{serverPort}/v1";
                else web.Environment["PADDLEOCR_MODEL_PATH"] = Path.Combine(data, "models", "paddleocr-vl-1.8");
                web.Environment["PADDLEOCR_LAYOUT_MODEL_PATH"] = layout;
                web.Environment["PADDLEOCR_PRELOAD"] = "0";
                web.Environment["PADDLEOCR_WEB_DATA"] = Path.Combine(cache, "sessions");
                web.Environment["PADDLEOCR_VENDOR_DIR"] = Path.Combine(source, "vendor");
                web.Environment["PADDLE_HOME"] = Path.Combine(cache, "paddle-cache");
                web.Environment["HF_HOME"] = Path.Combine(cache, "huggingface-cache");
                web.Environment["XDG_CACHE_HOME"] = Path.Combine(cache, "cache");
                web.Environment["TMP"] = web.Environment["TEMP"] = Path.Combine(cache, "tmp");
                web.Environment["HF_HUB_OFFLINE"] = "1";
                web.Environment["TRANSFORMERS_OFFLINE"] = "1";
                web.Environment["PADDLE_PDX_MODEL_SOURCE"] = "huggingface";
                web.Environment["PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK"] = "True";
                web.Environment["OMP_NUM_THREADS"] = "2";
                var workbench = StartProcess(web, Path.Combine(cache, "logs", $"workbench-{webPort}.log"));
                lock (_stateLock) _web = workbench;
                var url = new Uri($"http://127.0.0.1:{webPort}/");
                StatusChanged?.Invoke("Starting the PaddleOCR-VL workbench…");
                await WaitForHealthAsync(new Uri(url, "api/health"), workbench, "workbench",
                    TimeSpan.FromMinutes(2), token);

                lock (_stateLock)
                {
                    _activeBackend = backend;
                    _activePlan = plan;
                    _webUrl = url;
                    _sessionSerial++;
                    _criticalTicks = 0;
                }
                var live = HardwareBackend.Detect();
                var samples = SampleProcesses();
                Record("engine_started", live, plan, samples, note: plan.Derivation);
                _memoryTimer = new System.Threading.Timer(_ => Monitor(), null, TimeSpan.FromSeconds(2), TimeSpan.FromSeconds(2));
                StatusChanged?.Invoke("PaddleOCR-VL engine is ready.");
                return url;
            }
            catch (Exception ex)
            {
                try
                {
                    Record("startup_failed", HardwareBackend.Detect(), plan, SampleProcesses(),
                        outcome: ex.GetType().Name, note: ex.Message);
                }
                catch { }
                StopCore(recordStop: false);
                throw;
            }
        }
        finally
        {
            _startGate.Release();
        }
    }

    static async Task VerifyHashAsync(string path, string expected, CancellationToken token)
    {
        if (!File.Exists(path)) throw new FileNotFoundException("Required official model file is missing.", path);
        await using var stream = File.OpenRead(path);
        using var hash = SHA256.Create();
        var actual = await hash.ComputeHashAsync(stream, token);
        if (!Convert.ToHexString(actual).Equals(expected, StringComparison.OrdinalIgnoreCase))
            throw new InvalidDataException($"Publisher SHA-256 mismatch: {path}");
    }

    async Task WaitForHealthAsync(Uri uri, Process process, string role, TimeSpan timeout, CancellationToken token)
    {
        var end = DateTime.UtcNow + timeout;
        while (DateTime.UtcNow < end)
        {
            token.ThrowIfCancellationRequested();
            if (process.HasExited) throw new PaddleVlProcessExitException(role, process.ExitCode);
            var live = HardwareBackend.Detect();
            if (live.AvailablePhysicalRamBytes > 0 && live.AvailablePhysicalRamBytes < MemoryAdmission.CriticalFreeRamBytes)
            {
                MemoryRecovery.TrimWorkingSets(Environment.ProcessId);
                try { TempCache.ClearCacheFolders(ModelRegistry.DataDirectory); } catch { }
                live = HardwareBackend.Detect();
            }
            var commitLow = live.AvailableCommitBytes > 0 && live.AvailableCommitBytes < 256 * MemoryAdmission.MiB;
            if ((live.AvailablePhysicalRamBytes > 0 && live.AvailablePhysicalRamBytes < MemoryAdmission.CriticalFreeRamBytes) || commitLow)
            {
                var requirement = new PaddleVlMemoryRequirement(PaddleVlMemoryStage.Startup, 0, 0,
                    live.AdaptiveSafeReserveBytes, live.AdaptiveCommitReserveBytes,
                    live.AvailablePhysicalRamBytes, live.AvailableCommitBytes);
                throw new PaddleVlMemoryException(requirement,
                    $"Free memory is critically low ({PaddleVlMemoryPolicy.FormatMiB(live.AvailablePhysicalRamBytes)} free RAM; " +
                    $"required {PaddleVlMemoryPolicy.FormatGiB(requirement.RequiredAvailablePhysicalBytes)}; " +
                    $"available commit {PaddleVlMemoryPolicy.FormatGiB(live.AvailableCommitBytes)} of {PaddleVlMemoryPolicy.FormatGiB(requirement.RequiredAvailableCommitBytes)}; " +
                    $"shortfall {PaddleVlMemoryPolicy.FormatMiB(Math.Max(0, requirement.RequiredAvailablePhysicalBytes - live.AvailablePhysicalRamBytes))}; tier RED). " +
                    "Close other applications and retry.");
            }
            try
            {
                using var response = await _http.GetAsync(uri, token);
                if (response.IsSuccessStatusCode)
                {
                    if (process.HasExited) throw new PaddleVlProcessExitException(role, process.ExitCode);
                    return;
                }
            }
            catch (HttpRequestException) { }
            catch (TaskCanceledException) when (!token.IsCancellationRequested) { }
            await Task.Delay(750, token);
        }
        throw new TimeoutException($"PaddleOCR-VL {role} did not become available at {uri}.");
    }

    void Monitor()
    {
        PaddleVlRuntimePlan? plan;
        Process? web, server;
        ComputeBackend? backend;
        int serial;
        lock (_stateLock)
        {
            plan = _activePlan;
            web = _web;
            server = _server;
            backend = _activeBackend;
            serial = _sessionSerial;
        }
        if (plan is null) return;
        try
        {
            var exitedRole = "";
            int exitCode = 0;
            if (web is not null && web.HasExited) { exitedRole = "workbench"; exitCode = web.ExitCode; }
            else if (backend != ComputeBackend.NativeCpu && server is not null && server.HasExited) { exitedRole = "llama.cpp"; exitCode = server.ExitCode; }
            if (exitedRole.Length > 0)
            {
                var hw = HardwareBackend.Detect();
                var samples = SampleProcesses();
                lock (_stateLock) { if (serial != _sessionSerial) return; }
                Record("engine_exited_unexpectedly", hw, plan, samples,
                    outcome: $"{exitedRole} exited ({exitCode})", note: PaddleVlMemoryPolicy.DescribePlan(plan, hw));
                StopCore(recordStop: false);
                Stopped?.Invoke(PaddleVlHostStopReason.ProcessExited, exitedRole);
                return;
            }
            var live = HardwareBackend.Detect();
            var lowPhysical = live.AvailablePhysicalRamBytes > 0 && live.AvailablePhysicalRamBytes < MemoryAdmission.CriticalFreeRamBytes;
            var lowCommit = live.AvailableCommitBytes > 0 && live.AvailableCommitBytes < 256 * MemoryAdmission.MiB;
            var belowReserve = live.AvailablePhysicalRamBytes < live.AdaptiveSafeReserveBytes ||
                               live.AvailableCommitBytes < live.AdaptiveCommitReserveBytes;
            if (lowPhysical || lowCommit)
            {
                // Mid-run drop: first tick pauses briefly, frees caches/working sets and
                // resumes. A second consecutive critical tick saves a partial result
                // (workspace) and stops the engine instead of crashing.
                int ticks;
                lock (_stateLock) { if (serial != _sessionSerial) return; ticks = ++_criticalTicks; }
                if (ticks == 1)
                {
                    LowMemoryMode = true;
                    try { MemoryRecovery.TrimWorkingSets(Environment.ProcessId); } catch { }
                    try { TempCache.ClearCacheFolders(ModelRegistry.DataDirectory); } catch { }
                    Record("midrun_memory_reduced", live, plan, SampleProcesses(),
                        outcome: "critical memory: caches and working sets trimmed, low-memory settings selected for resume", note: PaddleVlMemoryPolicy.DescribePlan(plan, live));
                    return;
                }
                var samples = SampleProcesses();
                lock (_stateLock) { if (serial != _sessionSerial) return; }
                Record("engine_stopped_memory_critical", live, plan, samples,
                    outcome: "critical memory during recognition; partial result is saved", note: PaddleVlMemoryPolicy.DescribePlan(plan, live));
                StopCore(recordStop: false);
                Stopped?.Invoke(PaddleVlHostStopReason.MemoryReserve, "critical");
                return;
            }
            lock (_stateLock) { _criticalTicks = 0; }
            if (belowReserve)
            {
                try { MemoryRecovery.TrimWorkingSets(Environment.ProcessId); } catch { }
                try { TempCache.ClearCacheFolders(ModelRegistry.DataDirectory); } catch { }
                live = HardwareBackend.Detect();
                if (live.AvailablePhysicalRamBytes >= live.AdaptiveSafeReserveBytes) return;
            }
        }
        catch { }
    }

    public void RequireRecognitionMemory(bool pipelineWarm, int imageWidth = 0, int imageHeight = 0)
    {
        PaddleVlRuntimePlan? plan;
        lock (_stateLock) plan = _activePlan;
        if (plan is null) throw new InvalidOperationException("PaddleOCR-VL engine is not running.");
        var hw = HardwareBackend.Detect();
        var requirement = PaddleVlMemoryPolicy.RecognitionRequirement(plan, hw, pipelineWarm);
        var mode = LowMemoryMode ? MemoryMode.Aggressive : MemoryMode.Balanced;
        var workload = MemoryAdmission.EstimateWorkloadBytes("paddleocr-vl", imageWidth, imageHeight, mode);
        workload = Math.Max(workload, pipelineWarm ? plan.WarmRecognitionIncrementalBytes : plan.ColdRecognitionIncrementalBytes);
        workload = Math.Max(workload, plan.StandingPhysicalBytes);
        var decision = MemoryAdmission.Decide(MemoryReadings.FromHardware(hw), workload, mode, engine: "PaddleOCR-VL");
        lock (_stateLock) _lastMemoryDecision = decision;
        if (decision.Tier == MemoryTier.Red || (decision.Tier == MemoryTier.Orange && !LowMemoryMode))
        {
            Record("recognition_rejected_memory", hw, plan, SampleProcesses(),
                outcome: "rejected", note: decision.Message + " · " + PaddleVlMemoryPolicy.DescribePlan(plan, hw));
            throw new PaddleVlMemoryException(requirement, decision.Message);
        }
        if (decision.Tier != MemoryTier.Green)
            Record("recognition_low_memory", hw, plan, SampleProcesses(),
                outcome: decision.Tier == MemoryTier.Yellow ? "running with low-memory settings" : "continuing after user choice",
                note: decision.Message + $" · estimated {MemoryAdmission.TierLabel(decision.Tier)} for {imageWidth}x{imageHeight} ({plan.MemoryProfile})");
    }

    public IReadOnlyList<ProcessMemorySample> SampleProcesses()
    {
        Process? web, server;
        lock (_stateLock) { web = _web; server = _server; }
        var list = new List<ProcessMemorySample> { PaddleVlMemoryTelemetry.SampleProcess("app", CurrentProcess) };
        if (server is not null) list.Add(PaddleVlMemoryTelemetry.SampleProcess("llama-server", server));
        if (web is not null) list.Add(PaddleVlMemoryTelemetry.SampleProcess("paddle-workbench", web));
        return list;
    }

    public void RecordEvent(string eventName, IEnumerable<ProcessMemorySample> samples, double? elapsedSeconds = null,
        string? outcome = null, string? note = null)
    {
        var hw = HardwareBackend.Detect();
        PaddleVlRuntimePlan? plan;
        lock (_stateLock) plan = _activePlan;
        Record(eventName, hw, plan, samples, elapsedSeconds, outcome, note);
    }

    void Record(string eventName, HardwareProfile hw, PaddleVlRuntimePlan? plan,
        IEnumerable<ProcessMemorySample> samples, double? elapsedSeconds = null, string? outcome = null, string? note = null)
    {
        var report = PaddleVlMemoryTelemetry.Capture(hw, plan, eventName, samples, elapsedSeconds, outcome, note);
        lock (_stateLock) _lastMemoryReport = report;
        PaddleVlMemoryTelemetry.Record(report);
    }

    static int FreePort()
    {
        using var listener = new TcpListener(IPAddress.Loopback, 0);
        listener.Start();
        return ((IPEndPoint)listener.LocalEndpoint).Port;
    }

    static ProcessStartInfo NewProcess(string executable, string directory) => new(executable)
    {
        WorkingDirectory = directory, UseShellExecute = false, CreateNoWindow = true,
        RedirectStandardOutput = true, RedirectStandardError = true
    };

    static Process StartProcess(ProcessStartInfo info, string logPath)
    {
        var process = Process.Start(info) ?? throw new InvalidOperationException("Could not start PaddleOCR-VL process.");
        object gate = new();
        StreamWriter? log = null;
        try { log = new StreamWriter(new FileStream(logPath, FileMode.Append, FileAccess.Write, FileShare.ReadWrite), new UTF8Encoding(false)) { AutoFlush = true }; }
        catch { log = null; }
        void Write(string? line)
        {
            if (line is null || log is null) return;
            lock (gate) { try { log.WriteLine(line); } catch { } }
        }
        process.OutputDataReceived += (_, e) => Write(e.Data);
        process.ErrorDataReceived += (_, e) => Write(e.Data);
        process.BeginOutputReadLine();
        process.BeginErrorReadLine();
        return process;
    }

    /// <summary>Stops and releases both PaddleOCR-VL processes without killing unrelated processes.</summary>
    public void Stop() => StopCore(recordStop: true);

    void StopCore(bool recordStop)
    {
        System.Threading.Timer? timer;
        Process? web, server;
        PaddleVlRuntimePlan? plan;
        lock (_stateLock)
        {
            timer = _memoryTimer; _memoryTimer = null;
            web = _web; _web = null;
            server = _server; _server = null;
            _webUrl = null;
            _activeBackend = null;
            plan = _activePlan; _activePlan = null;
        }
        timer?.Dispose();
        KillProcess(server);
        KillProcess(web);
        if (recordStop && plan is not null)
        {
            try
            {
                var hw = HardwareBackend.Detect();
                Record("engine_stopped", hw, plan, new[] { PaddleVlMemoryTelemetry.SampleProcess("app", CurrentProcess) });
            }
            catch { }
        }
    }

    static void KillProcess(Process? process)
    {
        if (process is null) return;
        try
        {
            if (!process.HasExited)
            {
                process.Kill(entireProcessTree: true);
                try { process.WaitForExit(5000); } catch { }
            }
        }
        catch { }
        finally { try { process.Dispose(); } catch { } }
    }

    public void Dispose()
    {
        Stop();
        _http.Dispose();
        _startGate.Dispose();
    }
}
