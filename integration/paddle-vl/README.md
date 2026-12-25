# PaddleOCR-VL-1.8 integration stage

`upstream/` began as a byte-for-byte copy of the reference workbench source, static UI, vendored preview libraries, and Apache 2.0 license. `UPSTREAM_SHA256.json` records that baseline. `app.py` now has one configuration-only addition for `PADDLEOCR_LAYOUT_MODEL_PATH`, allowing reuse of the verified local layout weights; the original inference mechanisms remain in place. Native CPU loading breached this machine's Safe Mode RAM gate before inference, so no OCR readiness claim is made.

## Isolated environment

Python 3.12 is required. Create the environment on D: from the project root:

```powershell
& 'C:\Users\alarabi\AppData\Roaming\uv\python\cpython-3.12.15-windows-x86_64-none\python.exe' -m venv data\runtimes\paddle-vl-py312
```

The reference dependency list is `upstream/requirements-doc.txt`. Installing it may download a large PaddlePaddle runtime and model files. Confirm exact package sizes, license terms, hardware compatibility, and model publisher digests before installation through a future Model Manager flow. Do not bundle these dependencies or weights with the base application.

Once dependencies and a verified model are installed, launch with:

```powershell
.\integration\paddle-vl\Start-Workbench.ps1 -Backend native -ModelPath data\models\paddleocr-vl-1.8
```

For an independently installed local llama.cpp server, use `-Backend llama-cpp -ServerUrl http://127.0.0.1:8080/v1`. Other upstream server backend names are accepted with an explicit URL. The launcher sets session, cache, and temporary paths on D:, binds only to loopback, and disables model preload. The workbench is not considered Ready merely because the environment and weights exist. A local inference and corpus benchmark are required.

## Current boundary

The original WPF OCR engine list, settings, and exports are unchanged. The copied workbench is a separate integration stage; desktop embedding, model download management, per-page cancellation, inference verification, parity tests, and packaging are pending. See `ARCHITECTURE.md` and the main `CHECKPOINT.md`.
