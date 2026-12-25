using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace Moss.Native;

/// <summary>Pinned metadata for a file that belongs to an optional light OCR engine.</summary>
public sealed record LightModelFile(string RelativePath, long Size, string Sha256);

/// <summary>Descriptor for an optional CPU-only Arabic OCR engine.</summary>
public sealed class LightEngineSpec
{
    public string Id { get; init; } = "";
    public string Name { get; init; } = "";
    public string Provider { get; init; } = "";
    public int EngineIndex { get; init; }
    public string ModelDirectoryName { get; init; } = "";
    public string RuntimeDirectoryName { get; init; } = "";
    public string WorkerFileName { get; init; } = "";
    public string Repo { get; init; } = "";
    public string Revision { get; init; } = "";
    public string License { get; init; } = "";
    public long EstimatedRamBytes { get; init; }
    public string Description { get; init; } = "";
    public LightModelFile[] Files { get; init; } = [];
}

public sealed record LightEngineProbe(
    string Id,
    bool SpecFound,
    bool RuntimePresent,
    bool ModelsPresent,
    bool SizesMatch,
    bool ReceiptValid,
    string Summary,
    string[] Missing,
    long PresentBytes,
    long TotalBytes)
{
    public bool Ready => RuntimePresent && SizesMatch && ReceiptValid;
}

public sealed record LightOcrResult(string Text, double Seconds, long PeakWorkingSetBytes);

/// <summary>
/// Optional lightweight Arabic OCR engines: Waraqa ("Arabic Books (light)") and
/// RapidOCR + Arabic PP-OCRv3 ONNX ("Fast general (light)").
/// Both run on the embedded CPython 3.12 / ONNX Runtime runtime already shipped
/// with the application, load lazily only when selected, are stopped after use,
/// and refuse politely with the same adaptive memory reserve message as other
/// local engines when RAM is insufficient. Model weights are downloaded
/// separately by Model Manager after user confirmation; nothing is downloaded here.
/// </summary>
public static class LightOcrEngine
{
    public const int WaraqaIndex = 20;
    public const int RapidOcrIndex = 21;
    const string OcrgraftFallbackRuntime = "ocrgraft-py312";
    const string EmbededPython = "python.exe";
    const string PythonPathSeparator = ";";

    public static string? DataDirectoryOverride { get; set; }

    public static string DataDirectory
    {
        get
        {
            if (!string.IsNullOrWhiteSpace(DataDirectoryOverride)) return DataDirectoryOverride;
            var configured = Environment.GetEnvironmentVariable("MOSS_DATA_DIR");
            if (!string.IsNullOrWhiteSpace(configured)) return Path.GetFullPath(configured);
            foreach (var start in new[] { AppContext.BaseDirectory, Directory.GetCurrentDirectory() })
            {
                for (var dir = new DirectoryInfo(start); dir is not null; dir = dir.Parent)
                {
                    var data = Path.Combine(dir.FullName, "data");
                    if (Directory.Exists(Path.Combine(data, "models"))) return data;
                }
            }
            return Path.Combine(AppContext.BaseDirectory, "data");
        }
    }

    public static LightEngineSpec Waraqa { get; } = new()
    {
        Id = "waraqa",
        Name = "Arabic Books (light)",
        Provider = "Waraqa v0.1.0 (CPU ONNX)",
        EngineIndex = WaraqaIndex,
        ModelDirectoryName = "waraqa",
        RuntimeDirectoryName = "waraqa-py312",
        WorkerFileName = "waraqa_worker.py",
        Repo = "ieasybooks-org/waraqa",
        Revision = "6b7b57c6ce46d284612b5995106e5c7d3964c816",
        License = "Apache-2.0",
        EstimatedRamBytes = 768L * 1024 * 1024,
        Description = "Printed modern and classical Arabic books. Weak on complex multi-column tables and heavily watermarked bilingual forms; use PaddleOCR-VL for those.",
        Files =
        [
            new("book/couplets.onnx", 7_651_657, "dde9a28ca81d40702cce02293f76321425727a976eb74cddb74b15693f649139"),
            new("book/english.onnx", 7_851_242, "4fe33db7096d5f684c4432f857f395c82a6cdfae783bee493aff207ee1e888fb"),
            new("book/layout.onnx", 171_773_250, "5ce841cb310364d095f77e3093f5c105f87ee31292b3699cc8827713740b399e"),
            new("book/lines.onnx", 4_826_590, "6e58ad7b36ebe196f8dfabc26bb5a47e2dde247d8aba0c084149a00ef67af85e"),
            new("book/tables.onnx", 7_758_305, "d57a942af6a2f57d6a4a0372573c696a2379bf5857c45e2ac69993f3b334514b"),
            new("models/v1.onnx", 24_262_301, "4b365feb518204c465543c94174d839234c07d3f00444d1ed9b7d963ee3b65d5")
        ]
    };

    public static LightEngineSpec RapidOcr { get; } = new()
    {
        Id = "rapidocr",
        Name = "Fast general (light)",
        Provider = "RapidOCR 3.10 + Arabic PP-OCRv3 ONNX",
        EngineIndex = RapidOcrIndex,
        ModelDirectoryName = "rapidocr-ar",
        RuntimeDirectoryName = "rapidocr-ar-py312",
        WorkerFileName = "rapidocr_worker.py",
        Repo = "monkt/paddleocr-onnx",
        Revision = "7b02d0a30a07ba2b92ad1ff5a8941ae2c633de65",
        License = "Apache-2.0",
        EstimatedRamBytes = 512L * 1024 * 1024,
        Description = "Fast general CPU OCR for simple Arabic/English pages and small PCs. Arabic RTL extra (python-bidi) is included through the embedded runtime overlay.",
        Files =
        [
            new("detection/v3/config.json", 516, "c6a0b87e6965411a9b878e29b592b3c696163c0584f464c846c2547e41e104dc"),
            new("detection/v3/det.onnx", 2_429_873, "ee40e80071ba3a320d4efda75f3e22047a7d049e9bf7bcaaf9daea23fc21b935"),
            new("languages/arabic/config.json", 1_042, "bdb81247906501093a4a0fca188deb8f157e9ec63fbd89cc81c994889e7774f6"),
            new("languages/arabic/dict.txt", 405, "637c27c88512c22089bef927b34ada08f748dc132ac70facd68d8202384c2726"),
            new("languages/arabic/rec.onnx", 8_978_664, "7982d371612785238fd99080cff36354deaec84fdc6ff7da9c82af4243fa0c9a")
        ]
    };

    public static IReadOnlyList<LightEngineSpec> Specs { get; } = [Waraqa, RapidOcr];

    public static LightEngineSpec? SpecForIndex(int index) => index switch
    {
        WaraqaIndex => Waraqa,
        RapidOcrIndex => RapidOcr,
        _ => null
    };

    public static LightEngineSpec? SpecForId(string id) =>
        Specs.FirstOrDefault(s => string.Equals(s.Id, id, StringComparison.OrdinalIgnoreCase));

    public static string ModelDirectory(LightEngineSpec spec) => Path.Combine(DataDirectory, "models", spec.ModelDirectoryName);
    public static string RuntimeDirectory(LightEngineSpec spec) => Path.Combine(DataDirectory, "runtimes", spec.RuntimeDirectoryName);
    public static string UserRuntimeDirectory(LightEngineSpec spec) => Path.Combine(DataDirectory, "models", spec.ModelDirectoryName);
    public static string ReceiptPath(LightEngineSpec spec) => Path.Combine(ModelDirectory(spec), $"moss-verified-{spec.Id}.json");

    static IEnumerable<string> SearchBases()
    {
        yield return AppContext.BaseDirectory;
        yield return Directory.GetCurrentDirectory();
        for (var dir = new DirectoryInfo(AppContext.BaseDirectory); dir is not null; dir = dir.Parent)
            yield return dir.FullName;
        for (var dir = new DirectoryInfo(Directory.GetCurrentDirectory()); dir is not null; dir = dir.Parent)
            yield return dir.FullName;
    }

    public static string? FindWorkerScript(LightEngineSpec spec)
    {
        foreach (var dir in SearchBases().Distinct(StringComparer.OrdinalIgnoreCase))
        {
            var beside = Path.Combine(dir, "LightOCR", spec.WorkerFileName);
            if (File.Exists(beside)) return beside;
            var direct = Path.Combine(dir, "integration", spec.Id == RapidOcr.Id ? "rapidocr-ar" : "waraqa", "worker.py");
            if (File.Exists(direct)) return direct;
        }
        return null;
    }

    public static string? FindPython(LightEngineSpec spec)
    {
        var roots = new[]
        {
            Path.Combine(DataDirectory, "runtimes", spec.RuntimeDirectoryName),
            Path.Combine(DataDirectory, "runtimes", OcrgraftFallbackRuntime)
        };
        foreach (var root in roots)
        {
            var exe = Path.Combine(root, EmbededPython);
            if (File.Exists(exe)) return exe;
        }
        return null;
    }

    static string OverlaySitePackages(LightEngineSpec spec) =>
        Path.Combine(DataDirectory, "runtimes", spec.RuntimeDirectoryName, "site-packages");

    public static bool RuntimePresent(string id)
    {
        var spec = SpecForId(id);
        if (spec is null) return false;
        return FindPython(spec) is not null && FindWorkerScript(spec) is not null;
    }

    public static LightEngineProbe Probe(string id)
    {
        var spec = SpecForId(id);
        if (spec is null)
            return new LightEngineProbe(id, false, false, false, false, false, "unknown engine", ["unknown engine"], 0, 0);
        var python = FindPython(spec);
        var worker = FindWorkerScript(spec);
        var missing = new List<string>();
        if (python is null) missing.Add("embedded Python runtime (data/runtimes/ocrgraft-py312 or " + spec.RuntimeDirectoryName + ")");
        if (worker is null) missing.Add(spec.WorkerFileName + " worker script");
        if (spec.Id == Waraqa.Id && !Directory.Exists(OverlaySitePackages(spec)))
            missing.Add("Waraqa Python packages in data/runtimes/waraqa-py312/site-packages");
        if (spec.Id == RapidOcr.Id)
        {
            var overlay = OverlaySitePackages(spec);
            if (!Directory.Exists(overlay) || !Directory.Exists(Path.Combine(overlay, "bidi")))
                missing.Add("python-bidi RTL dependency in data/runtimes/rapidocr-ar-py312/site-packages");
        }
        var dir = ModelDirectory(spec);
        long present = 0, total = 0;
        var missingFiles = 0;
        var sizesMatch = true;
        foreach (var file in spec.Files)
        {
            total += file.Size;
            var path = Path.Combine(dir, file.RelativePath.Replace('/', Path.DirectorySeparatorChar));
            if (!File.Exists(path)) { missingFiles++; sizesMatch = false; continue; }
            var length = new FileInfo(path).Length;
            present += length;
            if (length != file.Size) sizesMatch = false;
        }
        var modelsPresent = missingFiles == 0;
        var receipt = modelsPresent && sizesMatch && VerificationReceiptValid(spec);
        var runtimePresent = python is not null && worker is not null && missing.Count == 0;
        var summary = runtimePresent
            ? (modelsPresent ? (sizesMatch ? (receipt ? "ready (files + verified receipt)" : "weights present; run Verify") : "model file size mismatch") : "models not installed")
            : "runtime missing: " + string.Join("; ", missing);
        return new LightEngineProbe(spec.Id, true, runtimePresent, modelsPresent, sizesMatch, receipt, summary, missing.ToArray(), present, total);
    }

    public static bool IsReady(string id) => Probe(id).Ready;

    public static bool VerificationReceiptValid(LightEngineSpec spec)
    {
        try
        {
            var receipt = ReceiptPath(spec);
            if (!File.Exists(receipt)) return false;
            using var doc = JsonDocument.Parse(File.ReadAllText(receipt));
            var root = doc.RootElement;
            if (!root.TryGetProperty("id", out var idEl) || idEl.GetString() != spec.Id) return false;
            if (!root.TryGetProperty("files", out var files) || files.ValueKind != JsonValueKind.Array) return false;
            var records = files.EnumerateArray().ToList();
            if (records.Count != spec.Files.Length) return false;
            foreach (var file in spec.Files)
            {
                var record = records.FirstOrDefault(r =>
                    string.Equals(r.TryGetProperty("rel", out var rel) ? rel.GetString() : null, file.RelativePath, StringComparison.OrdinalIgnoreCase));
                if (record.ValueKind != JsonValueKind.Undefined)
                {
                    var path = Path.Combine(ModelDirectory(spec), file.RelativePath.Replace('/', Path.DirectorySeparatorChar));
                    if (!File.Exists(path)) return false;
                    var info = new FileInfo(path);
                    if (info.Length != file.Size || info.Length != record.GetProperty("length").GetInt64()) return false;
                    continue;
                }
                // Receipts written by earlier integrations may use the absolute path instead of RelativePath.
                if (!records.Any(r => r.TryGetProperty("path", out var p) && string.Equals(Path.GetFileName(p.GetString()), Path.GetFileName(file.RelativePath), StringComparison.OrdinalIgnoreCase)))
                    return false;
            }
            foreach (var record in records)
            {
                var rel = record.TryGetProperty("rel", out var relEl) ? relEl.GetString() : null;
                if (string.IsNullOrWhiteSpace(rel)) continue;
                var path = Path.Combine(ModelDirectory(spec), rel.Replace('/', Path.DirectorySeparatorChar));
                if (!File.Exists(path)) return false;
                using var stream = File.OpenRead(path);
                var hash = Convert.ToHexString(SHA256.HashData(stream)).ToLowerInvariant();
                if (!string.Equals(hash, record.GetProperty("sha256").GetString(), StringComparison.OrdinalIgnoreCase)) return false;
            }
            return true;
        }
        catch { return false; }
    }

    static void WriteReceipt(LightEngineSpec spec, LightOcrResult result, string verifyImage)
    {
        var dir = ModelDirectory(spec);
        Directory.CreateDirectory(dir);
        var files = new List<object>();
        foreach (var file in spec.Files)
        {
            var path = Path.Combine(dir, file.RelativePath.Replace('/', Path.DirectorySeparatorChar));
            files.Add(new { rel = file.RelativePath, length = new FileInfo(path).Length, sha256 = file.Sha256 });
        }
        var payload = new
        {
            id = spec.Id,
            verifiedUtc = DateTime.UtcNow.ToString("o"),
            tool = "MOSS light OCR engine real inference verification",
            provider = spec.Provider,
            license = spec.License,
            sampleCharacters = result.Text.Length,
            seconds = result.Seconds,
            peakWorkingSetBytes = result.PeakWorkingSetBytes,
            verifySample = Path.GetFileName(verifyImage),
            files
        };
        File.WriteAllText(ReceiptPath(spec), JsonSerializer.Serialize(payload, new JsonSerializerOptions { WriteIndented = true }), new UTF8Encoding(false));
    }

    static readonly object Gate = new();
    static readonly Dictionary<string, WorkerState> Workers = new(StringComparer.OrdinalIgnoreCase);

    sealed class WorkerState
    {
        public Process? Process;
        public readonly Queue<string> Stderr = new();
        public readonly object StderrLock = new();
        public readonly SemaphoreSlim Gate = new(1, 1);
    }

    static WorkerState StateFor(string id)
    {
        lock (Gate)
        {
            if (!Workers.TryGetValue(id, out var state)) { state = new WorkerState(); Workers[id] = state; }
            return state;
        }
    }

    public static void Stop(string id)
    {
        WorkerState? state;
        lock (Gate) Workers.TryGetValue(id, out state);
        if (state is null) return;
        lock (state.StderrLock)
        {
            var proc = state.Process;
            state.Process = null;
            if (proc is not null)
            {
                try { if (!proc.HasExited) proc.Kill(entireProcessTree: true); } catch { }
                try { proc.Dispose(); } catch { }
            }
        }
    }

    public static void StopAll()
    {
        lock (Gate)
        {
            foreach (var id in Workers.Keys.ToArray()) Stop(id);
        }
    }

    static Process StartWorker(LightEngineSpec spec, WorkerState state, CancellationToken token)
    {
        var python = FindPython(spec) ?? throw new InvalidOperationException($"{spec.Name} needs the embedded Python runtime (not a system Python). Runtime is missing under data/runtimes.");
        var script = FindWorkerScript(spec) ?? throw new InvalidOperationException($"{spec.Name} worker script ({spec.WorkerFileName}) was not found beside the app or under integration/.");
        var modelDir = ModelDirectory(spec);
        if (!Directory.Exists(modelDir)) throw new FileNotFoundException($"{spec.Name} model files are not installed. Open Model Manager to download them.", modelDir);
        var psi = new ProcessStartInfo(python)
        {
            UseShellExecute = false,
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            CreateNoWindow = true,
            StandardInputEncoding = new UTF8Encoding(false),
            StandardOutputEncoding = new UTF8Encoding(false),
            StandardErrorEncoding = new UTF8Encoding(false),
            WorkingDirectory = AppContext.BaseDirectory
        };
        psi.ArgumentList.Add("-u");
        psi.ArgumentList.Add(script);
        if (spec.Id == RapidOcr.Id)
        {
            psi.ArgumentList.Add(modelDir);
        }
        else
        {
            psi.ArgumentList.Add(modelDir);
        }
        psi.Environment["PYTHONUTF8"] = "1";
        psi.Environment["PYTHONIOENCODING"] = "utf-8";
        psi.Environment["OMP_NUM_THREADS"] = "2";
        psi.Environment["MKL_NUM_THREADS"] = "2";
        psi.Environment["ORT_DISABLE_TELEMETRY"] = "1";
        var overlay = OverlaySitePackages(spec);
        if (Directory.Exists(overlay))
        {
            var old = Environment.GetEnvironmentVariable("PYTHONPATH");
            psi.Environment["PYTHONPATH"] = string.IsNullOrWhiteSpace(old) ? overlay : overlay + PythonPathSeparator + old;
        }
        var proc = Process.Start(psi) ?? throw new InvalidOperationException($"Failed to start the {spec.Name} CPU worker.");
        lock (state.StderrLock)
        {
            state.Stderr.Clear();
            proc.ErrorDataReceived += (_, e) =>
            {
                if (string.IsNullOrWhiteSpace(e.Data)) return;
                lock (state.StderrLock)
                {
                    while (state.Stderr.Count >= 20) state.Stderr.Dequeue();
                    state.Stderr.Enqueue(e.Data);
                }
            };
            proc.BeginErrorReadLine();
        }
        state.Process = proc;
        try
        {
            var ready = proc.StandardOutput.ReadLineAsync(token).AsTask().GetAwaiter().GetResult();
            if (string.IsNullOrWhiteSpace(ready))
            {
                string err;
                lock (state.StderrLock) err = string.Join(" | ", state.Stderr);
                var exit = proc.HasExited ? $"exit code {proc.ExitCode}" : "worker closed stdout";
                throw new InvalidOperationException($"{spec.Name} worker failed to start ({exit}). {(string.IsNullOrWhiteSpace(err) ? "No Python stderr was captured." : "Python stderr: " + Trim(err))}");
            }
            using var doc = JsonDocument.Parse(ready);
            if (!doc.RootElement.TryGetProperty("ready", out var r) || r.ValueKind != JsonValueKind.True)
                throw new InvalidOperationException($"{spec.Name} worker did not report ready: {Trim(ready, 400)}");
            return proc;
        }
        catch
        {
            Stop(spec.Id);
            throw;
        }
    }

    static string Trim(string text, int max = 800)
    {
        var normalized = string.Join(" ", text.Split(['\r', '\n'], StringSplitOptions.RemoveEmptyEntries)).Trim();
        return normalized.Length <= max ? normalized : normalized[^max..];
    }

    static void RequireMemory(LightEngineSpec spec)
    {
        var hw = HardwareBackend.Detect();
        var needRam = spec.EstimatedRamBytes + hw.AdaptiveSafeReserveBytes;
        var needCommit = spec.EstimatedRamBytes + hw.AdaptiveCommitReserveBytes;
        if (hw.AvailablePhysicalRamBytes <= 0 || hw.AvailablePhysicalRamBytes < needRam || hw.AvailableCommitBytes < needCommit)
        {
            throw new InvalidOperationException(
                $"{spec.Name} needs about {spec.EstimatedRamBytes / 1073741824d:F1} GB RAM plus adaptive Safe Mode reserve ({hw.AdaptiveSafeReserveBytes / 1073741824d:F1} GB RAM / {hw.AdaptiveCommitReserveBytes / 1073741824d:F1} GB commit). " +
                $"Available now: {hw.AvailablePhysicalRamBytes / 1073741824d:F1} GB RAM and {hw.AvailableCommitBytes / 1073741824d:F1} GB commit; close other applications before retrying. No other engine was substituted.");
        }
    }

    static void EnsureModelFiles(LightEngineSpec spec)
    {
        var dir = ModelDirectory(spec);
        var missing = spec.Files.Where(f => !File.Exists(Path.Combine(dir, f.RelativePath.Replace('/', Path.DirectorySeparatorChar)))).ToList();
        if (missing.Count > 0)
            throw new InvalidOperationException($"{spec.Name} model files are not installed ({missing.Count} of {spec.Files.Length} missing in {dir}). Open Model Manager to download and verify them. No other engine was used.");
        foreach (var file in spec.Files)
        {
            var path = Path.Combine(dir, file.RelativePath.Replace('/', Path.DirectorySeparatorChar));
            var info = new FileInfo(path);
            if (info.Length != file.Size)
                throw new InvalidDataException($"{spec.Name} model file size mismatch: {file.RelativePath} expected {file.Size:N0} bytes, found {info.Length:N0}. Open Model Manager to repair the download.");
        }
    }

    /// <summary>Runs real OCR on one image file. The worker is started lazily and stays loaded until Stop/StopAll.</summary>
    public static async Task<LightOcrResult> RecognizeAsync(int engineIndex, string imagePath, CancellationToken token)
    {
        var spec = SpecForIndex(engineIndex) ?? throw new ArgumentOutOfRangeException(nameof(engineIndex));
        return await RecognizeAsync(spec, imagePath, token);
    }

    public static async Task<LightOcrResult> RecognizeAsync(LightEngineSpec spec, string imagePath, CancellationToken token)
    {
        if (string.IsNullOrWhiteSpace(imagePath) || !File.Exists(imagePath))
            throw new FileNotFoundException("OCR input image was not found.", imagePath);
        if (FindPython(spec) is null || FindWorkerScript(spec) is null)
            throw new InvalidOperationException($"{spec.Name} runtime is not installed. It needs the embedded Python runtime and {spec.WorkerFileName}; no system Python is required. Open Model Manager for details.");
        EnsureModelFiles(spec);
        RequireMemory(spec);
        var state = StateFor(spec.Id);
        await state.Gate.WaitAsync(token);
        try
        {
            var proc = state.Process;
            if (proc is null || proc.HasExited)
            {
                Stop(spec.Id);
                proc = StartWorker(spec, state, token);
            }
            var request = spec.Id == RapidOcr.Id
                ? JsonSerializer.Serialize(new { image = imagePath })
                : JsonSerializer.Serialize(new { image = imagePath });
            await proc.StandardInput.WriteLineAsync(request.AsMemory(), token);
            await proc.StandardInput.FlushAsync(token);
            var line = await proc.StandardOutput.ReadLineAsync(token);
            if (string.IsNullOrWhiteSpace(line))
            {
                string err;
                lock (state.StderrLock) err = string.Join(" | ", state.Stderr);
                var exit = proc.HasExited ? $"exit code {proc.ExitCode}" : "stdout closed";
                Stop(spec.Id);
                throw new InvalidOperationException($"{spec.Name} worker failed ({exit}). {(string.IsNullOrWhiteSpace(err) ? "No Python stderr was captured." : "Python stderr: " + Trim(err))}");
            }
            using var doc = JsonDocument.Parse(line);
            var root = doc.RootElement;
            if (!root.TryGetProperty("ok", out var ok) || ok.ValueKind != JsonValueKind.True)
            {
                var error = root.TryGetProperty("error", out var e) ? e.GetString() : "worker error";
                var trace = root.TryGetProperty("trace", out var tr) ? tr.GetString() : null;
                throw new InvalidOperationException($"{spec.Name} failed: {Trim(error ?? "worker error")}" +
                    (string.IsNullOrWhiteSpace(trace) ? "" : " | " + Trim(trace, 400)));
            }
            var text = root.TryGetProperty("text", out var t) ? t.GetString() ?? "" : "";
            if (spec.Id == RapidOcr.Id && root.TryGetProperty("lines", out var lines) && lines.ValueKind == JsonValueKind.Array && lines.GetArrayLength() > 0)
            {
                var ordered = TextTools.GroupBoxesToLines(lines);
                if (!string.IsNullOrWhiteSpace(ordered)) text = ordered;
            }
            var seconds = root.TryGetProperty("seconds", out var sec) && sec.TryGetDouble(out var s) ? s : 0;
            long peak = 0;
            try { proc.Refresh(); peak = proc.PeakWorkingSet64; } catch { }
            return new LightOcrResult(text, seconds, peak);
        }
        catch (OperationCanceledException)
        {
            Stop(spec.Id);
            throw;
        }
        finally
        {
            state.Gate.Release();
        }
    }

    public static string? FindVerifyImage()
    {
        var configured = Environment.GetEnvironmentVariable("MOSS_LIGHT_VERIFY_IMAGE");
        if (!string.IsNullOrWhiteSpace(configured) && File.Exists(configured)) return configured;
        var data = DataDirectory;
        var candidates = new List<string>
        {
            Path.Combine(data, "corpus", "verify-arabic.png"),
            Path.Combine(data, "corpus", "mixed-p1.png"),
            Path.Combine(data, "corpus", "ar-p1.png")
        };
        foreach (var baseDir in SearchBases().Distinct(StringComparer.OrdinalIgnoreCase))
        {
            candidates.Add(Path.Combine(baseDir, "work", "pdf-fixtures", "mixed-offline.png"));
        }
        return candidates.FirstOrDefault(File.Exists);
    }

    /// <summary>
    /// Model Manager Verify: runs real local inference, checks Arabic output is non-empty,
    /// and writes a checksummed verification receipt (Saved only after inference succeeds).
    /// Requires the model files to already be installed.
    /// </summary>
    public static async Task<string> VerifyAsync(int engineIndex, CancellationToken token)
    {
        var spec = SpecForIndex(engineIndex) ?? throw new ArgumentOutOfRangeException(nameof(engineIndex));
        EnsureModelFiles(spec);
        if (FindPython(spec) is null || FindWorkerScript(spec) is null)
            throw new InvalidOperationException($"{spec.Name} runtime is missing. The embedded Python runtime and worker script are required (no system Python install is used).");
        var sample = FindVerifyImage() ?? throw new FileNotFoundException("Verification sample image was not found. Set MOSS_LIGHT_VERIFY_IMAGE to a PNG/JPG image or install data/corpus/verify-arabic.png.");
        try
        {
            // Warm load counts toward verification time; a second call measures warm inference.
            var result = await RecognizeAsync(spec, sample, token);
            token.ThrowIfCancellationRequested();
            if (string.IsNullOrWhiteSpace(result.Text))
                throw new InvalidDataException($"{spec.Name} returned empty text on the verification sample; not marked Ready.");
            if (!result.Text.Any(c => c is >= '\u0600' and <= '\u06FF'))
                throw new InvalidDataException($"{spec.Name} returned no Arabic characters on the verification sample; check RTL output. Text: {Trim(result.Text, 200)}");
            WriteReceipt(spec, result, sample);
            return $"{spec.Name} verified by real inference: {result.Text.Length} characters in {result.Seconds:F1} s · peak worker RAM {result.PeakWorkingSetBytes / 1048576d:F0} MB. Verification receipt saved.";
        }
        finally
        {
            Stop(spec.Id);
        }
    }
}
