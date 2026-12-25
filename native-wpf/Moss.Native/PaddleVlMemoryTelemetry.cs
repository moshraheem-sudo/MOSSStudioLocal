using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace Moss.Native;

public sealed record ProcessMemorySample(
    string Role,
    int Pid,
    bool Running,
    long WorkingSetBytes,
    long PrivateBytes,
    long PeakWorkingSetBytes);

public sealed record PaddleVlMemoryReport(
    DateTimeOffset TimestampUtc,
    string EventName,
    string? Backend,
    string? Profile,
    bool Simulated,
    long TotalPhysicalBytes,
    long AvailablePhysicalBytes,
    long AvailableCommitBytes,
    long ReservePhysicalBytes,
    long ReserveCommitBytes,
    long? EstimatedStandingPhysicalBytes,
    long? EstimatedStandingCommitBytes,
    long? EstimatedRecognitionIncrementalBytes,
    IReadOnlyList<ProcessMemorySample> Processes,
    long CombinedWorkingSetBytes,
    long CombinedPrivateBytes,
    long CombinedPeakWorkingSetBytes,
    double? ElapsedSeconds,
    string? Outcome,
    string? Note);

/// <summary>Records measured application/engine memory snapshots for diagnostics and acceptance evidence.</summary>
public static class PaddleVlMemoryTelemetry
{
    static readonly object Gate = new();
    static readonly JsonSerializerOptions JsonOptions = new()
    {
        WriteIndented = false,
        Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
        DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull
    };

    public static string TelemetryPath =>
        Path.Combine(ModelRegistry.DataDirectory, "paddle-vl", "memory-telemetry.jsonl");

    public static ProcessMemorySample SampleProcess(string role, Process? process)
    {
        if (process is null) return new(role, 0, false, 0, 0, 0);
        try
        {
            var pid = process.Id;
            if (process.HasExited) return new(role, pid, false, 0, 0, 0);
            return new(role, pid, true,
                Math.Max(0, process.WorkingSet64),
                Math.Max(0, process.PrivateMemorySize64),
                Math.Max(0, process.PeakWorkingSet64));
        }
        catch
        {
            return new(role, 0, false, 0, 0, 0);
        }
    }

    public static readonly ProcessMemorySample EmptySample = new("unknown", 0, false, 0, 0, 0);

    public static PaddleVlMemoryReport Capture(
        HardwareProfile hw,
        PaddleVlRuntimePlan? plan,
        string eventName,
        IEnumerable<ProcessMemorySample> samples,
        double? elapsedSeconds = null,
        string? outcome = null,
        string? note = null)
    {
        var list = samples.ToList();
        return new PaddleVlMemoryReport(
            DateTimeOffset.UtcNow,
            eventName,
            plan?.Backend.ToString(),
            plan?.MemoryProfile,
            hw.IsSimulated,
            hw.TotalPhysicalRamBytes,
            hw.AvailablePhysicalRamBytes,
            hw.AvailableCommitBytes,
            hw.AdaptiveSafeReserveBytes,
            hw.AdaptiveCommitReserveBytes,
            plan?.StandingPhysicalBytes,
            plan?.StandingCommitBytes,
            plan is null ? null : plan.ColdRecognitionIncrementalBytes,
            list,
            list.Sum(s => s.WorkingSetBytes),
            list.Sum(s => s.PrivateBytes),
            list.Sum(s => s.PeakWorkingSetBytes),
            elapsedSeconds,
            outcome,
            note);
    }

    public static void Record(PaddleVlMemoryReport report)
    {
        try
        {
            var path = TelemetryPath;
            Directory.CreateDirectory(Path.GetDirectoryName(path)!);
            var line = JsonSerializer.Serialize(report, JsonOptions);
            lock (Gate) File.AppendAllText(path, line + Environment.NewLine, new UTF8Encoding(false));
        }
        catch { /* diagnostics must never break recognition */ }
        try { App.LogLine("PaddleVL.Memory " + FormatSummary(report)); } catch { }
    }

    public static string FormatSummary(PaddleVlMemoryReport report)
    {
        static string Gb(long bytes) => (bytes / 1073741824d).ToString("F2") + " GB";
        static string Mb(long bytes) => (bytes / (1024d * 1024d)).ToString("F0") + " MB";
        var parts = string.Join(" + ", report.Processes.Where(p => p.Running)
            .Select(p => $"{p.Role} {Mb(p.WorkingSetBytes)} WS/{Mb(p.PrivateBytes)} priv"));
        var text = $"{report.EventName}: combined {Mb(report.CombinedWorkingSetBytes)} WS/{Mb(report.CombinedPrivateBytes)} priv/peak {Mb(report.CombinedPeakWorkingSetBytes)} WS ({parts}); " +
                   $"system free {Gb(report.AvailablePhysicalBytes)} RAM/{Gb(report.AvailableCommitBytes)} commit; " +
                   $"reserves {Gb(report.ReservePhysicalBytes)}/{Gb(report.ReserveCommitBytes)}";
        if (report.ElapsedSeconds is > 0) text += $"; elapsed {report.ElapsedSeconds:F1} s";
        if (!string.IsNullOrWhiteSpace(report.Outcome)) text += "; " + report.Outcome;
        if (!string.IsNullOrWhiteSpace(report.Note)) text += "; " + report.Note;
        if (report.Simulated) text += " [simulated hardware profile]";
        return text;
    }
}
