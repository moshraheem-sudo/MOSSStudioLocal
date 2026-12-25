using System;

namespace Moss.Native;

public static class DiagnosticsHelper
{
    public static string RecommendEngine(long totalRamBytes)
    {
        if (totalRamBytes > 0 && totalRamBytes < 8L * 1024 * 1024 * 1024)
            return "RapidOCR / PP-OCRv6 Tiny / Waraqa";
        return "PaddleOCR-VL or Nuqta";
    }

    public static string Classify(bool installed, bool inferenceReturnedText, bool timedOut, bool missingDependency)
    {
        if (!installed) return "Not installed";
        if (missingDependency) return "Broken (missing dependency)";
        if (timedOut) return "Broken (timeout)";
        if (!inferenceReturnedText) return "Broken (no text)";
        return "Ready";
    }
}