using Moss.Native;

namespace Moss.Native;

static class ModelRegistry
{
    public static string DataDirectory => LightOcrEngine.DataDirectory;
}

static class Program
{
    static int _failed;
    static void Check(bool ok, string name)
    {
        Console.WriteLine((ok ? "PASS: " : "FAIL: ") + name);
        if (!ok) _failed++;
    }

    static async Task<int> Main()
    {
        var root = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", ".."));
        LightOcrEngine.DataDirectoryOverride = Path.Combine(root, "data");
        Console.WriteLine("DATA=" + LightOcrEngine.DataDirectory);
        var sample = Path.Combine(root, "work", "pdf-fixtures", "mixed-offline.png");
        Environment.SetEnvironmentVariable("MOSS_LIGHT_VERIFY_IMAGE", Path.Combine(LightOcrEngine.DataDirectory, "corpus", "verify-arabic.png"));

        // Probe is pure filesystem/receipt; never starts a worker.
        var pw = LightOcrEngine.Probe("waraqa");
        var pr = LightOcrEngine.Probe("rapidocr");
        Check(pw.SpecFound && pw.ModelsPresent && pw.SizesMatch && pw.RuntimePresent, "waraqa probe: manifest files + embedded runtime present");
        Check(pr.SpecFound && pr.ModelsPresent && pr.SizesMatch && pr.RuntimePresent, "rapidocr probe: manifest files + embedded runtime present");
        Check(pw.TotalBytes == 224_123_345 && pr.TotalBytes == 11_410_500, $"manifest totals pinned ({pw.TotalBytes}, {pr.TotalBytes})");

        // Real inference for both engines on the mixed Arabic/English fixture.
        foreach (var spec in LightOcrEngine.Specs)
        {
            var r = await LightOcrEngine.RecognizeAsync(spec.EngineIndex, sample, CancellationToken.None);
            Console.WriteLine($"[{spec.Id}] seconds={r.Seconds:F2} peak_ws_mb={r.PeakWorkingSetBytes / 1048576d:F1} text={r.Text.Replace("\n", " | ")}");
            Check(r.Text.Any(ch => ch is >= '\u0600' and <= '\u06FF'), $"{spec.Id}: Arabic text returned (logical order)");
            Check(r.Text.Contains("بالعالم") || r.Text.Contains("بالعالم"), $"{spec.Id}: contains logical Arabic word بالعالم");
            Check(r.PeakWorkingSetBytes > 0, $"{spec.Id}: worker peak RAM measured ({r.PeakWorkingSetBytes / 1048576d:F0} MB)");
            var improved = ArabicTextPostProcessor.Process(r.Text);
            Console.WriteLine($"[{spec.Id}] post={improved.Replace("\n", " | ")}");
            Check(!string.IsNullOrWhiteSpace(improved), $"{spec.Id}: output passes Arabic post-processor");
            LightOcrEngine.Stop(spec.Id);
        }

        // Memory guard: simulated low memory must refuse politely before starting a worker.
        LightOcrEngine.StopAll();
        Environment.SetEnvironmentVariable("MDOCR_SIM_TOTAL_RAM_MB", "4096");
        Environment.SetEnvironmentVariable("MDOCR_SIM_AVAIL_RAM_MB", "128");
        Environment.SetEnvironmentVariable("MDOCR_SIM_TOTAL_COMMIT_MB", "4096");
        Environment.SetEnvironmentVariable("MDOCR_SIM_AVAIL_COMMIT_MB", "128");
        var refused = false;
        try { await LightOcrEngine.RecognizeAsync(LightOcrEngine.RapidOcrIndex, sample, CancellationToken.None); }
        catch (InvalidOperationException ex)
        {
            refused = ex.Message.Contains("Safe Mode reserve", StringComparison.Ordinal) && ex.Message.Contains("close other applications", StringComparison.Ordinal);
            Console.WriteLine("LOW_MEMORY: " + ex.Message);
        }
        Check(refused, "adaptive memory guard refuses politely with Safe Mode reserve text");
        foreach (var key in new[] { "MDOCR_SIM_TOTAL_RAM_MB", "MDOCR_SIM_AVAIL_RAM_MB", "MDOCR_SIM_TOTAL_COMMIT_MB", "MDOCR_SIM_AVAIL_COMMIT_MB" })
            Environment.SetEnvironmentVariable(key, null);

        // Real inference verification writes receipts; then Probe must report Ready.
        foreach (var spec in LightOcrEngine.Specs)
        {
            var receipt = LightOcrEngine.ReceiptPath(spec);
            if (File.Exists(receipt)) File.Delete(receipt);
            var message = await LightOcrEngine.VerifyAsync(spec.EngineIndex, CancellationToken.None);
            Console.WriteLine("VERIFY: " + message);
            Check(LightOcrEngine.Probe(spec.Id).Ready, $"{spec.Id}: Verify runs real inference and Probe reports Ready");
            Check(File.Exists(receipt), $"{spec.Id}: verification receipt saved");
            LightOcrEngine.StopAll();
        }
        Console.WriteLine(_failed == 0 ? "PASS: light OCR engine suite" : $"FAIL: {_failed} checks");
        return _failed == 0 ? 0 : 1;
    }
}
