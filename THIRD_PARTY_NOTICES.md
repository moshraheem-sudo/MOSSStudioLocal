# Third-party notices

## Bundled with the app
- MOSS OCR Studio app code and scripts (easyocr_worker.py, winocr.ps1): own code.
- Rust worker (moss-ocr-studio.exe): Tauri 2.13 (MIT/Apache-2.0), LiteParse 2.23.3 + liteparse-pdfium (Apache-2.0), ort/ONNX Runtime bindings (MIT), serde, base64, tokio, reqwest (rustls), sha2, image (MIT or Apache-2.0).
- onnxruntime.dll: ONNX Runtime (MIT).
- pdfium.dll: PDFium (BSD-3-Clause).
- .NET 8 / WPF runtime and VC++ libraries: Microsoft distribution terms (self-contained publish).
- Embedded Python runtimes (ocrgraft-py312, paddle-vl-py312, waraqa/rapidocr as applicable): Python (PSF), bundled by the app. Version: Python 3.12.x. UNVERIFIED: exact interpreter patch version and bundled wheel list were not re-checked for this notice.

## Downloaded at runtime
- llama.cpp b13159 CPU runtime: MIT. URL: GitHub release.
- Tesseract runtime ZIP: Tesseract (Apache-2.0), Leptonica (BSD-2-Clause), support libs.
- Tesseract traineddata (ara, eng; fast/best/standard): Apache-2.0.
- EasyOCR runtime ZIP: Python (PSF), PyTorch/torchvision (BSD-3-Clause), EasyOCR (Apache-2.0), OpenCV (Apache-2.0), NumPy/SciPy/scikit-image (BSD-3-Clause).
- EasyOCR weights (craft_mlt_25k.pth, arabic.pth, english_g2.pth): EasyOCR model files (Apache-2.0 per upstream).
- PaddleOCR PP-OCRv5 / Squiddle PP-OCRv6 recognizers and detector: Apache-2.0.
- PaddleOCR-VL-1.8 GGUF + PP-DocLayoutV4: Apache-2.0.
- paddleocr-vl-web workbench: upstream license included in integration/paddle-vl/upstream/LICENSE. Local patch: trailing EOS handling.
- ocrgraft: Apache-2.0; license in integration/ocrgraft/upstream/LICENSE.
- Nuqta 0.8B/4B GGUF: Apache-2.0 (publisher). Built on Qwen3.5 (Apache-2.0).
- OCRia-nano weights: OCRia-nano Model License (modified Open RAIL-M). UNVERIFIED for unrestricted redistribution: commercial use above $2M revenue/funding and use in a competing OCR/parsing product require a separate license from LlamaIndex. This app downloads weights only on user request; weights are not bundled.
- Waraqa light models: Apache-2.0 (publisher). UNVERIFIED: exact upstream license text not bundled.
- RapidOCR light models: Apache-2.0 (publisher). UNVERIFIED: exact upstream license text not bundled.

## Candidates (not installable from the UI until approved)
- Nuqta 0.8B/4B: Apache-2.0 (publisher) — UNVERIFIED exact license text.
- Squiddle PP-OCRv6 Tiny/Small/Medium: Apache-2.0 (publisher) — UNVERIFIED.
- PaddleOCR v5 English: Apache-2.0 (publisher) — UNVERIFIED.
- PaddleOCR v6 Small detector+recognizer: Apache-2.0 (publisher) — UNVERIFIED.
- Arabic PP-OCRv6 Small (medyas): Apache-2.0 (publisher) — UNVERIFIED.
- ocrs + RTen models: engine Apache-2.0/MIT; weights CC-BY-SA-4.0. BLOCKED from distribution (ShareAlike review needed).
- docTR Mobile ONNX: Apache-2.0 (publisher) — UNVERIFIED.
- TrOCR Small Printed: model-weight license not stated. BLOCKED.
- TrOCR Small Handwritten: no explicit license. BLOCKED.
- Kraken Arabic historical manuscripts: CC-BY-NC-SA-4.0. BLOCKED (non-commercial/share-alike).

## UNVERIFIED components
1. Embedded Python runtime exact version and wheel manifest.
2. Waraqa and RapidOCR exact upstream license text.
3. Squiddle, Paddle v5 English, Paddle v6, medyas, docTR publisher license text.
4. TrOCR license (not stated upstream).
5. OCRia-nano redistribution permission for this OCR product (likely needs separate license).
None of the blocked candidates are installable from the UI.