using Microsoft.Win32;

namespace Moss.Native;

/// <summary>Result of checking whether Windows can grow the pagefile under memory pressure.</summary>
public sealed record PagefileCheck(bool Ok, bool CanGrow, string Message);

/// <summary>
/// Reads the configured pagefile list and warns when every pagefile has a fixed
/// maximum size, because Windows then cannot expand commit memory under pressure.
/// </summary>
public static class PagefilePolicy
{
    const string MemoryManagementKey = @"SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management";

    /// <summary>Parses pagefile entries in Windows' "path initialMB maxMB" format.</summary>
    public static PagefileCheck ParseEntries(IEnumerable<string>? entries)
    {
        var list = (entries ?? []).Where(e => !string.IsNullOrWhiteSpace(e)).ToList();
        if (list.Count == 0)
            return new(true, true, "Pagefile: system-managed (Windows can grow commit memory).");
        var fixedSizes = new List<int>();
        foreach (var entry in list)
        {
            var parts = entry.Trim().Split(' ', StringSplitOptions.RemoveEmptyEntries);
            if (parts.Length < 3) continue;
            if (!int.TryParse(parts[^1], out var maxMb))
                return new(true, true, "Pagefile: status unavailable (unrecognized entry).");
            if (maxMb <= 0)
                return new(true, true, "Pagefile: growable (at least one pagefile is system-managed).");
            fixedSizes.Add(maxMb);
        }
        if (fixedSizes.Count == 0)
            return new(true, true, "Pagefile: system-managed (Windows can grow commit memory).");
        var total = fixedSizes.Sum();
        return new(false, false,
            $"Pagefile is fixed at a {total} MB maximum. Windows cannot grow commit memory under pressure; " +
            "enable a system-managed pagefile or raise the maximum size in System Properties > Advanced > Performance.");
    }

    public static PagefileCheck Check()
    {
        try
        {
            using var key = Registry.LocalMachine.OpenSubKey(MemoryManagementKey);
            if (key?.GetValue("PagingFiles") is string[] entries)
                return ParseEntries(entries);
            return new(true, true, "Pagefile: system-managed (Windows can grow commit memory).");
        }
        catch (Exception ex)
        {
            return new(true, true, "Pagefile: status unavailable (" + ex.Message + ").");
        }
    }
}
