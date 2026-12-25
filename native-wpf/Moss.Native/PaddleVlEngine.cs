using System.IO;

namespace Moss.Native;

/// <summary>The six official upstream PaddleOCR-VL-1.8 recognition modes.</summary>
public enum PaddleVlMode
{
    DocumentParsing,
    PlainOcr,
    Spotting,
    Formula,
    Table,
    Chart
}

/// <summary>Readiness snapshot for the independent PaddleOCR-VL-1.8 + PP-DocLayoutV4 engine.</summary>
public sealed record PaddleVlStatus(
    bool GgufModelPresent,
    bool VisionProjectorPresent,
    bool LayoutModelPresent,
    bool LlamaServerPresent,
    string? ResolvedLlamaServerPath,
    string ModelDirectory,
    string LayoutDirectory,
    ComputeBackend ResolvedBackend)
{
    public bool CanRunGgufInference =>
        GgufModelPresent && VisionProjectorPresent && LlamaServerPresent;

    public bool IsFullyInstalled =>
        CanRunGgufInference && LayoutModelPresent;
}

/// <summary>
/// Independent PaddleOCR-VL-1.8 + PP-DocLayoutV4 engine integration.
/// Does not replace or repurpose Nuqta or any other existing OCR engine.
/// </summary>
public static class PaddleVlEngine
{
    public static string GgufDirectory =>
        Path.Combine(ModelRegistry.DataDirectory, "models", "paddleocr-vl-1.8-gguf");

    public static string GgufModelPath =>
        Path.Combine(GgufDirectory, "PaddleOCR-VL-1.8-GGUF.gguf");

    public static string VisionProjectorPath =>
        Path.Combine(GgufDirectory, "PaddleOCR-VL-1.8-GGUF-mmproj.gguf");

    public static string LayoutDirectory =>
        Path.Combine(ModelRegistry.DataDirectory, "models", "pp-doclayoutv4");

    public static string ModeDisplayName(PaddleVlMode mode) => mode switch
    {
        PaddleVlMode.DocumentParsing => "Document Parsing",
        PaddleVlMode.PlainOcr => "Plain OCR",
        PaddleVlMode.Spotting => "Spotting",
        PaddleVlMode.Formula => "Formula Recognition",
        PaddleVlMode.Table => "Table Recognition",
        PaddleVlMode.Chart => "Chart Recognition",
        _ => mode.ToString()
    };

    public static string PromptForMode(PaddleVlMode mode) => mode switch
    {
        PaddleVlMode.DocumentParsing => throw new InvalidOperationException(
            "Document Parsing requires the PP-DocLayoutV4 pipeline; it is not a direct recognition prompt."),
        PaddleVlMode.PlainOcr => "OCR:",
        PaddleVlMode.Spotting => "Spotting:",
        PaddleVlMode.Formula => "Formula Recognition:",
        PaddleVlMode.Table => "Table Recognition:",
        PaddleVlMode.Chart => "Chart Recognition:",
        _ => "OCR:"
    };

    /// <summary>
    /// Builds CLI arguments for llama-server.exe when serving PaddleOCR-VL-1.8.
    /// Includes --special (-sp) so <|LOC_0|>..<|LOC_1000|> tokens required by
    /// upstream Spotting polygon parsing are not stripped from responses.
    /// The single-user workbench uses one slot, reduced batch/ubatch, q8_0 KV cache,
    /// and default mmap loading (no mlock) to keep resident memory lower while
    /// preserving quality on CPU and dedicated GPU runtimes.
    /// </summary>
    public static IReadOnlyList<string> BuildLlamaServerArgs(
        string host,
        int port,
        int ctxSize = 4096,
        int? threads = null,
        int gpuLayers = 0,
        int parallelSlots = 1,
        int batchSize = 512,
        int uBatchSize = 256,
        string cacheTypeK = "q8_0",
        string cacheTypeV = "q8_0",
        int imageMaxTokens = 0,
        double repeatPenalty = 1.08,
        int repeatLastN = 128)
    {
        var hw = HardwareBackend.Detect();
        var args = new List<string>
        {
            "-m", GgufModelPath,
            "--mmproj", VisionProjectorPath,
            "--special",
            "--ctx-size", ctxSize.ToString(System.Globalization.CultureInfo.InvariantCulture),
            "--parallel", parallelSlots.ToString(System.Globalization.CultureInfo.InvariantCulture),
            "--batch-size", batchSize.ToString(System.Globalization.CultureInfo.InvariantCulture),
            "--ubatch-size", uBatchSize.ToString(System.Globalization.CultureInfo.InvariantCulture),
            "--cache-type-k", cacheTypeK,
            "--cache-type-v", cacheTypeV,
            "--temp", "0",
            "--repeat-penalty", repeatPenalty.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture),
            "--repeat-last-n", repeatLastN.ToString(System.Globalization.CultureInfo.InvariantCulture),
            "--threads", (threads ?? hw.RecommendedCpuThreads).ToString(System.Globalization.CultureInfo.InvariantCulture),
            "-ngl", gpuLayers.ToString(System.Globalization.CultureInfo.InvariantCulture)
        };
        if (gpuLayers == 0)
            args.Add("--no-mmproj-offload");
        if (imageMaxTokens > 0)
        {
            args.Add("--image-max-tokens");
            args.Add(imageMaxTokens.ToString(System.Globalization.CultureInfo.InvariantCulture));
        }
        args.Add("--host");
        args.Add(host);
        args.Add("--port");
        args.Add(port.ToString(System.Globalization.CultureInfo.InvariantCulture));
        return args;
    }

    public static IReadOnlyList<string> BuildLlamaServerArgs(string host, int port, PaddleVlRuntimePlan plan, int? threads = null) =>
        BuildLlamaServerArgs(host, port, plan.ContextSize, threads, plan.GpuLayers, plan.ParallelSlots,
            plan.BatchSize, plan.UBatchSize, plan.CacheTypeK, plan.CacheTypeV, plan.ImageMaxTokens);

    public static PaddleVlStatus GetStatus(ComputeBackend requestedBackend = ComputeBackend.Auto)
    {
        var resolved = HardwareBackend.ResolveBackend(requestedBackend);
        var serverPath = HardwareBackend.FindLlamaServer(resolved);
        var layoutOk =
            File.Exists(Path.Combine(LayoutDirectory, "inference.json")) &&
            File.Exists(Path.Combine(LayoutDirectory, "inference.pdiparams")) &&
            File.Exists(Path.Combine(LayoutDirectory, "inference.yml"));

        return new PaddleVlStatus(
            GgufModelPresent: File.Exists(GgufModelPath),
            VisionProjectorPresent: File.Exists(VisionProjectorPath),
            LayoutModelPresent: layoutOk,
            LlamaServerPresent: serverPath is not null,
            ResolvedLlamaServerPath: serverPath,
            ModelDirectory: GgufDirectory,
            LayoutDirectory: LayoutDirectory,
            ResolvedBackend: resolved);
    }
}
