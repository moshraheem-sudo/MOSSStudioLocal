using System.IO;
using System.Runtime.InteropServices;

namespace Moss.Native;

/// <summary>Supported compute backends for hardware-adaptive OCR inference.</summary>
public enum ComputeBackend
{
    Auto,
    NativeCpu,
    LlamaCppCpu,
    Cuda,
    Vulkan
}

/// <summary>Snapshot of the current machine's hardware capabilities.</summary>
public sealed record HardwareProfile(
    string Architecture,
    int LogicalCores,
    long TotalPhysicalRamBytes,
    long AvailablePhysicalRamBytes,
    long AvailableCommitBytes,
    bool HasCudaDriver,
    bool HasVulkanLoader,
    int RecommendedCpuThreads,
    long AdaptiveSafeReserveBytes,
    long AdaptiveCommitReserveBytes,
    bool IsSimulated = false,
    long TotalCommitBytes = 0)
{
    // A display driver or Vulkan loader alone does not establish that a model
    // and its runtime can execute on the GPU. Auto uses a verified CPU path
    // until an inference-tested GPU profile is available.
    public ComputeBackend RecommendedBackend => ComputeBackend.LlamaCppCpu;

    public string Summary =>
        $"{Architecture} · {LogicalCores} cores · {TotalPhysicalRamBytes / 1073741824d:F1} GB RAM ({AvailablePhysicalRamBytes / 1073741824d:F1} GB free) · " +
        $"CUDA: {(HasCudaDriver ? "detected" : "no")} · Vulkan: {(HasVulkanLoader ? "detected" : "no")}" +
        (IsSimulated ? " · simulated profile" : "");
}

/// <summary>Dynamic hardware detection and backend selection with no hardcoded host specs.</summary>
public static class HardwareBackend
{
    const long MiB = 1024L * 1024;

    /// <summary>
    /// Test-only hardware profile overrides. These allow the same binary to be
    /// exercised against simulated 8 GB / low-memory computers without changing
    /// production reserves or detection on a real machine:
    /// MDOCR_SIM_TOTAL_RAM_MB, MDOCR_SIM_AVAIL_RAM_MB, MDOCR_SIM_TOTAL_COMMIT_MB,
    /// MDOCR_SIM_AVAIL_COMMIT_MB, MDOCR_SIM_CORES.
    /// </summary>
    static long? EnvLong(string name)
    {
        var raw = Environment.GetEnvironmentVariable(name);
        if (string.IsNullOrWhiteSpace(raw)) return null;
        return long.TryParse(raw.Trim(), System.Globalization.NumberStyles.Integer,
            System.Globalization.CultureInfo.InvariantCulture, out var value) && value >= 0 ? value : null;
    }

    public static HardwareProfile Detect()
    {
        var memory = new MemoryStatusEx { Length = (uint)Marshal.SizeOf<MemoryStatusEx>() };
        var ok = GlobalMemoryStatusEx(ref memory);
        var totalRam = ok ? checked((long)memory.TotalPhysical) : 0L;
        var availRam = ok ? checked((long)memory.AvailablePhysical) : 0L;
        var totalCommit = ok ? checked((long)memory.TotalPageFile) : 0L;
        var availCommit = ok ? checked((long)memory.AvailablePageFile) : 0L;
        var cores = Math.Max(1, Environment.ProcessorCount);

        var simTotalMb = EnvLong("MDOCR_SIM_TOTAL_RAM_MB");
        var simAvailMb = EnvLong("MDOCR_SIM_AVAIL_RAM_MB");
        var simTotalCommitMb = EnvLong("MDOCR_SIM_TOTAL_COMMIT_MB");
        var simAvailCommitMb = EnvLong("MDOCR_SIM_AVAIL_COMMIT_MB");
        var simCores = EnvLong("MDOCR_SIM_CORES");
        var simulated = simTotalMb is not null || simAvailMb is not null ||
                        simTotalCommitMb is not null || simAvailCommitMb is not null || simCores is not null;
        if (simulated)
        {
            if (simTotalMb is not null) totalRam = simTotalMb.Value * MiB;
            if (simAvailMb is not null) availRam = simAvailMb.Value * MiB;
            else if (simTotalMb is not null) availRam = (long)(totalRam * 0.55);
            if (simTotalCommitMb is not null) totalCommit = simTotalCommitMb.Value * MiB;
            else if (simTotalMb is not null && totalCommit <= 0) totalCommit = totalRam + 4L * 1024 * MiB;
            if (simAvailCommitMb is not null) availCommit = simAvailCommitMb.Value * MiB;
            else if (simTotalMb is not null) availCommit = (long)(Math.Max(totalCommit, totalRam) * 0.75);
            if (simCores is > 0) cores = (int)Math.Min(int.MaxValue, simCores.Value);
        }

        var hasCuda = HasSystemLibrary("nvcuda.dll");
        var hasVulkan = HasSystemLibrary("vulkan-1.dll");

        // Leave headroom for OS/UI while scaling conservatively on multi-core machines.
        var threads = cores <= 2 ? 1 : Math.Clamp(cores / 2, 2, 8);

        // Adaptive Safe Mode reserve: 15% of total RAM, capped at 3.18 GiB.
        // Commit is the primary limit; physical reserve stays small so tiny
        // shortfalls degrade to low-memory mode instead of blocking work.
        var reserve = totalRam > 0
            ? Math.Min(3180L * MiB, (long)(totalRam * 0.15))
            : 1024L * MiB;
        var commitReserve = totalCommit > 0
            ? Math.Min(3180L * MiB, (long)(totalCommit * 0.15))
            : 1024L * MiB;

        return new HardwareProfile(
            RuntimeInformation.OSArchitecture.ToString(),
            cores,
            totalRam,
            availRam,
            availCommit,
            hasCuda,
            hasVulkan,
            threads,
            reserve,
            commitReserve,
            simulated,
            totalCommit);
    }

    public static ComputeBackend ResolveBackend(ComputeBackend requested, HardwareProfile? profile = null)
    {
        var hw = profile ?? Detect();
        return requested switch
        {
            ComputeBackend.Auto => FindLlamaServer(ComputeBackend.LlamaCppCpu) is not null
                ? ComputeBackend.LlamaCppCpu : ComputeBackend.NativeCpu,
            ComputeBackend.Cuda => hw.HasCudaDriver && FindLlamaServer(ComputeBackend.Cuda) is not null
                ? ComputeBackend.Cuda : throw new PlatformNotSupportedException("A compatible CUDA driver and dedicated llama.cpp CUDA runtime are required."),
            ComputeBackend.Vulkan => hw.HasVulkanLoader && FindLlamaServer(ComputeBackend.Vulkan) is not null
                ? ComputeBackend.Vulkan : throw new PlatformNotSupportedException("A compatible Vulkan device and dedicated llama.cpp Vulkan runtime are required."),
            _ => requested
        };
    }

    public static string? FindLlamaServer(ComputeBackend backend)
    {
        var candidates = new List<string>();
        var data = ModelRegistry.DataDirectory;

        // Backend-specific runtime folders under data/runtimes or data/runtime.
        if (backend == ComputeBackend.Cuda)
        {
            candidates.Add(Path.Combine(data, "runtimes", "llama-cpp-cuda", "llama-server.exe"));
            candidates.Add(Path.Combine(data, "runtime", "llama-cpp", "cuda", "llama-server.exe"));
            return candidates.FirstOrDefault(File.Exists);
        }
        else if (backend == ComputeBackend.Vulkan)
        {
            candidates.Add(Path.Combine(data, "runtimes", "llama-cpp-vulkan", "llama-server.exe"));
            candidates.Add(Path.Combine(data, "runtime", "llama-cpp", "vulkan", "llama-server.exe"));
            return candidates.FirstOrDefault(File.Exists);
        }

        // Shared CPU fallback locations (pinned b13435-cpu first, then generic/legacy).
        candidates.Add(Path.Combine(data, "runtimes", "llama-cpp", "b13435-cpu", "llama-server.exe"));
        candidates.Add(Path.Combine(data, "runtimes", "llama-cpp-cpu", "llama-server.exe"));
        candidates.Add(Path.Combine(data, "runtime", "llama-cpp", "b13159-cpu", "llama-server.exe"));
        candidates.Add(Path.Combine(data, "runtime", "llama-cpp", "cpu", "llama-server.exe"));

        return candidates.FirstOrDefault(File.Exists);
    }

    static bool HasSystemLibrary(string dllName)
    {
        try
        {
            var sys = Environment.SystemDirectory;
            return File.Exists(Path.Combine(sys, dllName));
        }
        catch { return false; }
    }

    [StructLayout(LayoutKind.Sequential)]
    struct MemoryStatusEx
    {
        public uint Length;
        public uint MemoryLoad;
        public ulong TotalPhysical;
        public ulong AvailablePhysical;
        public ulong TotalPageFile;
        public ulong AvailablePageFile;
        public ulong TotalVirtual;
        public ulong AvailableVirtual;
        public ulong AvailableExtendedVirtual;
    }

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool GlobalMemoryStatusEx(ref MemoryStatusEx buffer);
}
