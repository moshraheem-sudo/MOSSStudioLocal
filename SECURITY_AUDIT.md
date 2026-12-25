# Security Audit (updated 2026-12-18 after independent audit)

- **Loopback Binding**: `llama-server.exe` and the workbench bind to `127.0.0.1` only. Ports are now chosen dynamically from free loopback ports in both `PaddleVlWorkbenchHost` and `PaddleVlWorkbenchWindow` (previously fixed 8780/8781 could collide or be hijacked).
- **Process Ownership Checks**: health checks now fail if the owned process has exited; startup uses `--host 127.0.0.1` and dynamic ports.
- **WebView2 Navigation Guard**: `NavigationStarting` cancels any URL outside `http://127.0.0.1:<active workbench port>`; `NewWindowRequested` blocks popups.
- **Model Integrity**: GGUF, mmproj, PP-DocLayoutV4 and native weights are checked against publisher SHA-256 constants before launch; Model Manager Verify uses the same hashes.
- **Subprocess Safety**: `OcrGraftEngine.GraftAsync` now kills the child process tree on cancellation; Tesseract locator uses `subprocess.run` with list args, timeout and no shell.
- **Process Cleanup**: workbench window and host kill process trees on stop/close; probe scripts terminate owned processes in `finally`.
- **Logging**: PaddleOCR-VL child stdout/stderr is written to `data/paddle-vl/logs/` instead of being discarded.
- **No Hardcoded User Credentials / API Keys**: none found in audited files.
- **Risk Note**: llama-server still logs no API key and permissive CORS; acceptable only while bound to loopback. Keep loopback-only.
