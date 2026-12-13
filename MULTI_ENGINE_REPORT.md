# MOSS Studio Local — Phase 04 Multi-Engine Report

## Result

Implemented and launch-verified the multi-engine foundation while preserving the PySide6 shell and existing `GenerationWorker`. The UI routes image jobs through the stable-diffusion.cpp provider adapter. Ideogram 4.6, WanGP, ComfyUI and Diffusers are registered as placeholders and cannot be selected as operational providers.

No heavyweight runtime was installed and no model weights were downloaded. Model storage contained **0 files**, so a real generation smoke test was not possible.

## Delivered

- Added versioned provider/job contracts, a registry and engine router. The existing stable-diffusion.cpp path retains its CLI argument builder, worker signals, progress, logging and cancellation behavior.
- Added D:-only runtime fingerprint registration, active-version switching and rollback metadata. Runtime/resource preflight distinguishes execution checks from model-download eligibility.
- Added persistent, prompt-free job records with state transitions, progress, cancellation, restart recovery, D:-path confinement and output MIME/SHA-256 verification. Successful, integrity-verified model executions can be written to the existing execution-validation registry; file presence alone still cannot produce `Ready`.
- Added Hugging Face repository discovery through official HTTPS metadata APIs. Discovery pins branch/tag input to the returned immutable commit, lists supported files with size/LFS SHA-256/license/gating metadata, and the UI presents explicit file selection. Custom manifests retain revision, size, hash and license metadata. Existing manual-path, direct-URL and local-import flows remain available.
- Corrected the verified Telegram undefined references (`p`, `e`, `target_uid`) without changing access-control decisions.
- Updated [DEVELOPMENT_ROADMAP.md](DEVELOPMENT_ROADMAP.md) to record Phase 04 status and carry-forward work.

Credentials are not written to manifests, job records or logs. Optional providers, remote endpoints and repository code execution remain disabled. The model downloader remains hardware-independent; hardware/resource findings affect execution preflight only.

## Pre-change checkpoint and rollback

Created and archive-verified a 78-file source/configuration checkpoint before edits:

- `D:\MOSSStudioLocal\recovery\source-checkpoints\phase04-prechange-20261209-224145.zip`
- SHA-256 manifest: `D:\MOSSStudioLocal\recovery\source-checkpoints\phase04-prechange-20261209-224145.sha256.txt`

The archive excludes the installed `.venv312`, engine runtime and model weights. To restore, extract the archive to a separate staging folder, review the manifest, then copy the source files back to the project. Do not overwrite `D:\MOSSStudioLocal\data`, runtime installs, models or user outputs. The workspace is not a Git repository, so no Git checkpoint was possible.

## Verification

| Check | Result |
|---|---|
| Regression + focused provider/discovery tests, `.venv312` Python 3.12.15 | **32 passed, 0 failed** |
| `py_compile` for changed app, provider, runtime, discovery and test modules | Passed |
| Existing `engine\sd-cli.exe --help` through provider probe | Exit code 0; CLI discovery only |
| Provider registry import/smoke check | stable-diffusion.cpp operational; four planned providers remain placeholders |
| Windows launch via `run.bat` | Passed; Create Images and Models & Engine UI visible |
| Models UI and Hugging Face dialog | D: model/runtime paths and controls verified; discovery/pinned-revision/file-selection UI visible |
| Hardware-independent download behavior | Existing 4 GB VRAM / large-model eligibility regression test passed; no download was started |
| Hub discovery | Mocked public/gated metadata, nested files, revision pinning and access-denial tests passed; no live repository or token was used |
| Real image generation | Not run: no model weights installed |

Pylance no longer reports the three undefined names fixed in `app.py`. Existing unrelated unused-import/variable warnings remain.

## Modified files

- `app.py`
- `mossstudio/downloads.py`
- `mossstudio/engine.py`
- `mossstudio/engine_router.py` — new
- `mossstudio/job_manager.py` — new
- `mossstudio/model_discovery.py` — new
- `mossstudio/provider_contracts.py` — new
- `mossstudio/provider_registry.py` — new
- `mossstudio/runtime_manager.py` — new
- `tests/test_model_discovery.py` — new
- `tests/test_provider_core.py` — new
- `DEVELOPMENT_ROADMAP.md`
- `MULTI_ENGINE_REPORT.md` — new

## Remaining blockers and Phase 05 readiness

- No model/runtime/hardware tuple has completed a real generation test. No model is marked `Ready`; the pinned CPU engine has only passed CLI discovery.
- Hugging Face behavior is tested with mocked API responses, not live public/gated repositories. Gated discovery/download still requires a user token and terms acceptance on Hugging Face.
- Job restart recovery marks interrupted jobs recoverable but does not replay prompts or automatically retry them. User data/prompts are intentionally not persisted in the job journal.
- Ideogram, WanGP, ComfyUI and Diffusers still need isolated runtimes, provider-specific contracts/workflows, license review and execution evidence. Do not claim compatibility with the Quadro K3100M.
- Existing packaging blocker remains: `MOSSStudioLocal.spec` is missing. Optional Argos dependencies `spacy` and `stanza` remain unresolved; translation is untested.

**Readiness:** Phase 05 may proceed with live Hub/access validation and further manifest completion. Operational integration of any new engine remains gated on isolated runtime support and a real, matching execution test.
