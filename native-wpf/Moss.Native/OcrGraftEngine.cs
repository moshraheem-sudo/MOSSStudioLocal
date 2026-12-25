using System.Diagnostics;
using System.IO;
using System.Text;

namespace Moss.Native;

/// <summary>Locator backend selection for ocrgraft searchable-PDF generation.</summary>
public enum OcrGraftLocatorMode
{
    Auto,
    RapidOcr,
    MossArabic
}

/// <summary>Readiness snapshot for the optional experimental ocrgraft searchable-PDF module.</summary>
public sealed record OcrGraftStatus(
    bool RuntimePresent,
    string? PythonExe,
    string? UpstreamDirectory,
    bool TesseractReady,
    string TesseractDetail,
    string? LocatorModulePath,
    string? VersionNote)
{
    public bool IsReady => RuntimePresent && PythonExe is not null && UpstreamDirectory is not null;
}

/// <summary>
/// Independent optional post-processing module wrapping https://github.com/IamSmokeY/ocrgraft
/// (Apache-2.0, pinned commit c93db99abe88703684667932b4ef59f36b20cb4e).
/// Kept Experimental until Windows + Arabic RTL validation completes.
/// Uses --no-fill by default in strict mode so rough box-finder text is never injected.
/// </summary>
public static class OcrGraftEngine
{
    public const string PinnedCommit = "c93db99abe88703684667932b4ef59f36b20cb4e";
    public static bool IsExperimental => true;

    static readonly object ProbeLock = new();
    static (bool Ready, string Detail, string? Exe, string? Tessdata)? _tessProbe;

    public static string RuntimeDirectory =>
        Path.Combine(ModelRegistry.DataDirectory, "runtimes", "ocrgraft-py312");

    public static string? FindPythonExe()
    {
        // Relocatable standalone CPython lives at the runtime root (no pyvenv.cfg, no Scripts launcher).
        var portable = Path.Combine(RuntimeDirectory, "python.exe");
        if (File.Exists(portable)) return portable;
        var legacy = Path.Combine(RuntimeDirectory, "Scripts", "python.exe");
        return File.Exists(legacy) ? legacy : null;
    }

    public static string? FindUpstreamDirectory()
    {
        // Packaged output copies the locator adapter; the upstream package itself lives in the isolated runtime.
        foreach (var dir in SearchBases())
        {
            var p = Path.Combine(dir, "integration", "ocrgraft", "upstream");
            if (Directory.Exists(p)) return p;
            var installed = Path.Combine(dir, "ocrgraft", "upstream");
            if (Directory.Exists(installed)) return installed;
        }
        var site = Path.Combine(RuntimeDirectory, "Lib", "site-packages", "ocrgraft");
        return Directory.Exists(site) ? site : null;
    }

    public static string? FindLocatorModule()
    {
        foreach (var dir in SearchBases())
        {
            var p = Path.Combine(dir, "ocrgraft", "moss_arabic_locator.py");
            if (File.Exists(p)) return p;
            var legacy = Path.Combine(dir, "integration", "ocrgraft", "moss_arabic_locator.py");
            if (File.Exists(legacy)) return legacy;
        }
        return null;
    }

    static IEnumerable<string> SearchBases()
    {
        yield return AppContext.BaseDirectory;
        yield return ModelRegistry.DataDirectory;
        for (var dir = new DirectoryInfo(AppContext.BaseDirectory); dir is not null; dir = dir.Parent)
            yield return dir.FullName;
    }

    /// <summary>
    /// Verifies Tesseract by executing it, not by checking for a file name only.
    /// Requires an executable that runs and reports Arabic or English traineddata.
    /// </summary>
    public static (bool Ready, string Detail, string? Exe, string? Tessdata) ProbeTesseract()
    {
        lock (ProbeLock)
        {
            if (_tessProbe is { } cached) return cached;
        }
        var result = ProbeTesseractCore();
        lock (ProbeLock) _tessProbe = result;
        return result;
    }

    static (bool Ready, string Detail, string? Exe, string? Tessdata) ProbeTesseractCore()
    {
        var data = ModelRegistry.DataDirectory;
        var exeCandidates = new List<string>();
        try
        {
            var reg = ModelRegistry.TesseractExe;
            if (!string.IsNullOrWhiteSpace(reg)) exeCandidates.Add(reg);
        }
        catch { }
        exeCandidates.AddRange(new[]
        {
            Path.Combine(data, "runtimes", "tesseract", "tesseract.exe"),
            Path.Combine(data, "models", "Tesseract", "tesseract.exe"),
            Path.Combine(data, "models", "Tesseract-OCR", "tesseract.exe"),
            Path.Combine(data, "tools", "tesseract", "tesseract.exe")
        });
        var tessCandidates = new[]
        {
            Path.Combine(data, "runtimes", "tesseract", "tessdata"),
            Path.Combine(data, "models", "Tesseract", "tessdata"),
            Path.Combine(data, "models", "Tesseract-OCR", "tessdata"),
            Path.Combine(data, "tools", "tesseract", "tessdata_best"),
            Path.Combine(data, "tools", "tesseract", "standard"),
            Path.Combine(data, "tools", "tesseract", "tessdata_fast"),
            Path.Combine(data, "tools", "tesseract", "tessdata")
        };
        var notes = new List<string>();
        foreach (var exe in exeCandidates.Distinct(StringComparer.OrdinalIgnoreCase))
        {
            if (!File.Exists(exe)) continue;
            var exeDir = Path.GetDirectoryName(exe)!;
            if (!File.Exists(Path.Combine(exeDir, "libtesseract-5.dll")))
            {
                notes.Add($"{exe}: libtesseract-5.dll missing");
                continue;
            }
            foreach (var tess in tessCandidates.Distinct(StringComparer.OrdinalIgnoreCase))
            {
                if (!Directory.Exists(tess)) continue;
                if (!File.Exists(Path.Combine(tess, "ara.traineddata")) && !File.Exists(Path.Combine(tess, "eng.traineddata")))
                    continue;
                try
                {
                    var psi = new ProcessStartInfo(exe)
                    {
                        UseShellExecute = false,
                        RedirectStandardOutput = true,
                        RedirectStandardError = true,
                        CreateNoWindow = true
                    };
                    psi.Environment["TESSDATA_PREFIX"] = tess;
                    psi.ArgumentList.Add("--list-langs");
                    using var proc = Process.Start(psi);
                    if (proc is null) { notes.Add($"{exe}: could not start"); continue; }
                    var stdout = proc.StandardOutput.ReadToEnd();
                    var stderr = proc.StandardError.ReadToEnd();
                    if (!proc.WaitForExit(20000))
                    {
                        try { proc.Kill(true); } catch { }
                        notes.Add($"{exe}: --list-langs timed out");
                        continue;
                    }
                    if (proc.ExitCode != 0)
                    {
                        notes.Add($"{exe}: --list-langs exit {proc.ExitCode}: {stderr.Trim()}");
                        continue;
                    }
                    var langs = stdout.Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries)
                        .Select(l => l.Trim()).ToHashSet(StringComparer.OrdinalIgnoreCase);
                    var hasAra = langs.Contains("ara");
                    var hasEng = langs.Contains("eng");
                    if (!hasAra && !hasEng)
                    {
                        notes.Add($"{exe}: no ara/eng traineddata in {tess}");
                        continue;
                    }
                    var detail = $"Tesseract verified ({exe}); languages: {(hasAra ? "ara" : "")}{(hasAra && hasEng ? "+" : "")}{(hasEng ? "eng" : "")}; tessdata: {tess}";
                    return (true, detail, exe, tess);
                }
                catch (Exception ex)
                {
                    notes.Add($"{exe}: {ex.Message}");
                }
            }
        }
        var fail = "Tesseract is not ready: " + (notes.Count > 0 ? string.Join(" | ", notes) : "no tesseract.exe with libtesseract-5.dll found");
        return (false, fail, null, null);
    }

    public static OcrGraftStatus GetStatus()
    {
        var py = FindPythonExe();
        var upstream = FindUpstreamDirectory();
        var locator = FindLocatorModule();
        var tess = ProbeTesseract();
        return new OcrGraftStatus(
            RuntimePresent: py is not null,
            PythonExe: py,
            UpstreamDirectory: upstream,
            TesseractReady: tess.Ready,
            TesseractDetail: tess.Detail,
            LocatorModulePath: locator,
            VersionNote: $"Experimental · Apache-2.0 · commit {PinnedCommit[..12]}");
    }

    /// <summary>
    /// Grafts per-page UTF-8 text/Markdown files onto a scanned PDF as an invisible
    /// searchable text layer. Strict mode passes --no-fill.
    /// </summary>
    public static async Task<string> GraftAsync(
        string inputPdf,
        string outputPdf,
        IReadOnlyList<string> pageTextFiles,
        bool strictNoFill = true,
        OcrGraftLocatorMode locatorMode = OcrGraftLocatorMode.Auto,
        CancellationToken token = default)
    {
        var py = FindPythonExe()
            ?? throw new FileNotFoundException("Isolated ocrgraft Python 3.12 runtime is not installed under data/runtimes/ocrgraft-py312.");
        if (!File.Exists(inputPdf))
            throw new FileNotFoundException("Input PDF not found.", inputPdf);
        if (pageTextFiles.Count == 0)
            throw new ArgumentException("At least one page text file is required.", nameof(pageTextFiles));

        var locatorModule = FindLocatorModule();
        bool useMossArabic;
        switch (locatorMode)
        {
            case OcrGraftLocatorMode.MossArabic:
                if (locatorModule is null)
                    throw new FileNotFoundException("MOSS Arabic locator adapter (moss_arabic_locator.py) was not found.");
                var manual = ProbeTesseract();
                if (!manual.Ready)
                    throw new InvalidOperationException(manual.Detail);
                useMossArabic = true;
                break;
            case OcrGraftLocatorMode.RapidOcr:
                useMossArabic = false;
                break;
            default:
                // Auto is language-aware: use the Arabic+English Tesseract locator only when
                // Tesseract has been executed and offers the verified traineddata; otherwise RapidOCR.
                useMossArabic = locatorModule is not null && ProbeTesseract().Ready;
                break;
        }

        // Never use Scripts\ocrgraft.exe: pip console-script launchers embed absolute build paths.
        var psi = new ProcessStartInfo(py);
        psi.UseShellExecute = false;
        psi.RedirectStandardOutput = true;
        psi.RedirectStandardError = true;
        psi.CreateNoWindow = true;
        psi.StandardOutputEncoding = new UTF8Encoding(false);
        psi.StandardErrorEncoding = new UTF8Encoding(false);
        psi.Environment["PYTHONUTF8"] = "1";
        psi.Environment["PYTHONIOENCODING"] = "utf-8";
        psi.Environment["MOSS_DATA_DIR"] = ModelRegistry.DataDirectory;
        if (useMossArabic && locatorModule is not null)
        {
            var locatorDir = Path.GetDirectoryName(locatorModule)!;
            var oldPath = Environment.GetEnvironmentVariable("PYTHONPATH");
            psi.Environment["PYTHONPATH"] = string.IsNullOrEmpty(oldPath) ? locatorDir : locatorDir + Path.PathSeparator + oldPath;
        }
        psi.ArgumentList.Add("-c");
        psi.ArgumentList.Add("import sys; from ocrgraft.cli import main; sys.argv = sys.argv[1:]; main()");
        psi.ArgumentList.Add("ocrgraft");
        psi.ArgumentList.Add(inputPdf);
        psi.ArgumentList.Add(outputPdf);
        if (strictNoFill) psi.ArgumentList.Add("--no-fill");
        if (useMossArabic)
        {
            psi.ArgumentList.Add("--locator");
            psi.ArgumentList.Add("moss_arabic_locator:locate_arabic_eng");
        }
        psi.ArgumentList.Add("--text");
        foreach (var tf in pageTextFiles) psi.ArgumentList.Add(tf);

        using var proc = Process.Start(psi) ?? throw new InvalidOperationException("Failed to start ocrgraft process.");
        var stdout = proc.StandardOutput.ReadToEndAsync(CancellationToken.None);
        var stderr = proc.StandardError.ReadToEndAsync(CancellationToken.None);
        try
        {
            await proc.WaitForExitAsync(token);
        }
        catch (OperationCanceledException)
        {
            try { if (!proc.HasExited) proc.Kill(entireProcessTree: true); } catch { }
            throw;
        }
        var outText = await stdout;
        var errText = await stderr;
        if (proc.ExitCode != 0)
            throw new InvalidOperationException($"ocrgraft failed (exit {proc.ExitCode}): {errText}".Trim());
        return string.IsNullOrWhiteSpace(outText) ? $"Searchable PDF saved to {outputPdf}" : outText.Trim();
    }
}
