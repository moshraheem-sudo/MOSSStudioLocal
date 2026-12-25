using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;

namespace Moss.Native;

/// <summary>Memory pressure tiers used right before each OCR run and during a run.</summary>
public enum MemoryTier
{
    Green,
    Yellow,
    Orange,
    Red
}

/// <summary>User-selected memory policy. Balanced is the default.</summary>
public enum MemoryMode
{
    Safe,
    Balanced,
    Aggressive
}

/// <summary>Point-in-time memory readings. Tests supply these values directly.</summary>
public sealed record MemoryReadings(
    long TotalPhysicalBytes,
    long AvailablePhysicalBytes,
    long TotalCommitBytes,
    long AvailableCommitBytes,
    bool IsSimulated = false)
{
    public static MemoryReadings FromHardware(HardwareProfile hw) =>
        new(hw.TotalPhysicalRamBytes, hw.AvailablePhysicalRamBytes, hw.TotalCommitBytes, hw.AvailableCommitBytes, hw.IsSimulated);

    public static MemoryReadings Detect() => FromHardware(HardwareBackend.Detect());
}

/// <summary>Reduced settings used when memory is tight. Never changes OCR accuracy code paths.</summary>
public sealed record LowMemorySettings(
    int ContextSize,
    int BatchSize,
    int UBatchSize,
    int ParallelWorkers,
    double ImageScale,
    bool UseMmap,
    bool ReleaseOtherModels)
{
    public static readonly LowMemorySettings Normal = new(4096, 512, 256, 1, 1.0, true, true);
    public static readonly LowMemorySettings Lowest = new(2048, 128, 64, 1, 0.75, true, true);
}

/// <summary>Decision returned by the tiered memory policy.</summary>
public sealed record MemoryDecision(
    MemoryTier Tier,
    bool Allowed,
    bool UseLowMemorySettings,
    long RequiredRamBytes,
    long RequiredCommitBytes,
    long AvailableRamBytes,
    long AvailableCommitBytes,
    long ShortfallBytes,
    long ReserveBytes,
    string Message,
    LowMemorySettings Settings)
{
    public bool NeedsUserChoice => Tier == MemoryTier.Orange && !Allowed;
}

/// <summary>
/// Adaptive, tiered memory policy. A tiny shortfall (for example 30 MB) never
/// blocks extraction. It runs with low-memory settings, retries once after
/// trimming, and refuses only when memory or commit is critically low.
/// </summary>
public static class MemoryAdmission
{
    public const long MiB = 1024L * 1024;
    public const long GiB = 1024L * MiB;
    public const long CriticalFreeRamBytes = 600 * MiB;
    public const long DiskWarnFreeBytes = 20 * GiB;
    public const long ReserveCapBytes = 3180 * MiB;

    public static long AdaptiveReserveBytes(long totalPhysicalBytes) =>
        totalPhysicalBytes > 0
            ? Math.Min(ReserveCapBytes, (long)(totalPhysicalBytes * 0.15))
            : 1024 * MiB;

    public static long AdaptiveCommitReserveBytes(long totalCommitBytes) =>
        totalCommitBytes > 0
            ? Math.Min(ReserveCapBytes, (long)(totalCommitBytes * 0.15))
            : 1024 * MiB;

    /// <summary>Small-shortfall tolerance for each mode: percent of requirement, or the byte floor.</summary>
    public static (double Percent, long Floor) ToleranceFor(MemoryMode mode) => mode switch
    {
        MemoryMode.Safe => (0.10, 512 * MiB),
        MemoryMode.Aggressive => (0.40, 1536 * MiB),
        _ => (0.25, 1024 * MiB)
    };

    /// <summary>Workload estimate derived from the engine and the actual image size.</summary>
    public static long EstimateWorkloadBytes(string engine, int imageWidth, int imageHeight, MemoryMode mode)
    {
        var megaPixels = Math.Max(0.1, (imageWidth > 0 ? imageWidth : 2480) * (double)(imageHeight > 0 ? imageHeight : 3508) / 1_000_000d);
        var key = (engine ?? "").ToLowerInvariant();
        double baseMb = key switch
        {
            "paddleocr-vl" => 1900,
            "waraqa" => 450,
            "rapidocr" => 260,
            "pp-ocrv6-tiny" or "sq-tiny" or "pp-ocrv5" => 380,
            "nuqta-4b" => 4096,
            "nuqta-0.8b" => 1024,
            _ => 500
        };
        double perMpMb = key switch
        {
            "paddleocr-vl" => 32,
            "waraqa" => 16,
            "rapidocr" => 12,
            "nuqta-4b" or "nuqta-0.8b" => 24,
            _ => 14
        };
        var modeScale = mode switch { MemoryMode.Safe => 1.15, MemoryMode.Aggressive => 0.90, _ => 1.0 };
        return (long)((baseMb + megaPixels * perMpMb) * MiB * modeScale);
    }

    /// <summary>Optional fixed engine standing cost (for example the derived PaddleOCR-VL plan).</summary>
    public static long WorkloadBytes(string engine, int imageWidth, int imageHeight, MemoryMode mode, long? standingBytes = null)
    {
        if (standingBytes is > 0) return standingBytes.Value;
        return EstimateWorkloadBytes(engine, imageWidth, imageHeight, mode);
    }

    public static MemoryDecision Decide(MemoryReadings r, long workloadBytes, MemoryMode mode = MemoryMode.Balanced, bool tryAnywayWhenSmall = true, string engine = "OCR")
    {
        var reserve = AdaptiveReserveBytes(r.TotalPhysicalBytes);
        var commitReserve = AdaptiveCommitReserveBytes(r.TotalCommitBytes > 0 ? r.TotalCommitBytes : r.TotalPhysicalBytes + 4 * GiB);
        var requiredRam = checked(workloadBytes + reserve);
        var requiredCommit = checked(workloadBytes + commitReserve);
        var shortfall = Math.Max(0, requiredRam - r.AvailablePhysicalBytes);
        var commitShortfall = Math.Max(0, requiredCommit - r.AvailableCommitBytes);
        var (tolerancePercent, toleranceFloor) = ToleranceFor(mode);
        var yellowLimit = Math.Max((long)(requiredRam * tolerancePercent), toleranceFloor);

        static string Gb(long bytes) => (bytes / (double)GiB).ToString("F2") + " GB";
        static string Mb(long bytes) => (bytes / (double)MiB).ToString("F0") + " MB";

        // RED: memory readings unavailable, free RAM critically low, or commit nearly exhausted.
        if (r.AvailablePhysicalBytes <= 0)
        {
            return new(MemoryTier.Red, false, false, requiredRam, requiredCommit, r.AvailablePhysicalBytes, r.AvailableCommitBytes,
                shortfall, reserve,
                $"{engine} needs about {Gb(requiredRam)} free RAM (commit {Gb(requiredCommit)}). Windows did not report available memory. " +
                $"Required RAM/commit: {Gb(requiredRam)}/{Gb(requiredCommit)}; available: {Gb(r.AvailablePhysicalBytes)}/{Gb(r.AvailableCommitBytes)}; " +
                $"shortfall: {Mb(shortfall)} RAM/{Mb(commitShortfall)} commit; mode: {mode}; tier: RED. Close other applications and retry, or use a lighter engine.",
                LowMemorySettings.Normal);
        }
        if (r.AvailablePhysicalBytes < CriticalFreeRamBytes)
        {
            return new(MemoryTier.Red, false, false, requiredRam, requiredCommit, r.AvailablePhysicalBytes, r.AvailableCommitBytes,
                shortfall, reserve,
                $"Free RAM is critically low ({Mb(r.AvailablePhysicalBytes)}). Required RAM/commit: {Gb(requiredRam)}/{Gb(requiredCommit)}; " +
                $"available: {Gb(r.AvailablePhysicalBytes)}/{Gb(r.AvailableCommitBytes)}; shortfall: {Mb(shortfall)} RAM/{Mb(commitShortfall)} commit; " +
                $"mode: {mode}; tier: RED. Close other applications, then retry. Safe Mode reserve is preserved.",
                LowMemorySettings.Normal);
        }
        if (r.TotalCommitBytes > 0 && (r.AvailableCommitBytes < commitReserve || commitShortfall > Math.Max((long)(requiredCommit * tolerancePercent), 256 * MiB)))
        {
            return new(MemoryTier.Red, false, false, requiredRam, requiredCommit, r.AvailablePhysicalBytes, r.AvailableCommitBytes,
                shortfall, reserve,
                $"Free commit is nearly exhausted ({Gb(r.AvailableCommitBytes)} of {Gb(requiredCommit)} needed). Required RAM/commit: {Gb(requiredRam)}/{Gb(requiredCommit)}; " +
                $"available: {Gb(r.AvailablePhysicalBytes)}/{Gb(r.AvailableCommitBytes)}; shortfall: {Mb(shortfall)} RAM/{Mb(commitShortfall)} commit; " +
                $"mode: {mode}; tier: RED. Close other applications, then retry. Safe Mode reserve is preserved.",
                LowMemorySettings.Normal);
        }

        if (shortfall == 0 && commitShortfall == 0)
            return new(MemoryTier.Green, true, false, requiredRam, requiredCommit, r.AvailablePhysicalBytes, r.AvailableCommitBytes,
                0, reserve,
                $"{engine}: enough memory ({Gb(r.AvailablePhysicalBytes)} free RAM; need about {Gb(requiredRam)}). " +
                $"Required RAM/commit: {Gb(requiredRam)}/{Gb(requiredCommit)}; available: {Gb(r.AvailablePhysicalBytes)}/{Gb(r.AvailableCommitBytes)}; " +
                $"shortfall: 0; mode: {mode}; tier: GREEN.",
                LowMemorySettings.Normal);

        if (shortfall <= yellowLimit && commitShortfall == 0)
        {
            if (tryAnywayWhenSmall || mode == MemoryMode.Aggressive)
                return new(MemoryTier.Yellow, true, true, requiredRam, requiredCommit, r.AvailablePhysicalBytes, r.AvailableCommitBytes,
                    shortfall, reserve,
                    $"Memory is short by {Mb(shortfall)}. Running {engine} with low-memory settings (Safe Mode reserve is kept). " +
                    $"Required RAM/commit: {Gb(requiredRam)}/{Gb(requiredCommit)}; available: {Gb(r.AvailablePhysicalBytes)}/{Gb(r.AvailableCommitBytes)}; " +
                    $"shortfall: {Mb(shortfall)} RAM/{Mb(commitShortfall)} commit; mode: {mode}; tier: YELLOW.",
                    LowMemorySettings.Lowest);
            return new(MemoryTier.Orange, false, false, requiredRam, requiredCommit, r.AvailablePhysicalBytes, r.AvailableCommitBytes,
                shortfall, reserve,
                $"Memory is short by {Mb(shortfall)} and automatic low-memory mode is off. Choose how to continue. " +
                $"Required RAM/commit: {Gb(requiredRam)}/{Gb(requiredCommit)}; available: {Gb(r.AvailablePhysicalBytes)}/{Gb(r.AvailableCommitBytes)}; " +
                $"shortfall: {Mb(shortfall)} RAM/{Mb(commitShortfall)} commit; mode: {mode}; tier: ORANGE.",
                LowMemorySettings.Lowest);
        }

        return new(MemoryTier.Orange, false, false, requiredRam, requiredCommit, r.AvailablePhysicalBytes, r.AvailableCommitBytes,
            shortfall, reserve,
            $"Memory is short by {Mb(shortfall)} ({Gb(r.AvailablePhysicalBytes)} free RAM; need about {Gb(requiredRam)}). Choose how to continue. " +
            $"Required RAM/commit: {Gb(requiredRam)}/{Gb(requiredCommit)}; available: {Gb(r.AvailablePhysicalBytes)}/{Gb(r.AvailableCommitBytes)}; " +
            $"shortfall: {Mb(shortfall)} RAM/{Mb(commitShortfall)} commit; mode: {mode}; tier: ORANGE.",
            LowMemorySettings.Lowest);
    }

    /// <summary>Friendly tier names for the notice line.</summary>
    public static string TierLabel(MemoryTier tier) => tier switch
    {
        MemoryTier.Green => "GREEN",
        MemoryTier.Yellow => "YELLOW",
        MemoryTier.Orange => "ORANGE",
        _ => "RED"
    };

    /// <summary>Top memory-using processes for RED diagnostics. Never kills them.</summary>
    public static IReadOnlyList<string> TopMemoryProcesses(int count = 5)
    {
        var list = new List<string>();
        try
        {
            foreach (var group in Process.GetProcesses()
                .Select(p =>
                {
                    try { return (Name: p.ProcessName, Bytes: p.WorkingSet64); }
                    catch { return (Name: "", Bytes: 0L); }
                    finally { try { p.Dispose(); } catch { } }
                })
                .Where(p => p.Bytes > 0)
                .GroupBy(p => p.Name)
                .Select(g => (Name: g.Key, Bytes: g.Sum(x => x.Bytes)))
                .OrderByDescending(p => p.Bytes)
                .Take(Math.Max(1, count)))
                list.Add($"{group.Name} {group.Bytes / (double)MiB:F0} MB");
        }
        catch { }
        return list;
    }
}

/// <summary>One automatic recovery attempt: trim working sets, collect, clear caches, then re-check.</summary>
public sealed class MemoryRecovery
{
    readonly HashSet<string> _done = new(StringComparer.OrdinalIgnoreCase);

    /// <summary>Returns true when the run key has not been retried yet.</summary>
    public bool Begin(string runKey)
    {
        if (_done.Contains(runKey)) return false;
        _done.Add(runKey);
        return true;
    }

    public static void TrimWorkingSets(int ownPid = 0)
    {
        // Trimming unrelated applications is intrusive and cannot be used as
        // an admission shortcut. Worker owners unload their own idle engines.
        try
        {
            using var process = Process.GetProcessById(ownPid > 0 ? ownPid : Environment.ProcessId);
            EmptyWorkingSet(process.Handle);
        }
        catch { }
        try { GC.Collect(); GC.WaitForPendingFinalizers(); GC.Collect(); } catch { }
    }

    /// <summary>
    /// Retries once after trimming. Returns the re-read decision; the retry is
    /// idempotent per run key, so a second call returns the same readings without trimming again.
    /// </summary>
    public MemoryDecision RetryOnce(string runKey, Func<MemoryReadings> read, Func<MemoryReadings, MemoryDecision> decide, Action? trim = null)
    {
        if (!Begin(runKey) || read is null || decide is null) return decide!(read!());
        try { (trim ?? (() => TrimWorkingSets()))(); } catch { }
        var after = read();
        return decide(after);
    }

    [DllImport("psapi.dll", SetLastError = true)]
    static extern bool EmptyWorkingSet(IntPtr hProcess);
}

/// <summary>Continuous mid-run memory check (called every 1-2 s).</summary>
public enum MidRunAction
{
    None,
    ReduceAndResume,
    SavePartialAndStop
}

public sealed class MidRunMemoryGuard
{
    readonly long _criticalFreeRamBytes;
    bool _reduced;
    int _ticks;

    public MidRunMemoryGuard(long criticalFreeRamBytes = MemoryAdmission.CriticalFreeRamBytes) =>
        _criticalFreeRamBytes = criticalFreeRamBytes;

    public int Ticks => _ticks;
    public bool Reduced => _reduced;

    /// <summary>Readings below the critical RAM line request one reduction, then a partial save.</summary>
    public MidRunAction Tick(MemoryReadings readings, bool canReduce = true)
    {
        _ticks++;
        if (readings.AvailablePhysicalBytes <= 0 || readings.AvailablePhysicalBytes >= _criticalFreeRamBytes)
            return MidRunAction.None;
        if (canReduce && !_reduced)
        {
            _reduced = true;
            return MidRunAction.ReduceAndResume;
        }
        return MidRunAction.SavePartialAndStop;
    }

    public void Reset()
    {
        _reduced = false;
        _ticks = 0;
    }
}

/// <summary>Saves completed text before a memory failure so no work is lost.</summary>
public static class PartialResultStore
{
    public static string Save(string directory, string label, string text, string? reason = null)
    {
        if (string.IsNullOrWhiteSpace(text)) return "";
        Directory.CreateDirectory(directory);
        var safe = string.Join("_", (label ?? "result").Split(Path.GetInvalidFileNameChars(), StringSplitOptions.RemoveEmptyEntries));
        if (safe.Length > 40) safe = safe[..40];
        var path = Path.Combine(directory, $"partial-{safe}-{DateTime.Now:yyyyMMdd-HHmmss}.txt");
        var header = $"PARTIAL RESULT · {label} · {DateTime.Now:yyyy-MM-dd HH:mm:ss}" +
                     (string.IsNullOrWhiteSpace(reason) ? "" : $" · {reason}") + Environment.NewLine + Environment.NewLine;
        File.WriteAllText(path, header + text, new System.Text.UTF8Encoding(false));
        return path;
    }

    public static string DefaultDirectory(string dataDirectory) => Path.Combine(dataDirectory, "partial-results");
}

/// <summary>Disk and temp/cache folder checks.</summary>
public sealed record DiskCheckResult(bool Ok, long FreeBytes, string DriveRoot, string Message);

public static class TempCache
{
    public static DiskCheckResult CheckDrive(string path)
    {
        try
        {
            var root = Path.GetPathRoot(Path.GetFullPath(path)) ?? "";
            var drive = new DriveInfo(root);
            var free = drive.AvailableFreeSpace;
            var ok = free >= MemoryAdmission.DiskWarnFreeBytes;
            var msg = ok
                ? $"Disk {root.TrimEnd('\\')} has {free / (double)MemoryAdmission.GiB:F1} GB free."
                : $"Disk {root.TrimEnd('\\')} has only {free / (double)MemoryAdmission.GiB:F1} GB free. Free at least 20 GB so temp files and the cache can grow.";
            return new(ok, free, root, msg);
        }
        catch (Exception ex)
        {
            return new(false, 0, "", "Disk check failed: " + ex.Message);
        }
    }

    /// <summary>Default cache/temp folder: a non-system fixed drive with space, otherwise the system temp folder.</summary>
    public static string ChooseDefault(IEnumerable<(string Root, bool IsSystem, bool IsReady, long FreeBytes)> drives, string systemTemp)
    {
        var best = drives.Where(d => d.IsReady && !d.IsSystem).OrderByDescending(d => d.FreeBytes).FirstOrDefault();
        return best.Root is not null && best.FreeBytes > MemoryAdmission.DiskWarnFreeBytes
            ? Path.Combine(best.Root, "MossOcrTemp")
            : systemTemp;
    }

    public static string ChooseDefaultFromMachine()
    {
        try
        {
            var systemRoot = Path.GetPathRoot(Environment.SystemDirectory) ?? "C:\\";
            var list = DriveInfo.GetDrives()
                .Where(d => d.DriveType == DriveType.Fixed)
                .Select(d =>
                {
                    try { return (d.RootDirectory.FullName, string.Equals(d.Name, systemRoot, StringComparison.OrdinalIgnoreCase), d.IsReady, d.IsReady ? d.AvailableFreeSpace : 0L); }
                    catch { return (d.RootDirectory.FullName, false, false, 0L); }
                });
            return ChooseDefault(list, Path.GetTempPath());
        }
        catch { return Path.GetTempPath(); }
    }

    /// <summary>Applies the chosen temp folder to this process (Path.GetTempPath reads TEMP/TMP).</summary>
    public static string Apply(string? configuredFolder, string? dataDirectory = null)
    {
        var folder = configuredFolder;
        if (string.IsNullOrWhiteSpace(folder) || !Directory.Exists(Path.GetDirectoryName(folder.TrimEnd('\\', '/')) ?? ""))
            folder = ChooseDefaultFromMachine();
        try
        {
            Directory.CreateDirectory(folder);
            Environment.SetEnvironmentVariable("TEMP", folder);
            Environment.SetEnvironmentVariable("TMP", folder);
            return folder;
        }
        catch { return Path.GetTempPath(); }
    }

    /// <summary>
    /// Clears only this application's temporary/cache folders (never models, runtimes,
    /// sessions or the user's data). In-use files are skipped; failures never throw.
    /// Returns the number of bytes freed.
    /// </summary>
    public static long ClearCacheFolders(string? dataDirectory, params string[] extraFolders)
    {
        long freed = 0;
        var roots = new List<string>();
        if (!string.IsNullOrWhiteSpace(dataDirectory))
        {
            var cache = Path.Combine(dataDirectory, "paddle-vl");
            roots.Add(Path.Combine(cache, "tmp"));
            roots.Add(Path.Combine(cache, "paddle-cache"));
            roots.Add(Path.Combine(cache, "cache"));
        }
        roots.AddRange((extraFolders ?? []).Where(f => !string.IsNullOrWhiteSpace(f)));
        foreach (var root in roots)
        {
            try
            {
                if (!Directory.Exists(root)) continue;
                foreach (var file in Directory.EnumerateFiles(root, "*", SearchOption.AllDirectories))
                {
                    try
                    {
                        var length = new FileInfo(file).Length;
                        File.Delete(file);
                        freed += length;
                    }
                    catch { /* in use: skip */ }
                }
                foreach (var dir in Directory.EnumerateDirectories(root, "*", SearchOption.AllDirectories)
                             .OrderByDescending(d => d.Length))
                {
                    try { if (!Directory.EnumerateFileSystemEntries(dir).Any()) Directory.Delete(dir); }
                    catch { }
                }
            }
            catch { }
        }
        return freed;
    }
}
