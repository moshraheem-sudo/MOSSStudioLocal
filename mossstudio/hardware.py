from __future__ import annotations

import csv
import io
import platform
import shutil
import subprocess
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import psutil


_GIB = 1024**3
_MIB = 1024**2


@dataclass(frozen=True)
class GPUDevice:
    name: str
    vendor: str
    compute_capability: str | None = None
    driver_version: str | None = None
    total_vram_bytes: int | None = None
    used_vram_bytes: int | None = None
    free_vram_bytes: int | None = None
    utilization_percent: int | None = None

    @property
    def architecture(self) -> str | None:
        if self.vendor.casefold() == "nvidia" and self.compute_capability:
            return f"SM {self.compute_capability.replace('.', '')}"
        return None


@dataclass(frozen=True)
class HardwareInventory:
    system: str
    cpu_name: str
    cpu_architecture: str
    physical_cpu_cores: int
    logical_cpu_cores: int
    cpu_usage_percent: float | None
    ram_total_bytes: int | None
    ram_available_bytes: int | None
    ram_used_bytes: int | None
    ram_usage_percent: float | None
    gpus: tuple[GPUDevice, ...] = ()
    probe_errors: tuple[str, ...] = ()

    @property
    def primary_gpu(self) -> GPUDevice | None:
        return self.gpus[0] if self.gpus else None


class CompatibilityStatus(StrEnum):
    REQUIREMENTS_MET = "requirements_met"
    REQUIREMENTS_NOT_MET = "requirements_not_met"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class BackendCompatibility:
    backend: str
    status: CompatibilityStatus
    details: str


def _nvidia_smi_candidates() -> tuple[Path, ...]:
    candidates = [
        shutil.which("nvidia-smi"),
        r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe",
        r"C:\Windows\System32\nvidia-smi.exe",
    ]
    unique: list[Path] = []
    seen: set[str] = set()
    for candidate in candidates:
        if not candidate:
            continue
        path = Path(candidate)
        key = str(path).casefold()
        if key not in seen and path.is_file():
            seen.add(key)
            unique.append(path)
    return tuple(unique)


def _optional_number(value: str, *, multiplier: int = 1) -> int | None:
    normalized = value.strip().casefold()
    if normalized in {"", "n/a", "na", "not supported", "[not supported]"}:
        return None
    try:
        return round(float(normalized) * multiplier)
    except ValueError:
        return None


def _probe_nvidia_gpus() -> tuple[tuple[GPUDevice, ...], tuple[str, ...]]:
    candidates = _nvidia_smi_candidates()
    if not candidates:
        return (), ("nvidia-smi was not found; NVIDIA GPU and driver details are unknown.",)

    errors: list[str] = []
    for executable in candidates:
        try:
            result = subprocess.run(
                [
                    str(executable),
                    "--query-gpu=name,driver_version,memory.total,memory.used,memory.free,utilization.gpu",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                timeout=3,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError) as exc:
            errors.append(f"{executable.name} probe failed: {exc}")
            continue

        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip().splitlines()
            errors.append(
                f"{executable.name} exited with code {result.returncode}."
                + (f" {detail[-1][:200]}" if detail else "")
            )
            continue

        rows = list(csv.reader(io.StringIO(result.stdout), skipinitialspace=True))
        devices: list[GPUDevice] = []
        for row in rows:
            if len(row) < 6:
                continue
            name, driver, total, used, free, utilization = row[:6]
            devices.append(
                GPUDevice(
                    name=name.strip(),
                    vendor="NVIDIA",
                    driver_version=driver.strip() or None,
                    total_vram_bytes=_optional_number(total, multiplier=_MIB),
                    used_vram_bytes=_optional_number(used, multiplier=_MIB),
                    free_vram_bytes=_optional_number(free, multiplier=_MIB),
                    utilization_percent=_optional_number(utilization),
                )
            )
        if not devices:
            errors.append(f"{executable.name} returned no parseable GPU rows.")
            continue

        try:
            capability_result = subprocess.run(
                [
                    str(executable),
                    "--query-gpu=compute_cap",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                timeout=3,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError) as exc:
            errors.append(f"NVIDIA compute capability query failed: {exc}")
            return tuple(devices), tuple(errors)

        if capability_result.returncode == 0:
            capabilities = [
                row[0].strip()
                for row in csv.reader(io.StringIO(capability_result.stdout), skipinitialspace=True)
                if row and row[0].strip()
            ]
            devices = [
                GPUDevice(
                    name=device.name,
                    vendor=device.vendor,
                    compute_capability=(
                        capabilities[index]
                        if index < len(capabilities) and capabilities[index].casefold() not in {"n/a", "na"}
                        else None
                    ),
                    driver_version=device.driver_version,
                    total_vram_bytes=device.total_vram_bytes,
                    used_vram_bytes=device.used_vram_bytes,
                    free_vram_bytes=device.free_vram_bytes,
                    utilization_percent=device.utilization_percent,
                )
                for index, device in enumerate(devices)
            ]
        else:
            detail = (capability_result.stderr or capability_result.stdout).strip().splitlines()
            errors.append(
                "NVIDIA driver did not report compute capability."
                + (f" {detail[-1][:200]}" if detail else "")
            )
        return tuple(devices), tuple(errors)
    return (), tuple(errors or ("NVIDIA GPU details could not be queried.",))


def hardware_inventory() -> HardwareInventory:
    errors: list[str] = []
    try:
        memory = psutil.virtual_memory()
    except psutil.Error as exc:
        memory = None
        errors.append(f"System memory probe failed: {exc}")
    physical = psutil.cpu_count(logical=False) or psutil.cpu_count(logical=True) or 1
    logical = psutil.cpu_count(logical=True) or physical
    gpus, probe_errors = _probe_nvidia_gpus()
    try:
        cpu_usage = psutil.cpu_percent(interval=None)
    except psutil.Error as exc:
        cpu_usage = None
        errors.append(f"CPU usage probe failed: {exc}")
    return HardwareInventory(
        system=platform.platform(),
        cpu_name=platform.processor() or platform.machine(),
        cpu_architecture=platform.machine() or "unknown",
        physical_cpu_cores=physical,
        logical_cpu_cores=logical,
        cpu_usage_percent=cpu_usage,
        ram_total_bytes=memory.total if memory else None,
        ram_available_bytes=memory.available if memory else None,
        ram_used_bytes=memory.used if memory else None,
        ram_usage_percent=memory.percent if memory else None,
        gpus=gpus,
        probe_errors=tuple(errors) + probe_errors,
    )


def _version_parts(value: str) -> tuple[int, ...] | None:
    try:
        return tuple(int(part) for part in value.split("."))
    except ValueError:
        return None


def assess_backend_compatibility(
    backend: str,
    inventory: HardwareInventory,
    *,
    minimum_compute_capability: str | None = None,
    minimum_driver_version: str | None = None,
) -> BackendCompatibility:
    normalized = backend.strip().casefold()
    if normalized == "cpu":
        if inventory.physical_cpu_cores <= 0:
            return BackendCompatibility(
                normalized,
                CompatibilityStatus.UNKNOWN,
                "CPU details are unavailable; provider runtime validation is required.",
            )
        return BackendCompatibility(
            normalized,
            CompatibilityStatus.REQUIREMENTS_MET,
            "A CPU is detected; model and runtime execution still require provider validation.",
        )

    if normalized != "cuda":
        return BackendCompatibility(
            normalized,
            CompatibilityStatus.UNKNOWN,
            "This hardware probe does not establish compatibility for the requested backend.",
        )

    gpu = inventory.primary_gpu
    if gpu is None or gpu.vendor.casefold() != "nvidia":
        return BackendCompatibility(
            normalized,
            CompatibilityStatus.UNKNOWN,
            "NVIDIA hardware was not identified; CUDA compatibility remains unknown.",
        )

    if minimum_compute_capability:
        actual = _version_parts(gpu.compute_capability or "")
        required = _version_parts(minimum_compute_capability)
        if actual is None or required is None:
            return BackendCompatibility(
                normalized,
                CompatibilityStatus.UNKNOWN,
                "The GPU compute capability or required minimum is unavailable.",
            )
        width = max(len(actual), len(required))
        if actual + (0,) * (width - len(actual)) < required + (0,) * (width - len(required)):
            return BackendCompatibility(
                normalized,
                CompatibilityStatus.REQUIREMENTS_NOT_MET,
                f"GPU compute capability {gpu.compute_capability} is below required {minimum_compute_capability}.",
            )

    if minimum_driver_version:
        actual_driver = _version_parts(gpu.driver_version or "")
        required_driver = _version_parts(minimum_driver_version)
        if actual_driver is None or required_driver is None:
            return BackendCompatibility(
                normalized,
                CompatibilityStatus.UNKNOWN,
                "The installed NVIDIA driver or required minimum is unavailable.",
            )
        width = max(len(actual_driver), len(required_driver))
        if actual_driver + (0,) * (width - len(actual_driver)) < required_driver + (0,) * (width - len(required_driver)):
            return BackendCompatibility(
                normalized,
                CompatibilityStatus.REQUIREMENTS_NOT_MET,
                f"NVIDIA driver {gpu.driver_version} is below required {minimum_driver_version}.",
            )

    if not minimum_compute_capability and not minimum_driver_version:
        return BackendCompatibility(
            normalized,
            CompatibilityStatus.UNKNOWN,
            "An NVIDIA GPU is detected, but no provider requirements were supplied; runtime probing is required.",
        )
    return BackendCompatibility(
        normalized,
        CompatibilityStatus.REQUIREMENTS_MET,
        "Supplied hardware requirements are met; provider runtime and model execution remain unverified.",
    )


def _format_gib(value: int | None) -> str:
    return "Unavailable" if value is None else f"{value / _GIB:.1f} GB"


def hardware_snapshot(*, inventory: HardwareInventory | None = None) -> dict[str, str]:
    current = inventory or hardware_inventory()
    gpu = current.primary_gpu
    info = {
        "System": current.system,
        "CPU": current.cpu_name,
        "CPU architecture": current.cpu_architecture,
        "CPU cores": (
            f"{current.physical_cpu_cores} physical / "
            f"{current.logical_cpu_cores} logical"
        ),
        "CPU usage": (
            "Unavailable"
            if current.cpu_usage_percent is None
            else f"{current.cpu_usage_percent:.0f}%"
        ),
        "RAM": (
            "Unavailable"
            if current.ram_usage_percent is None
            or current.ram_used_bytes is None
            or current.ram_total_bytes is None
            else (
                f"{current.ram_usage_percent:.0f}% "
                f"({current.ram_used_bytes / _GIB:.1f}/{current.ram_total_bytes / _GIB:.1f} GB)"
            )
        ),
        "RAM total": _format_gib(current.ram_total_bytes),
        "RAM available": _format_gib(current.ram_available_bytes),
        "GPU": gpu.name if gpu else "Not detected",
        "GPU architecture": (
            gpu.architecture or "Unknown; provider validation required"
            if gpu
            else "Unknown"
        ),
        "GPU driver": gpu.driver_version or "Unavailable" if gpu else "Unavailable",
        "VRAM": _format_gib(gpu.total_vram_bytes if gpu else None),
        "VRAM used": _format_gib(gpu.used_vram_bytes if gpu else None),
        "VRAM free": _format_gib(gpu.free_vram_bytes if gpu else None),
        "GPU utilization": (
            f"{gpu.utilization_percent}%"
            if gpu and gpu.utilization_percent is not None
            else "Unavailable"
        ),
        "Backend compatibility": "Requires provider runtime probe; hardware facts alone are insufficient",
        "GPU probe": "; ".join(current.probe_errors) or "No probe errors",
        "Engine": "Ready when sd-cli.exe is selected",
        "Model status": "See Models page",
    }
    return info
