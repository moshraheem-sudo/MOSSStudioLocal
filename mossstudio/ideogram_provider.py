from __future__ import annotations

import re
import json
import subprocess
import time
from pathlib import Path
from pathlib import PurePosixPath
from typing import Any, Mapping, Sequence

from PySide6.QtCore import QThread, Signal

from mossstudio.downloads import ModelFile
from mossstudio.ideogram_runtime import IdeogramRuntimeManager
from mossstudio.job_manager import _sha256_file, image_media_type
from mossstudio.model_manager import IDEOGRAM_46_VARIANTS, ModelManagerError, require_d_drive
from mossstudio.provider_contracts import (
    JobEvent,
    JobRequest,
    ProviderDescriptor,
    ProviderOutput,
    ProviderProbe,
    ProviderResult,
    ProviderStatus,
    ProviderValidation,
)


IDEOGRAM_PROVIDER_ID = "ideogram4.6"
IDEOGRAM_SAMPLER_PRESET = "V4_6_TURBO_12"
IDEOGRAM_LOCAL_MAGIC_PROMPT = "qwen3-vl-lora"
_MODEL_FILES = {
    "model_index.json",
    "scheduler/scheduler_config.json",
    "text_encoder/config.json",
    "tokenizer/tokenizer.json",
    "tokenizer/tokenizer_config.json",
    "transformer/config.json",
    "vae/config.json",
    "vae/diffusion_pytorch_model.safetensors",
}
_MAGIC_FILES = {
    "magic_prompt_lora/adapter_config.json",
    "magic_prompt_lora/adapter_model.safetensors",
    "magic_prompt_lora/chat_template.jinja",
    "magic_prompt_lora/generation_config.json",
    "magic_prompt_lora/lm_head.safetensors",
    "magic_prompt_lora/processor_config.json",
    "magic_prompt_lora/system_prompts.json",
    "magic_prompt_lora/tokenizer.json",
    "magic_prompt_lora/tokenizer_config.json",
}


class IdeogramProviderError(ValueError):
    pass


def ideogram_required_paths(model_root: Path, *, magic_prompt: bool) -> tuple[str, ...]:
    root = require_d_drive(model_root)
    paths = set(_MODEL_FILES)
    text_shards = _expected_shards(
        root,
        "text_encoder/model.safetensors.index.json",
        "text_encoder",
        "model",
    )
    transformer_shards = _expected_shards(
        root,
        "transformer/diffusion_pytorch_model.safetensors.index.json",
        "transformer",
        "diffusion_pytorch_model",
    )
    if not text_shards:
        raise IdeogramProviderError("The selected repository is missing text-encoder Safetensors weights.")
    if not transformer_shards:
        raise IdeogramProviderError("The selected repository is missing transformer Safetensors weights.")
    paths.update(f"text_encoder/{name}" for name in text_shards)
    paths.update(f"transformer/{name}" for name in transformer_shards)
    for index_path in (
        "text_encoder/model.safetensors.index.json",
        "transformer/diffusion_pytorch_model.safetensors.index.json",
    ):
        if (root / index_path).is_file():
            paths.add(index_path)
        elif any("-of-" in name for name in (text_shards if index_path.startswith("text_encoder") else transformer_shards)):
            raise IdeogramProviderError(f"The sharded model is missing its weight index: {index_path}")
    if magic_prompt:
        paths.update(_MAGIC_FILES)
    return tuple(sorted(paths))


def _expected_shards(root: Path, index_path: str, folder: str, prefix: str) -> tuple[str, ...]:
    index = root / index_path
    if index.is_file():
        try:
            data = json.loads(index.read_text(encoding="utf-8"))
            weight_map = data.get("weight_map") if isinstance(data, dict) else None
            values = tuple(weight_map.values()) if isinstance(weight_map, dict) else ()
        except (OSError, ValueError) as exc:
            raise IdeogramProviderError(f"The model weight index is invalid: {index_path}") from exc
        if not values or any(
            not isinstance(name, str)
            or PurePosixPath(name).name != name
            or "\\" in name
            or not name.startswith(prefix)
            or not name.endswith(".safetensors")
            for name in values
        ):
            raise IdeogramProviderError(f"The model weight index has an invalid shard list: {index_path}")
        names = set(values)
        missing = sorted(name for name in names if not (root / folder / name).is_file())
        if missing:
            raise IdeogramProviderError(f"The model is missing indexed weight shards: {', '.join(missing)}")
        return tuple(sorted(names))
    shards = tuple(sorted(path.name for path in (root / folder).glob(f"{prefix}*.safetensors")))
    if any("-of-" in name for name in shards):
        raise IdeogramProviderError(f"The sharded model is missing its weight index: {index_path}")
    return shards


def validate_ideogram_dimensions(width: int | None, height: int | None, *, has_references: bool) -> None:
    if width is None or height is None:
        if not has_references or width is not None or height is not None:
            raise IdeogramProviderError("Text-to-image needs both output dimensions; reference-size output needs neither.")
        return
    if type(width) is not int or type(height) is not int:
        raise IdeogramProviderError("Ideogram output dimensions must be whole numbers.")
    if width < 256 or height < 256 or width > 8192 or height > 8192:
        raise IdeogramProviderError("Ideogram output sides must be between 256 and 8192 pixels.")
    if width % 16 or height % 16:
        raise IdeogramProviderError("Ideogram output width and height must be multiples of 16.")
    if width * height > 4096 * 4096:
        raise IdeogramProviderError("Ideogram output area cannot exceed 4096 × 4096 pixels.")
    if max(width / height, height / width) > 6:
        raise IdeogramProviderError("Ideogram output aspect ratio cannot exceed 6:1.")


def build_ideogram_payload(
    *,
    prompt: str,
    output_path: Path,
    model_root: Path,
    references: Sequence[Path],
    options: Mapping[str, Any],
    device: str,
) -> dict[str, object]:
    if not prompt.strip():
        raise IdeogramProviderError("A prompt is required.")
    if device not in {"cpu", "cuda", "rocm", "mps"}:
        raise IdeogramProviderError(f"Unsupported Ideogram device: {device}")
    width = options.get("width")
    height = options.get("height")
    validate_ideogram_dimensions(width, height, has_references=bool(references))
    seed = options.get("seed", 0)
    if type(seed) is not int or seed < 0:
        raise IdeogramProviderError("Ideogram seed must be a non-negative integer.")
    output = require_d_drive(output_path)
    model = require_d_drive(model_root)
    reference_paths = [str(Path(path).expanduser().resolve()) for path in references]
    if any(not Path(path).is_file() for path in reference_paths):
        raise IdeogramProviderError("Every Ideogram reference image must exist before starting.")
    return {
        "prompt": prompt,
        "output": str(output),
        "model_root": str(model),
        "references": reference_paths,
        "width": width,
        "height": height,
        "seed": seed,
        "device": device,
        "magic_prompt": bool(options.get("magic_prompt", True)),
        "snapback": bool(options.get("snapback", True)),
        "sampler_preset": IDEOGRAM_SAMPLER_PRESET,
    }


class IdeogramGenerationWorker(QThread):
    output = Signal(str)
    completed = Signal(bool, str, dict)
    progress = Signal(int, int, str, str)

    def __init__(
        self,
        *,
        runtime_manager: IdeogramRuntimeManager,
        job_id: str,
        payload: Mapping[str, object],
        hive_text_key: str,
        hive_visual_key: str,
    ) -> None:
        super().__init__()
        self.runtime_manager = runtime_manager
        self.job_id = job_id
        self.payload = dict(payload)
        self.hive_text_key = hive_text_key
        self.hive_visual_key = hive_visual_key
        self.process = None
        self.cancelled = False

    def cancel(self) -> None:
        self.cancelled = True
        if self.process is not None and self.process.poll() is None:
            try:
                self.process.terminate()
            except OSError:
                pass

    def run(self) -> None:
        if self.cancelled:
            self.completed.emit(False, "Ideogram generation cancelled before launch.", {"cancelled": True})
            return
        try:
            record = self.runtime_manager.active()
            if record is None:
                raise IdeogramProviderError("No verified Ideogram runtime is active.")
            if self.cancelled:
                self.completed.emit(False, "Ideogram generation cancelled before launch.", {"cancelled": True})
                return
            env = self.runtime_manager.child_environment(Path(record.source_root))
            env["HIVE_TEXT_MODERATION_KEY"] = self.hive_text_key
            env["HIVE_VISUAL_MODERATION_KEY"] = self.hive_visual_key
            command = [record.python_executable, str(Path(__file__).with_name("ideogram_worker.py"))]
            self.progress.emit(0, 0, "Loading isolated Ideogram runtime.", "")

            self.process = subprocess.Popen(
                command,
                cwd=record.source_root,
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            request = json.dumps(self.payload, ensure_ascii=False).encode("utf-8")
            _stdout, stderr = self.process.communicate(input=request)
            if self.cancelled:
                self.completed.emit(False, "Ideogram generation was cancelled.", {"cancelled": True})
                return
            if self.process.returncode:
                safe_error = _safe_worker_error(stderr)
                self.completed.emit(
                    False,
                    f"Ideogram inference failed ({safe_error}); prompt and reference data were omitted from logs.",
                    {"cancelled": False},
                )
                return
            output_path = Path(str(self.payload["output"]))
            if not output_path.is_file() or output_path.stat().st_size <= 0:
                self.completed.emit(False, "Ideogram exited successfully but did not produce a non-empty image.", {})
                return
            self.progress.emit(1, 1, "Ideogram image generated; verifying output.", "")
            self.completed.emit(True, "Ideogram inference completed.", {"output": str(output_path), "backend": "ideogram"})
        except (OSError, subprocess.SubprocessError, IdeogramProviderError, ValueError) as exc:
            self.completed.emit(False, str(exc), {"cancelled": self.cancelled})
        finally:
            self.process = None
            self.hive_text_key = ""
            self.hive_visual_key = ""
            self.payload.clear()


def _safe_worker_error(stderr: bytes) -> str:
    for line in stderr.decode("utf-8", errors="replace").splitlines():
        match = re.fullmatch(r"IDEOGRAM_ERROR:([A-Za-z][A-Za-z0-9_]{0,80})", line.strip())
        if match:
            return match.group(1)
    return "runtime error details withheld for prompt privacy"


class Ideogram46Provider:
    descriptor = ProviderDescriptor(
        provider_id=IDEOGRAM_PROVIDER_ID,
        display_name="Ideogram 4.6 Dev",
        protocol_version="1",
        modalities=("image",),
        tasks=("text-to-image", "image-edit"),
        status=ProviderStatus.OPERATIONAL,
        description="Official Ideogram 4.6 Python pipeline in an isolated D: runtime.",
    )

    def __init__(self, runtime_manager: IdeogramRuntimeManager) -> None:
        self.runtime_manager = runtime_manager
        self._workers: dict[str, IdeogramGenerationWorker] = {}
        self._events: dict[str, list[JobEvent]] = {}
        self._last_probe: tuple[float, ProviderProbe] | None = None

    def probe(self, *args: Any, **kwargs: Any) -> ProviderProbe:
        result = self.runtime_manager.probe()
        self._last_probe = (time.monotonic(), result)
        return result

    @property
    def last_probe(self) -> ProviderProbe | None:
        return self._last_probe[1] if self._last_probe else None

    def validate(
        self,
        request: JobRequest,
        *,
        model_root: Path,
        model_files: Sequence[ModelFile],
        verified_models: Mapping[str, tuple[str, int, int]],
        options: Mapping[str, Any],
        references: Sequence[Path],
        hive_text_key: str,
        hive_visual_key: str,
    ) -> ProviderValidation:
        blockers: list[str] = []
        warnings: list[str] = []
        if request.provider_id != IDEOGRAM_PROVIDER_ID:
            blockers.append("Job provider does not match Ideogram 4.6.")
        if not request.safety_approved:
            blockers.append("Central MOSS usage confirmation is required.")
        if request.network_policy != "external_safety_screening":
            blockers.append("Official Ideogram safety screening is required and sends prompts/references/outputs to Hive.")
        if not hive_text_key or not hive_visual_key:
            blockers.append("Save both Hive moderation keys with DPAPI before enabling Ideogram screening.")
        if request.modality != "image" or request.task not in self.descriptor.tasks:
            blockers.append(f"Unsupported Ideogram task: {request.modality}/{request.task}.")
        variant = next((item for item in IDEOGRAM_46_VARIANTS if item.variant_id == request.model_id), None)
        if variant is None:
            blockers.append("Select a registered BF16, FP8 or NF4 Ideogram variant.")
        elif request.model_revision != variant.revision:
            blockers.append("Ideogram jobs must use the variant's pinned Hugging Face revision.")
        try:
            root = require_d_drive(model_root)
            validate_ideogram_dimensions(
                options.get("width"),
                options.get("height"),
                has_references=bool(references),
            )
            specs = {
                spec.remote_path: spec
                for spec in model_files
                if spec.repo == (variant.repository if variant else "")
                and spec.revision == (variant.revision if variant else "")
                and spec.repository_layout
            }
            if variant and not all(
                spec.requires_auth and spec.requires_license and spec.license_accepted for spec in specs.values()
            ):
                blockers.append("The registered variant manifest must retain gated access and accepted license terms.")
            required_paths = ideogram_required_paths(root, magic_prompt=bool(options.get("magic_prompt", True)))
            for remote_path in required_paths:
                spec = specs.get(remote_path)
                if spec is None:
                    blockers.append(f"Ideogram model manifest is incomplete: {remote_path}")
                    continue
                target = require_d_drive(root / remote_path)
                try:
                    target.resolve().relative_to(root.resolve())
                except ValueError:
                    blockers.append(f"Ideogram model path escapes its repository folder: {remote_path}")
                    continue
                if not target.is_file():
                    blockers.append(f"Required Ideogram model file is missing: {remote_path}")
                    continue
                if not (spec.sha256 or spec.git_oid):
                    blockers.append(f"Ideogram source has no trusted hash for: {remote_path}")
                    continue
                signature = (str(target.resolve()), target.stat().st_size, target.stat().st_mtime_ns)
                if verified_models.get(spec.key) != signature:
                    blockers.append(f"Verify the downloaded Ideogram file before execution: {remote_path}")
        except (ModelManagerError, IdeogramProviderError, OSError) as exc:
            blockers.append(str(exc))

        probe = self.probe()
        if not probe.available:
            blockers.append(probe.details or "Install and activate a compatible isolated Ideogram runtime on D:.")
        elif variant and variant.weight_format == "NF4" and not set(probe.backends).intersection({"cuda", "rocm"}):
            blockers.append("Official NF4 weights require CUDA or ROCm; the active runtime reports no compatible GPU backend.")
        elif probe.backends == ("cpu",):
            warnings.append("CPU execution is available upstream, but local speed and memory capacity are untested.")
        if not references and request.task != "text-to-image":
            blockers.append("Ideogram image editing requires at least one local reference image.")
        if references and request.task != "image-edit":
            blockers.append("Reference-image jobs must use the image-edit task.")
        return ProviderValidation(not blockers, tuple(warnings), tuple(blockers))

    def submit(
        self,
        request: JobRequest,
        *,
        prompt: str,
        output_path: Path,
        model_root: Path,
        references: Sequence[Path],
        options: Mapping[str, Any],
        hive_text_key: str,
        hive_visual_key: str,
    ) -> IdeogramGenerationWorker:
        probe = (
            self._last_probe[1]
            if self._last_probe and time.monotonic() - self._last_probe[0] < 30
            else self.probe()
        )
        variant = next(item for item in IDEOGRAM_46_VARIANTS if item.variant_id == request.model_id)
        device = (
            "cuda" if set(probe.backends).intersection({"cuda", "rocm"})
            else "mps" if "mps" in probe.backends
            else "cpu"
        )
        if variant.weight_format == "NF4" and not set(probe.backends).intersection({"cuda", "rocm"}):
            raise IdeogramProviderError("NF4 requires a CUDA or ROCm runtime; no GPU fallback will be assumed.")
        payload = build_ideogram_payload(
            prompt=prompt,
            output_path=output_path,
            model_root=model_root,
            references=references,
            options=options,
            device=device,
        )
        worker = IdeogramGenerationWorker(
            runtime_manager=self.runtime_manager,
            job_id=request.job_id,
            payload=payload,
            hive_text_key=hive_text_key,
            hive_visual_key=hive_visual_key,
        )
        self._workers[request.job_id] = worker
        worker.finished.connect(lambda job_id=request.job_id: self._workers.pop(job_id, None))
        self._record(request.job_id, "starting", "Isolated Ideogram worker created.")
        return worker

    def events(self, job_id: str) -> tuple[JobEvent, ...]:
        return tuple(self._events.get(job_id, ()))

    def cancel(self, job_id: str) -> bool:
        worker = self._workers.get(job_id)
        if worker is None:
            return False
        worker.cancel()
        self._record(job_id, "cancelling", "Cancellation requested.")
        return True

    def collect(self, job_id: str, output_path: Path, message: str = "Ideogram generation finished.") -> ProviderResult:
        path = require_d_drive(output_path)
        if not path.is_file():
            return ProviderResult(False, message="Ideogram output is missing.", error_code="missing_output")
        media_type = image_media_type(path)
        if media_type is None:
            return ProviderResult(False, message="Ideogram output is not a supported image.", error_code="invalid_output")
        result = ProviderResult(True, (ProviderOutput(path, media_type, _sha256_file(path)),), message=message)
        self._record(job_id, "collected", "Output candidate captured for MOSS integrity validation.")
        return result

    def shutdown(self) -> None:
        for worker in tuple(self._workers.values()):
            worker.cancel()

    def recover(self) -> tuple[str, ...]:
        return ()

    def _record(self, job_id: str, state: str, message: str) -> None:
        self._events.setdefault(job_id, []).append(JobEvent(job_id, state, message, created_at=time.time()))
        del self._events[job_id][:-100]
