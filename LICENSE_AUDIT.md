# MOSS OCR Studio — License Audit (`LICENSE_AUDIT.md`)

**Date**: 2026-12-25  
**Machine-readable registry**: [MODEL_LICENSES.json](MODEL_LICENSES.json)

## Core Compliance Principle
> On-demand downloading does **NOT** bypass model license restrictions. Components that prohibit use or distribution inside a competing OCR / document-parsing product are gated out of **Public / Release** builds at compile time (`PUBLIC_EDITION`) and retained only inside **Research / Debug** builds (`RESEARCH_EDITION`).

## Build Editions (Same Project, Zero Code Duplication)
Defined in `native-wpf/Moss.Native/Moss.Native.csproj`:
- **`Research` Edition** (`Debug`, `Research` → defines `RESEARCH_EDITION`): Includes `OCRia-nano 1.5` for Research Purposes in accordance with its license.
- **`Public` Edition** (`Release`, `Public` → defines `PUBLIC_EDITION`): Disables/excludes `OCRia-nano 1.5` until written licensing permission is obtained from LlamaIndex.

## Verified License Matrix

| Component | License | Research | Commercial | Public Dist. | On-Demand (Public) | Source |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **OCRia-nano 1.5** | Modified OpenRAIL-M (LlamaIndex) | Yes | Restricted* | **No** | **No** | https://huggingface.co/llamaindex/OCRia-nano/blob/main/LICENSE |
| LiteParse (Rust) | Apache-2.0 | Yes | Yes | Yes | Yes | https://github.com/run-llama/liteparse/blob/main/LICENSE |
| PaddleOCR PP-OCRv5 (det/ar/en) | Apache-2.0 | Yes | Yes | Yes | Yes | https://huggingface.co/PaddlePaddle |
| PaddleOCR-VL-1.8 GGUF + PP-DocLayoutV4 | Apache-2.0 | Yes | Yes | Yes | Yes | https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.8-GGUF |
| paddleocr-vl-web | Apache-2.0 | Yes | Yes | Yes | Yes | https://github.com/hqman/paddleocr-vl-web |
| Squiddle PP-OCRv6 (Tiny/Small/Medium) | Apache-2.0 | Yes | Yes | Yes | Yes | https://huggingface.co/storytracer/squiddleocr |
| Nuqta Arabic OCR (0.8B / 4B GGUF) | Apache-2.0 | Yes | Yes | Yes | Yes | https://huggingface.co/SalahALHaismawi/Nuqta-Arabic-OCR-0.8B-GGUF |
| Waraqa v0.1.0 | Apache-2.0 | Yes | Yes | Yes | Yes | https://huggingface.co/ieasybooks-org/waraqa |
| RapidOCR 3.10 + monkt Arabic ONNX | Apache-2.0 | Yes | Yes | Yes | Yes | https://huggingface.co/monkt/paddleocr-onnx |
| Tesseract 5 + tessdata | Apache-2.0 (Leptonica BSD-2) | Yes | Yes | Yes | Yes | https://github.com/tesseract-ocr/tesseract |
| EasyOCR 1.7.2 + weights | Apache-2.0 (PyTorch BSD-3) | Yes | Yes | Yes | Yes | https://github.com/JaidedAI/EasyOCR |
| llama.cpp (`b13159` / `b13435`) | MIT | Yes | Yes | Yes | Yes | https://github.com/ggml-org/llama.cpp |
| ocrgraft (`c93db99...`) | Apache-2.0 | Yes | Yes | Yes | Yes | https://github.com/IamSmokeY/ocrgraft |
| ONNX Runtime | MIT | Yes | Yes | Yes | Yes | https://github.com/microsoft/onnxruntime |
| PDFium | BSD-3-Clause | Yes | Yes | Yes | Yes | https://pdfium.googlesource.com/pdfium/ |
| Python 3.12 / 3.14 | PSF License | Yes | Yes | Yes | Yes | https://www.python.org/ |

### *OCRia-nano 1.5 Restriction Detail (`data/models/ocria-nano/LICENSE`)
- **Section I(o) — Competing Service**: *"any product or service, including any API, hosted service or software, that offers document parsing, optical character recognition, or extraction of text, tables, charts or fields from documents, and that competes with any product or service offered by Licensor or its affiliates, including LlamaParse and LlamaCloud."*
- **Attachment A §2(a)–(c)**: Prohibits commercial use above `$2,000,000` gross revenue or `$2,000,000` total funding, and prohibits use **in or as part of a Competing Service regardless of revenue or funding**, except for **Research Purposes**.
- **Licensing contact**: https://www.llamaindex.ai/contact

## Excluded Candidates (Not Installable)
- **Kraken historical handwriting** (`CC-BY-NC-SA-4.0`) — excluded.
- **ocrs / RTen weights** (`CC-BY-SA-4.0`) — excluded.
- **TrOCR** (no explicit weight license) — excluded.
