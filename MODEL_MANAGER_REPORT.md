# Universal Model Manager — Phase 03 Report

## Outcome

Implemented an independent model-management layer without changing the existing generation engine. Download eligibility is independent of GPU, VRAM and RAM; compatibility remains advisory for downloads and separate from generation checks. New downloads, partial files, imports and validation records are restricted to D:.

The manager supports Hugging Face repository file manifests (including nested/multi-file paths), HTTPS direct URLs, and local-file imports that copy to D: while retaining the source. It checks disk space, reports progress, supports pause/resume/cancel, verifies configured SHA-256 or expected size, and preserves resumable partials. Gated Hugging Face downloads require a saved read token and explicit license confirmation; the token uses Windows DPAPI and is sent only to `huggingface.co`. Credential-bearing URLs are rejected.

Model states distinguish download, runtime, hardware, unsupported, test and readiness status. A file's presence alone cannot produce `Ready`: integrity and matching execution evidence for the model assets, provider, runtime and hardware are required. Ideogram 4.6 Dev BF16, FP8 and NF4 are listed for planning only; no weight manifest or runtime was added.

## Verification

- **Tests:** `python -m unittest discover -s tests -v` — **20 passed, 0 failed**.
- **Syntax:** `py_compile` passed for all changed Python files.
- **Runtime:** confirmed `.venv312` is Python 3.12.15.
- **UI:** launched with `run.bat`; verified D: model and engine paths, import/source/token controls, and active Download buttons while the model cards displayed `Hardware Limited`. The Ideogram cards displayed `Runtime Required • Untested` and had no download controls. The Hugging Face repository form was opened and canceled without saving credentials.
- **Storage:** the existing D: model directory contained no model files, and no custom model registry existed; no existing weights needed migration.
- No model weights were downloaded, no Hugging Face token was entered, and no generation smoke test was run.

Pylance reported no errors in `mossstudio/downloads.py`; `mossstudio/model_manager.py` has one unused-variable warning. It also reports unrelated undefined names (`p`, `e`, `target_uid`) in Telegram handlers in `app.py`; those locations were not changed in this phase.

## Remaining work / blockers

- Hugging Face file paths must currently be entered manually; automatic repository file discovery and remote manifest/size/checksum retrieval are not implemented.
- No matching execution evidence exists yet, and no UI flow records a real generation/edit validation. Downloaded models therefore remain `Untested` until a later runtime-validation workflow verifies execution.
- Direct URLs must be HTTPS and cannot embed credentials; non-Hugging-Face authenticated direct-download flows are not supported.
- Local imports use a synchronous copy with progress/cancellation callbacks. The small-file cases are tested; responsiveness and cancellation timing during multi-gigabyte copies were not stress-tested.
- No provider adapter or Ideogram runtime is implemented; provider identity is recorded in the validation schema to support a later independent-provider layer.

## Modified files

- `app.py` — removed hardware-based download denial; added model-state/advisory UI, Hugging Face repository and token controls, direct/local imports, cancellation controls, and Ideogram planning cards.
- `mossstudio/downloads.py` — added model-source metadata, D:-only targets, disk checks, authorization handling and cancellation while preserving resume and integrity checks.
- `mossstudio/model_manager.py` — added source/path validation, storage checks, hardware advisories, model states, execution evidence registry and Ideogram variant registrations.
- `mossstudio/secrets.py` — generalized the existing DPAPI helper for local credentials.
- `README.md` — documented model download eligibility, sources, security and readiness semantics.
- `tests/test_model_manager.py` — added focused coverage for 4 GB hardware with large-model eligibility, storage, multi-file manifests, access controls, integrity, cancellation/resume, imports and readiness.
- `MODEL_MANAGER_REPORT.md` — this report.

No Git checkpoint was created: the workspace is not a Git repository.
