# Functional Acceptance Report (independent audit, 2026-12-18)

All results below are from this audit session on this machine. Synthetic parser tests are not counted as inference.

## Build and runtime

| Item | Status | Evidence |
| :--- | :--- | :--- |
| WPF Release build | BUILD VERIFIED | `dotnet build native-wpf/Moss.Native/Moss.Native.csproj -c Release --no-restore` -> 0 errors, 2 pre-existing warnings (CS1998, CS0414). |
| WPF process launch | RUNTIME VERIFIED (startup only) | `work/ui_launch_check.ps1`: process started, window title `MDocr v1.0`, Responded=True. Screenshot captured the desktop browser, not the app window, so UI appearance is NOT visually verified. |
| Portable publish | BUILD VERIFIED | `dotnet publish ... -p:PublishSingleFile=true -o distribution/portable-audit-20261218` succeeded; ZIP `distribution/MDocr-v1.0-paddle-audit-20261218-Portable.zip` (83,710,259 bytes, SHA-256 `502a39357797cf8062e4268bf692cbb9d4cfc333e7f73d0b98c8732c6db0b214`). No models or optional runtimes bundled. |
| Windows Setup (.exe) | NOT IMPLEMENTED IN THIS SESSION | Inno Setup (`ISCC.exe`) is not installed on this machine; existing installer script was not rebuilt. |

## PaddleOCR-VL-1.8 + PP-DocLayoutV4 (real inference, llama.cpp b13435-cpu, `--special`)

Input: `work/pdf-fixtures/english-offline.png` (1650x200, SHA-256 `bfafe47c...e7e2f`) unless noted.
Model SHA-256 `01583c92...414ac`, projector SHA-256 `7562bdda...b567`, layout `inference.pdiparams` SHA-256 `7d05848c...cc8b`.

| Mode | Status | Observed result |
| :--- | :--- | :--- |
| Plain OCR | FUNCTIONALLY VALIDATED (single sample) | `OCR SAMPLE 2026 - English` in 30.1 s; `results/ocr-en.json`. |
| Spotting (English) | FUNCTIONALLY VALIDATED (single sample) | 8 LOC tokens -> 1 polygon `[[66.0,48.4],[1593.9,48.4],[1593.9,168.2],[66.0,168.2]]` inside image; text `OCR SAMPLE 2026 - English`; 35.6 s; overlay `results/spotting-en-overlay.png`; parsed `results/spotting-en-parsed.json`. |
| Spotting (Arabic) | FUNCTIONALLY VALIDATED (single sample) | Input `work/pdf-fixtures/arabic-offline.png` (1270x180); 8 LOC tokens -> 1 polygon `[[69.8,56.7],[1178.6,56.7],[1178.6,153.9],[69.8,153.9]]`; text `مرحبا بالعالم - اختبار التعرف`; 17.0 s; overlay `results/spotting-ar-overlay.png`. |
| Formula Recognition | FUNCTIONALLY VALIDATED (single sample) | `\[\mathrm{OCR~SAMPLE~2026-English}\]` in 28.2 s; `results/formula-en.json`. |
| Table Recognition | FUNCTIONALLY VALIDATED (single sample) | `<fcel>OCR SAMPLE 2026 - English<nl>` in 26.0 s; `results/table-en.json`. |
| Chart Recognition | FUNCTIONALLY VALIDATED (single sample) | `Item | Value` / `OCR SAMPLE | 2026 - English` in 31.1 s; `results/chart-en.json`. |
| Document Parsing (PP-DocLayoutV4) | FUNCTIONALLY VALIDATED (single sample) | Workbench + llama.cpp: 1 region label `text`, bbox `[4,0,1649,200]`, text `OCR SAMPLE 2026 - English</s>`; 51.8 s total, pipeline ready in 13.8 s; `results/parse-en.json`. The EOS-strip patch was added after this run; a re-run was blocked by the adaptive RAM gate (free RAM 5.45 GB < 5.56 GB required), so the clean-text parse output is source-verified only. |
| Peak memory | MEASURED | llama-server peak RSS about 1.80 GB; minimum free RAM 3.41 GB during parse, above the 3.41 GB adaptive reserve. |
| CUDA / Vulkan | NOT VERIFIED | No dedicated CUDA/Vulkan llama.cpp runtime installed; Auto resolves to CPU. |
| Native Paddle CPU backend | NOT RE-RUN | Previous probe hit the RAM gate; not retested in this session. |

### Defects found and fixed in PaddleOCR-VL path
1. `probe_direct_mode.py` sent prompt text before the image. The upstream workbench sends image first. With text first, Spotting returned no LOC tokens even with `--special`. Fixed to image-first; Spotting then produced real LOC tokens.
2. `PaddleVlWorkbenchHost.cs` launched llama-server with a hand-built argument list that omitted `--special`. Fixed to use `PaddleVlEngine.BuildLlamaServerArgs` (includes `--special`).
3. Upstream `parse_spotting_output` rejected real output because `--special` appends the EOS token `</s>` after the LOC tokens. Patched the local upstream copy (`integration/paddle-vl/upstream/app.py`) to tolerate and strip trailing end tokens; also strips EOS from OCR/formula/table/chart/parse text. `UPSTREAM_SHA256.json` updated for `app.py`.
4. `PaddleVlWorkbenchWindow.cs` used fixed ports 8780/8781, ignored the selected native backend, and could not find `Start-Workbench.ps1` in a published layout. Fixed: dynamic loopback ports, native vs llama.cpp backend handling, `MOSS_DATA_DIR`/`-DataRoot` passed, packaged script lookup, process-exit checks.
5. `run_acceptance_tests.ps1` cached stdout (which excluded `output`) and required status `PASS` that the probe never wrote, so caching never worked; parse mode was a stub. Fixed: copies `probe-<task>-result.json`, checks `input_sha256` + mode-specific output, and runs new `probe_parse.py` for real Document Parsing.

## ocrgraft searchable PDF (isolated Python 3.12.15 runtime)

| Test | Status | Observed result |
| :--- | :--- | :--- |
| Arabic single page | FUNCTIONALLY VALIDATED | `data/corpus/ar-scan.pdf` + text `بسم الله الرحمن الرحيم`: 4 words placed, 0 estimated, 0 filled, 0 not placed; extracted text `' بسم الله الرحمن الرحيم'`; `test-outputs/v2/ar-tess-v2.pdf`. |
| English single page | FUNCTIONALLY VALIDATED | `data/corpus/en-scan.pdf`: 5 words placed, 0 not placed; extracted `'MOSS OCR Studio benchmark test '`; `test-outputs/v2/en-tess-v2.pdf`. |
| Multi-page (Arabic + English) | FUNCTIONALLY VALIDATED | 2-page PDF: page 1 4/4 words, page 2 5/5 words; extracted both texts in order; `test-outputs/v2/two-page-searchable.pdf`. |
| Existing text layer detection | FUNCTIONALLY VALIDATED | Re-running on `ar-tess-v2.pdf`: `page 1: skipped, already has text`; no duplicate layer; `test-outputs/v2/ar-skip.pdf`. |
| Locator readiness | RUNTIME VERIFIED | `find_tesseract()` runs `--list-langs` with `TESSDATA_PREFIX`; found Tesseract 5.4.0 at `data/runtimes/tesseract/tesseract.exe` with `data/models/Tesseract/tessdata` (`ara+eng`). |
| Auto locator selection | SOURCE IMPLEMENTED / BUILD VERIFIED | `OcrGraftEngine.ProbeTesseract()` executes Tesseract and checks `ara`/`eng`; Auto uses MOSS Arabic locator only when verified, else RapidOCR. Not exercised through the WPF dialog. |
| WPF Searchable PDF export dialog | SOURCE IMPLEMENTED / BUILD VERIFIED | New `SearchablePdfExportWindow.cs` wired to File menu and Export menu: locator choice, strict `--no-fill`, output path, progress, cancel, missing-word warnings. Not clicked through in the running app. |
| 30-document CER/WER benchmark | NOT RUN | Only the 3 small corpus scans above were tested. No CER/WER or 30-document validation is claimed. |

### Defects found and fixed in ocrgraft path
1. `ocrgraft.pth` pointed to the absolute development path `D:\App Window\MOSS OCR Studio\integration\ocrgraft\upstream\src`. Replaced with a real package copy in the isolated runtime `Lib/site-packages/ocrgraft`; verified `ocrgraft.__file__` resolves inside the runtime.
2. `moss_arabic_locator.py` only searched relative to its own source location and trusted file existence. Rewritten to resolve via `MOSS_DATA_DIR`/`MOSS_TESSERACT_EXE`/`MOSS_TESSDATA_PREFIX`, execute `--list-langs`, require `ara`/`eng`, pick the available language, parse TSV with `split('\t', 11)`, set line score from confidence, and raise clear errors.
3. `OcrGraftEngine.cs` Auto selected Tesseract only because `ModelRegistry.TesseractExe` existed. Fixed to run a real probe; explicit `MossArabic` fails clearly when not ready; cancellation now kills the child process tree; locator module is found in packaged output (`ocrgraft/moss_arabic_locator.py` copied by csproj).
4. `ModelManagerWindow.cs` had no Download/Verify/Delete wiring for `paddleocr-vl-1.8`. Added pinned Hugging Face URLs + SHA-256/size checks for GGUF, mmproj and PP-DocLayoutV4 files, Verify, and Delete actions. Download/Verify were not clicked in the running UI.

## Remaining blockers / not verified
- Windows Setup `.exe` not built (Inno Setup missing).
- Python runtimes (`paddle-vl-py312`, `ocrgraft-py312`) are still virtual environments whose `pyvenv.cfg` points to the developer's uv Python on C:. They are not relocatable as-is; an installer/runtime manager step is required to recreate or package a portable Python. They are excluded from the portable ZIP.
- WPF UI (main window, Model Manager, workbench WebView2, searchable PDF dialog) was not visually reviewed.
- GPU backends, 30-document ocrgraft benchmark, CER/WER, multi-page PaddleOCR-VL parsing, and full regression of every existing engine were not run.
