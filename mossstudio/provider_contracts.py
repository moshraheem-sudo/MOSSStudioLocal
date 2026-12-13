from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any, Mapping, Protocol, Sequence


class ProviderStatus(StrEnum):
    OPERATIONAL = "operational"
    PLACEHOLDER = "placeholder"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class ProviderDescriptor:
    provider_id: str
    display_name: str
    protocol_version: str
    modalities: tuple[str, ...]
    tasks: tuple[str, ...]
    status: ProviderStatus
    description: str = ""


@dataclass(frozen=True)
class ProviderProbe:
    available: bool
    version: str | None = None
    backends: tuple[str, ...] = ()
    details: str = ""


@dataclass(frozen=True)
class ProviderValidation:
    accepted: bool
    warnings: tuple[str, ...] = ()
    blockers: tuple[str, ...] = ()


@dataclass(frozen=True)
class JobRequest:
    job_id: str
    provider_id: str
    model_id: str
    model_revision: str
    task: str
    modality: str
    input_asset_ids: tuple[str, ...]
    parameters: Mapping[str, Any]
    output_dir: Path
    safety_approved: bool
    network_policy: str = "local_only"


@dataclass(frozen=True)
class ProviderOutput:
    path: Path
    media_type: str
    sha256: str


@dataclass(frozen=True)
class ProviderResult:
    success: bool
    outputs: tuple[ProviderOutput, ...] = ()
    message: str = ""
    error_code: str | None = None


@dataclass(frozen=True)
class JobEvent:
    job_id: str
    state: str
    message: str
    progress: float | None = None
    created_at: float = field(default=0.0)


class RuntimeProvider(Protocol):
    descriptor: ProviderDescriptor

    def probe(self, *args: Any, **kwargs: Any) -> ProviderProbe: ...

    def validate(self, request: JobRequest, *args: Any, **kwargs: Any) -> ProviderValidation: ...

    def submit(self, request: JobRequest, *args: Any, **kwargs: Any) -> Any: ...

    def events(self, job_id: str) -> Sequence[JobEvent]: ...

    def cancel(self, job_id: str) -> bool: ...

    def collect(self, job_id: str, *args: Any, **kwargs: Any) -> ProviderResult: ...

    def shutdown(self) -> None: ...

    def recover(self) -> Sequence[str]: ...
