from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from mossstudio.hardware import HardwareInventory, hardware_inventory


_MIB = 1024**2
_GIB = 1024**3
_MINIMUM_FREE_RAM_BYTES = 512 * _MIB


class ResourceManagerError(RuntimeError):
    def __init__(self, message: str, *, warnings: tuple[str, ...] = ()) -> None:
        super().__init__(message)
        self.warnings = warnings


@dataclass(frozen=True)
class ModelMemoryEstimate:
    weight_file_bytes: int | None
    runtime_overhead_bytes: int | None = None

    @property
    def known_bytes(self) -> int | None:
        if self.weight_file_bytes is None:
            return self.runtime_overhead_bytes
        if self.runtime_overhead_bytes is None:
            return self.weight_file_bytes
        return self.weight_file_bytes + self.runtime_overhead_bytes

    @property
    def is_lower_bound(self) -> bool:
        return self.runtime_overhead_bytes is None


def estimate_model_memory(
    file_sizes: Iterable[int],
    *,
    runtime_overhead_bytes: int | None = None,
) -> ModelMemoryEstimate:
    sizes = tuple(file_sizes)
    if any(not isinstance(size, int) or isinstance(size, bool) or size < 0 for size in sizes):
        raise ValueError("Model file sizes must be non-negative integers.")
    if runtime_overhead_bytes is not None and runtime_overhead_bytes < 0:
        raise ValueError("Runtime overhead cannot be negative.")
    return ModelMemoryEstimate(
        weight_file_bytes=sum(sizes) if sizes else None,
        runtime_overhead_bytes=runtime_overhead_bytes,
    )


@dataclass(frozen=True)
class ProviderResourcePolicy:
    provider_id: str
    integration_status: str
    memory_controls: tuple[str, ...]
    offload_modes: tuple[str, ...]
    quantization_modes: tuple[str, ...]
    low_memory_profiles: tuple[str, ...]
    unload_behavior: str
    evidence: str


_RESOURCE_POLICIES = {
    "stable-diffusion.cpp": ProviderResourcePolicy(
        provider_id="stable-diffusion.cpp",
        integration_status="integrated",
        memory_controls=("cpu_backend", "cpu_offload", "memory_mapping"),
        offload_modes=("cpu",),
        quantization_modes=(),
        low_memory_profiles=(),
        unload_behavior="Generation subprocess exits after each job.",
        evidence="The existing argument builder gates flags against the selected sd-cli --help output.",
    ),
    "ideogram4.6": ProviderResourcePolicy(
        provider_id="ideogram4.6",
        integration_status="runtime_gated",
        memory_controls=(),
        offload_modes=(),
        quantization_modes=(),
        low_memory_profiles=(),
        unload_behavior="The isolated inference subprocess exits after each job.",
        evidence="No provider-specific offload or low-memory mode is implemented or validated.",
    ),
    "wangp": ProviderResourcePolicy(
        provider_id="wangp",
        integration_status="placeholder",
        memory_controls=(),
        offload_modes=(),
        quantization_modes=(),
        low_memory_profiles=(),
        unload_behavior="Not integrated.",
        evidence="Upstream MMGP capabilities are not registered as local provider capabilities.",
    ),
    "comfyui": ProviderResourcePolicy(
        provider_id="comfyui",
        integration_status="placeholder",
        memory_controls=(),
        offload_modes=(),
        quantization_modes=(),
        low_memory_profiles=(),
        unload_behavior="Not integrated.",
        evidence="No local ComfyUI runtime or resource adapter is installed.",
    ),
    "diffusers": ProviderResourcePolicy(
        provider_id="diffusers",
        integration_status="placeholder",
        memory_controls=(),
        offload_modes=(),
        quantization_modes=(),
        low_memory_profiles=(),
        unload_behavior="Not integrated.",
        evidence="No shared Diffusers runtime or resource adapter is installed.",
    ),
}


def provider_resource_policy(provider_id: str) -> ProviderResourcePolicy | None:
    return _RESOURCE_POLICIES.get(provider_id)


@dataclass(frozen=True)
class ResourceSnapshot:
    hardware: HardwareInventory
    captured_at: float
    monitor_error: str = ""


@dataclass(frozen=True)
class ResourceRequest:
    job_id: str
    provider_id: str
    model_id: str
    weight_files: tuple[Path, ...] = ()


@dataclass(frozen=True)
class ResourceAssessment:
    allowed: bool
    estimate: ModelMemoryEstimate
    warnings: tuple[str, ...]
    blockers: tuple[str, ...]
    active_jobs: int
    effective_capacity: int
    snapshot: ResourceSnapshot


@dataclass(frozen=True)
class ResourceSchedulerStatus:
    active_jobs: int
    maximum_concurrent_jobs: int
    effective_capacity: int
    active_by_provider: tuple[tuple[str, int], ...]
    warnings: tuple[str, ...] = ()
    monitor_error: str = ""


@dataclass(frozen=True)
class RecoveryPlan:
    memory_pressure: bool
    actions: tuple[str, ...] = ()


def append_recovery_advice(message: str, actions: Iterable[str]) -> str:
    safe_actions = tuple(action for action in actions if isinstance(action, str) and action.strip())
    if not safe_actions:
        return message
    return message + "\n\nSuggested recovery:\n" + "\n".join(
        f"- {action}" for action in safe_actions
    )


def is_memory_pressure_error(message: str) -> bool:
    normalized = message.casefold()
    markers = (
        "out of memory",
        "memoryerror",
        "not enough memory",
        "failed to allocate",
        "allocation failed",
        "cuda error: out of memory",
        "hip out of memory",
    )
    return any(marker in normalized for marker in markers)


def recovery_plan(provider_id: str, message: str) -> RecoveryPlan:
    if not is_memory_pressure_error(message):
        return RecoveryPlan(False)

    actions = [
        "Pause other generation jobs and retry after available memory recovers.",
        "Reduce image dimensions or other workload settings before retrying.",
    ]
    policy = provider_resource_policy(provider_id)
    if policy and "cpu" in policy.offload_modes:
        actions.append(
            "For stable-diffusion.cpp, use CPU offload only when the selected runtime advertises the required flag."
        )
    elif policy and policy.integration_status == "runtime_gated":
        actions.append(
            "No Ideogram offload profile is validated; use only a backend advertised by its active runtime probe."
        )
    else:
        actions.append(
            "No provider-specific offload advice is available until that provider's capabilities are verified."
        )
    return RecoveryPlan(True, tuple(actions))


class ResourceLease:
    def __init__(self, manager: ResourceManager, job_id: str, warnings: tuple[str, ...]) -> None:
        self._manager = manager
        self.job_id = job_id
        self.warnings = warnings
        self._released = False
        self._lock = threading.Lock()

    def release(self) -> bool:
        with self._lock:
            if self._released:
                return False
            self._released = True
        return self._manager.release(self.job_id)


class ResourceManager:
    """Monitors host resources and admits provider jobs without claiming model fit."""

    def __init__(
        self,
        *,
        max_concurrent_jobs: int = 1,
        snapshot_provider: Callable[[], HardwareInventory] = hardware_inventory,
        monitor_interval: float = 5.0,
    ) -> None:
        if max_concurrent_jobs < 1:
            raise ValueError("Maximum concurrent jobs must be at least one.")
        if monitor_interval <= 0:
            raise ValueError("Resource monitor interval must be positive.")
        self._snapshot_provider = snapshot_provider
        self._monitor_interval = monitor_interval
        self._lock = threading.RLock()
        self._active: dict[str, ResourceRequest] = {}
        self._maximum_concurrent_jobs = max_concurrent_jobs
        self._snapshot: ResourceSnapshot | None = None
        self._monitor_error = ""
        self._stop_event = threading.Event()
        self._monitor_thread: threading.Thread | None = None

    def set_max_concurrent_jobs(self, value: int) -> None:
        if value < 1:
            raise ValueError("Maximum concurrent jobs must be at least one.")
        with self._lock:
            self._maximum_concurrent_jobs = value

    def start_monitor(self) -> None:
        with self._lock:
            if self._monitor_thread and self._monitor_thread.is_alive():
                return
            self._stop_event.clear()
            self._monitor_thread = threading.Thread(
                target=self._monitor_loop,
                name="moss-resource-monitor",
                daemon=True,
            )
            self._monitor_thread.start()

    def close(self) -> None:
        self._stop_event.set()
        with self._lock:
            thread = self._monitor_thread
        if thread and thread.is_alive():
            thread.join(timeout=max(1.0, self._monitor_interval + 1.0))

    def refresh(self) -> ResourceSnapshot:
        hardware = self._snapshot_provider()
        snapshot = ResourceSnapshot(hardware, time.time())
        with self._lock:
            self._snapshot = snapshot
            self._monitor_error = ""
        return snapshot

    def snapshot(self) -> ResourceSnapshot:
        with self._lock:
            snapshot = self._snapshot
            monitor_error = self._monitor_error
        if snapshot is None:
            snapshot = self.refresh()
        if monitor_error:
            return ResourceSnapshot(snapshot.hardware, snapshot.captured_at, monitor_error)
        return snapshot

    def assess(self, request: ResourceRequest) -> ResourceAssessment:
        snapshot = self.snapshot()
        estimate = self._estimate_request(request)
        with self._lock:
            return self._assess(request, estimate, snapshot)

    def reserve(self, request: ResourceRequest) -> ResourceLease:
        snapshot = self.snapshot()
        estimate = self._estimate_request(request)
        with self._lock:
            assessment = self._assess(request, estimate, snapshot)
            if not assessment.allowed:
                details = "; ".join(assessment.blockers)
                raise ResourceManagerError(details, warnings=assessment.warnings)
            self._active[request.job_id] = request
            return ResourceLease(self, request.job_id, assessment.warnings)

    def release(self, job_id: str) -> bool:
        with self._lock:
            return self._active.pop(job_id, None) is not None

    def status(self) -> ResourceSchedulerStatus:
        snapshot = self.snapshot()
        with self._lock:
            counts: dict[str, int] = {}
            for request in self._active.values():
                counts[request.provider_id] = counts.get(request.provider_id, 0) + 1
            warnings = self._pressure_warnings(snapshot.hardware)
            pressured = any(
                "under pressure" in warning or "CPU usage is high" in warning
                for warning in warnings
            )
            return ResourceSchedulerStatus(
                active_jobs=len(self._active),
                maximum_concurrent_jobs=self._maximum_concurrent_jobs,
                effective_capacity=1 if pressured else self._maximum_concurrent_jobs,
                active_by_provider=tuple(sorted(counts.items())),
                warnings=warnings,
                monitor_error=snapshot.monitor_error,
            )

    @staticmethod
    def recovery_plan(provider_id: str, message: str) -> RecoveryPlan:
        return recovery_plan(provider_id, message)

    def _monitor_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.refresh()
            except (OSError, RuntimeError) as exc:
                with self._lock:
                    self._monitor_error = f"Resource sampling failed: {exc}"
            self._stop_event.wait(self._monitor_interval)

    @staticmethod
    def _estimate_request(request: ResourceRequest) -> ModelMemoryEstimate:
        sizes: list[int] = []
        for path in request.weight_files:
            try:
                if path.is_file():
                    sizes.append(path.stat().st_size)
            except OSError as exc:
                raise ResourceManagerError(f"Could not inspect model file size: {path}: {exc}") from exc
        return estimate_model_memory(sizes)

    def _assess(
        self,
        request: ResourceRequest,
        estimate: ModelMemoryEstimate,
        snapshot: ResourceSnapshot,
    ) -> ResourceAssessment:
        hardware = snapshot.hardware
        gpu = hardware.primary_gpu
        warnings: list[str] = []
        blockers: list[str] = []

        if not request.job_id.strip() or not request.provider_id.strip() or not request.model_id.strip():
            blockers.append("Job, provider and model identifiers are required.")
        if request.job_id in self._active:
            blockers.append(f"Resource reservation already exists for job {request.job_id}.")

        if hardware.ram_available_bytes is None:
            warnings.append("Available system RAM is unknown; runtime memory compatibility is unverified.")
        elif hardware.ram_available_bytes < _MINIMUM_FREE_RAM_BYTES:
            blockers.append(
                f"Only {hardware.ram_available_bytes} bytes of RAM are available; "
                f"at least {_MINIMUM_FREE_RAM_BYTES} bytes are reserved for host stability."
            )

        pressure_warnings = self._pressure_warnings(hardware)
        warnings.extend(pressure_warnings)
        pressure = any("under pressure" in warning or "CPU usage is high" in warning for warning in pressure_warnings)
        if snapshot.monitor_error:
            warnings.append(snapshot.monitor_error)
        if hardware.probe_errors and gpu is None:
            warnings.append("GPU probe details are incomplete; provider runtime probing is still required.")

        capacity = 1 if pressure else self._maximum_concurrent_jobs
        if len(self._active) >= capacity:
            blockers.append(
                f"Resource scheduler capacity is reached ({len(self._active)}/{capacity} active); "
                "retry after an active job finishes."
            )
        return ResourceAssessment(
            allowed=not blockers,
            estimate=estimate,
            warnings=tuple(dict.fromkeys(warnings)),
            blockers=tuple(blockers),
            active_jobs=len(self._active),
            effective_capacity=capacity,
            snapshot=snapshot,
        )

    @staticmethod
    def _pressure_warnings(hardware: HardwareInventory) -> tuple[str, ...]:
        warnings: list[str] = []
        if hardware.ram_available_bytes is None:
            warnings.append("Available system RAM is unknown; runtime memory compatibility is unverified.")
        elif hardware.ram_total_bytes:
            ram_pressure_limit = max(_GIB, round(hardware.ram_total_bytes * 0.10))
            if hardware.ram_available_bytes <= ram_pressure_limit:
                warnings.append("System RAM is under pressure; new jobs will be serialized.")

        gpu = hardware.primary_gpu
        if gpu is None or gpu.free_vram_bytes is None:
            warnings.append("Free GPU memory is unknown; provider hardware compatibility remains unverified.")
        elif gpu.total_vram_bytes:
            vram_pressure_limit = max(256 * _MIB, round(gpu.total_vram_bytes * 0.10))
            if gpu.free_vram_bytes <= vram_pressure_limit:
                warnings.append("GPU memory is under pressure; new jobs will be serialized.")

        if hardware.cpu_usage_percent is not None and hardware.cpu_usage_percent >= 90:
            warnings.append("CPU usage is high; new jobs will be serialized.")
        return tuple(warnings)
