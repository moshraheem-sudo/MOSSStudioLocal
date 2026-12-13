# MOSS Studio Local — Development Roadmap

Updated after Phase 06. Phases 01–05 are complete; Phase 06 adds independent resource monitoring, lower-bound memory estimation, job admission and provider-specific recovery advice. WanGP/MMGP remains a researched but unintegrated future provider. See [MASTER_ARCHITECTURE.md](MASTER_ARCHITECTURE.md), [MULTI_ENGINE_REPORT.md](MULTI_ENGINE_REPORT.md), [IDEOGRAM_INTEGRATION_REPORT.md](IDEOGRAM_INTEGRATION_REPORT.md) and [RESOURCE_MANAGER_REPORT.md](RESOURCE_MANAGER_REPORT.md) for evidence and limits.

## Verified current baseline

- PySide6 remains the application shell. Its current generation path selects a `stable-diffusion.cpp` executable through `GenerationWorker` / `build_generation_args`.
- Phase 02 installed the official pinned stable-diffusion.cpp CPU runtime (`4e1f8e1`) and verified CLI discovery. No model weights exist; no generation result or model/provider/hardware tuple is validated.
- The detected machine is Quadro K3100M, 4 GB VRAM, CUDA 10.1 and 15.9 GB RAM. This is a local compatibility constraint, never a download restriction or a limit on future supported hardware.
- Phase 03 added D:-only new downloads/imports, storage/access checks, resumable transfer, hardware advisories, model states and matching execution-evidence rules. Hugging Face file paths are still entered manually.
- The Phase 03 suite passed 20 tests. `MODEL_MANAGER_REPORT.md` records exact validation and limitations.
- Phase 04 adds provider contracts/registry/router, a stable-diffusion.cpp adapter, D:-scoped runtime and job state, output evidence checks, and Hugging Face metadata discovery pinned to immutable commits. Phase 05 implements Ideogram 4.6 BF16/FP8/NF4 manifests and an isolated official-pipeline adapter; no Ideogram runtime or weights are installed and no variant is `Ready`. WanGP, ComfyUI and Diffusers remain placeholders.
- The three Telegram undefined names previously reported by Pylance were corrected. Phase 04 passed 32 tests; Phase 05's full unittest suite passes 39 tests and the app UI smoke passed. Live gated-Hub access, Ideogram runtime probing and image generation remain untested because the local model folder contains zero files and no Ideogram runtime is registered.
- Phase 06 verified the NVIDIA adapter and driver (Quadro K3100M, driver 427.60, 4 GB VRAM); this installed `nvidia-smi` does not expose `compute_cap`, so GPU architecture/backend compatibility remain unknown. RAM and CPU load vary between samples. No new model weights or optional provider runtimes were installed; the existing CPU runtime remains without a model for generation.
- Carry-forward blockers: missing `MOSSStudioLocal.spec` expected by `scripts/build_all.py`; `pip check` flags optional Argos translation metadata dependencies `spacy` and `stanza`; translation behavior is untested.

## Non-negotiable invariants

1. GPU/VRAM/RAM never decide whether a user-authorized download can proceed. Source access, accepted terms, destination, disk space and integrity do.
2. Keep the existing PySide6 UI, CPU provider, user settings, existing safety checks and D: storage policy. Do not equate upstream claims with local compatibility.
3. Keep provider dependencies isolated and pinned. Do not import ComfyUI, WanGP or a Diffusers stack into the app environment.
4. Model code licenses, weight licenses, custom-node licenses and runtime licenses are separate records. Review exact terms before redistribution, paid use, hosted exposure or bundling.
5. A model is `Ready` only after a real, matching load and required generation/edit test succeeds and output integrity is checked.
6. Default to local processing; keep remote moderation, network endpoints, third-party code and external prompt services disabled until disclosed and explicitly authorized.
7. New project data, providers, models, downloads, caches, temporary files, outputs and recovery snapshots stay on D:. Fail visibly rather than spill to C:.

## Prioritized implementation

### Priority 0 — Carry-forward correctness and release blockers

- Keep Pylance free of undefined-name errors in the affected Telegram access-control handlers and add focused behavior tests for approval/rejection rollback paths.
- Resolve the missing `MOSSStudioLocal.spec` / `scripts/build_all.py` packaging contract. Document which files are built and which optional provider runtimes remain user-installed.
- Audit Argos translation dependencies. Make translation optional and isolated or declare the exact compatible dependencies; missing optional packages must not break core startup or silently claim translation works.
- Verify all runtime, pip/Hugging Face/PyTorch/compiler caches, temp paths, installer outputs and logs resolve to D:.

**Acceptance:** source and packaged launch use the intended Python 3.12 environment; a clean build/install and cache audit show no implicit C: data/runtime paths; optional translation either passes an offline test or is clearly unavailable without affecting other features.

### Priority 1 — Phase 05: Ideogram 4.6 Dev integration (provider implemented; runtime unvalidated)

- The existing discovery UI registers the three official gated repositories at pinned revisions and exposes explicit file selection; it never begins a download automatically.
- Download authorization requires the user's Hugging Face token and a separate confirmation that the applicable Ideogram Non-Commercial weight terms were accepted. LFS SHA-256 and regular Git-blob SHA-1 integrity are both verified.
- The official pipeline is isolated behind a D:-only runtime manager. Registration checks the official source origin, clean checkout and reviewed commit; caches/temp paths are redirected to D: and inherited API credentials are removed.
- UI settings expose supported resolution, seed, multi-reference editing, reference-size output, local Magic Prompt and snapback. Unsupported CFG/negative-prompt/SD controls are disabled. Hive screening is explicit opt-in, requires DPAPI-protected text and visual keys, and discloses that prompts, references and outputs leave the device.
- Official README backend matrix: BF16 supports Diffusers; FP8 and NF4 do not. NF4 requires CUDA/ROCm. The adapter follows the official PyTorch pipeline; no alternative backend compatibility is assumed.
- Per-model `Ready` status requires matching verified files, a successful runtime probe and persisted, matching execution evidence. A runtime probe alone does not establish model readiness.

**Acceptance:** focused mocked provider/download tests, full regression tests and an offscreen UI smoke pass. Still required before operational compatibility claims: live discovery/download using user-authorized access, a verified isolated runtime, load checks and real text-to-image plus reference-edit smoke tests on each advertised hardware/backend. No model is currently marked Ready.

### Priority 1 — Phase 04: Provider and job core (implemented)

- Versioned contracts and registry/router operations are defined; stable-diffusion.cpp is integrated through its existing worker. Ideogram has a provider adapter but no runtime/model execution evidence; WanGP, ComfyUI and Diffusers remain placeholders.
- The persistent job manager records state/progress without prompts, supports cancellation and restart recovery, and verifies D:-scoped image outputs by type and SHA-256.
- Provider supervision in child processes, loopback server authorization, richer cross-modality event/asset manifests and provider-specific recovery still remain.

**Acceptance:** contract tests cover success, failure, cancellation, restart, path escape and malformed outputs; integration verifies the existing CPU runtime still starts and unsupported configurations stay unready; no provider can bypass central safety, D: paths or integrity checks.

### Priority 1 — Phase 06: Intelligent resource and memory management (implemented)

- A five-second background monitor records CPU load, available/total system RAM, NVIDIA adapter/driver and available/total VRAM. Unknown GPU/backend data stays unknown; the current driver does not report compute capability. Non-NVIDIA GPU enumeration remains future work.
- Model file sizes provide a lower-bound weight estimate only. Peak allocations/activations are provider-specific and are not inferred from that estimate.
- The scheduler applies the existing concurrency setting, reduces effective concurrency to one under measured RAM/VRAM/CPU pressure, retains queued Telegram work, and releases reservations when a provider worker exits. A 512 MiB free-RAM host-safety floor affects execution only, never downloads.
- Provider policy is explicit: stable-diffusion.cpp controls remain gated by the selected CLI's advertised flags; Ideogram has no claimed offload profile; WanGP/MMGP, ComfyUI and Diffusers remain placeholders. OOM handling is advisory and does not retry automatically.
- WanGP's Python API and MMGP capabilities were studied from upstream docs. MMGP requires provider-side PyTorch lifecycle integration and carries WanGP Community License 2.0 terms; it is not installed or copied into MOSS.

**Acceptance:** resource tests cover hardware unknown/unsupported states, lower-bound estimates, pressure-aware scheduling, reservation release and provider-specific OOM advice; full regressions and offscreen UI smoke pass. Still required: device/backend-specific execution evidence, provider memory profiles, and measured peak-memory estimates.

### Priority 1 — Phase 07: Hardware assessment and runtime lifecycle (metadata/rollback foundation implemented)

- CPU/OS/RAM and NVIDIA model/driver/VRAM probes are implemented. Compute capability is queried when supported; the current driver rejects that query. AMD/Intel enumeration and installed-backend validation remain outstanding. Provider runtime probes and execution evidence remain authoritative.
- A D:-only runtime catalog with executable fingerprints, active-version switching and rollback is implemented. No runtime installer or optional provider environment was installed.
- Add pinned install manifests and per-provider isolated environments under D:. Install only after user action and verified official artifact hashes/signatures.
- Install to a staged version directory; self-test, switch an active pointer and retain the prior version for rollback. Snapshot settings, provider manifests and registry schema without copying/deleting model weights.

**Acceptance:** unknown hardware never becomes supported by default; failed/partial installs leave the active runtime untouched; rollback restores a working prior version and leaves user settings, models and outputs intact; removing an optional provider does not affect app startup.

### Priority 2 — Phase 08: Stable provider and ComfyUI adapter

- Preserve the current stable-diffusion.cpp CPU configuration and verify generation with a small, authorized test model when one is available. Pin the runtime revision; validate upstream feature changes before upgrading.
- Add ComfyUI as an optional external process using API-format workflows, HTTP job submission, WebSocket progress and documented history/output retrieval. Keep its Python environment and custom nodes separate.
- Review GPL-3.0 distribution obligations before packaging ComfyUI or derived components; default to an explicitly user-installed provider and never auto-install custom nodes.

**Acceptance:** image generation/edit workflows run through the MOSS job lifecycle with verified files/progress/cancel/error recovery; ComfyUI being absent or incompatible leaves the original CPU flow functional; no LAN binding or arbitrary node execution occurs by default.

### Priority 1 — Phase 09: Ideogram 4.6 Dev runtime and execution validation (carry-forward)

- The provider, registry entries, model-discovery controls, settings, Hive opt-in and runtime probe/activation UI are implemented. Do not install an incompatible GPU stack or download weights automatically.
- The supported inference route is the reviewed official PyTorch pipeline. BF16 is the only variant listed as Diffusers-supported by the official README; FP8/NF4 have no official Diffusers support. The existing stable-diffusion.cpp CPU runtime is not assumed to load these variants.
- Hosted Magic Prompt is not integrated; local Qwen3-VL-LoRA Magic Prompt is exposed. Hive screening is required by this app's safety policy and is opt-in because it sends content externally.
- Do not claim K3100M execution. Current local checks found 4 GB VRAM, 15.9 GB RAM, zero model files and no registered Ideogram runtime.

**Acceptance:** each variant has verified file integrity, accepted weight terms, a successful isolated-runtime import, independent load, text-to-image and multi-reference edit tests, and hardware-specific execution evidence. Only matching evidence yields `Ready`; failed or untested combinations remain blocked/unready. Review the non-commercial weight terms before redistribution, hosted/API service or commercial offering.

### Priority 2 — Phase 10: WanGP provider

- Use WanGP’s documented Python API (`init`, session submit, progress/events, result, cancel) through a dedicated worker environment and MOSS bridge. Pin code and dependencies; disclose WanGP integration in UI and documentation.
- Review WanGP Community License 2.0 and each third-party model/component license before redistribution or commercial use. Its terms restrict paid embedding/API/hosted/OEM use without separate written permission.
- Keep WanGP-managed memory profiles/offloading inside its provider. MOSS supplies capability facts and records actual results; it does not promise that offload makes every model fit.

**Acceptance:** image jobs pass provider contract and recovery tests first; video/audio tasks are added only after per-task validation on documented hardware. The K3100M is not declared compatible based on WanGP’s general low-VRAM claims.

### Priority 3 — Phase 11: Video, audio and 3D capability growth

- Expand the capability schema and UI by typed modality/task, inputs, outputs, limits and post-processing stages.
- Prefer provider/model capabilities already supported and documented; keep image, video, audio and 3D profiles independent. Share only hash-identical compatible components with valid licenses.
- Add tasks one at a time (video generation/editing; speech/music/transcription; 3D generation/reconstruction) with safety, privacy and resource preflight appropriate to that task.

**Acceptance:** every exposed task has an end-to-end fixture or real smoke test, typed/verified outputs, cancellation and recovery coverage, documented resource limits and a matching license record. No unsupported modality is selectable as operational.

### Priority 3 — Phase 12: Release readiness

- Add Windows D:-only installation/update/rollback tests, provider-contract CI, model-manifest fixtures and tests for safe process/API boundaries.
- Audit logs, credentials, local network exposure, downloaded code and safety regressions. Publish a support matrix based on tested hardware/runtime/model revisions, not upstream marketing estimates.
- Keep weight downloads opt-in and separate from application/provider installation.

**Acceptance:** all focused suites pass; packaging and provider installation succeed from a clean D:-only setup; rollback is tested; optional missing providers do not break startup; release claims match recorded execution evidence and legal notices.

## Phase gates

- Only stable-diffusion.cpp has local runtime evidence. Ideogram provider code is registered but no model variant is operational/Ready until isolated runtime, license, contract and matching execution tests pass; WanGP, ComfyUI and Diffusers remain placeholders.
- Ideogram downloads are explicit, gated by access and terms, and independent of hardware. Never download weights automatically or mark a variant Ready before matching execution evidence.
- Do not bundle WanGP, ComfyUI, custom nodes or model weights until the exact redistribution terms have been reviewed.
- Treat provider upgrades as new validation identities. A change to model revision, weights, runtime/backend build, driver or material generation settings invalidates prior readiness evidence.
