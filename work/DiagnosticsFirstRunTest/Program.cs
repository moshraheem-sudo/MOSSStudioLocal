using Moss.Native;

static void Require(bool value, string label)
{
    if (!value) throw new Exception("FAIL: " + label);
    Console.WriteLine("PASS: " + label);
}

// first-run recommendation by RAM
Require(DiagnosticsHelper.RecommendEngine(4L * 1024 * 1024 * 1024) == "RapidOCR / PP-OCRv6 Tiny / Waraqa", "4 GB -> light engine");
Require(DiagnosticsHelper.RecommendEngine(8L * 1024 * 1024 * 1024) == "PaddleOCR-VL or Nuqta", "8 GB -> heavy engine");
Require(DiagnosticsHelper.RecommendEngine(16L * 1024 * 1024 * 1024) == "PaddleOCR-VL or Nuqta", "16 GB -> heavy engine");

// diagnostics mocked states
Require(DiagnosticsHelper.Classify(false, false, false, false) == "Not installed", "not installed");
Require(DiagnosticsHelper.Classify(true, true, false, false) == "Ready", "ready");
Require(DiagnosticsHelper.Classify(true, false, false, false) == "Broken (no text)", "broken no text");
Require(DiagnosticsHelper.Classify(true, false, true, false) == "Broken (timeout)", "timeout");
Require(DiagnosticsHelper.Classify(true, false, false, true) == "Broken (missing dependency)", "missing dll");
Console.WriteLine("ALL PASS");
