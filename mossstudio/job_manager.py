from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
import time
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Callable

from mossstudio.model_manager import require_d_drive
from mossstudio.provider_contracts import JobRequest, ProviderOutput, ProviderResult


class JobManagerError(ValueError):
    pass


class JobState(StrEnum):
    QUEUED = "queued"
    PREFLIGHT = "preflight"
    STARTING = "starting"
    LOADING = "loading"
    RUNNING = "running"
    COLLECTING = "collecting"
    CANCELLING = "cancelling"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    RECOVERABLE = "recoverable"


_ACTIVE_STATES = {
    JobState.QUEUED.value,
    JobState.PREFLIGHT.value,
    JobState.STARTING.value,
    JobState.LOADING.value,
    JobState.RUNNING.value,
    JobState.COLLECTING.value,
    JobState.CANCELLING.value,
}

_ALLOWED_TRANSITIONS = {
    JobState.QUEUED.value: {JobState.PREFLIGHT.value, JobState.CANCELLED.value, JobState.FAILED.value},
    JobState.PREFLIGHT.value: {JobState.STARTING.value, JobState.CANCELLED.value, JobState.FAILED.value},
    JobState.STARTING.value: {JobState.LOADING.value, JobState.RUNNING.value, JobState.CANCELLING.value, JobState.FAILED.value},
    JobState.LOADING.value: {JobState.RUNNING.value, JobState.CANCELLING.value, JobState.FAILED.value},
    JobState.RUNNING.value: {JobState.COLLECTING.value, JobState.CANCELLING.value, JobState.FAILED.value},
    JobState.COLLECTING.value: {JobState.COMPLETED.value, JobState.CANCELLING.value, JobState.FAILED.value},
    JobState.CANCELLING.value: {JobState.CANCELLED.value, JobState.FAILED.value},
    JobState.RECOVERABLE.value: {JobState.QUEUED.value, JobState.CANCELLED.value},
}


@dataclass
class JobRecord:
    job_id: str
    provider_id: str
    model_id: str
    model_revision: str
    task: str
    modality: str
    output_dir: str
    state: str
    created_at: float
    updated_at: float
    message: str = ""
    outputs: list[dict[str, str]] = field(default_factory=list)
    events: list[dict[str, object]] = field(default_factory=list)


def image_media_type(path: Path) -> str | None:
    try:
        with path.open("rb") as stream:
            header = stream.read(16)
    except OSError:
        return None
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if header.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if header.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "image/webp"
    return None


def video_media_type(path: Path) -> str | None:
    try:
        with path.open("rb") as stream:
            header = stream.read(32)
    except OSError:
        return None
    if header[4:8] == b"ftyp":
        return "video/mp4"
    if header.startswith(b"\x1a\x45\xdf\xa3"):
        return "video/webm"
    if header.startswith(b"RIFF") and header[8:12] == b"AVI ":
        return "video/x-msvideo"
    return None


def output_media_type(path: Path) -> str | None:
    return image_media_type(path) or video_media_type(path)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class JobManager:
    def __init__(self, path: Path) -> None:
        self.path = require_d_drive(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._cancel_callbacks: dict[str, Callable[[], None]] = {}
        self._jobs = self._read_jobs()

    def create(self, request: JobRequest) -> JobRecord:
        if not request.safety_approved:
            raise JobManagerError("The central usage confirmation is required before submitting a job.")
        if not request.job_id.strip() or not request.provider_id.strip() or not request.model_id.strip():
            raise JobManagerError("Job, provider and model identifiers are required.")
        output_dir = require_d_drive(request.output_dir)
        now = time.time()
        record = JobRecord(
            job_id=request.job_id,
            provider_id=request.provider_id,
            model_id=request.model_id,
            model_revision=request.model_revision,
            task=request.task,
            modality=request.modality,
            output_dir=str(output_dir),
            state=JobState.QUEUED.value,
            created_at=now,
            updated_at=now,
        )
        with self._lock:
            if request.job_id in self._jobs:
                raise JobManagerError(f"Job ID already exists: {request.job_id}")
            self._jobs[request.job_id] = record
            self._event(record, JobState.QUEUED.value, "Job accepted.")
            self._write_jobs()
        return record

    def transition(self, job_id: str, state: JobState, message: str = "") -> JobRecord:
        with self._lock:
            record = self._get(job_id)
            allowed = _ALLOWED_TRANSITIONS.get(record.state, set())
            if state.value not in allowed:
                raise JobManagerError(f"Invalid job transition: {record.state} -> {state.value}")
            record.state = state.value
            record.message = message[:500]
            record.updated_at = time.time()
            self._event(record, state.value, record.message)
            self._write_jobs()
            return record

    def bind_cancel(self, job_id: str, callback: Callable[[], None]) -> None:
        with self._lock:
            self._get(job_id)
            self._cancel_callbacks[job_id] = callback

    def cancel(self, job_id: str) -> bool:
        with self._lock:
            record = self._get(job_id)
            if record.state not in _ACTIVE_STATES:
                return False
            callback = self._cancel_callbacks.get(job_id)
            if callback is None:
                if JobState.CANCELLED.value not in _ALLOWED_TRANSITIONS.get(record.state, set()):
                    return False
                self.transition(job_id, JobState.CANCELLED, "Cancelled before execution.")
                return True
            if record.state != JobState.CANCELLING.value:
                self.transition(job_id, JobState.CANCELLING, "Cancellation requested.")
        callback()
        return True

    def finish(
        self,
        job_id: str,
        result: ProviderResult,
        *,
        cancelled: bool = False,
    ) -> JobRecord:
        with self._lock:
            record = self._get(job_id)
            self._cancel_callbacks.pop(job_id, None)
            if cancelled:
                if record.state != JobState.CANCELLING.value:
                    self.transition(job_id, JobState.CANCELLING, "Cancellation acknowledged.")
                return self.transition(job_id, JobState.CANCELLED, result.message or "Job cancelled.")
            if not result.success:
                if record.state == JobState.CANCELLING.value:
                    return self.transition(job_id, JobState.FAILED, result.message or "Cancellation failed.")
                return self.transition(job_id, JobState.FAILED, result.message or "Provider reported failure.")
            if record.state != JobState.COLLECTING.value:
                self.transition(job_id, JobState.COLLECTING, "Verifying provider outputs.")
            try:
                outputs = self._verify_outputs(record, result.outputs)
            except JobManagerError as exc:
                self.transition(job_id, JobState.FAILED, str(exc))
                raise
            record.outputs = [
                {"path": str(output.path), "media_type": output.media_type, "sha256": output.sha256}
                for output in outputs
            ]
            return self.transition(job_id, JobState.COMPLETED, result.message or "Outputs verified.")

    def recover_interrupted(self) -> tuple[str, ...]:
        recovered: list[str] = []
        with self._lock:
            for record in self._jobs.values():
                if record.state in _ACTIVE_STATES:
                    record.state = JobState.RECOVERABLE.value
                    record.message = "Application exited before job completion; output must be revalidated."
                    record.updated_at = time.time()
                    self._event(record, JobState.RECOVERABLE.value, record.message)
                    recovered.append(record.job_id)
            if recovered:
                self._write_jobs()
        return tuple(recovered)

    def get(self, job_id: str) -> JobRecord:
        with self._lock:
            return self._get(job_id)

    def records(self) -> tuple[JobRecord, ...]:
        with self._lock:
            return tuple(self._jobs.values())

    def record_progress(self, job_id: str, completed: int, total: int, stage: str) -> None:
        if completed < 0 or total < 0:
            raise JobManagerError("Job progress values cannot be negative.")
        with self._lock:
            record = self._get(job_id)
            if record.state not in _ACTIVE_STATES:
                return
            progress = completed / total if total else None
            message = stage[:200]
            record.updated_at = time.time()
            record.events.append(
                {
                    "state": record.state,
                    "message": message,
                    "progress": progress,
                    "created_at": record.updated_at,
                }
            )
            del record.events[:-100]
            self._write_jobs()

    @staticmethod
    def _verify_outputs(record: JobRecord, outputs: tuple[ProviderOutput, ...]) -> tuple[ProviderOutput, ...]:
        if not outputs:
            raise JobManagerError("Provider reported success without output files.")
        output_root = require_d_drive(Path(record.output_dir)).resolve()
        verified: list[ProviderOutput] = []
        for output in outputs:
            path = require_d_drive(output.path).resolve()
            try:
                path.relative_to(output_root)
            except ValueError as exc:
                raise JobManagerError(f"Provider output escaped its assigned job directory: {path}") from exc
            if not path.is_file() or path.stat().st_size <= 0:
                raise JobManagerError(f"Provider output is missing or empty: {path}")
            if record.modality == "image":
                actual_media_type = image_media_type(path)
            elif record.modality == "video":
                actual_media_type = video_media_type(path)
            else:
                actual_media_type = None
            if actual_media_type is None or actual_media_type != output.media_type:
                raise JobManagerError(f"Provider output has an unsupported or mismatched media type: {path}")
            actual_hash = _sha256_file(path)
            if output.sha256 and output.sha256.casefold() != actual_hash:
                raise JobManagerError(f"Provider output checksum does not match: {path}")
            verified.append(ProviderOutput(path, actual_media_type, actual_hash))
        return tuple(verified)

    def _get(self, job_id: str) -> JobRecord:
        try:
            return self._jobs[job_id]
        except KeyError as exc:
            raise JobManagerError(f"Unknown job: {job_id}") from exc

    @staticmethod
    def _event(record: JobRecord, state: str, message: str) -> None:
        record.events.append({"state": state, "message": message[:500], "created_at": time.time()})
        del record.events[:-100]

    def _read_jobs(self) -> dict[str, JobRecord]:
        if not self.path.exists():
            return {}
        try:
            rows = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
                raise ValueError("the job registry must be a list of objects")
            jobs = [JobRecord(**row) for row in rows]
            return {job.job_id: job for job in jobs}
        except (OSError, TypeError, ValueError) as exc:
            raise JobManagerError(f"Could not read the job registry: {exc}") from exc

    def _write_jobs(self) -> None:
        descriptor, temporary_name = tempfile.mkstemp(prefix=self.path.name + ".", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                json.dump([asdict(record) for record in self._jobs.values()], stream, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            Path(temporary_name).replace(self.path)
        except OSError:
            Path(temporary_name).unlink(missing_ok=True)
            raise
