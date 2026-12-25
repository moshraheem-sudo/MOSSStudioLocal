# PaddleOCR-VL-1.8 Web Workbench

**English** | [简体中文](README_zh.md)

A lightweight, local-first, split-pane Web UI for **[PaddleOCR-VL-1.8](https://github.com/PaddlePaddle/PaddleOCR)** across **Apple Silicon (MLX Metal)**, **NVIDIA GPU (vLLM / SGLang / Docker)**, **Windows / Linux / AMD / CPU (`llama.cpp` / Native PaddlePaddle)**, **FastDeploy**, and **remote OpenAI-compatible VLM servers**.

It combines **PP-DocLayoutV4** (layout detection, reading order, automatic figure cropping) with a pluggable **PaddleOCR-VL-1.8 (0.9B)** inference backend — giving you fast, private, offline-capable document parsing with side-by-side visual inspection.

![PaddleOCR-VL-1.8 Web Workbench](docs/screenshot.jpg)

---

## Features

- **Cross-Hardware Pluggable VLM Backends**
  - Supports all 6 official `PaddleOCRVL` v1.8 backends out of the box: `mlx-vlm-server`, `vllm-server`, `sglang-server`, `fastdeploy-server`, `llama-cpp-server`, and `native`.
  - Run 100% locally on Mac / Linux / Windows, launch with Docker Compose on NVIDIA GPUs, or run the lightweight Web UI on a laptop pointing at a remote GPU server.
- **Full Two-Stage Document Parsing (`Doc Parse`)**
  - Detects headings, text blocks, display/inline formulas, tables, charts, and figures via **PP-DocLayoutV4**.
  - Automatically crops figure/diagram regions and embeds them directly into rendered Markdown.
  - Recognizes text, math LaTeX, tables, and charts with **PaddleOCR-VL-1.8 (0.9B)**.
- **Direct Single-Shot VLM Modes**
  - Switch on the fly to `Plain OCR`, `Spotting` (text-line polygon localization), `Formula`, `Table`, or `Chart` — supported on both server backends and `native` mode.
- **Split-Pane Visual Workbench**
  - **Left pane**: Original image or multi-page PDF viewer (`pypdfium2`), zoom/fit controls, drag-and-drop upload, clipboard paste (`⌘V` / `Ctrl+V`), and color-coded interactive polygon layout overlays.
  - **Right pane**: Live Markdown + KaTeX formula preview with embedded cropped figures, raw Markdown source, interactive block inspector (bidirectional highlight with the left pane), copy, download `.md`, and one-click `.zip` export (`.md` + `imgs/`).
- **Bilingual UI (English / 简体中文) & 100% Offline-Ready**
  - Defaults to English, with a top-right dropdown to switch between English and Chinese without losing your session.
  - Frontend dependencies (`KaTeX`, `marked`, `DOMPurify`) are vendored locally in `vendor/` — no external CDN calls required.

---

## Hardware & Backend Matrix

| Hardware / Platform | Recommended Backend (`PADDLEOCR_VL_BACKEND`) | Inference Engine | Quick Launch |
| --- | --- | --- | --- |
| **Apple Silicon (M1–M4)** | `mlx-vlm-server` (`mlx`) | `mlx-vlm` (Apple Metal GPU) | `./setup.sh && ./start.sh` |
| **NVIDIA GPU (Linux, Docker)** | `vllm-server` (`vllm`) | `vllm/vllm-openai` (CUDA) | `docker compose up -d --build` |
| **NVIDIA GPU (Linux, Local)** | `vllm-server` / `sglang-server` | vLLM / SGLang (CUDA) | `BACKEND=vllm ./setup.sh && PADDLEOCR_VL_BACKEND=vllm ./start.sh` |
| **Windows / AMD / Intel / CPU** | `llama-cpp-server` (`llama-cpp`) | `llama.cpp` (Vulkan / CUDA / ROCm / CPU) | `python run.py --backend llama-cpp --vl-url http://127.0.0.1:8080/v1` |
| **Single-Process GPU or CPU** | `native` | PaddlePaddle (`paddlepaddle` / `paddlepaddle-gpu`) | `BACKEND=native ./setup.sh && PADDLEOCR_VL_BACKEND=native ./start.sh` |
| **Ascend / Kunlunxin / Enterprise** | `fastdeploy-server` (`fastdeploy`) | Paddle FastDeploy | `PADDLEOCR_VL_BACKEND=fastdeploy PADDLEOCR_VL_URL=http://<host>:<port>/v1 ./start.sh` |
| **Laptop + Remote GPU Server** | Any `*-server` | Remote OpenAI-compatible endpoint | `BACKEND=remote ./setup.sh && PADDLEOCR_VL_BACKEND=vllm PADDLEOCR_VL_URL=http://<gpu-host>:8000/v1 ./start.sh` |

---

## Architecture

```text
Browser (http://127.0.0.1:8780)
  └── FastAPI Web Workbench (.venv_doc · PaddleOCR 3.8.0 + PP-DocLayoutV4 + pypdfium2)
        ├── Stage 1: PP-DocLayoutV4 (layout boxes, reading order, figure cropping)
        └── Stage 2: Pluggable PaddleOCR-VL-1.8 (0.9B) Backend
              ├── mlx-vlm-server    ──► Apple Silicon Metal GPU (.venv_mlx)
              ├── vllm-server       ──► NVIDIA CUDA / AMD ROCm (Docker or .venv_vllm)
              ├── sglang-server     ──► NVIDIA CUDA
              ├── fastdeploy-server ──► NVIDIA / Ascend / Kunlunxin
              ├── llama-cpp-server  ──► Windows / Linux / macOS (GGUF, Vulkan/CUDA/CPU)
              └── native            ──► In-process PaddlePaddle (GPU or CPU)
```

Keeping the VLM server in its own virtual environment or container isolates `mlx-vlm` / `vllm` (PyTorch / `transformers 5.x`) from `paddlepaddle` / `paddlex`.

---

## Quick Start

> For step-by-step instructions across Apple Silicon, NVIDIA GPU, Windows, `llama.cpp`, and Docker, see **[INSTALL.md](INSTALL.md)** ([中文安装文档](INSTALL_zh.md)).

### Apple Silicon (macOS arm64)

```bash
chmod +x setup.sh start.sh

# Default (HuggingFace):
./setup.sh
# Or Mainland China mirror (ModelScope + Baidu BOS):
MODEL_SOURCE=modelscope ./setup.sh

./start.sh
```

### NVIDIA GPU (Docker Compose — Fastest on Linux)

```bash
docker compose up -d --build
```

### Windows / Cross-Platform Python Launcher

```bash
# After installing requirements-doc.txt into .venv_doc (see INSTALL.md):
python run.py --backend native
# Or connect to a local llama-server / remote vLLM server:
python run.py --backend llama-cpp --vl-url http://127.0.0.1:8080/v1
```

Then open **http://127.0.0.1:8780** in your browser.

---

## Modes

| Mode | Pipeline | Output |
| --- | --- | --- |
| **Doc Parse** (default) | `PP-DocLayoutV4` + `PaddleOCR-VL-1.8` | Structured Markdown, LaTeX math, cropped figures (`imgs/`), color-coded layout polygons, ZIP export |
| **Plain OCR** | `PaddleOCR-VL-1.8` | Direct full-page text & formula transcription (`OCR:`) |
| **Spotting** | `PaddleOCR-VL-1.8` | Line-level text + quadrilateral coordinates (`Spotting:`) |
| **Formula** | `PaddleOCR-VL-1.8` | LaTeX formula recognition (`Formula Recognition:`) |
| **Table** | `PaddleOCR-VL-1.8` | HTML/Markdown table recognition (`Table Recognition:`) |
| **Chart** | `PaddleOCR-VL-1.8` | Structured chart data extraction (`Chart Recognition:`) |

---

## Configuration

All settings can be overridden via environment variables (or `run.py` CLI flags):

| Variable | Default | Description |
| --- | --- | --- |
| `PADDLEOCR_VL_BACKEND` | `auto` | `mlx-vlm-server` (`mlx`), `vllm-server` (`vllm`), `sglang-server` (`sglang`), `fastdeploy-server` (`fastdeploy`), `llama-cpp-server` (`llama-cpp`), or `native` |
| `PADDLEOCR_VL_URL` | `http://127.0.0.1:8111` | OpenAI-compatible VLM server base URL (`PADDLEOCR_MLX_URL` also supported) |
| `PADDLEOCR_VL_API_KEY` | *(empty)* | Optional Bearer API key for authenticated remote VLM servers |
| `PADDLEOCR_VL_MODEL_NAME` | *(auto)* | Explicit API model ID sent to remote VLM servers (auto-discovered from `/v1/models` if unset) |
| `PADDLEOCR_MODEL_PATH` | `./models/PaddleOCR-VL-1.8` | Local model directory or HuggingFace repo ID (e.g. `mlx-community/PaddleOCR-VL-1.8-8bit`) |
| `PADDLEOCR_DEVICE` | *(auto)* | PaddlePaddle device for `PP-DocLayoutV4` / `native` mode (e.g. `cpu`, `gpu:0`) |
| `PADDLEOCR_WEB_HOST` | `127.0.0.1` | Bind host for the Web UI (`0.0.0.0` for LAN/Docker) |
| `PADDLEOCR_WEB_PORT` | `8780` | Bind port for the Web UI |
| `PADDLEOCR_ALLOWED_HOSTS` | `127.0.0.1,localhost` (`*` if `0.0.0.0`) | Comma-separated `TrustedHostMiddleware` allowlist |
| `PADDLEOCR_PDF_DPI` | `180` | Rendering DPI for uploaded PDF pages |
| `PADDLEOCR_PRELOAD` | `1` | Preload `PP-DocLayoutV4` / pipeline on startup (`0` for lazy load) |
| `PADDLEOCR_WEB_DATA` | `./data` | Directory for uploaded sessions, rendered pages, and cached OCR results |
| `PADDLE_PDX_MODEL_SOURCE` | `BOS` | PaddleX layout model source (`BOS`, `huggingface`, `modelscope`) |

---

## API Overview

| Endpoint | Method | Description |
| --- | --- | --- |
| `/api/health` | `GET` | Service, active VLM backend, and pipeline readiness status |
| `/api/sessions` | `POST` | Upload an image or PDF (`multipart/form-data`, field `file`) |
| `/api/sessions/{id}/pages/{page}.png` | `GET` | Rendered PNG for a session page |
| `/api/sessions/{id}/ocr` | `POST` | Run parsing/OCR (`{"page": 1, "task": "parse", "force": false}`) |
| `/api/sessions/{id}/assets/{page_tag}/{path}` | `GET` | Serve cropped figure images from parsed output |
| `/api/sessions/{id}/export-zip?task=parse` | `GET` | Download Markdown + `imgs/` bundle as a ZIP archive |

---

## Project Layout

```text
paddleocr-vl-web/
├── app.py                  # FastAPI backend (PaddleOCR-VL-1.8 multi-backend + PDF renderer)
├── run.py                  # Cross-platform Python launcher (Windows / Linux / macOS)
├── setup.sh                # Idempotent environment & model installer (auto/mlx/vllm/native/remote)
├── start.sh                # Unified Unix launcher (Apple Silicon MLX / vLLM / native / external)
├── Dockerfile              # Container image for Web UI + PP-DocLayoutV4
├── docker-compose.yml      # Ready-to-run profiles: NVIDIA vLLM, CPU native, and remote VLM
├── requirements-mlx.txt    # Dependencies for Apple Silicon .venv_mlx
├── requirements-doc.txt    # Dependencies for .venv_doc (PaddleOCR 3.8.0 + Web UI)
├── static/
│   ├── index.html          # Split-pane Web UI markup (English default + 中文 toggle)
│   ├── app.css             # Styling & layout polygon colors
│   └── app.js              # Interactive viewer, i18n, KaTeX/Markdown renderer
├── vendor/                 # Local offline copies of KaTeX, marked, DOMPurify + licenses
├── samples/                # Optional demo files (auto-hidden in UI if absent)
├── README.md / README_zh.md
├── INSTALL.md / INSTALL_zh.md
└── LICENSE                 # Apache-2.0
```

---

## Acknowledgements

- [PaddlePaddle/PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) (`PaddleOCR-VL-1.8` & `PP-DocLayoutV4`)
- [Blaizzy/mlx-vlm](https://github.com/Blaizzy/mlx-vlm) & [Apple MLX](https://github.com/ml-explore/mlx)
- [vLLM](https://github.com/vllm-project/vllm), [SGLang](https://github.com/sgl-project/sglang), and [llama.cpp](https://github.com/ggml-org/llama.cpp)
- [KaTeX](https://katex.org/), [marked](https://marked.js.org/), and [DOMPurify](https://github.com/cure53/DOMPurify)

## License

[Apache License 2.0](LICENSE)
