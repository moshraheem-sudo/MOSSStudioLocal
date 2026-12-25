# Licenses and attribution

LiteParse engine: Apache-2.0 (https://github.com/run-llama/liteparse/blob/main/LICENSE).

OCRia-nano weights: OCRia-nano-1 Model License (https://huggingface.co/llamaindex/OCRia-nano/blob/main/LICENSE). Personal/research use is permitted subject to the full license. A competing OCR/parsing product may need separate permission. Model weights are not bundled.

ONNX Runtime: MIT.

## Redistribution audit (MDocr v1.0, 2026-12-13)

Bundled in the portable ZIP / Setup:
- MDocr WPF application and scripts (easyocr_worker.py, winocr.ps1): own code.
- Rust worker (moss-ocr-studio.exe): Tauri 2.13 (MIT/Apache-2.0), LiteParse 2.23.3 + liteparse-pdfium (Apache-2.0), ort/ONNX Runtime bindings (MIT), serde/serde_json, base64, tokio, reqwest (rustls), sha2, image (all MIT or Apache-2.0). All permissive.
- onnxruntime.dll: MIT.
- pdfium.dll: PDFium, BSD-3-Clause.
- D3DCompiler_47_cor3.dll, wpfgfx_cor3.dll, PresentationNative_cor3.dll, PenImc_cor3.dll, vcruntime140_cor3.dll: Microsoft .NET/WPF runtime and VC++ redistributable libraries, redistributable under Microsoft's distribution terms as part of a self-contained .NET publish.

Optional runtimes downloaded by the Runtime Manager (not bundled in the portable ZIP):
- Tesseract runtime ZIP: Tesseract OCR (Apache-2.0; full text in the archive's LICENSES.txt), Leptonica (BSD-2-Clause), plus permissive support libraries (zlib/png-style, BSD-style, libjpeg-turbo, giflib, libwebp).
- EasyOCR runtime ZIP: Python (PSF), PyTorch/torchvision (BSD-3-Clause), EasyOCR (Apache-2.0), OpenCV (Apache-2.0), NumPy/SciPy/scikit-image (BSD-3-Clause). Per-component license files are included inside the archive.

Models downloaded on demand by the Model Manager (never bundled; user downloads at own responsibility):
- PaddleOCR PP-OCRv5 / Squiddle PP-OCRv6 recognizers and detector: Apache-2.0.
- EasyOCR weights, Tesseract tessdata (fast/best/standard): Apache-2.0.
- Nuqta GGUF models (optional, not yet operational): publisher states Apache-2.0.
- OCRia-nano weights: covered by the OCRia-nano-1 Model License (LlamaIndex). Personal/research use is permitted subject to the full license; a competing OCR/parsing product may need separate permission. Weights are NOT bundled with MDocr and are downloaded only when the user chooses them in Model Manager.

Catalogue entries excluded from distribution over license terms: Kraken historical handwriting (CC-BY-NC-SA-4.0) and ocrs/RTen weights (CC-BY-SA-4.0); TrOCR entries excluded (no explicit weight license).

## Additional components (2026-12-18 audit)

- PaddleOCR-VL-1.8 / PaddleOCR-VL-1.8-GGUF / PP-DocLayoutV4 (PaddlePaddle, Hugging Face): Apache-2.0. Model weights are NOT bundled; downloaded on demand with pinned revision and SHA-256.
- paddleocr-vl-web workbench (https://github.com/hqman/paddleocr-vl-web): upstream license file is included in `integration/paddle-vl/upstream/LICENSE` and copied to `PaddleVL/LICENSE`. Local patch: trailing EOS token handling in `app.py`.
- ocrgraft (https://github.com/IamSmokeY/ocrgraft, commit c93db99abe88703684667932b4ef59f36b20cb4e): Apache-2.0; license in `integration/ocrgraft/upstream/LICENSE`. Not bundled in the base portable ZIP; installed in an optional isolated runtime.
- llama.cpp (ggml-org/llama.cpp): MIT; optional runtime, not bundled.
- Tesseract OCR 5: Apache-2.0; Leptonica BSD-2-Clause; optional runtime/traineddata, not bundled.
- Python 3.12: PSF License; optional isolated runtimes, not bundled.
