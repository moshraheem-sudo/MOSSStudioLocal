# MOSS Studio Local — Master Architecture

**Research checked:** 2026-12-09. Official `main` branches are mutable; compatibility statements below distinguish upstream documentation from the versions installed and tested in this project. This is a design document only: no runtime, model, dependency or application behavior was changed.

## Architecture decision

Keep the PySide6 application as the user-facing shell. Add a provider supervisor beside the existing orchestration and model manager; do not make each backend a dependency of the application’s `.venv312`. Providers own their model loading, memory policy and task-specific parameters. MOSS owns authorization, model provenance, shared D: storage, safety/privacy decisions, jobs, output validation and provider selection.

```mermaid
flowchart LR
    U[PySide6 UI] --> O[Orchestrator and Job Manager]
    O --> P[Central safety, privacy and output policy]
    O --> C[Capability and hardware assessment]
    O --> M[Model Registry and HF Discovery]
    M --> D[Authorized Downloader]
    D --> S[(D: Content Store and Manifests)]
    O --> V[Provider Supervisor]
    S --> V
    V --> SD[stable-diffusion.cpp process]
    V --> CO[ComfyUI process + HTTP/WebSocket]
    V --> WG[WanGP worker process + documented API]
    V --> DF[Diffusers / Ideogram worker process]
    V --> F[Future image, video, audio and 3D providers]
    V --> J[(D: Job workspace, outputs and evidence)]
    J --> O
```

The boundary is process isolation, not a common Python import surface. Keep existing `GenerationWorker` / `build_generation_args` as the first provider adapter; replace the single-engine assumption incrementally. A provider crash, upgrade or missing optional dependency must not prevent the PySide6 app, model downloads, or other providers from starting.

## Official compatibility and interfaces

| Candidate | Verified upstream interface and scope | License (code; weights are separate) | Project compatibility decision |
|---|---|---|---|
| **stable-diffusion.cpp** | C/C++ CLI (`sd-cli`) and local `sd-server` HTTP/Web UI. Upstream documents image, edit and video model families, CPU/CUDA/Vulkan/Metal/OpenCL/SYCL backends, Safetensors/GGUF/PyTorch formats, CPU/disk parameter placement and memory-aware execution. Its current model guide documents Ideogram 4.6 Dev components and BF16/FP8 paths. | MIT for repository code; each model keeps its own terms. | Phase 02 installed a pinned **CPU** binary (commit `4e1f8e1`) and verified `--help`, not generation. It is not the newer moving upstream tree. Upstream README dates its Ideogram 4.6 Dev “Day-0” support to 2026-12-10, after this review date; treat current-branch documentation as a candidate, not installed/released compatibility. Its current guide does not establish NF4 support. |
| **Ideogram 4.6 Dev** | Official Python/PyTorch inference; BF16 has a Diffusers pipeline example. The model is a 9.3B single-stream DiT with Qwen3-VL text features, VAE and optional local magic-prompt LoRA. The reference-edit path accepts one or more images. The README lists BF16 38 GB, FP8 21 GB and NF4 14 GB package sizes, including text encoder, VAE and 2.9 GB magic-prompt LoRA; FP8/NF4 are marked as not Diffusers-supported there, and NF4 hardware is CUDA/ROCm. | Repository inference code: Apache-2.0. Weights: separate Ideogram Non-Commercial Model Agreement, dated 2026-12-09. Its conditional commercial grant refers to total annual revenue below US$1M (including affiliates); Model Services/hosted access are excluded from that grant. The full terms also govern model derivatives and outputs. | Treat BF16, FP8 and NF4 as independent variants. BF16 is the only one with an official Diffusers example in the reviewed README. FP8 has an upstream stable-diffusion.cpp guide but no local test. No reviewed official path establishes NF4 support in this project. Do not equate archive size with required VRAM. |
| **WanGP** | Python application with `shared.api.init(...)`, reusable sessions, `submit_task`, progress/events, result retrieval and cancellation; also offers queue/CLI and MCP surfaces. Covers image/video/audio and 3D workflows. Its docs expose memory profiles, quantization and CPU/RAM offload; these are provider-owned policies. | WanGP Community License 2.0, not an SPDX license. Allows free/internal use under its terms, but restricts paid embedding, hosted/API/SaaS, white-label and OEM commercialization without a separate written license. Third-party components retain their own licenses. Integrations must disclose WanGP use. | Integrate only as an isolated, pinned worker using the documented API. No import into MOSS’s Python environment. Obtain distribution/licensing review before bundling or commercializing it. Its “4 GB VRAM” claim is model- and configuration-dependent; installation guidance targets GTX 10xx and newer stacks, not the project’s K3100M. |
| **ComfyUI** | Separate Python server; API-format workflow submitted over HTTP (`/prompt`), monitored over WebSocket (`/ws`), and outputs/results retrieved through history/view endpoints. Its node graph covers image, video, audio and 3D workflows. Upstream documents queueing, model offload/streaming and a broad 4 GB VRAM + 8 GB RAM claim for supported workloads. | GPL-3.0 for the repository; custom nodes and model weights may have other terms. | Use a separate process and official API workflow format; do not import ComfyUI into MOSS. The general low-memory claim is not a K3100M test. Current documentation targets modern PyTorch/backend stacks; K3100M compatibility is unverified. Review obligations before redistributing binaries or source. |
| **Hugging Face Diffusers** | Python library of interchangeable pipelines, models and schedulers, loaded from local paths or the Hub. Its documented options include device maps, sharded checkpoints, model CPU offload and sequential CPU offload; sequential offload may be extremely slow. It has no common generation server protocol by itself. | Apache-2.0 for the library; each model and auxiliary dependency has its own license. | Run only inside a dedicated, locked worker environment with a narrow MOSS bridge. Use for pipelines not covered by the C++ provider; do not infer a pipeline is supported merely because Diffusers can load other model families. |

### Hardware facts and claims

The verified machine is Windows 10, Python 3.12.15, 15.9 GB RAM and an NVIDIA Quadro K3100M with 4 GB VRAM; its driver reports CUDA 10.1. The project’s installed stable-diffusion.cpp runtime is CPU-only. No model weights are present and no image generation has been verified. Therefore:

- The existing CPU executable and CLI detection are the only verified local runtime path; **model execution is untested**.
- Do not select the CUDA builds documented for ComfyUI/WanGP or claim Ideogram support on this K3100M. Those projects document newer PyTorch/CUDA requirements and/or minimum GPU families; none of the reviewed official sources verifies this card.
- CPU/disk offload can reduce accelerator residency, not erase RAM, storage, compute, operator, driver or model-format constraints. A successful download is not a compatibility result.
- Download eligibility stays independent of every hardware finding. The compatibility service reports `supported`, `limited`, `unsupported` or `unknown`, with evidence and the exact model/provider/runtime tuple.
- Future GPUs are not constrained by the K3100M baseline. Re-probe the target machine and provider’s documented backend matrix at install and before each execution.

## Contracts

### Model and asset manifest

Represent a **model variant** separately from its files and provider recipes. A versioned manifest contains:

`model_id`, immutable source revision/commit, display metadata, task/modality, component roles, file paths/sizes/SHA or Hub LFS OIDs, format/dtype/quantization, license and access gate, accepted terms, provenance, provider compatibility claims, and test evidence. A recipe names the exact compatible component versions; it must not imply the recipe is operational just because all files exist.

Automatic Hub discovery should query repository metadata and file-tree information, resolve a branch/tag to an immutable commit, show file/size/license/access details, and let the user select files before downloading. Use the official Hub API/client and revision-aware download functions with file filters and a D:-configured cache. The authenticated Hub client handles gated access and expiring redirects; do not persist signed URLs. Credentials remain DPAPI-protected and are never placed in manifests, command lines or logs. Never execute repository Python/custom code as a side effect of discovery or download. Treat pickle-based weights as unsafe unless an explicit, reviewed provider path establishes safe loading.

The GPU/VRAM/RAM fields belong only to compatibility metadata, never download authorization. Downloads require valid user-authorized source/access, writable D: storage and sufficient space. Large and multi-file transfers remain resumable, cancellable, integrity-checked and atomically published only after verification.

### Storage and reuse

Use `D:\MOSSStudioLocal` as the application data root and keep project, runtime environments, provider caches, download staging, models, outputs and recovery data on D:. Fail visibly if D: is unavailable; never silently spill to C:. Redirect Python/pip, Hugging Face, PyTorch, compiler, temporary and provider caches explicitly.

Store immutable content objects by verified hash, with repository snapshots/manifests referring to them. Providers receive read-only paths. Share a tokenizer, VAE, encoder or other component only when format, revision, role, configuration and hash prove it is identical and the applicable licenses allow the use. Do not share converted, quantized or same-named-but-different files. Never let a provider move, overwrite or clean the shared store.

### Provider and job contracts

Every provider declares a versioned descriptor: provider/build/protocol version; modalities and tasks; accepted formats and component roles; operating systems/backends; parameter and input limits; installation/runtime fingerprint; and support status with evidence. Provider-specific options remain namespaced and are validated against that descriptor.

Required operations:

1. `probe()` — report process health, version, backends, devices and capabilities.
2. `validate(model_manifest, recipe, hardware)` — return structured loadability, requirements, missing files and warnings; never mutate the model registry.
3. `submit(job_request)` — return a provider job ID after validating the exact task, inputs and parameters.
4. `events(job_id)` — emit typed phase/progress/preview/log events with secrets and prompts redacted.
5. `cancel(job_id)` — request cooperative cancellation and report whether it completed.
6. `collect(job_id)` — return output paths, MIME types, hashes, metadata and exit/failure information.
7. `shutdown()` / `recover()` — release resources and report/reconcile orphaned work after restart.

The MOSS-side job request carries a stable job ID, model/recipe revision, task and modality, typed input asset IDs, parameters, output directory, safety decision and privacy/network policy. The provider cannot choose an arbitrary host path, bypass central safety checks or change where outputs are saved. A local child process uses a versioned JSONL/stdin-stdout bridge or a provider’s documented local API; HTTP servers bind to loopback with an ephemeral port and per-session secret. Do not expose them on the LAN by default.

```text
queued -> preflight -> acquiring -> starting -> loading -> running
   |         |            |           |          |          |
   +---------+------------+-----------+----------+----------+
                          -> failed / cancelled / recoverable
running -> collecting -> output verification -> complete
```

The job manager serializes or budgets GPU-heavy work, persists transitions/events, supports cancel/retry and marks a process crash as `recoverable` or `failed`, never `complete`. A provider-reported success is not enough: verify output existence, supported MIME/type, nonzero size and hash before publishing it.

### Runtime isolation, checkpoints and rollback

Each runtime has a separate, versioned environment/binary tree under D: and a lock/provenance record (upstream URL, tag/commit, dependency hashes, backend build flags and installer hash). Install only on explicit user action, using pinned official artifacts and hash/signature checks; no auto-updating moving branches. Keep optional Python stacks (WanGP, ComfyUI, Diffusers) independent of `.venv312` and of each other.

Install to a new version directory, run non-generation health checks and a provider self-test, then atomically switch an active-version record. Before updates, checkpoint application settings, model/recipe manifests, registry schema version and provider pointer. Rollback restores those records and the prior runtime version without deleting model weights or user outputs. Retain prior versions until the user removes them; record migration and recovery outcomes.

## Ideogram 4.6 Dev integration gates

1. Implement manifest discovery and per-variant license/access confirmation first. Each BF16/FP8/NF4 variant has its own file list, revision, hash, package estimate and terms acceptance; no GPU-based download block.
2. Select a provider **per variant**, not per product name. Current official Diffusers support is documented for BF16 only. The reviewed stable-diffusion.cpp guide describes BF16/FP8 components and reference editing, but the project’s pinned CPU executable is older and not validated; NF4 is not established by either reviewed integration path.
3. Verify model loading, text-to-image and reference editing separately on declared hardware, including output hash and reproducible validation record. Until then show `Runtime Required`, `Untested` or `Unsupported` as appropriate; never `Ready`.
4. Respect the separate Ideogram weight agreement. The current model license’s small-business commercial grant is conditional and does not authorize Model Services/hosted access in all cases. Require legal/product review before redistribution, paid use or hosted exposure. The repository’s optional Hive screening transmits prompts, reference images and generated images to Hive; keep that remote behavior off by default and disclose/obtain explicit consent. Optional OpenRouter magic prompt also sends prompts and references outside the device; default to the documented local Qwen3-VL route or disable it.

## Modality expansion and safeguards

Use modality-typed inputs/outputs (`image`, `video`, `audio`, `text`, `mesh/3D`) and task capability declarations. Phase image generation/editing first, then video, audio and 3D; providers opt in per task instead of inheriting support from another provider. Store media and metadata in job-scoped D: workspaces and output manifests. Preserve source files when importing.

All providers use the existing MOSS lawful-use and adult-fictional-content controls before submit. They cannot bypass local safety checks. Default to local processing; remote moderation, model endpoints, telemetry, custom-node code and external prompt services must be disabled by default, disclosed and explicitly authorized. Keep DPAPI credentials, prompt/image inputs and user paths out of command-line arguments and ordinary logs. Install no custom nodes/extensions automatically; make code execution a separate explicit trust decision.

## Sources

- [stable-diffusion.cpp README](https://github.com/leejet/stable-diffusion.cpp), [Ideogram model guide](https://github.com/leejet/stable-diffusion.cpp/blob/master/docs/models/ideogram4.md), [backend placement](https://github.com/leejet/stable-diffusion.cpp/blob/master/docs/guides/backend.md), [performance/offload](https://github.com/leejet/stable-diffusion.cpp/blob/master/docs/guides/performance.md), [build guide](https://github.com/leejet/stable-diffusion.cpp/blob/master/docs/build.md), [MIT license](https://github.com/leejet/stable-diffusion.cpp/blob/master/LICENSE).
- [Ideogram 4.6 Dev repository](https://github.com/ideogram-oss/ideogram4.6), [model zoo/inference/license README](https://github.com/ideogram-oss/ideogram4.6/blob/main/README.md), [model license](https://github.com/ideogram-oss/ideogram4.6/blob/main/model_licenses/LICENSE-IDEOGRAM-4-6-NON-COMMERCIAL).
- [WanGP repository](https://github.com/DeepBeepMeep/WanGP), [Python API](https://github.com/DeepBeepMeep/WanGP/blob/main/docs/API.md), [installation/backend guidance](https://github.com/DeepBeepMeep/WanGP/blob/main/docs/INSTALLATION.md), [WanGP Community License 2.0](https://github.com/DeepBeepMeep/WanGP/blob/main/LICENSE.txt).
- [ComfyUI repository](https://github.com/Comfy-Org/ComfyUI), [server API examples](https://docs.comfy.org/development/comfyui-server/api-examples), [system requirements](https://docs.comfy.org/installation/system_requirements), [GPL-3.0 license](https://github.com/Comfy-Org/ComfyUI/blob/master/LICENSE).
- [Diffusers repository](https://github.com/huggingface/diffusers), [memory optimization](https://huggingface.co/docs/diffusers/optimization/memory), [Apache-2.0 license](https://github.com/huggingface/diffusers/blob/main/LICENSE).
- [Hugging Face Hub API](https://huggingface.co/docs/hub/api) and [revision-aware downloads/cache controls](https://huggingface.co/docs/huggingface_hub/guides/download).
- Project evidence: [BASELINE_REPORT.md](BASELINE_REPORT.md), [STABILITY_REPORT.md](STABILITY_REPORT.md), [MODEL_MANAGER_REPORT.md](MODEL_MANAGER_REPORT.md).
