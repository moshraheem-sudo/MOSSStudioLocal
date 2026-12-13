from __future__ import annotations

import subprocess
import time
from pathlib import Path
from typing import Any, Mapping

from mossstudio.engine import GenerationWorker, inspect_help
from mossstudio.job_manager import _sha256_file, output_media_type
from mossstudio.ideogram_provider import IDEOGRAM_PROVIDER_ID, Ideogram46Provider, IdeogramGenerationWorker
from mossstudio.ideogram_runtime import IdeogramRuntimeManager
from mossstudio.downloads import ModelFile
from mossstudio.model_manager import require_d_drive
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
from mossstudio.provider_registry import ProviderRegistry, ProviderRegistryError, register_future_provider_placeholders
from mossstudio.runtime_manager import ResourceRequirements, RuntimeManager


class EngineRouterError(ValueError):
    pass


class StableDiffusionCppProvider:
    descriptor = ProviderDescriptor(
        provider_id="stable-diffusion.cpp",
        display_name="stable-diffusion.cpp",
        protocol_version="1",
        modalities=("image", "video"),
        tasks=("text-to-image", "image-edit", "image-to-video", "upscale"),
        status=ProviderStatus.OPERATIONAL,
        description="Local adapter for the existing MOSS GenerationWorker and pinned sd-cli runtime.",
    )

    def __init__(self) -> None:
        self._workers: dict[str, GenerationWorker] = {}
        self._events: dict[str, list[JobEvent]] = {}

    def probe(self, executable: Path) -> ProviderProbe:
        path = require_d_drive(executable)
        if not path.is_file():
            return ProviderProbe(False, details=f"Runtime executable is missing: {path}")
        try:
            text = inspect_help(path)
        except (OSError, subprocess.SubprocessError, RuntimeError) as exc:
            return ProviderProbe(False, details=f"Could not inspect sd-cli: {exc}")
        version = next((line.strip() for line in text.splitlines() if "version" in line.casefold()), None)
        return ProviderProbe(
            True,
            version=version,
            details="CLI discovery succeeded; backend and model execution are not inferred from --help.",
        )

    def validate(
        self,
        request: JobRequest,
        *,
        executable: Path,
        model_paths: Mapping[str, Path],
        runtime_manager: RuntimeManager,
    ) -> ProviderValidation:
        blockers: list[str] = []
        required_keys = set(request.parameters.get("required_model_keys", ()))
        if request.provider_id != self.descriptor.provider_id:
            blockers.append("Job provider does not match the stable-diffusion.cpp adapter.")
        if not request.safety_approved:
            blockers.append("Central safety and usage approval is required.")
        if request.network_policy != "local_only":
            blockers.append("The stable-diffusion.cpp adapter only supports local execution.")
        if request.modality not in self.descriptor.modalities or request.task not in self.descriptor.tasks:
            blockers.append(f"Unsupported task for this provider: {request.modality}/{request.task}.")
        try:
            runtime = require_d_drive(executable)
            require_d_drive(request.output_dir)
            if not runtime.is_file():
                blockers.append(f"Runtime executable is missing: {runtime}")
            for name, value in model_paths.items():
                if not value:
                    continue
                path = require_d_drive(Path(value))
                if name in required_keys and not path.is_file():
                    blockers.append(f"Required model asset is missing: {name}")
        except (OSError, ValueError) as exc:
            blockers.append(str(exc))
        assessment = runtime_manager.assess_resources(
            request.output_dir,
            ResourceRequirements(minimum_free_disk_bytes=32 * 1024 * 1024),
        )
        blockers.extend(assessment.blockers)
        return ProviderValidation(
            accepted=not blockers,
            warnings=assessment.warnings,
            blockers=tuple(blockers),
        )

    def submit(
        self,
        request: JobRequest,
        *,
        executable: Path,
        model_paths: Mapping[str, Path],
        options: Mapping[str, Any],
        prompt: str,
        output_path: Path,
        log_dir: Path,
    ) -> GenerationWorker:
        worker = GenerationWorker(
            str(require_d_drive(executable)),
            model_paths,
            dict(options),
            prompt,
            str(require_d_drive(output_path)),
            str(require_d_drive(log_dir)),
        )
        self._workers[request.job_id] = worker
        self._record(request.job_id, "starting", "Local sd-cli worker created.")
        worker.finished.connect(lambda job_id=request.job_id: self._workers.pop(job_id, None))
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

    def collect(self, job_id: str, output_path: Path, message: str = "Generation finished.") -> ProviderResult:
        path = require_d_drive(output_path)
        if not path.is_file():
            return ProviderResult(False, message="Provider output is missing.", error_code="missing_output")
        media_type = output_media_type(path)
        if media_type is None:
            return ProviderResult(False, message="Provider output is not a supported image or video.", error_code="invalid_output")
        output = ProviderOutput(path, media_type, _sha256_file(path))
        self._record(job_id, "collected", "Output candidate captured.")
        return ProviderResult(True, (output,), message=message)

    def shutdown(self) -> None:
        for worker in tuple(self._workers.values()):
            if worker.isRunning():
                worker.cancel()

    def recover(self) -> tuple[str, ...]:
        return ()

    def _record(self, job_id: str, state: str, message: str) -> None:
        self._events.setdefault(job_id, []).append(JobEvent(job_id, state, message, created_at=time.time()))
        del self._events[job_id][:-100]


class EngineRouter:
    def __init__(self, runtime_manager: RuntimeManager, registry: ProviderRegistry | None = None) -> None:
        self.runtime_manager = runtime_manager
        self.registry = registry or ProviderRegistry()
        if not any(item.provider_id == "stable-diffusion.cpp" for item in self.registry.descriptors()):
            self.registry.register(StableDiffusionCppProvider())
        self.ideogram_runtime_manager = IdeogramRuntimeManager(runtime_manager.data_root / "ideogram46")
        if not any(item.provider_id == IDEOGRAM_PROVIDER_ID for item in self.registry.descriptors()):
            self.registry.register(Ideogram46Provider(self.ideogram_runtime_manager))
        register_future_provider_placeholders(self.registry)

    def route(self, request: JobRequest) -> Any:
        try:
            provider = self.registry.get(request.provider_id)
        except ProviderRegistryError as exc:
            raise EngineRouterError(str(exc)) from exc
        descriptor = provider.descriptor
        if request.modality not in descriptor.modalities or request.task not in descriptor.tasks:
            raise EngineRouterError(
                f"Provider {request.provider_id} does not advertise {request.modality}/{request.task}."
            )
        return provider

    def submit_generation(
        self,
        request: JobRequest,
        *,
        executable: Path,
        model_paths: Mapping[str, Path],
        options: Mapping[str, Any],
        prompt: str,
        output_path: Path,
        log_dir: Path,
    ) -> GenerationWorker:
        provider = self.route(request)
        validation = provider.validate(
            request,
            executable=executable,
            model_paths=model_paths,
            runtime_manager=self.runtime_manager,
        )
        if not validation.accepted:
            details = "; ".join(validation.blockers)
            raise EngineRouterError(details or "Provider rejected the generation request.")
        worker = provider.submit(
            request,
            executable=executable,
            model_paths=model_paths,
            options=options,
            prompt=prompt,
            output_path=output_path,
            log_dir=log_dir,
        )
        return worker

    def submit_ideogram_generation(
        self,
        request: JobRequest,
        *,
        prompt: str,
        output_path: Path,
        model_root: Path,
        model_files: tuple[ModelFile, ...],
        verified_models: Mapping[str, tuple[str, int, int]],
        references: tuple[Path, ...],
        options: Mapping[str, Any],
        hive_text_key: str,
        hive_visual_key: str,
    ) -> IdeogramGenerationWorker:
        provider = self.route(request)
        if not isinstance(provider, Ideogram46Provider):
            raise EngineRouterError(f"Provider {request.provider_id} is not the Ideogram 4.6 adapter.")
        validation = provider.validate(
            request,
            model_root=model_root,
            model_files=model_files,
            verified_models=verified_models,
            options=options,
            references=references,
            hive_text_key=hive_text_key,
            hive_visual_key=hive_visual_key,
        )
        if not validation.accepted:
            details = "; ".join(validation.blockers)
            raise EngineRouterError(details or "Ideogram rejected the generation request.")
        return provider.submit(
            request,
            prompt=prompt,
            output_path=output_path,
            model_root=model_root,
            references=references,
            options=options,
            hive_text_key=hive_text_key,
            hive_visual_key=hive_visual_key,
        )
