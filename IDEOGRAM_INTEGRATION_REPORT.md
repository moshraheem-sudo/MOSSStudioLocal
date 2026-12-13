# MOSS Studio Local — Phase 05 Ideogram 4.6 Integration Report

## Result

Integrated Ideogram 4.6 Dev BF16, FP8 and NF4 into the existing PySide6 model and job flows. The implementation uses the reviewed official Python pipeline behind an isolated D: runtime manager. It does not replace stable-diffusion.cpp, fetch weights automatically, or install dependencies.

No Ideogram model files or runtime are installed locally. The model folder contains zero files and the Ideogram runtime registry is absent. Consequently, no live model load, runtime probe or image generation was performed, and no variant is marked `Ready`.

## Verified official metadata and interfaces

| Variant | Hugging Face repository | Pinned revision | Listed size |
|---|---|---|---:|
| BF16 | [Ideogram-4.6-dev](https://huggingface.co/ideogram-ai/Ideogram-4.6-dev) | `3293483fef40536b15b2edbb9696ecb870432493` | 38 GB |
| FP8 | [Ideogram-4.6-dev-fp8](https://huggingface.co/ideogram-ai/Ideogram-4.6-dev-fp8) | `ba43c51b4e8d93cf5f191205be0aa7b4a4dd4e72` | 21 GB |
| NF4 | [Ideogram-4.6-dev-nf4](https://huggingface.co/ideogram-ai/Ideogram-4.6-dev-nf4) | `9de727a4a8b9a99fc1af7cabea5eeef5e132f1bf` | 14 GB |

All three repositories are gated and use the separate Ideogram 4.6 Non-Commercial weight terms. The existing discovery UI pins revisions, lists supported files and requires explicit file selection, Hugging Face authorization and user confirmation of accepted terms before downloads. Download eligibility remains independent of hardware.

The official [README and inference entrypoint](https://github.com/ideogram-oss/ideogram4.6/tree/8d4685de27e2ba222dee8c757842c923f4cbb67d) were reviewed at commit `8d4685de27e2ba222dee8c757842c923f4cbb67d`. The provider follows the documented pipeline path for text-to-image, one-or-more reference images, reference-sized output, local Qwen3-VL-LoRA Magic Prompt, the 12-step preset and snapback. Unsupported CFG, negative prompt and stable-diffusion.cpp controls are disabled for Ideogram.

The official backend table lists Diffusers support for BF16 only; FP8 and NF4 are not listed as Diffusers-supported. NF4 requires CUDA or ROCm, while the official README describes FP8/NF4 as fitting a 24 GB GPU. These are upstream claims, not local compatibility results. The integration uses the official PyTorch pipeline; no alternate backend compatibility is assumed. WanGP, ComfyUI and Diffusers remain placeholders.

The upstream code repository is Apache-2.0; the model weights have separate Ideogram terms. No redistribution or commercial-use interpretation is made here.

## Safety, privacy and storage

- Ideogram requires the existing central usage confirmation.
- Hive text and visual screening must be explicitly enabled. The UI discloses that prompts, references and outputs are sent to Hive; both keys are stored with Windows DPAPI. With screening disabled or keys missing, generation is blocked.
- Credentials are removed from the child runtime environment before explicitly opted-in Hive keys are passed. Prompts and reference paths are sent to the child over stdin, not command-line arguments; child error logs omit prompt content.
- The runtime source must be a clean checkout of the reviewed official commit. Runtime registration, cache/temp directories, model paths, generated output and job records are confined to D:. Existing reference images are read in place.
- LFS files use source SHA-256; regular Hugging Face Git files use the pinned Git-blob SHA-1. Shard indexes are checked against the required weight files. A model becomes `Ready` only with verified required assets, an available runtime, matching hardware/runtime/model evidence and a successfully verified output.

## Verification

| Check | Result |
|---|---|
| Full regression suite (`.venv312` Python 3.12, `unittest discover -s tests -v`) | **39 passed, 0 failed** |
| Changed-module `py_compile` | Passed |
| Offscreen PySide6 launch smoke | Passed; all three variants selectable, Ideogram controls toggle, existing controls restore |
| Focused provider tests | Passed; dimensions/reference-size validation, multi-reference payload, shard-index completeness, Hive/consent gate, NF4 CPU block and D: cache/secret isolation |
| Existing model/download tests | Passed; resume/cancel, hash verification, gated access, disk checks and simulated 4 GB VRAM large-model eligibility |
| Hugging Face discovery tests | Mocked only; immutable revision, LFS SHA-256 and Git-blob SHA-1 covered. No live gated repository request was made |
| Runtime import/backend validation | **Not run**; no registered Ideogram runtime |
| Real model load or image generation | **Not run**; zero model files and no runtime. No weights were downloaded |

`pytest` is not installed in the existing virtual environment; the repository's unittest suite was used without installing packages. Pylance reports no app errors; unresolved `torch`, `PIL` and `ideogram4` imports in the worker are expected until the isolated runtime is installed. Existing unrelated app warnings remain.

## Remaining blockers

1. Provide a compatible Python/PyTorch environment and clean official source checkout under `D:\MOSSStudioLocal\runtimes\ideogram46`, then register and probe it in the UI. The UI can register/probe an existing runtime; runtime dependency installation is intentionally not automated in this phase.
2. Obtain user-authorized access to each gated repository and accept its terms. Then download and verify all required files. No live Hub or credential flow was exercised.
3. Validate real BF16, FP8 and NF4 loads plus text-to-image and multi-reference edits on supported hardware. The current Quadro K3100M has 4 GB VRAM and 15.9 GB RAM; no compatibility is claimed. NF4 will be blocked unless the active runtime reports CUDA or ROCm. BF16/FP8 may show hardware warnings and require explicit confirmation.
4. Hive credentials and live moderation behavior remain untested. The only configured path requires explicit opt-in.
5. Existing packaging and optional translation dependency blockers from [MULTI_ENGINE_REPORT.md](MULTI_ENGINE_REPORT.md) remain unchanged.

## Pre-change checkpoint

The required source checkpoint was created and ZIP-verified before implementation:

- `D:\MOSSStudioLocal\recovery\source-checkpoints\phase05-prechange-20261209-230600.zip`
- SHA-256: `d61a36f6df13fce275149383b5482e04669c7acecf194266f4fe82c7a089d776`
- 70 source/configuration files; model weights, runtime binaries and `.venv312` excluded.

The workspace is not a Git repository; no Git checkpoint was possible.

## Modified files

- `app.py`
- `mossstudio/model_manager.py`
- `mossstudio/downloads.py`
- `mossstudio/model_discovery.py`
- `mossstudio/engine_router.py`
- `mossstudio/ideogram_provider.py` — new
- `mossstudio/ideogram_runtime.py` — new
- `mossstudio/ideogram_worker.py` — new
- `tests/test_ideogram_provider.py` — new
- `tests/test_model_discovery.py`
- `tests/test_model_manager.py`
- `tests/test_provider_core.py`
- `DEVELOPMENT_ROADMAP.md`
- `IDEOGRAM_INTEGRATION_REPORT.md` — new
