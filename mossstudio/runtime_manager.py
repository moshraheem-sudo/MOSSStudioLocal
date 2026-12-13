from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Mapping

import psutil

from mossstudio.model_manager import require_d_drive


class RuntimeManagerError(ValueError):
    pass


@dataclass(frozen=True)
class RuntimeRecord:
    runtime_id: str
    provider_id: str
    executable: str
    version: str
    fingerprint: str


@dataclass(frozen=True)
class ResourceRequirements:
    minimum_free_disk_bytes: int = 0
    minimum_available_ram_bytes: int = 0
    minimum_vram_bytes: int = 0


@dataclass(frozen=True)
class ResourceAssessment:
    allowed: bool
    available_ram_bytes: int | None
    free_disk_bytes: int
    warnings: tuple[str, ...] = ()
    blockers: tuple[str, ...] = ()


def file_fingerprint(path: Path) -> str:
    resolved = require_d_drive(path)
    if not resolved.is_file():
        raise RuntimeManagerError(f"Runtime executable does not exist: {resolved}")
    digest = hashlib.sha256()
    with resolved.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class RuntimeManager:
    def __init__(self, data_root: Path) -> None:
        self.data_root = require_d_drive(data_root)
        self.state_path = self.data_root / "runtime_state.json"
        self.data_root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def fingerprint(executable: Path) -> str:
        return file_fingerprint(executable)

    def assess_resources(
        self,
        target: Path,
        requirements: ResourceRequirements = ResourceRequirements(),
        *,
        available_ram_bytes: int | None = None,
        available_vram_bytes: int | None = None,
    ) -> ResourceAssessment:
        destination = require_d_drive(target)
        destination.mkdir(parents=True, exist_ok=True)
        free_disk = shutil.disk_usage(destination).free
        if available_ram_bytes is None:
            try:
                available_ram_bytes = psutil.virtual_memory().available
            except (OSError, RuntimeError):
                available_ram_bytes = None

        blockers: list[str] = []
        warnings: list[str] = []
        if requirements.minimum_free_disk_bytes < 0:
            raise RuntimeManagerError("Minimum free disk requirement cannot be negative.")
        if free_disk < requirements.minimum_free_disk_bytes:
            blockers.append(
                f"Insufficient free space on D: ({free_disk} bytes available; "
                f"{requirements.minimum_free_disk_bytes} bytes required)."
            )
        if requirements.minimum_available_ram_bytes:
            if available_ram_bytes is None:
                warnings.append("Available system RAM could not be measured.")
            elif available_ram_bytes < requirements.minimum_available_ram_bytes:
                blockers.append(
                    f"Insufficient available RAM ({available_ram_bytes} bytes available; "
                    f"{requirements.minimum_available_ram_bytes} bytes required)."
                )
        if requirements.minimum_vram_bytes:
            if available_vram_bytes is None:
                warnings.append("Available VRAM is unknown; provider compatibility remains unverified.")
            elif available_vram_bytes < requirements.minimum_vram_bytes:
                blockers.append(
                    f"Insufficient available VRAM ({available_vram_bytes} bytes available; "
                    f"{requirements.minimum_vram_bytes} bytes required)."
                )
        return ResourceAssessment(not blockers, available_ram_bytes, free_disk, tuple(warnings), tuple(blockers))

    def register(
        self,
        runtime_id: str,
        provider_id: str,
        executable: Path,
        version: str,
    ) -> RuntimeRecord:
        if not runtime_id.strip() or not provider_id.strip() or not version.strip():
            raise RuntimeManagerError("Runtime ID, provider ID and version are required.")
        resolved = require_d_drive(executable)
        record = RuntimeRecord(
            runtime_id=runtime_id,
            provider_id=provider_id,
            executable=str(resolved),
            version=version,
            fingerprint=file_fingerprint(resolved),
        )
        state = self._read_state()
        runtimes = dict(state.get("runtimes", {}))
        runtimes[runtime_id] = asdict(record)
        state["runtimes"] = runtimes
        self._write_state(state)
        return record

    def activate(self, runtime_id: str) -> RuntimeRecord:
        state = self._read_state()
        runtimes = state.get("runtimes", {})
        raw = runtimes.get(runtime_id)
        if not isinstance(raw, dict):
            raise RuntimeManagerError(f"Runtime is not registered: {runtime_id}")
        record = RuntimeRecord(**raw)
        executable = require_d_drive(Path(record.executable))
        if not executable.is_file() or file_fingerprint(executable) != record.fingerprint:
            raise RuntimeManagerError("The registered runtime changed or is missing; active selection was not changed.")
        previous = state.get("active_runtime")
        history = list(state.get("previous_runtimes", []))
        if previous and previous != runtime_id:
            history.append(previous)
        state["active_runtime"] = runtime_id
        state["previous_runtimes"] = history[-16:]
        self._write_state(state)
        return record

    def rollback(self) -> RuntimeRecord:
        state = self._read_state()
        history = list(state.get("previous_runtimes", []))
        runtimes: Mapping[str, dict[str, str]] = state.get("runtimes", {})
        while history:
            candidate = history.pop()
            raw = runtimes.get(candidate)
            if not isinstance(raw, dict):
                continue
            record = RuntimeRecord(**raw)
            executable = require_d_drive(Path(record.executable))
            if executable.is_file() and file_fingerprint(executable) == record.fingerprint:
                state["active_runtime"] = candidate
                state["previous_runtimes"] = history
                self._write_state(state)
                return record
        raise RuntimeManagerError("No verified previous runtime is available for rollback.")

    def _read_state(self) -> dict[str, object]:
        if not self.state_path.exists():
            return {"runtimes": {}, "active_runtime": None, "previous_runtimes": []}
        try:
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise RuntimeManagerError(f"Could not read runtime state: {exc}") from exc
        if not isinstance(state, dict) or not isinstance(state.get("runtimes", {}), dict):
            raise RuntimeManagerError("Runtime state has an invalid structure.")
        return state

    def _write_state(self, state: dict[str, object]) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=self.state_path.name + ".", suffix=".tmp", dir=self.state_path.parent
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                json.dump(state, stream, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            Path(temporary_name).replace(self.state_path)
        except OSError:
            Path(temporary_name).unlink(missing_ok=True)
            raise
