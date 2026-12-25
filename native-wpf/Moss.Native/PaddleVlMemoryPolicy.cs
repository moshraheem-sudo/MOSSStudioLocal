using System.IO;
using System.Text.Json;

namespace Moss.Native;

public enum PaddleVlMemoryStage
{
    Startup,
    Recognition
}

/// <summary>One memory admission calculation for PaddleOCR-VL.</summary>
public sealed record PaddleVlMemoryRequirement(
    PaddleVlMemoryStage Stage,
    long AdditionalPhysicalBytes,
    long AdditionalCommitBytes,
    long ReservePhysicalBytes,
    long ReserveCommitBytes,
    long AvailablePhysicalBytes,
    long AvailableCommitBytes)
{
    public long RequiredAvailablePhysicalBytes => checked(ReservePhysicalBytes + AdditionalPhysicalBytes);
    public long RequiredAvailableCommitBytes => checked(ReserveCommitBytes + AdditionalCommitBytes);
    public bool PhysicalOk => AvailablePhysicalBytes >= RequiredAvailablePhysicalBytes;
    public bool CommitOk => AvailableCommitBytes >= RequiredAvailableCommitBytes;
    public bool Ok => PhysicalOk && CommitOk && AvailablePhysicalBytes > 0;
}

public sealed class PaddleVlMemoryException : InvalidOperationException
{
    public PaddleVlMemoryRequirement Requirement { get; }

    public PaddleVlMemoryException(PaddleVlMemoryRequirement requirement, string message) : base(message)
    {
        Requirement = requirement;
    }
}

/// <summary>
/// Selected llama.cpp / native runtime settings plus the memory model derived from
/// the installed model files, text-model architecture metadata, and workload stage.
/// </summary>
public sealed record PaddleVlRuntimePlan(
    ComputeBackend Backend,
    string MemoryProfile,
    int ContextSize,
    int ParallelSlots,
    int BatchSize,
    int UBatchSize,
    string CacheTypeK,
    string CacheTypeV,
    int ImageMaxTokens,
    int GpuLayers,
    bool UseMmap,
    bool LockMemory,
    long ModelFileBytes,
    long LayoutFileBytes,
    long KVCacheBytes,
    long StandingPhysicalBytes,
    long StandingCommitBytes,
    long ColdRecognitionIncrementalBytes,
    long WarmRecognitionIncrementalBytes,
    string Derivation)
{
    public string ShortSettings =>
        Backend == ComputeBackend.NativeCpu
            ? "native CPU (Paddle native inference path)"
            : $"{Backend} · ctx {ContextSize} · 1 slot · batch {BatchSize}/{UBatchSize} · KV {CacheTypeK}/{CacheTypeV}" +
              (ImageMaxTokens > 0 ? $" · image tokens ≤ {ImageMaxTokens}" : " · image tokens by preprocessor") +
              $" · {(UseMmap ? "mmap" : "private load")} · {(LockMemory ? "mlock" : "no mlock")} · GPU layers {GpuLayers}";
}

/// <summary>
/// Workload-aware memory admission for PaddleOCR-VL. It preserves the adaptive
/// physical/committed reserves and never kills unrelated processes.
/// </summary>
public static class PaddleVlMemoryPolicy
{
    const long MiB = 1024L * 1024;
    const double Q8_0BytesPerElement = 34.0 / 32.0;

    static string ModelDirectory => Path.Combine(ModelRegistry.DataDirectory, "models", "paddleocr-vl-1.8");

    static long FileBytesOr(string path, long fallback)
    {
        try { return File.Exists(path) ? new FileInfo(path).Length : fallback; }
        catch { return fallback; }
    }

    static (int Layers, int HeadDim, int KvHeads, int HiddenSize) ReadTextArchitecture()
    {
        // Official PaddleOCR-VL-1.8/GGUF metadata values; overridden from installed config.json when readable.
        var layers = 18;
        var headDim = 128;
        var kvHeads = 2;
        var hidden = 1024;
        try
        {
            var config = Path.Combine(ModelDirectory, "config.json");
            if (File.Exists(config))
            {
                using var doc = JsonDocument.Parse(File.ReadAllText(config));
                var root = doc.RootElement;
                if (root.TryGetProperty("num_hidden_layers", out var l) && l.TryGetInt32(out var lv) && lv > 0) layers = lv;
                if (root.TryGetProperty("num_key_value_heads", out var k) && k.TryGetInt32(out var kv) && kv > 0) kvHeads = kv;
                if (root.TryGetProperty("head_dim", out var hd) && hd.TryGetInt32(out var hdv) && hdv > 0) headDim = hdv;
                if (root.TryGetProperty("hidden_size", out var h) && h.TryGetInt32(out var hv) && hv > 0) hidden = hv;
            }
        }
        catch { /* fall back to the pinned model metadata */ }
        return (layers, headDim, kvHeads, hidden);
    }

    public static PaddleVlRuntimePlan BuildPlan(ComputeBackend requestedBackend, HardwareProfile hw, bool lowMemory = false)
    {
        var backend = requestedBackend == ComputeBackend.Auto
            ? HardwareBackend.ResolveBackend(ComputeBackend.Auto, hw)
            : requestedBackend;

        var ggufBytes = FileBytesOr(PaddleVlEngine.GgufModelPath, 935_768_736);
        var mmprojBytes = FileBytesOr(PaddleVlEngine.VisionProjectorPath, 881_770_560);
        var layoutBytes = FileBytesOr(Path.Combine(PaddleVlEngine.LayoutDirectory, "inference.pdiparams"), 135_557_882);
        var coldIncremental = (long)(layoutBytes * 1.5) + 384 * MiB;
        var warmIncremental = (long)(layoutBytes * 0.5) + 160 * MiB;

        if (backend == ComputeBackend.NativeCpu)
        {
            var weights = FileBytesOr(Path.Combine(ModelDirectory, "model.safetensors"), 1_917_255_968);
            // Native Paddle initialization has been observed to hold several weight copies.
            var standing = checked(weights * 3 + 768 * MiB);
            return new PaddleVlRuntimePlan(
                backend, "native-cpu", 0, 1, 0, 0, "n/a", "n/a", 0, 0, false, false,
                weights, layoutBytes, 0, standing, standing, coldIncremental, warmIncremental,
                $"native weights {weights / 1073741824d:F2} GiB ×3 + 768 MiB runtime overhead; recognition pipeline derived from PP-DocLayoutV4 params ({layoutBytes / (1024d * 1024d):F0} MiB)");
        }

        var modelBytes = checked(ggufBytes + mmprojBytes);
        var arch = ReadTextArchitecture();
        // Single-user workbench: one slot, reduced batch/ubatch, and q8_0 KV cache.
        // Context stays 4096: lowering to 2048 only saved ~37 MiB at startup and risked
        // truncating ~1039-token page prompts plus up to 2048 generated tokens.
        // Low-memory mode (YELLOW / "Run with lowest-memory settings") lowers the
        // context and batch sizes. Normal GREEN runs keep 4096/512/256.
        var contextSize = lowMemory ? 2048 : 4096;
        const int parallelSlots = 1;
        var batchSize = lowMemory ? 128 : 512;
        var uBatchSize = lowMemory ? 64 : 256;
        const string cacheK = "q8_0";
        const string cacheV = "q8_0";
        // Measured on the local runtime: --image-max-tokens 512 neither changed startup
        // footprint nor reduced the 1039-token page prompt, so keep the upstream
        // preprocessor limit instead of silently lowering recognition resolution.
        const int imageMaxTokens = 0;
        var memoryProfile = lowMemory ? "lowest-memory" : "balanced-low-memory";
        var gpuLayers = backend is ComputeBackend.Cuda or ComputeBackend.Vulkan ? 99 : 0;

        var kvBytes = (long)(contextSize * (double)arch.Layers * arch.KvHeads * arch.HeadDim * 2 * Q8_0BytesPerElement);
        // Measured on the local 16 GB machine (llama.cpp b13435 CPU): resident working set is
        // about 0.95x the mapped model files; private/commit is about 0.72x plus KV and runtime.
        var computePhysical = (64L + 16L * uBatchSize / 256) * MiB; // compute scratch for batch/ubatch
        var pythonIdle = 64 * MiB;
        var standingPhysical = (long)(modelBytes * 0.95) + kvBytes + computePhysical + pythonIdle;
        var standingCommit = (long)(modelBytes * 0.72) + kvBytes + 96 * MiB + pythonIdle;
        // Mmap stays enabled (default). --load-mode none / --no-mmap would copy weights into
        // private memory; --mlock would prevent Windows from reclaiming them under pressure.
        const bool useMmap = true;
        const bool lockMemory = false;

        return new PaddleVlRuntimePlan(
            backend, memoryProfile, contextSize, parallelSlots, batchSize, uBatchSize, cacheK, cacheV,
            imageMaxTokens, gpuLayers, useMmap, lockMemory,
            modelBytes, layoutBytes, kvBytes, standingPhysical, standingCommit,
            coldIncremental, warmIncremental,
            $"online model files {modelBytes / 1073741824d:F2} GiB (GGUF + mmproj); {arch.Layers} layers × {arch.KvHeads} KV heads × {arch.HeadDim} dim → KV {kvBytes / (1024d * 1024d):F1} MiB at ctx {contextSize} ({cacheK}); " +
            $"mmap-resident standing WS={standingPhysical / 1073741824d:F2} GiB, commit={standingCommit / 1073741824d:F2} GiB; " +
            $"first recognition pipeline incremental {coldIncremental / 1073741824d:F2} GiB derived from PP-DocLayoutV4 params {layoutBytes / (1024d * 1024d):F0} MiB, warm page incremental {warmIncremental / (1024d * 1024d):F0} MiB");
    }

    public static PaddleVlMemoryRequirement StartupRequirement(PaddleVlRuntimePlan plan, HardwareProfile hw) =>
        new(PaddleVlMemoryStage.Startup,
            plan.StandingPhysicalBytes, plan.StandingCommitBytes,
            hw.AdaptiveSafeReserveBytes, hw.AdaptiveCommitReserveBytes,
            hw.AvailablePhysicalRamBytes, hw.AvailableCommitBytes);

    public static PaddleVlMemoryRequirement RecognitionRequirement(PaddleVlRuntimePlan plan, HardwareProfile hw, bool pipelineWarm) =>
        new(PaddleVlMemoryStage.Recognition,
            pipelineWarm ? plan.WarmRecognitionIncrementalBytes : plan.ColdRecognitionIncrementalBytes,
            pipelineWarm ? plan.WarmRecognitionIncrementalBytes : plan.ColdRecognitionIncrementalBytes,
            hw.AdaptiveSafeReserveBytes, hw.AdaptiveCommitReserveBytes,
            hw.AvailablePhysicalRamBytes, hw.AvailableCommitBytes);

    public static void RequireStartup(PaddleVlRuntimePlan plan, HardwareProfile hw)
    {
        var requirement = StartupRequirement(plan, hw);
        if (!requirement.Ok)
            throw new PaddleVlMemoryException(requirement, "PaddleOCR-VL startup memory admission failed.");
    }

    public static void RequireRecognition(PaddleVlRuntimePlan plan, HardwareProfile hw, bool pipelineWarm)
    {
        var requirement = RecognitionRequirement(plan, hw, pipelineWarm);
        if (!requirement.Ok)
            throw new PaddleVlMemoryException(requirement, "PaddleOCR-VL recognition memory admission failed.");
    }

    public static string FormatGiB(long bytes) => (bytes / 1073741824d).ToString("F2") + " GB";
    public static string FormatMiB(long bytes) => (bytes / (1024d * 1024d)).ToString("F0") + " MB";

    public static string DescribePlan(PaddleVlRuntimePlan plan, HardwareProfile hw) =>
        $"{plan.MemoryProfile} profile · {plan.ShortSettings} · estimated engine {FormatGiB(plan.StandingPhysicalBytes)} RAM / {FormatGiB(plan.StandingCommitBytes)} commit, " +
        $"first recognition +{FormatGiB(plan.ColdRecognitionIncrementalBytes)}, warm page +{FormatMiB(plan.WarmRecognitionIncrementalBytes)} · " +
        $"system {FormatGiB(hw.AvailablePhysicalRamBytes)} free RAM, {FormatGiB(hw.AvailableCommitBytes)} free commit, reserves {FormatGiB(hw.AdaptiveSafeReserveBytes)} RAM / {FormatGiB(hw.AdaptiveCommitReserveBytes)} commit";
}
