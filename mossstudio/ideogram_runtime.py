from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Mapping

from PySide6.QtCore import QThread, Signal

from mossstudio.model_manager import require_d_drive
from mossstudio.provider_contracts import ProviderProbe


IDEOGRAM_SOURCE_REPOSITORY = "https://github.com/ideogram-oss/ideogram4.6.git"
IDEOGRAM_SOURCE_REVISION = "8d4685de27e2ba222dee8c757842c923f4cbb67d"
_PROBE_SCRIPT = (
    "import json, torch; "
    "from ideogram4 import (PRESETS_4_6, Ideogram4_6Pipeline, Ideogram4_6PipelineConfig, "
    "Qwen3VlLoraMagicPrompt, aspect_ratio_from_size, check_sizes, moderate_image, "
    "moderate_prompt, resolve_lora_dir); "
    "cuda=torch.cuda.is_available(); "
    "hip=getattr(torch.version, 'hip', None); "
    "mps=bool(getattr(getattr(torch.backends, 'mps', None), 'is_available', lambda: False)()); "
    "print(json.dumps({'torch':torch.__version__, 'cuda':cuda, 'hip':bool(hip), 'mps':mps}))"
)


class IdeogramRuntimeError(ValueError):
    pass


class IdeogramRuntimeProbeWorker(QThread):
    completed = Signal(object)

    def __init__(self, manager: "IdeogramRuntimeManager") -> None:
        super().__init__()
        self.manager = manager

    def run(self) -> None:
        try:
            result = self.manager.probe()
        except (IdeogramRuntimeError, OSError) as exc:
            result = ProviderProbe(False, details=str(exc))
        self.completed.emit(result)


@dataclass(frozen=True)
class IdeogramRuntimeRecord:
    runtime_id: str
    python_executable: str
    source_root: str
    source_revision: str
    fingerprint: str


class IdeogramRuntimeManager:
    """Tracks verified Ideogram source and an isolated Python runtime under D:."""

    def __init__(self, runtime_root: Path) -> None:
        self.runtime_root = require_d_drive(runtime_root)
        self.state_path = self.runtime_root / "runtime_state.json"
        self.cache_root = require_d_drive(self.runtime_root / "cache")
        for path in (self.runtime_root, self.cache_root):
            path.mkdir(parents=True, exist_ok=True)

    def register(
        self,
        runtime_id: str,
        python_executable: Path,
        source_root: Path,
    ) -> IdeogramRuntimeRecord:
        if not runtime_id or any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for char in runtime_id):
            raise IdeogramRuntimeError("Runtime ID must contain only letters, numbers, hyphens or underscores.")
        python = self._runtime_path(python_executable)
        source = self._runtime_path(source_root)
        if not python.is_file():
            raise IdeogramRuntimeError(f"Isolated Python executable is missing: {python}")
        if not (source / "run_inference.py").is_file() or not (source / "src" / "ideogram4").is_dir():
            raise IdeogramRuntimeError("Choose the official Ideogram source tree with run_inference.py and src/ideogram4.")
        self._verify_source_checkout(source)
        fingerprint = self._fingerprint(python, source)
        record = IdeogramRuntimeRecord(
            runtime_id=runtime_id,
            python_executable=str(python),
            source_root=str(source),
            source_revision=IDEOGRAM_SOURCE_REVISION,
            fingerprint=fingerprint,
        )
        state = self._read_state()
        runtimes = dict(state.get("runtimes", {}))
        runtimes[runtime_id] = asdict(record)
        state["runtimes"] = runtimes
        self._write_state(state)
        return record

    def activate(self, runtime_id: str) -> IdeogramRuntimeRecord:
        state = self._read_state()
        raw = state.get("runtimes", {}).get(runtime_id)
        if not isinstance(raw, dict):
            raise IdeogramRuntimeError(f"Ideogram runtime is not registered: {runtime_id}")
        record = IdeogramRuntimeRecord(**raw)
        self._verify_record(record)
        previous = state.get("active_runtime")
        history = list(state.get("previous_runtimes", []))
        if previous and previous != runtime_id:
            history.append(previous)
        state["active_runtime"] = runtime_id
        state["previous_runtimes"] = history[-16:]
        self._write_state(state)
        return record

    def active(self) -> IdeogramRuntimeRecord | None:
        state = self._read_state()
        runtime_id = state.get("active_runtime")
        raw = state.get("runtimes", {}).get(runtime_id) if runtime_id else None
        if not isinstance(raw, dict):
            return None
        record = IdeogramRuntimeRecord(**raw)
        self._verify_record(record)
        return record

    def rollback(self) -> IdeogramRuntimeRecord:
        state = self._read_state()
        history = list(state.get("previous_runtimes", []))
        runtimes: Mapping[str, dict[str, str]] = state.get("runtimes", {})
        while history:
            candidate = history.pop()
            raw = runtimes.get(candidate)
            if not isinstance(raw, dict):
                continue
            record = IdeogramRuntimeRecord(**raw)
            try:
                self._verify_record(record)
            except IdeogramRuntimeError:
                continue
            state["active_runtime"] = candidate
            state["previous_runtimes"] = history
            self._write_state(state)
            return record
        raise IdeogramRuntimeError("No verified previous Ideogram runtime is available for rollback.")

    def probe(self, *, timeout: float = 30) -> ProviderProbe:
        record = self.active()
        if record is None:
            return ProviderProbe(False, details="No verified Ideogram runtime is active.")
        python = Path(record.python_executable)
        source = Path(record.source_root)
        env = self.child_environment(source)
        try:
            result = subprocess.run(
                [str(python), "-c", _PROBE_SCRIPT],
                cwd=str(source),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return ProviderProbe(False, details=f"Could not probe the isolated Ideogram runtime: {exc}")
        if result.returncode:
            detail=(result.stderr or result.stdout).strip().splitlines()
            return ProviderProbe(
                False,
                details=("Ideogram runtime dependencies or imports failed: " + detail[-1][:300]) if detail else "Ideogram runtime probe failed.",
            )
        try:
            info = json.loads(result.stdout.strip().splitlines()[-1])
        except (IndexError, ValueError) as exc:
            raise IdeogramRuntimeError("The Ideogram runtime returned malformed capability data.") from exc
        backends = ["cpu"]
        if info.get("cuda"):
            backends.append("rocm" if info.get("hip") else "cuda")
        if info.get("mps"):
            backends.append("mps")
        return ProviderProbe(
            True,
            version=f"Ideogram source {record.source_revision}; PyTorch {info.get('torch', 'unknown')}",
            backends=tuple(backends),
            details="Isolated runtime imports succeeded; no model was loaded or executed.",
        )

    def child_environment(self, source_root: Path) -> dict[str, str]:
        source = self._runtime_path(source_root)
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        for name in tuple(env):
            normalized = name.upper()
            if any(marker in normalized for marker in ("TOKEN", "API_KEY", "SECRET", "PASSWORD", "ACCESS_KEY")):
                env.pop(name, None)
        for name in (
            "HF_TOKEN",
            "HUGGINGFACE_HUB_TOKEN",
            "HUGGINGFACE_TOKEN",
            "OPENAI_API_KEY",
            "ANTHROPIC_API_KEY",
            "GOOGLE_API_KEY",
            "AWS_ACCESS_KEY_ID",
            "AWS_SECRET_ACCESS_KEY",
            "AZURE_OPENAI_API_KEY",
            "GITHUB_TOKEN",
            "TELEGRAM_BOT_TOKEN",
            "MAGIC_PROMPT_API_KEY",
            "MAGIC_PROMPT_URL_KEY",
            "HIVE_TEXT_MODERATION_KEY",
            "HIVE_VISUAL_MODERATION_KEY",
            "PIP_INDEX_URL",
            "PIP_EXTRA_INDEX_URL",
            "UV_INDEX_URL",
        ):
            env.pop(name, None)
        env["PYTHONNOUSERSITE"] = "1"
        env["PYTHONPATH"] = str(source / "src")
        env["HF_HOME"] = str(self.cache_root / "huggingface")
        env["HUGGINGFACE_HUB_CACHE"] = str(self.cache_root / "huggingface" / "hub")
        env["TORCH_HOME"] = str(self.cache_root / "torch")
        env["TRANSFORMERS_CACHE"] = str(self.cache_root / "transformers")
        env["XDG_CACHE_HOME"] = str(self.cache_root / "xdg")
        env["MPLCONFIGDIR"] = str(self.cache_root / "matplotlib")
        env["TORCHINDUCTOR_CACHE_DIR"] = str(self.cache_root / "torchinductor")
        env["TRITON_CACHE_DIR"] = str(self.cache_root / "triton")
        env["PIP_CACHE_DIR"] = str(self.cache_root / "pip")
        env["CUDA_CACHE_PATH"] = str(self.cache_root / "cuda")
        env["TEMP"] = str(self.cache_root / "tmp")
        env["TMP"] = str(self.cache_root / "tmp")
        env["HOME"] = str(self.cache_root / "home")
        env["USERPROFILE"] = str(self.cache_root / "home")
        env["LOCALAPPDATA"] = str(self.cache_root / "local")
        env["APPDATA"] = str(self.cache_root / "roaming")
        for variable in (
            "HF_HOME",
            "HUGGINGFACE_HUB_CACHE",
            "TORCH_HOME",
            "TRANSFORMERS_CACHE",
            "XDG_CACHE_HOME",
            "MPLCONFIGDIR",
            "TORCHINDUCTOR_CACHE_DIR",
            "TRITON_CACHE_DIR",
            "PIP_CACHE_DIR",
            "CUDA_CACHE_PATH",
            "TEMP",
            "TMP",
            "HOME",
            "LOCALAPPDATA",
            "APPDATA",
        ):
            cache_path=require_d_drive(Path(env[variable]))
            cache_path.mkdir(parents=True, exist_ok=True)
        return env

    def _verify_source_checkout(self, source: Path) -> None:
        try:
            revision = subprocess.run(
                ["git", "-C", str(source), "rev-parse", "HEAD"],
                check=True,
                capture_output=True,
                text=True,
                timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).stdout.strip()
            origin = subprocess.run(
                ["git", "-C", str(source), "remote", "get-url", "origin"],
                check=True,
                capture_output=True,
                text=True,
                timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).stdout.strip().removesuffix("/")
        except (OSError, subprocess.SubprocessError) as exc:
            raise IdeogramRuntimeError(f"Could not verify the official Ideogram source checkout: {exc}") from exc
        if revision != IDEOGRAM_SOURCE_REVISION:
            raise IdeogramRuntimeError("Ideogram source does not match the reviewed official commit.")
        allowed_origins = {IDEOGRAM_SOURCE_REPOSITORY, "https://github.com/ideogram-oss/ideogram4.6"}
        if origin not in allowed_origins:
            raise IdeogramRuntimeError("Ideogram source origin is not the official repository.")
        try:
            dirty = subprocess.run(
                ["git", "-C", str(source), "status", "--porcelain"],
                check=True,
                capture_output=True,
                text=True,
                timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).stdout.strip()
        except (OSError, subprocess.SubprocessError) as exc:
            raise IdeogramRuntimeError(f"Could not check the Ideogram source tree: {exc}") from exc
        if dirty:
            raise IdeogramRuntimeError("Ideogram source has local changes; only a clean reviewed checkout can be activated.")

    def _verify_record(self, record: IdeogramRuntimeRecord) -> None:
        if record.source_revision != IDEOGRAM_SOURCE_REVISION:
            raise IdeogramRuntimeError("Registered runtime source revision is not the reviewed official commit.")
        python = self._runtime_path(Path(record.python_executable))
        source = self._runtime_path(Path(record.source_root))
        if not python.is_file():
            raise IdeogramRuntimeError("Registered Ideogram Python executable is missing.")
        self._verify_source_checkout(source)
        if self._fingerprint(python, source) != record.fingerprint:
            raise IdeogramRuntimeError("Registered Ideogram runtime changed; active selection was not trusted.")

    def _runtime_path(self, path: Path) -> Path:
        resolved = require_d_drive(path)
        try:
            resolved.relative_to(self.runtime_root)
        except ValueError as exc:
            raise IdeogramRuntimeError(
                "Ideogram source and interpreter must remain inside the isolated D: runtime root."
            ) from exc
        return resolved

    @staticmethod
    def _fingerprint(python: Path, source: Path) -> str:
        digest = hashlib.sha256()
        for path in (python, source / "pyproject.toml", source / "run_inference.py"):
            if not path.is_file():
                raise IdeogramRuntimeError(f"Required runtime file is missing: {path.name}")
            with path.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(block)
        return digest.hexdigest()

    def _read_state(self) -> dict[str, object]:
        if not self.state_path.exists():
            return {"runtimes": {}, "active_runtime": None, "previous_runtimes": []}
        try:
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise IdeogramRuntimeError(f"Could not read Ideogram runtime state: {exc}") from exc
        if not isinstance(state, dict) or not isinstance(state.get("runtimes", {}), dict):
            raise IdeogramRuntimeError("Ideogram runtime state has an invalid structure.")
        return state

    def _write_state(self, state: dict[str, object]) -> None:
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
