# MOSS Studio Local — Phase 06: Resource Management

## Result

Added a shared resource monitor, model-weight lower-bound estimator, job admission scheduler, per-provider memory policy registry and advisory out-of-memory recovery. Existing PySide6, model download rules, D: paths, safety prompts and execution-validation gates remain in place. No runtime or weights were installed or downloaded.

```text
psutil + nvidia-smi ──> HardwareInventory ──> pressure warnings / effective concurrency
model file sizes ─────> lower-bound estimate ─┐
provider + job ───────> ResourceRequest ─────┴─> reservation ──> provider worker
worker exits ───────────────────────────────────────────────────> release reservation
memory failure ─────────────────────────────────────────────────> provider-safe advice
```

### Implemented behavior

- Samples CPU/RAM and available NVIDIA VRAM in a background monitor every five seconds. The System Monitor page displays available memory, GPU/driver/architecture details, pressure warnings and active reservations.
- Computes known model weight-file bytes. It labels this as a lower bound: runtime allocations and activations are unknown, so the estimate never certifies that a model fits or blocks it based on GPU capacity.
- Uses the existing concurrency setting as its upper limit. If RAM or VRAM is low, or CPU usage reaches 90%, effective concurrency drops to one and Telegram jobs remain queued. A separate 512 MiB free-RAM host-safety floor blocks execution below that point; concurrency admission may also defer work. Neither check affects downloads.
- Releases reservations when the existing per-job provider process/thread exits. OOM failures produce provider-specific recovery suggestions; there are no automatic retries or unverified offload settings.
- Registers only existing stable-diffusion.cpp CPU/offload/memory-mapping controls, with CLI options still gated by the selected runtime’s `--help`. Ideogram and future WanGP, ComfyUI and Diffusers policies advertise no unverified offload, quantization or low-memory profiles.
- Monitoring reads hardware facts only; it does not collect prompts, credentials or generated content.

## WanGP/MMGP findings

Reviewed the official [WanGP README](https://github.com/DeepBeepMeep/WanGP/blob/main/README.md), [Python API](https://github.com/DeepBeepMeep/WanGP/blob/main/docs/API.md), [installation guide](https://github.com/DeepBeepMeep/WanGP/blob/main/docs/INSTALLATION.md), [MMGP README](https://github.com/DeepBeepMeep/WanGP/blob/main/mmgp/README.md), [MMGP runtime API](https://github.com/DeepBeepMeep/WanGP/blob/main/mmgp/runtime.py) and [license](https://github.com/DeepBeepMeep/WanGP/blob/main/LICENSE.txt) on 2026-12-10.

- WanGP exposes a Python session/job interface (`init`, `submit_task`, events/results and cancellation) suitable for an isolated future provider. Its API requires integrations to disclose WanGP use in their UI and documentation.
- WanGP advertises 4 GB VRAM / 8 GB RAM for selected models, not as a guarantee for every model. Its installation guide lists GTX 10xx and RTX 20xx-or-newer classes; the Quadro K3100M is not listed.
- MMGP is integrated into the provider’s PyTorch model lifecycle, not a standalone runtime switch. Its documented features include CPU/RAM residency, block swapping, VRAM budgets, optional allocator support, quantization handlers and explicit `release()` / `unload_all()` calls. The MMGP README specifies PyTorch 2.1+ and an NVIDIA GPU. These features are not enabled in MOSS.
- The installed system reports a Quadro K3100M, driver 427.60 and 4 GB VRAM. Its `nvidia-smi` reports memory and driver, but rejects the `compute_cap` query; GPU architecture and CUDA/provider compatibility therefore remain **unknown**. A recent sample showed 15.9 GB total RAM, 2.5 GB available and high CPU use; these are volatile measurements, not model requirements.
- The WanGP Community License 2.0 has restrictions on paid embedding/API/hosted/OEM use. No WanGP/MMGP code or dependency was copied, installed or bundled; review the license and third-party model terms before any future distribution or commercial integration.

## Verification

- Focused resource tests: **8 passed**.
- Full unittest suite: **47 passed**.
- `py_compile` for `app.py`, hardware/resource modules and new tests: **passed**.
- Offscreen application launch: **passed**; System Monitor resource fields populated and the background monitor stopped cleanly on exit.
- Pylance: no diagnostics in the new hardware/resource modules or resource tests; all 12 existing `hardware_snapshot` call sites are signature-compatible.
- No model weights or optional runtimes were present for a real generation/OOM smoke test. No inference or hardware compatibility was established.

## Checkpoint and changed files

Pre-change source checkpoint: `D:\MOSSStudioLocal\recovery\source-checkpoints\phase06-prechange-20261210-001125.zip`  
SHA-256: `064562f1a5b4fed76940bacf222c1c0075f2e0ec759de8acfbb9cfd625ef13e7`  
Verified: 82 source files, ZIP CRC and per-file hashes.

Modified:

- `app.py`
- `mossstudio/hardware.py`
- `mossstudio/resource_manager.py` (new)
- `tests/test_resource_manager.py` (new)
- `DEVELOPMENT_ROADMAP.md`
- `RESOURCE_MANAGER_REPORT.md` (new)

## Remaining blockers

- GPU architecture probing depends on driver support; AMD/Intel GPU inventory and backend-specific compatibility probes remain unimplemented.
- File sizes are only a lower-bound estimate. Accurate activation/peak-memory estimates require provider- and model-specific execution evidence.
- WanGP/MMGP, ComfyUI and Diffusers remain uninstalled placeholders. Their unload/offload/quantization policies must be integrated and tested inside their isolated runtimes before being advertised.
- No local model/runtime combination has been validated by generation in this phase.
- The workspace is not a Git repository; the verified D: source ZIP is the phase checkpoint.
