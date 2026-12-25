# MOSS OCR Studio — Full Source Audit (2026-12-18)

## Git State Snapshot
- Modified tracked files: `CHECKPOINT.md`, `SAFE_BUILD.ps1`, `native-wpf/Moss.Native/MainWindow.xaml`, `native-wpf/Moss.Native/MainWindow.xaml.cs`, `native-wpf/Moss.Native/ModelRegistry.cs`, `native-wpf/Moss.Native/Moss.Native.csproj`, `native-wpf/Moss.Native/NuqtaWorker.cs`.
- New untracked source files: `HardwareBackend.cs`, `OcrGraftEngine.cs`, `PaddleVlEngine.cs`, `PaddleVlWorkbenchWindow.cs`, `PaddleVlWorkbenchHost.cs`, `integration/`.

## Component Audit
| File | Status | Findings |
| :--- | :--- | :--- |
| `HardwareBackend.cs` | BUILD VERIFIED | Dynamic RAM (`GlobalMemoryStatusEx`), core count, `nvcuda.dll`/`vulkan-1.dll` detection, adaptive reserve (20% total RAM clamped 1–4 GiB). **Gap**: DLL presence alone does not guarantee functional CUDA/Vulkan acceleration. |
| `PaddleVlEngine.cs` | BUILD VERIFIED | Defines all 6 modes; `BuildLlamaServerArgs(...)` passes `--special` for `<|LOC_...|>` preservation and adaptive `--threads`. Dynamic paths via `ModelRegistry.DataDirectory`. |
| `PaddleVlWorkbenchWindow.cs` | BUILD VERIFIED | Embeds `Microsoft.Web.WebView2` `1.0.4402.50` with `NavigationStarting` loopback guard (`http://127.0.0.1:8780`) and `NewWindowRequested` popup blocking. External browser fallback retained. **Gap**: UI not yet screenshot-verified at runtime. |
| `ModelRegistry.cs` | BUILD VERIFIED | Registers `paddleocr-vl-1.8` at `EngineIndex = 19` (zero conflicts confirmed). Reports GGUF, `mmproj`, `PP-DocLayoutV4`, `llama-server.exe` readiness. **Gap**: Download/repair/remove UI wiring in `ModelManagerWindow.cs` is not yet implemented for `paddleocr-vl-1.8`. |
| `OcrGraftEngine.cs` | SOURCE IMPLEMENTED | Wraps pinned `ocrgraft` (`c93db99abe88703684667932b4ef59f36b20cb4e`, Apache-2.0) with `--no-fill`, UTF-8 env vars, and CLI args matching verified `src/ocrgraft/cli.py` (`source`, `target`, `--text`, `--no-fill`). **Gap**: Isolated Python 3.12 venv `data/runtimes/ocrgraft-py312` does not exist yet. |
| `NuqtaWorker.cs` | BUILD VERIFIED | Uses `HardwareBackend.Detect()` for adaptive RAM reserve and thread count. Unchanged `--special` (not required for Nuqta). |
| `integration/paddle-vl/probe_direct_mode.py` | RUNTIME VERIFIED | Passes `--special`; correctly enforces adaptive RAM gate (`BLOCKED` at 2.0 GiB free RAM vs ~5.2 GiB required). |
| `integration/paddle-vl/run_acceptance_tests.ps1` | SOURCE IMPLEMENTED | Strict caching requires `status == "PASS"`, matching `task`, `input_sha256`, non-empty `output`, and `<|LOC_\d+|>` for `spotting`. |
