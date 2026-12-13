# MOSS Studio Local — Baseline Report

**Baseline date:** 2026-12-09  
**Scope:** Inspection and non-model tests only. No application changes, engine downloads, or model weights were made.

## Verified baseline

- The project is a Windows/PySide6 desktop app. [app.py](app.py) coordinates the UI and currently selects one `sd-cli.exe`; [mossstudio/engine.py](mossstudio/engine.py) constructs family-specific CLI arguments and executes that process. There is no provider interface yet.
- [mossstudio/downloads.py](mossstudio/downloads.py) catalogs model files/suites and implements resumable HTTP downloads, expected-size checks and configured SHA-256 checks. Download transfers themselves do not measure free disk space or authenticate to Hugging Face.
- [mossstudio/hardware.py](mossstudio/hardware.py) reports CPU/RAM and queries `nvidia-smi` for NVIDIA GPU name and total/used/free VRAM. It does not identify other GPU vendors or runtime/driver capabilities. Detection exceptions are swallowed; unknown VRAM is treated as zero by the UI checks.
- [tests/test_model_families.py](tests/test_model_families.py) checks catalog references and CLI argument construction; it does not load model weights or generate an image.
- The project tree is on `D:`. No `engine` or `models` directory, engine executable, installed Python 3.12 dependencies, or Git metadata is present in this workspace snapshot.

## GPU/RAM download restrictions

Download restrictions live in the UI, not the downloader. `app.py::_download_incompatibility` compares detected **total** VRAM and RAM against suite metadata in `MODEL_SUITES`; the model row disables download/resume when it reports a shortfall, and `start_download` repeats the check. Current catalog thresholds include 6 GB VRAM for Z-Image/SDXL, 8 GB for FLUX.2 Klein/FLUX.1 Schnell/Qwen Turbo/MOSS, 12 GB for Qwen Edit, and 21 GB for P-H3. Several suites also declare minimum system RAM. These are stored estimates, not measured execution outcomes. If hardware is unknown, most checks do not block; P-H3 still cannot execute in the current engine.

Generation has a separate VRAM/RAM guard in `app.py::generate`. `mossstudio/engine.py::build_generation_args` explicitly rejects P-H3's ComfyUI W4A8 format. Thus the current UI can prevent legitimate downloads on low-capacity machines even though downloading does not require GPU capacity; removing that gate must not imply runtime support.

## Readiness and validation gaps

- `_is_suite_ready` and startup model selection largely treat file presence as readiness. A present file is not proof of compatible format, successful load, or successful generation.
- The downloader validates source size and/or configured checksums when available. The runtime checks that requested flags appear in `sd-cli --help`, then checks process exit and output-file existence; this does not establish a tested model/runtime/hardware combination.
- No model-specific execution-validation record or separate compatibility assessment exists. Current model/runtime branching and GPU suitability rules are coupled to the UI/catalog.
- Gated Ideogram weights have no Hugging Face access-token or accepted-license flow in the current downloader.
- There is no explicit disk-space preflight. Interrupted transfers are resumable, but storage exhaustion is discovered during writing.

## D: placement and setup

- `install.bat` creates `.venv312` and downloads the engine relative to the project root; with the current project on D:, those files are on D:. `build_all.py` also writes build/dist output under the project root.
- App settings, logs, translation runtime, gallery/history and default model folder resolve under `%LOCALAPPDATA%\MOSSStudioLocal` (normally C:). `installer.iss` defaults the installed app to `%LOCALAPPDATA%\Programs\MOSS Studio Local`. Python/pip caches are not explicitly redirected. These defaults conflict with the requirement to keep project data, runtimes, models and caches on D:.
- `scripts/build_all.py` expects `MOSSStudioLocal.spec`, which is absent from the inspected file inventory.

## Ideogram 4.6 Dev evidence and blockers

The [official model page](https://ideogram.ai/models/4.6-dev) describes a 9.3B image-editing/generation model and lists packaged weights of **38 GB BF16**, **21 GB FP8**, and **14 GB NF4**. The [official repository README](https://github.com/ideogram-oss/ideogram4.6) says weights are gated on Hugging Face, require accepting the model license and authenticating, and are loaded through its Python/PyTorch and Diffusers-based code. It lists NF4 hardware as CUDA/ROCm and distinguishes the Apache-2.0 repository code from the separate Ideogram 4.6 weight license, which the README describes as non-commercial with commercial eligibility for businesses under US$1M annual revenue. These are download-package sizes, not a guarantee of runtime VRAM. This implementation is not a `stable-diffusion.cpp` model family; no weights were downloaded and no execution claim is made.

The official README also documents optional Hive prompt/image screening: when configured, prompts, reference images and generated images are sent to Hive; without a key the check is skipped with a warning. Any future integration must make this network behavior explicit and preserve local-use/privacy expectations.

## Tests run

- `python -m py_compile app.py mossstudio\downloads.py mossstudio\engine.py mossstudio\hardware.py` — passed under the installed Python 3.14.
- Direct Python 3.12.15 test discovery could not import the test module because `requests` is not installed in that interpreter. The `py -3.12` launcher alias did not resolve the available 3.12 runtime.
- Running the suite with the installed Python 3.14 failed in `setUpClass`: the test unconditionally invokes `engine\cuda\sd-cli.exe --help`, which is absent. **0 tests ran.** No model/runtime execution test was possible.

## Baseline decision

Keep the current PySide6 UI, downloader integrity behavior, DPAPI-protected Telegram credentials, encrypted local vault, and existing usage/safety confirmations. Phase 01 should remove hardware-based *download permission* only after storage and access checks exist; compatibility and execution must remain separate, evidence-bearing states. Current support claims should remain limited to what is actually tested.
