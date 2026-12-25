# Regression Test Report (updated 2026-12-18 after independent audit)

- **Release build**: PASS — `dotnet build native-wpf/Moss.Native/Moss.Native.csproj -c Release --no-restore` -> 0 errors, 2 pre-existing warnings (CS1998, CS0414).
- **Publish**: PASS — self-contained single-file publish to `distribution/portable-audit-20261218`; portable ZIP created with worker, corpus, PaddleVL upstream + Start-Workbench.ps1, ocrgraft locator. No models/runtimes bundled.
- **App startup**: process starts, creates window `MDocr v1.0`, Responded=True (`work/ui-launch-check.json`). No new entries in `data/logs/app-errors.log` beyond Startup lines.
- **Existing engines preserved in source**: OCRia-nano, PaddleOCR PP-OCRv5, Squiddle PP-OCRv6, Nuqta, EasyOCR, Tesseract, Windows OCR, Native PDF text — no engine removed or replaced. `EngineIndex = 19` unique.
- **PaddleOCR-VL**: all 6 modes real inference validated on one English fixture; Arabic Spotting validated. See `FUNCTIONAL_ACCEPTANCE_REPORT.md`.
- **ocrgraft**: Arabic, English, multi-page, existing-text skip validated via CLI. See `FUNCTIONAL_ACCEPTANCE_REPORT.md`.
- **Not run**: interactive regression of every existing OCR engine, UI click-through (Model Manager, workbench WebView2, searchable PDF dialog), GPU backends, 30-document benchmark, clean-machine install test.
