from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Callable, Protocol
from urllib.parse import parse_qsl, quote, urlsplit, urlunsplit


class ModelStatus(StrEnum):
    NOT_DOWNLOADED = "Not Downloaded"
    DOWNLOADED = "Downloaded"
    RUNTIME_REQUIRED = "Runtime Required"
    HARDWARE_LIMITED = "Hardware Limited"
    UNSUPPORTED = "Unsupported"
    UNTESTED = "Untested"
    READY = "Ready"


@dataclass(frozen=True)
class ModelVariantRegistration:
    variant_id: str
    label: str
    repository: str
    weight_format: str
    package_size: str
    requires_auth: bool
    requires_license: bool
    runtime_id: str | None
    hardware_note: str
    revision: str = "main"
    license_id: str = "ideogram-4-6-non-commercial"
    license_url: str = "https://ideogram.ai/legal/ideogram-4-6-non-commercial-model-agreement/"


IDEOGRAM_46_VARIANTS = (
    ModelVariantRegistration(
        "ideogram_46_bf16",
        "Ideogram 4.6 Dev BF16",
        "ideogram-ai/Ideogram-4.6-dev",
        "BF16",
        "38 GB",
        True,
        True,
        None,
        "Official page: 38 GB BF16 weights; CPU, NVIDIA, AMD and Apple paths are advertised, but local execution is untested.",
        "3293483fef40536b15b2edbb9696ecb870432493",
    ),
    ModelVariantRegistration(
        "ideogram_46_fp8",
        "Ideogram 4.6 Dev FP8",
        "ideogram-ai/Ideogram-4.6-dev-fp8",
        "FP8",
        "21 GB",
        True,
        True,
        None,
        "Official page: 21 GB FP8 weights; 24 GB GPU fit is an upstream claim, not a local compatibility result.",
        "ba43c51b4e8d93cf5f191205be0aa7b4a4dd4e72",
    ),
    ModelVariantRegistration(
        "ideogram_46_nf4",
        "Ideogram 4.6 Dev NF4",
        "ideogram-ai/Ideogram-4.6-dev-nf4",
        "NF4",
        "14 GB",
        True,
        True,
        None,
        "Official page: 14 GB NF4 weights; CUDA or ROCm is required. The Quadro K3100M is not validated.",
        "9de727a4a8b9a99fc1af7cabea5eeef5e132f1bf",
    ),
)


class ModelManagerError(ValueError):
    pass


class DownloadAuthorizationError(ModelManagerError):
    pass


class InsufficientDiskSpaceError(ModelManagerError):
    pass


class LocalImportCancelledError(ModelManagerError):
    pass


SUPPORTED_MODEL_SUFFIXES = frozenset(
    {
        ".bin",
        ".ckpt",
        ".gguf",
        ".json",
        ".jinja",
        ".merges",
        ".model",
        ".onnx",
        ".pt",
        ".pth",
        ".safetensors",
        ".tiktoken",
        ".txt",
        ".vocab",
        ".yaml",
        ".yml",
    }
)

DOWNLOAD_SPACE_RESERVE_BYTES = 256 * 1024 * 1024


class DiskUsage(Protocol):
    free: int


def validate_huggingface_repo_id(repo_id: str) -> str:
    if not isinstance(repo_id,str):
        raise ModelManagerError("Hugging Face repository ID must be text.")
    value = repo_id.strip()
    parts = value.split("/")
    if len(parts) != 2 or any(
        not part
        or part in {".", ".."}
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", part)
        for part in parts
    ):
        raise ModelManagerError("Use a Hugging Face model repository ID in owner/repository form.")
    return value


def validate_huggingface_revision(revision: str) -> str:
    if not isinstance(revision,str):
        raise ModelManagerError("Hugging Face revision must be text.")
    value = revision.strip()
    parts = value.split("/")
    if not value or any(
        not part
        or part in {".", ".."}
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", part)
        for part in parts
    ):
        raise ModelManagerError("The Hugging Face revision contains an invalid path component.")
    return value


def validate_model_folder(folder: str) -> Path:
    if not isinstance(folder,str):
        raise ModelManagerError("Model folder must be text.")
    value = folder.strip().replace("\\", "/")
    path = PurePosixPath(value)
    if not value or path.is_absolute() or any(part in {"", ".", ".."} for part in value.split("/")):
        raise ModelManagerError("Model folder must be a safe relative path.")
    return Path(*path.parts)


def validate_huggingface_file_path(file_path: str) -> str:
    if not isinstance(file_path,str):
        raise ModelManagerError("Hugging Face file path must be text.")
    value = file_path.strip().replace("\\", "/")
    path = PurePosixPath(value)
    if (
        not value
        or path.is_absolute()
        or any(part in {"", ".", ".."} for part in value.split("/"))
        or path.suffix.casefold() not in SUPPORTED_MODEL_SUFFIXES
    ):
        raise ModelManagerError(
            "Repository files must use a supported model/configuration format and a safe relative path."
        )
    return path.as_posix()


def validate_huggingface_file_manifest(repo_id: str, revision: str, file_paths: list[str]) -> tuple[str, ...]:
    validate_huggingface_repo_id(repo_id)
    validate_huggingface_revision(revision)
    if not isinstance(file_paths,list) or any(not isinstance(path,str) for path in file_paths):
        raise ModelManagerError("The Hugging Face file manifest must be a list of file paths.")
    files = tuple(validate_huggingface_file_path(path) for path in file_paths if path.strip())
    if not files:
        raise ModelManagerError("Add at least one supported file from the Hugging Face repository.")
    if len(set(files)) != len(files):
        raise ModelManagerError("The Hugging Face file list contains duplicate paths.")
    return files


def huggingface_file_url(repo_id: str, revision: str, file_path: str) -> str:
    repo = validate_huggingface_repo_id(repo_id)
    rev = validate_huggingface_revision(revision)
    remote_path = validate_huggingface_file_path(file_path)
    encoded_revision = "/".join(quote(part, safe="") for part in rev.split("/"))
    encoded_path = "/".join(quote(part, safe="") for part in remote_path.split("/"))
    return f"https://huggingface.co/{repo}/resolve/{encoded_revision}/{encoded_path}?download=true"


def validate_direct_download_url(url: str) -> str:
    if not isinstance(url,str):
        raise ModelManagerError("Direct download URL must be text.")
    value = url.strip()
    parsed = urlsplit(value)
    if (
        parsed.scheme.casefold() != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.fragment
    ):
        raise ModelManagerError("Direct model downloads require an HTTPS URL without embedded credentials or fragments.")
    sensitive_query_names = {
        "access_token",
        "api_key",
        "auth",
        "authorization",
        "auth_token",
        "key",
        "session_token",
        "sig",
        "signature",
        "token",
        "x-amz-credential",
        "x-amz-security-token",
        "x-amz-signature",
        "x-goog-credential",
        "x-goog-signature",
    }
    if any(name.casefold() in sensitive_query_names for name, _value in parse_qsl(parsed.query, keep_blank_values=True)):
        raise ModelManagerError("Credential-bearing URLs are not stored. Use the protected Hugging Face token flow instead.")
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, parsed.query, ""))


def huggingface_repo_folder(repo_id: str, revision: str) -> Path:
    repo = validate_huggingface_repo_id(repo_id)
    rev = validate_huggingface_revision(revision)
    digest = hashlib.sha256(f"{repo}@{rev}".encode("utf-8")).hexdigest()[:10]
    owner, name = repo.split("/")
    safe_revision = "_".join(rev.split("/"))
    return Path("huggingface") / f"{owner}_{name}_{digest}" / safe_revision


def require_d_drive(path: Path) -> Path:
    resolved = Path(path).expanduser().resolve()
    if resolved.drive.upper() != "D:":
        raise ModelManagerError(f"Model files and download partials must stay on D:; got {resolved}")
    return resolved


def check_download_space(
    target: Path,
    expected_size: int | None,
    partial_size: int = 0,
    reserve_bytes: int = DOWNLOAD_SPACE_RESERVE_BYTES,
    disk_usage: Callable[[Path], DiskUsage] = shutil.disk_usage,
) -> int:
    destination = require_d_drive(Path(target).parent)
    destination.mkdir(parents=True, exist_ok=True)
    if expected_size is not None and expected_size < 0:
        raise ModelManagerError("Expected download size cannot be negative.")
    if partial_size < 0 or reserve_bytes < 0:
        raise ModelManagerError("Partial and reserve sizes cannot be negative.")
    remaining = max(expected_size - partial_size, 0) if expected_size is not None else 0
    required = remaining + reserve_bytes
    free = disk_usage(destination).free
    if free < required:
        raise InsufficientDiskSpaceError(
            f"Not enough free space on D: ({free} bytes free; {required} bytes required, including reserve)."
        )
    return free


def import_local_model(
    source: Path,
    model_root: Path,
    import_id: str,
    progress: Callable[[int, int], bool | None] | None = None,
) -> Path:
    source_path = Path(source).expanduser().resolve()
    if not source_path.is_file():
        raise ModelManagerError("Choose an existing local model file.")
    if source_path.suffix.casefold() not in SUPPORTED_MODEL_SUFFIXES:
        raise ModelManagerError("The selected file type is not supported by the model manager.")
    source_size = source_path.stat().st_size
    if source_size == 0:
        raise ModelManagerError("The selected model file is empty.")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", import_id):
        raise ModelManagerError("The local import identifier is invalid.")

    root = require_d_drive(model_root)
    target = root / "custom" / "imports" / import_id / source_path.name
    if source_path == target.resolve():
        return target

    check_download_space(target, source_size, reserve_bytes=0)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".importing")
    if target.exists() or temporary.exists():
        raise ModelManagerError("The D: import destination already exists; choose the file again to create a new entry.")

    try:
        with source_path.open("rb") as source_stream, temporary.open("xb") as target_stream:
            copied = 0
            total = source_size
            while chunk := source_stream.read(4 * 1024 * 1024):
                if progress and progress(copied, total):
                    raise LocalImportCancelledError("Local model import cancelled; the original file was not changed.")
                target_stream.write(chunk)
                copied += len(chunk)
                if progress:
                    progress(copied, total)
            target_stream.flush()
            os.fsync(target_stream.fileno())
        shutil.copystat(source_path, temporary)
        temporary.rename(target)
    finally:
        if temporary.exists():
            temporary.unlink()
    return target


def validate_download_authorization(
    *,
    requires_auth: bool,
    has_token: bool,
    requires_license: bool,
    license_accepted: bool,
) -> None:
    if requires_license and not license_accepted:
        raise DownloadAuthorizationError("Accept the repository's license terms on Hugging Face before downloading.")
    if requires_auth and not has_token:
        raise DownloadAuthorizationError("A saved Hugging Face read token is required for this repository.")


def assess_hardware_compatibility(
    *,
    minimum_vram_gb: float | None,
    minimum_ram_gb: float | None,
    detected_vram_gb: float | None,
    detected_ram_gb: float | None,
) -> tuple[bool, tuple[str, ...]]:
    warnings = []
    if minimum_vram_gb and detected_vram_gb is not None and detected_vram_gb < minimum_vram_gb:
        warnings.append(f"VRAM {detected_vram_gb:g} GB detected; estimate is {minimum_vram_gb:g} GB.")
    if minimum_ram_gb and detected_ram_gb is not None and detected_ram_gb < minimum_ram_gb:
        warnings.append(f"RAM {detected_ram_gb:g} GB detected; estimate is {minimum_ram_gb:g} GB.")
    return bool(warnings), tuple(warnings)


def model_statuses(
    *,
    downloaded: bool,
    runtime_available: bool,
    hardware_limited: bool,
    unsupported: bool,
    integrity_verified: bool,
    execution_verified: bool,
) -> tuple[ModelStatus, ...]:
    states = [ModelStatus.DOWNLOADED if downloaded else ModelStatus.NOT_DOWNLOADED]
    if hardware_limited:
        states.append(ModelStatus.HARDWARE_LIMITED)
    if unsupported:
        states.append(ModelStatus.UNSUPPORTED)
    elif not runtime_available:
        states.append(ModelStatus.RUNTIME_REQUIRED)
    elif downloaded:
        if execution_verified and integrity_verified and not hardware_limited:
            states.append(ModelStatus.READY)
        else:
            states.append(ModelStatus.UNTESTED)
    return tuple(states)


@dataclass(frozen=True)
class ExecutionValidation:
    variant_id: str
    asset_fingerprint: str
    provider_id: str
    runtime_fingerprint: str
    hardware_fingerprint: str
    test_kind: str
    passed: bool
    output_sha256: str

    def verifies(
        self,
        *,
        variant_id: str,
        asset_fingerprint: str,
        provider_id: str,
        runtime_fingerprint: str,
        hardware_fingerprint: str,
    ) -> bool:
        return (
            self.passed
            and self.test_kind in {"smoke_generation", "smoke_edit"}
            and bool(re.fullmatch(r"[0-9a-fA-F]{64}", self.output_sha256))
            and self.variant_id == variant_id
            and self.asset_fingerprint == asset_fingerprint
            and self.provider_id == provider_id
            and self.runtime_fingerprint == runtime_fingerprint
            and self.hardware_fingerprint == hardware_fingerprint
        )


class ExecutionValidationRegistry:
    def __init__(self, path: Path):
        self.path = require_d_drive(path)

    def records(self) -> tuple[ExecutionValidation, ...]:
        if not self.path.exists():
            return ()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, list):
                raise ValueError("the registry root must be a list")
            if any(not isinstance(row, dict) for row in raw):
                raise ValueError("every registry entry must be an object")
            return tuple(ExecutionValidation(**row) for row in raw)
        except (OSError, TypeError, ValueError) as exc:
            raise ModelManagerError(f"Could not read the model execution-validation registry: {exc}") from exc

    def record(self, evidence: ExecutionValidation) -> None:
        current = [asdict(item) for item in self.records()]
        identity = (
            evidence.variant_id,
            evidence.asset_fingerprint,
            evidence.provider_id,
            evidence.runtime_fingerprint,
            evidence.hardware_fingerprint,
            evidence.test_kind,
        )
        current = [
            item
            for item in current
            if (
                item["variant_id"],
                item["asset_fingerprint"],
                item["provider_id"],
                item["runtime_fingerprint"],
                item["hardware_fingerprint"],
                item["test_kind"],
            )
            != identity
        ]
        current.append(asdict(evidence))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(json.dumps(current, indent=2), encoding="utf-8")
        temporary.replace(self.path)

    def has_verified_execution(
        self,
        *,
        variant_id: str,
        asset_fingerprint: str,
        provider_id: str,
        runtime_fingerprint: str,
        hardware_fingerprint: str,
    ) -> bool:
        expected = {
            "variant_id": variant_id,
            "asset_fingerprint": asset_fingerprint,
            "provider_id": provider_id,
            "runtime_fingerprint": runtime_fingerprint,
            "hardware_fingerprint": hardware_fingerprint,
        }
        return any(record.verifies(**expected) for record in self.records())
