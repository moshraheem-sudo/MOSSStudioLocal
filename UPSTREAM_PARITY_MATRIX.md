# Upstream Functional Parity Matrix (updated 2026-12-18 after independent audit)

## paddleocr-vl-web (`https://github.com/hqman/paddleocr-vl-web`)
| Feature | Status | Evidence / Notes |
| :--- | :--- | :--- |
| Plain OCR (`OCR:`) | FUNCTIONALLY VALIDATED (single sample) | Real llama.cpp b13435-cpu inference on `work/pdf-fixtures/english-offline.png`: `OCR SAMPLE 2026 - English`, 30.1 s; `integration/paddle-vl/results/ocr-en.json`. |
| Spotting (`Spotting:`) | FUNCTIONALLY VALIDATED (English + Arabic single samples) | `--special` + image-first prompt order produces real LOC tokens. English: 8 LOC -> 1 polygon inside 1650x200 image; Arabic: 8 LOC -> 1 polygon inside 1270x180 image, text `مرحبا بالعالم - اختبار التعرف`. Overlays and parsed JSON in `integration/paddle-vl/results/`. |
| Formula Recognition | FUNCTIONALLY VALIDATED (single sample) | LaTeX output `\[\mathrm{OCR~SAMPLE~2026-English}\]`; `results/formula-en.json`. |
| Table Recognition | FUNCTIONALLY VALIDATED (single sample) | `<fcel>OCR SAMPLE 2026 - English<nl>`; `results/table-en.json`. |
| Chart Recognition | FUNCTIONALLY VALIDATED (single sample) | `Item | Value` / `OCR SAMPLE | 2026 - English`; `results/chart-en.json`. |
| Document Parsing (`PP-DocLayoutV4`) | FUNCTIONALLY VALIDATED (single sample) | Real workbench + llama.cpp parse: 1 region (`text`, bbox `[4,0,1649,200]`), 51.8 s; `results/parse-en.json`. Multi-page and diverse layouts not tested. |
| Embedded WebView2 UI | BUILD VERIFIED | `Microsoft.Web.WebView2 1.0.4402.50`; dynamic loopback ports; navigation/popup guards; packaged `Start-Workbench.ps1` lookup. Not visually verified. |
| ModelRegistry Registration | BUILD VERIFIED | `paddleocr-vl-1.8` (`EngineIndex = 19`), unique. |
| ModelManager Download/Repair/Remove | SOURCE IMPLEMENTED / BUILD VERIFIED | Pinned HF URLs + SHA-256/size for GGUF, mmproj, PP-DocLayoutV4 files; Verify and Delete wired. Not clicked in UI. |
| GPU (CUDA/Vulkan) | NOT VERIFIED | No dedicated runtime installed. |

## ocrgraft (`https://github.com/IamSmokeY/ocrgraft`, commit `c93db99abe88703684667932b4ef59f36b20cb4e`)
| Feature | Status | Evidence / Notes |
| :--- | :--- | :--- |
| Upstream Clone & License Audit | RUNTIME VERIFIED | Apache-2.0, v0.1.0 Alpha. Local upstream copy patched only in `integration/paddle-vl/upstream/app.py` (EOS handling); ocrgraft upstream untouched. |
| CLI Signature Verification | RUNTIME VERIFIED | `--text`, `--no-fill`, `--locator`, `--force` confirmed against `cli.py`. |
| Isolated Python 3.12 Runtime | RUNTIME VERIFIED (non-relocatable) | `data/runtimes/ocrgraft-py312` Python 3.12.15; ocrgraft installed non-editable into site-packages. Base Python path still points to developer uv install. |
| MOSS Arabic Locator | FUNCTIONALLY VALIDATED (small corpus) | Tesseract 5.4.0 `--oem 1 -l ara+eng tsv`; real probe via `--list-langs`; Arabic 4/4 words, English 5/5 words, 2-page 9/9 words, 0 unplaced. |
| Existing text-layer detection | FUNCTIONALLY VALIDATED | Re-run on searchable PDF: `page 1: skipped, already has text`. |
| WPF Searchable PDF Export | SOURCE IMPLEMENTED / BUILD VERIFIED | `SearchablePdfExportWindow.cs` + File/Export menu wiring. Not clicked in running app. |
| 30-document CER/WER benchmark | NOT RUN | Only 3 corpus scans + 1 merged 2-page PDF tested. |
