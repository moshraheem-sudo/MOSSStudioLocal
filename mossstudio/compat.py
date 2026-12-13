"""Real compatibility checks for models and the selected execution backend.

The result is one honest status per model, based on the selected engine, the
detected execution backend, the installed component files and the requested
execution mode. A model is never reported Ready from a file name alone.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Iterable

from mossstudio.model_catalog import (
    TASK_IMAGE_TO_VIDEO,
    TASK_TEXT_TO_VIDEO,
    TASK_UPSCALE,
    ModelDefinition,
)
from mossstudio.model_registry import STATUS_INSTALLED, STATUS_PARTIAL, InstalledModel

PROFILE_SD_CLI = "sd-cli"
PROFILE_COMFYUI = "comfyui"
PROFILE_IDEOGRAM = "ideogram"


class ExecutionMode(StrEnum):
    AUTO = "auto"
    GPU = "gpu"
    CPU = "cpu"
    HYBRID = "hybrid"


EXECUTION_MODES = (
    ("Auto (recommended)", ExecutionMode.AUTO.value),
    ("GPU only", ExecutionMode.GPU.value),
    ("CPU only", ExecutionMode.CPU.value),
    ("Hybrid / CPU offload", ExecutionMode.HYBRID.value),
)


class Availability(StrEnum):
    READY = "Ready"
    READY_CPU_ONLY = "Ready on CPU only"
    READY_SLOW = "Ready but slow"
    MISSING_BASE_MODEL = "Missing required base model"
    MISSING_COMPONENTS = "Missing component files"
    NOT_INDEXED = "Installed but not indexed"
    INCOMPATIBLE = "Incompatible with current backend"
    NEEDS_DEPENDENCIES = "Needs additional dependencies"
    NOT_INSTALLED = "Not installed"
    UNSUPPORTED_ENGINE = "Not supported by this engine"


@dataclass(frozen=True)
class Hardware:
    ram_gb: float = 0.0
    vram_gb: float = 0.0
    cores: int = 0
    gpu_name: str = ""

    @property
    def has_gpu(self) -> bool:
        return bool(self.gpu_name) and self.vram_gb > 0


@dataclass(frozen=True)
class EngineCapabilities:
    path: str
    available: bool
    version: str = ""
    flags: frozenset[str] = frozenset()
    gpu_devices: tuple[str, ...] = ()
    issue: str = ""

    @property
    def gpu_available(self) -> bool:
        return bool(self.gpu_devices)

    def supports(self, flag: str) -> bool:
        return flag in self.flags


@dataclass(frozen=True)
class Assessment:
    model_id: str
    status: Availability
    message: str
    detail: str = ""
    runnable: bool = False
    slow: bool = False
    missing: tuple[str, ...] = ()
    backend: str = ""

    @property
    def ok(self) -> bool:
        return self.runnable


_ENGINE_CACHE: dict[tuple[str, int, int], EngineCapabilities] = {}

_HELP_FLAGS = (
    "--backend",
    "--offload-to-cpu",
    "--mmap",
    "--vae-tiling",
    "--lora-model-dir",
    "--upscale-model",
    "--diffusion-model",
    "--llm",
    "--auto-fit",
    "--max-vram",
    "--max-ram",
    "--sigmas",
    "--ref-image",
    "--init-img",
)


def _run_engine(path: Path, extra: list[str]) -> tuple[str, int]:
    result = subprocess.run(
        [str(path), *extra],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return (result.stdout or "") + "\n" + (result.stderr or ""), result.returncode


def engine_capabilities(executable: str | Path, *, force: bool = False) -> EngineCapabilities:
    path = Path(executable)
    if not str(path).strip():
        return EngineCapabilities("", False, issue="No engine executable is selected.")
    try:
        stat = path.stat()
    except OSError:
        return EngineCapabilities(str(path), False, issue=f"Engine executable not found: {path}")
    key = (str(path.resolve()), stat.st_size, stat.st_mtime_ns)
    if not force and key in _ENGINE_CACHE:
        return _ENGINE_CACHE[key]
    try:
        help_text, code = _run_engine(path, ["--help"])
    except (OSError, subprocess.SubprocessError) as exc:
        return EngineCapabilities(str(path), False, issue=f"Could not inspect the engine: {exc}")
    if code not in (0, 1):
        return EngineCapabilities(str(path), False, issue=f"Engine --help failed with code {code}.")
    flags = frozenset(flag for flag in _HELP_FLAGS if flag in help_text)
    if "vid_gen" in help_text:
        flags = flags | {"vid_gen"}
    version = next((line.strip() for line in help_text.splitlines() if "version" in line.casefold()), "")
    gpu_devices: tuple[str, ...] = ()
    try:
        device_text, device_code = _run_engine(path, ["--list-devices"])
        if device_code == 0:
            names = []
            for line in device_text.splitlines():
                if "\t" not in line:
                    continue
                name = line.split("\t", 1)[0].strip()
                if name and name.upper() != "CPU":
                    names.append(name)
            gpu_devices = tuple(names)
    except (OSError, subprocess.SubprocessError):
        gpu_devices = ()
    result = EngineCapabilities(str(path), True, version=version, flags=flags, gpu_devices=gpu_devices)
    if len(_ENGINE_CACHE) > 8:
        _ENGINE_CACHE.clear()
    _ENGINE_CACHE[key] = result
    return result


def _requires_video(model: ModelDefinition) -> bool:
    return TASK_TEXT_TO_VIDEO in model.tasks or TASK_IMAGE_TO_VIDEO in model.tasks


def _status(status: Availability, message: str, *, detail: str = "", runnable: bool = False, slow: bool = False, missing: Iterable[str] = (), backend: str = "", model_id: str = "") -> Assessment:
    return Assessment(
        model_id=model_id,
        status=status,
        message=message,
        detail=detail,
        runnable=runnable,
        slow=slow,
        missing=tuple(missing),
        backend=backend,
    )


def _backend_state(mode: ExecutionMode, engine: EngineCapabilities, hardware: Hardware) -> tuple[str, bool]:
    """Return (backend, gpu_usable) for the requested mode."""
    if not engine.gpu_available:
        return "cpu", False
    if not hardware.has_gpu:
        return "cpu", False
    return "gpu", True


def assess(
    model: ModelDefinition,
    installed: InstalledModel | None,
    engine: EngineCapabilities,
    hardware: Hardware,
    mode: ExecutionMode | str = ExecutionMode.AUTO,
    *,
    base_installed: bool | None = None,
    runtime_ready: bool | None = None,
) -> Assessment:
    mode = ExecutionMode(str(mode))
    backend, gpu_usable = _backend_state(mode, engine, hardware)
    model_id = model.model_id

    if model.engine == PROFILE_COMFYUI:
        return _status(
            Availability.UNSUPPORTED_ENGINE,
            "Needs ComfyUI with about 21 GB VRAM",
            detail=model.note,
            backend=backend,
            model_id=model_id,
        )
    if model.engine == PROFILE_IDEOGRAM:
        if runtime_ready is False:
            return _status(
                Availability.NEEDS_DEPENDENCIES,
                "Ideogram runtime is not installed",
                detail="Install the isolated Ideogram runtime and accept its license, then rescan.",
                backend=backend,
                model_id=model_id,
            )
        if installed is None or not installed.installed:
            missing = installed.missing if installed else ("Ideogram package",)
            return _status(
                Availability.MISSING_COMPONENTS if installed and installed.present else Availability.NOT_INSTALLED,
                "Ideogram weights are not complete",
                detail="Missing: " + ", ".join(missing),
                missing=missing,
                backend=backend,
                model_id=model_id,
            )
        return _assess_hardware(model, backend, gpu_usable, hardware, mode, model_id=model_id)

    if not engine.available:
        return _status(
            Availability.NEEDS_DEPENDENCIES,
            "Engine executable is missing",
            detail=engine.issue or "Choose a working sd-cli.exe on the Models & Engine tab.",
            backend=backend,
            model_id=model_id,
        )
    if _requires_video(model) and not engine.supports("vid_gen"):
        return _status(
            Availability.INCOMPATIBLE,
            "This engine build has no video mode",
            detail="The selected sd-cli does not list vid_gen. Choose a build with video support.",
            backend=backend,
            model_id=model_id,
        )
    if TASK_UPSCALE in model.tasks and not engine.supports("--upscale-model"):
        return _status(
            Availability.INCOMPATIBLE,
            "This engine build has no upscale mode",
            detail="The selected sd-cli does not support --upscale-model.",
            backend=backend,
            model_id=model_id,
        )
    if model.base_model and base_installed is False:
        return _status(
            Availability.MISSING_BASE_MODEL,
            f"Requires base model {model.base_model}",
            detail=model.note,
            backend=backend,
            model_id=model_id,
        )
    if installed is None or not installed.present:
        if installed is not None and installed.partial:
            return _status(
                Availability.MISSING_COMPONENTS,
                "Incomplete or damaged component files",
                detail="Incomplete: " + ", ".join(installed.partial)
                + (". Resume the download or download a verified replacement." if not model.note else ". " + model.note),
                missing=installed.partial,
                backend=backend,
                model_id=model_id,
            )
        return _status(
            Availability.NOT_INSTALLED,
            "No component files found",
            detail=model.note,
            backend=backend,
            model_id=model_id,
        )
    if installed.status != STATUS_INSTALLED or installed.missing:
        missing = installed.missing or ("unknown component",)
        return _status(
            Availability.MISSING_COMPONENTS,
            f"{len(missing)} component group(s) missing",
            detail="Missing: " + ", ".join(missing),
            missing=missing,
            backend=backend,
            model_id=model_id,
        )

    verdict = _assess_hardware(model, backend, gpu_usable, hardware, mode, model_id=model_id)
    if not verdict.runnable:
        return verdict
    if not installed.indexed:
        return _status(
            Availability.NOT_INDEXED,
            "Files were found outside the model folder",
            detail=(
                "The files are usable through the local registry. Move them into the model folder, "
                "or change the model folder to the one that holds them."
            ),
            runnable=True,
            slow=verdict.slow,
            backend=verdict.backend,
            model_id=model_id,
        )
    return verdict


def _assess_hardware(
    model: ModelDefinition,
    backend: str,
    gpu_usable: bool,
    hardware: Hardware,
    mode: ExecutionMode,
    *,
    model_id: str,
) -> Assessment:
    model_id = model_id or model.model_id
    ram_ok = not model.min_ram_gb or hardware.ram_gb >= model.min_ram_gb - 1.0
    ram_text = f"{hardware.ram_gb:.1f} GB RAM" if hardware.ram_gb else "RAM unknown"
    vram_text = f"{hardware.vram_gb:.1f} GB VRAM" if hardware.vram_gb else "VRAM unknown"

    if mode == ExecutionMode.CPU or not gpu_usable:
        if not ram_ok:
            return _status(
                Availability.INCOMPATIBLE,
                f"Needs about {model.min_ram_gb:g} GB system RAM",
                detail=f"Detected {ram_text}. Close memory-heavy programs or use a computer with more RAM.",
                backend="cpu",
                model_id=model_id,
            )
        if mode == ExecutionMode.GPU:
            return _status(
                Availability.INCOMPATIBLE,
                "No usable GPU backend in this engine",
                detail=(
                    "The selected sd-cli lists only the CPU device. Choose the CPU or Auto execution mode, "
                    "or select a CUDA build of the engine."
                ),
                backend="cpu",
                model_id=model_id,
            )
        slow = model.slow_on_cpu or (model.profile == "video") or model.recommended_vram_gb >= 12
        if slow:
            return _status(
                Availability.READY_SLOW,
                "Runs on the CPU; expect a long wait",
                detail=f"CPU build, {hardware.cores or '?'} cores, {ram_text}. No GPU is used in this mode.",
                runnable=True,
                slow=True,
                backend="cpu",
                model_id=model_id,
            )
        return _status(
            Availability.READY_CPU_ONLY,
            "Runs on the CPU only",
            detail=f"CPU build, {hardware.cores or '?'} cores, {ram_text}.",
            runnable=True,
            backend="cpu",
            model_id=model_id,
        )

    # A GPU backend exists and the mode allows it.
    if hardware.vram_gb >= model.min_vram_gb or not model.min_vram_gb:
        return _status(
            Availability.READY,
            "Ready on the GPU",
            detail=f"{vram_text}, {ram_text}.",
            runnable=True,
            backend="gpu",
            model_id=model_id,
        )
    offload_ok = model.supports_offload and ram_ok and mode in (ExecutionMode.AUTO, ExecutionMode.HYBRID)
    if offload_ok:
        return _status(
            Availability.READY_SLOW,
            f"Runs with CPU offload ({hardware.vram_gb:.1f} GB VRAM)",
            detail=(
                f"{vram_text} is below the {model.min_vram_gb:g} GB estimate. "
                f"Weights move between RAM and VRAM, so generation is slower."
            ),
            runnable=True,
            slow=True,
            backend="hybrid",
            model_id=model_id,
        )
    return _status(
        Availability.INCOMPATIBLE,
        f"Needs about {model.min_vram_gb:g} GB VRAM",
        detail=(
            f"Detected {vram_text}. Use Auto or Hybrid mode, choose a lighter quantization, "
            "or use a stronger GPU."
        ),
        backend=backend,
        model_id=model_id,
    )


def engine_args_for_mode(mode: ExecutionMode | str, engine: EngineCapabilities, *, offload: bool = False) -> dict[str, object]:
    """Translate an execution mode into GenerationWorker options."""
    mode = ExecutionMode(str(mode))
    if mode == ExecutionMode.CPU:
        return {"compute_backend": "cpu", "offload": True}
    if mode == ExecutionMode.HYBRID:
        return {"compute_backend": "hybrid", "offload": True}
    if mode == ExecutionMode.GPU:
        return {"compute_backend": "gpu", "offload": False}
    return {"compute_backend": "auto", "offload": bool(offload)}
