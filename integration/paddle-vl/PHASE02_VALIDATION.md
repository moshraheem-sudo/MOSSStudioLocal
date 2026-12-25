# Phase 02 validation (in progress)

Date: 2026-12-18. All values below are actual observations from this machine. The existing WPF app and installer were not modified.

## Hardware and backend

| Item | Observation |
| --- | --- |
| CPU | Intel Core i7-4910MQ, 4 cores / 8 logical processors |
| RAM | 15.88 GB installed; 5.72 GB free at start of installation |
| D: free | 47.11 GB at start; 43.75 GB after model download |
| GPU 1 | Intel HD Graphics 4600, driver 20.19.15.5126 |
| GPU 2 | NVIDIA Quadro K3100M, approximately 4 GB adapter memory, driver 25.21.14.2760 |
| Python | CPython 3.12.15 x64, isolated at `data/runtimes/paddle-vl-py312` |
| Selected backend | Native PaddlePaddle CPU for first probe. The Quadro K3100M has compute capability 3.0; current PaddlePaddle Windows GPU instructions require capability above 7.5. |

GPU compatibility sources: [NVIDIA legacy GPU list](https://developer.nvidia.com/cuda/gpus/legacy), [PaddlePaddle Windows installation requirements](https://github.com/PaddlePaddle/docs/blob/develop/docs/install/pip/windows-pip_en.md).

## Installed packages and verified weights

The isolated environment has `paddlepaddle==3.3.1` (CPU), `paddleocr==3.8.0`, `paddlex==3.8.0`, `fastapi==0.168.3`, `pypdfium2==5.15.2`, and OpenCV 4.10.0. All imported successfully; `pip check` reported no broken requirements. The full pip report is `pip-install-report.json` and the install transcript is `pip-install.log`.

| Official source | Pinned revision | Files | Bytes | Verification |
| --- | --- | ---: | ---: | --- |
| [PP-DocLayoutV4](https://huggingface.co/PaddlePaddle/PP-DocLayoutV4) | `d77d29861881a39d6ca2585a586c34d8e0caffb1` | 5 | 136,858,544 | Publisher LFS SHA-256 and Git object IDs match |
| [PaddleOCR-VL-1.8](https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.8) | `7ce6ff8e4aac449e61f6086641912161b09216ae` | 21 | 1,930,509,426 | Publisher LFS SHA-256 and Git object IDs match |

Per-file SHA-256 and publisher object identifiers are in each model directory's `mdocr-source-manifest.json`. Models, pip cache, and temp files are on D:. These are model integrity results, not OCR readiness results.

## Native inference probe

`probe_native.py` passed explicit local paths for PP-DocLayoutV4 and PaddleOCR-VL-1.8 into the original `PaddleOCRVL` v1.8 constructor. It ran with Hugging Face offline mode and two CPU threads. The loader opened `model.safetensors`, proving that it reached the verified recognition weights. Free physical RAM then fell from 6.83 GB to 1.18 GB during initialization. The project Safe Mode floor is 3.2 GB, so both probe Python processes were stopped; free RAM recovered to 8.03 GB. No prediction returned. `native-probe.log` is the transcript. Native CPU readiness: **FAIL under this machine's current RAM gate**.

The copied workbench also launched on `127.0.0.1:8781` with no preload and returned HTTP 200 from `/api/health`. Its response listed all six requested modes plus seal, `model_loaded:false`, and `pipeline_loaded:false`. The endpoint's `vlm_ready:true` is a backend capability flag and does **not** prove loaded weights or successful inference. The server was then stopped and the port closed.

## Pending evidence

The separate llama.cpp CPU path has now executed one real direct Arabic `OCR:` request on `work/corpus/ar-p1.png` using the verified official GGUF and mmproj. The prior checkpoint records 119.93 s and 303 output characters; this establishes one local inference, not engine readiness or corpus quality. The official GGUF repository revision `160d75aebaf1c56c6bd3b8b195e14d2a2b9b52a2` supplied 5 verified files (1,817,577,709 bytes). The llama.cpp b13435 Windows CPU release ZIP (27,614,131 bytes) matched publisher SHA-256 `370cb8d2d0c1735a5fb83eec6d4a6916f39566b9fbb864baee9f0d409b47189c`; `llama-server.exe --version` reported build 13435.

The idle server and workbench processes were later found holding free RAM at 1.6 GB, below Safe Mode's 3.2 GB floor. They were stopped; free RAM recovered to approximately 4.2 GB. No further inference is safe at that starting headroom. Spotting, Formula, Table, Chart, full Document Parsing, English/mixed quality, multipage PDF behavior, figure crops, overlays, reading order, Markdown, bidirectional highlighting, reference parity, GPU utilization, and offline end-to-end inference are **NOT RUN**. Peak RAM and CER/WER remain unmeasured. No model is marked Ready.

## WPF source integration (2026-12-18 continuation)

The WPF Release source build passed with 0 errors and 2 existing warnings. An Experimental OCR menu now starts the packaged original workbench through an independent host with Auto, Native CPU, llama.cpp CPU, CUDA, and Vulkan choices. It checks publisher-pinned model hashes, resolves optional assets from the existing configurable data directory, reserves RAM based on the installed model sizes and 20% of system RAM (clamped to 1–4 GiB), and monitors available RAM while its own processes run. Manual GPU requests fail if the corresponding dedicated runtime is absent; no GPU result is claimed. The build output contains the 77 upstream source/UI/license files (1,601,159 bytes) and no model weights or optional runtimes. `SAFE_BUILD.ps1` now includes these sources in its build manifest; the distribution stage and installer have not been rebuilt or tested.

Available RAM at the latest check was approximately 5.1 GB. The observed llama server alone used about 2 GB; with the adaptive reserve near 3.2 GB on this machine, a workbench inference test remains gated. This value is a live machine condition, not a public application requirement. Desktop launch, six-mode behavior, and all quality comparisons remain **NOT RUN** in this continuation.

## Sequential direct-mode test

With 5.34 GB free RAM, a single smaller-context (2048) llama.cpp CPU probe was permitted by the model-size budget plus adaptive reserve. It used the same official GGUF and projector, two CPU threads, and a 200 ms physical/commit monitor. `Spotting:` on `work/pdf-fixtures/english-offline.png` returned `OCR SAMPLE 2026 - English` in 24.935 s after a 19.913 s load. Peak server RSS was 1,801,699,328 bytes; minimum free RAM was 3,955,376,128 bytes, above the 3,411,039,846-byte adaptive reserve. Minimum available commit was 8,141,430,784 bytes, above the 4,294,967,296-byte reserve. The owned server stopped cleanly and free RAM recovered.

This is **real model inference**, but Spotting mode remains **not validated**: the output lacked the required line polygons. The test shows a prompt or backend behavior issue that needs comparison with the original upstream workbench on the same input. The direct result is saved as `probe-spotting-result.json`. Table, formula, chart, full parse, Arabic/English CER/WER, and UI parity remain pending.

The next Arabic direct test was deferred after free RAM fell to 4.90 GB, below the measured probe budget plus the adaptive reserve. Existing `work/corpus/ground_truth.json` Arabic entries contain U+FFFD replacement characters; no CER was calculated from them. Future direct-mode probes label a nonempty response `INFERENCE_OK_UNVERIFIED` pending mode-specific quality checks.
