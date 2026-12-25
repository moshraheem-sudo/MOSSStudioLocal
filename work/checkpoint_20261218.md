# MOSS OCR Studio — Checkpoint (safe-pause state, 2026-12-18 21:46 UTC)

Status: **PAUSED at user request at a safe checkpoint.** No background build or test is running.
Current phase: unified main-window UI is implemented and visually verified; relocatable Python runtimes and a relocatable Portable ZIP are built and extraction-tested; Setup EXE script is ready and Inno Setup ISCC was found at `C:\Users\alarabi\AppData\Local\Programs\Inno Setup 6\ISCC.exe` but not yet compiled.

## Current session results (2026-12-18)

### 1. Unified MainWindow workspace host (Priority 1–4)
- `IWorkspaceView.cs` added (`CanClose`, `OnClosed`). `MainWindow.xaml` now has `MainWorkspace` plus overlay `WorkspaceOverlay` with header Back button (`WorkspaceBackButton`), title (`WorkspaceTitle`), `WorkspaceContent`.
- `MainWindow.xaml.cs` adds `ShowWorkspace`, `WorkspaceBack_Click`, `Settings_Click`, `ApplyUiDirection`, `RefreshAfterModelManagerAsync`. Main content stays alive under the overlay, so loaded PDF, OCR results, engine selection, settings and downloads are preserved.
- Internal views created: `ModelManagerView.cs` (from ModelManagerWindow), `ModelSetup.cs` partial renamed, `RuntimeManagerView.cs` (from RuntimeManagerWindow), `SearchablePdfView.cs` (from SearchablePdfExportWindow), `PaddleVlWorkspaceView.cs` (new), `SettingsView.cs` (new). Old `ModelManagerWindow.cs`, `RuntimeManagerWindow.cs`, `SearchablePdfExportWindow.cs`, `PaddleVlWorkbenchWindow.cs` removed after backup in `work/backups/ui-unification-20261218/`.
- `PaddleVlWorkspaceView`: immediate UI, lazy/automatic `PaddleVlWorkbenchHost.StartAsync(Auto)`, Open PDF/Image, clipboard paste, drag-drop, page preview/navigation, 6 modes, progress/cancel, result text, polygon overlay, copy/export, Advanced settings expander (backend/restart/stop/logs).
- Branding unified to **MOSS OCR Studio** in window title, About, tray, Smart Snip title, App startup messages, csproj Product/Title/Description, installer scripts. Internal names (`Moss.Native.exe`, namespaces, data paths, `MDocr.ico`, AppId) preserved for compatibility.
- Fixed real bug found during UI test: `SaveSearchablePdf_Click` used `section.Number - 1` but page numbers are 0-based; corrected to `section.Number`. Before fix the UI showed "No OCR text is available"; after fix Searchable PDF workspace opened normally.
- RTL Back arrow flips between `←` and `→`; UI direction saved as `ui_direction` in `ui-settings.json`; existing settings preserved.

### 2. Visual verification (Priority 5) — actual WPF windows via `PrintWindow(PW_RENDERFULLCONTENT=2)` + UIAutomation
Screenshots in `work/ui-shots/` (real `Moss.Native.exe` window, 1942x1042):
- `01-main-dark-ltr.png`; `02-model-manager.png`; `03-main-after-back.png`; `04-paddle-vl-workspace.png`.
- `05-settings-dark-ltr.png`; `06-settings-light.png`; `07-settings-light-rtl.png`; `08-main-light-rtl.png`; `09-main-maximized-light-rtl.png`.
- `10-main-pdf-loaded.png` (Arabic corpus PDF loaded); `11-main-ocr-result.png` (OCRia-nano 1.5 Arabic result on main workspace); `12-searchable-pdf-workspace.png` (internal Searchable PDF Export view); `13-paddle-vl-ready.png`, `14-paddle-vl-image-loaded.png`, `15-paddle-vl-result.png` (Document Parsing result `OCR SAMPLE 2026 - English` with polygon overlay); `16-main-after-paddle-back.png` (Back restores main workspace with OCR result preserved).
- After standalone runtime conversion: `17-paddle-runtime-reloc-ready.png`, `18-paddle-runtime-reloc-result.png` (Document Parsing finished in 24.1 s, 1 region, clean text without `</s>`).
- Extracted Portable ZIP test: `19-portable-extracted-main.png` (status "Model integrity verified; local OCR engine ready", "OCRia 1.5 Installed · Ready"); `20-portable-extracted-ocr.png` (Arabic OCR from bundled corpus: "Extraction complete · OCRia-nano 1.5 · 1 page(s) in 0.84 s").
- Note: `work/portable-verify.json` was not written because `portable_verify.ps1` hung after the OCR screenshot; that background job was stopped and the temp directory removed. The extracted runtimes import check was therefore not completed in that run.

### 3. Runtime portability (Priority 6)
- Converted `data/runtimes/ocrgraft-py312` and `data/runtimes/paddle-vl-py312` from uv venvs to standalone CPython 3.12.15 copies: full base CPython copied into each runtime root, `pyvenv.cfg` removed, `Scripts\python.exe`, `pythonw.exe`, activate scripts and `.exe` launchers removed. Backups of the old `pyvenv.cfg` files in `work/backups/runtimes-20261218/`.
- Code updated to prefer runtime root `python.exe`: `OcrGraftEngine.cs` (also no longer uses `Scripts\ocrgraft.exe`; invokes `python -c` module entry), `PaddleVlWorkbenchHost.cs`, `integration/paddle-vl/Start-Workbench.ps1`, `integration/paddle-vl/run_acceptance_tests.ps1`.
- Relocation test 1 (`work/relocation_test.ps1`, `work/relocation-test.json`): temp copy of both runtimes; ocrgraft module loaded from temp, CLI exit 0; PaddleOCR imports loaded from temp, uvicorn app startup completed. Health poll returned null (backend URL was intentionally unreachable in that test), process was stopped.
- Relocation test 2 (`work/relocation_ocrgraft.ps1`, `work/relocation-ocrgraft.json`): temp copy of ocrgraft runtime + locator: `page 1: 4 words placed (0 estimated, 0 filled in), 0 not placed`, output PDF written. This proves the ocrgraft runtime and Arabic locator work after moving.

### 4. Remaining functional validation (Priority 7)
- Parse EOS-strip fix validated live through the app: Document Parsing output is `OCR SAMPLE 2026 - English` with no trailing `</s>` (screenshots 15/18).
- Spotting polygon geometry (`work/validation-evidence.json`): English bbox IoU 0.8806, 97.73% of ink pixels inside polygon; Arabic bbox IoU 0.8143, 97.04% of ink pixels inside polygon.
- Arabic searchable PDF (`integration/ocrgraft/test-outputs/v2/ar-tess-v2.pdf` vs `data/corpus/ar-scan.pdf`): extracted text `بسم الله الرحمن الرحيم`; all 4 words found by text search; rendered page visual diff mean 0.0, max 0, 0 changed pixels (perfect visual preservation).
- Not yet done: 30-document ocrgraft benchmark; formula/table/chart/layout accuracy against ground truth; all existing OCR engines regression; full cancellation/process-cleanup tests in the new views; GPU backends (no compatible runtime/hardware verification).

### 5. Distribution (Priority 8)
- Staged `distribution/MOSS-OCR-Studio-1.0.0-Portable/` (2.2 GB) with self-contained app, `moss-ocr-studio.exe` worker, `easyocr_worker.py`, `PaddleVL`, `ocrgraft` locator, `data/models/ocria-nano`, `data/models/Tesseract/tessdata/{ara,eng,osd}.traineddata`, `data/runtimes/{ocrgraft-py312,paddle-vl-py312,llama-cpp,tesseract}`, sample corpus, `LICENSES.md`.
- Built `distribution/MOSS-OCR-Studio-1.0.0-Portable.zip` (770 MB) and checksum `distribution/MOSS-OCR-Studio-1.0.0-Portable.sha256`: `00d2dfd908650ec752080031a96826cbfa731b9c587107c6ffc1c719eed289b8`.
- Included worker `moss-ocr-studio.exe` + `easyocr_worker.py` after the first extracted-ZIP test showed "Local OCR/PDF worker was not found beside the application"; re-test from the updated ZIP passed OCR (screenshots 19/20).
- `installer/MOSS_OCR_Studio.iss` updated: MOSS OCR Studio branding, `1.0.0`, stages from `distribution\MOSS-OCR-Studio-1.0.0-Portable`, offline runtimes/models included, excludes `Moss.Native.pdb`/`*.pyc`/`__pycache__`, preserves existing user settings (`data/ui-settings.json`, `data/settings.json` not shipped in stage), adds WebView2 detection + optional official bootstrapper install. Not compiled yet.
- Optional downloads remain for PaddleOCR-VL GGUF/layout models, EasyOCR runtime/models, GPU llama.cpp runtimes (Model Manager / Runtime Manager).

### 6. Stopped hanging command
- `work/portable_verify.ps1` (background process id `8976`, shell PID 2492) was still running after screenshots 19/20 were captured. It did not finish its finally block (extracted runtime checks and cleanup). It was stopped with `process stop`; leftover `Moss.Native.exe` PID 36436 was terminated and temp folder `moss-portable-6da7a615` removed. No 7z, PowerShell, or app test process remains from this session.

## Next safe steps after resume
1. Compile the Setup executable: `"C:\Users\alarabi\AppData\Local\Programs\Inno Setup 6\ISCC.exe" installer\MOSS_OCR_Studio.iss` (expect a long LZMA2 build); compute SHA-256 of `dist\MOSS-OCR-Studio-1.0.0-Setup.exe`.
2. Fix/trim `work/portable_verify.ps1` finally-block hang (run runtime checks separately with timeouts) and optionally produce `work/portable-verify.json` from the already-proven ZIP.
3. Finish remaining functional tests: 30-document ocrgraft benchmark, ground-truth accuracy for formula/table/chart/layout, full engine regression, cancellation/cleanup in new views.
4. Update `FUNCTIONAL_ACCEPTANCE_REPORT.md`, `KNOWN_ISSUES.md` and `LICENSES.md` to reflect the checkpoint state.

---

# Historical checkpoint (pre-2026-12-18)

