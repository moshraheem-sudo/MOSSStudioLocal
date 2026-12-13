"""Persistent model registry.

The registry keeps a local record of every known model, the files that make it
up, where those files were last found, and which parts are still missing.
On every scan the registry is reconciled with disk. Files that moved inside a
remembered folder are re-linked automatically instead of being downloaded twice.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Mapping, Sequence

STATUS_INSTALLED = "installed"
STATUS_PARTIAL = "partial"
STATUS_NOT_INSTALLED = "not_installed"

REGISTRY_VERSION = 1
MAX_ROOTS = 12
SKIP_DIRS = {".git", "__pycache__", ".cache", "tmp"}
WEIGHT_SUFFIXES = {".gguf", ".safetensors", ".pth", ".pt", ".ckpt", ".bin", ".onnx"}
MIN_WEIGHT_BYTES = 4096


def _acceptable_file(path: Path, expected_size: int | None) -> bool:
    try:
        size = path.stat().st_size
    except OSError:
        return False
    if size <= 0:
        return False
    if path.suffix.casefold() in WEIGHT_SUFFIXES and size < MIN_WEIGHT_BYTES:
        return False
    if expected_size and size != expected_size:
        return False
    return True


def normalize_root(root: str | Path) -> str:
    return str(Path(root).expanduser().resolve())


def _is_under(path: Path, root: str) -> bool:
    try:
        Path(path).resolve().relative_to(Path(root))
        return True
    except (OSError, ValueError):
        return False


@dataclass(frozen=True)
class ComponentLocation:
    key: str
    path: str
    size: int
    mtime_ns: int

    def to_dict(self) -> dict[str, object]:
        return {"key": self.key, "path": self.path, "size": self.size, "mtime_ns": self.mtime_ns}

    @classmethod
    def from_dict(cls, row: Mapping[str, object]) -> "ComponentLocation":
        return cls(
            key=str(row.get("key", "")),
            path=str(row.get("path", "")),
            size=int(row.get("size", 0) or 0),
            mtime_ns=int(row.get("mtime_ns", 0) or 0),
        )


@dataclass
class InstalledModel:
    model_id: str
    status: str = STATUS_NOT_INSTALLED
    components: dict[str, ComponentLocation] = field(default_factory=dict)
    missing: tuple[str, ...] = ()
    partial: tuple[str, ...] = ()
    indexed: bool = False
    roots: tuple[str, ...] = ()
    updated_at: float = 0.0

    @property
    def installed(self) -> bool:
        return self.status == STATUS_INSTALLED

    @property
    def present(self) -> bool:
        return bool(self.components)

    def path_for(self, key: str) -> Path | None:
        item = self.components.get(key)
        return Path(item.path) if item else None

    def to_dict(self) -> dict[str, object]:
        return {
            "model_id": self.model_id,
            "status": self.status,
            "components": {key: value.to_dict() for key, value in self.components.items()},
            "missing": list(self.missing),
            "partial": list(self.partial),
            "indexed": self.indexed,
            "roots": list(self.roots),
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, row: Mapping[str, object]) -> "InstalledModel":
        raw_components = row.get("components")
        components: dict[str, ComponentLocation] = {}
        if isinstance(raw_components, dict):
            for key, value in raw_components.items():
                if isinstance(value, dict):
                    location = ComponentLocation.from_dict(value)
                    components[location.key or str(key)] = location
        return cls(
            model_id=str(row.get("model_id", "")),
            status=str(row.get("status", STATUS_NOT_INSTALLED)),
            components=components,
            missing=tuple(str(item) for item in row.get("missing", ()) or ()),
            partial=tuple(str(item) for item in row.get("partial", ()) or ()),
            indexed=bool(row.get("indexed", False)),
            roots=tuple(str(item) for item in row.get("roots", ()) or ()),
            updated_at=float(row.get("updated_at", 0.0) or 0.0),
        )


class ModelRegistryError(ValueError):
    pass


class ModelRegistry:
    """JSON-backed catalog of installed models and their component files."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._records: dict[str, InstalledModel] = {}
        self._roots: list[str] = []
        self._loaded = False
        self.last_relinked: tuple[str, ...] = ()
        self.last_scan_roots: tuple[str, ...] = ()

    # ---- persistence -------------------------------------------------
    def load(self) -> "ModelRegistry":
        self._records = {}
        self._roots = []
        self._loaded = True
        if not self.path.exists():
            return self
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ModelRegistryError(f"Could not read the model registry: {exc}") from exc
        if not isinstance(payload, dict):
            raise ModelRegistryError("The model registry file has an invalid structure.")
        if int(payload.get("version", 0) or 0) != REGISTRY_VERSION:
            # Older or newer layout: keep the file, start from disk truth.
            return self
        roots = payload.get("roots")
        if isinstance(roots, list):
            self._roots = [str(item) for item in roots if isinstance(item, str) and item]
        models = payload.get("models")
        if isinstance(models, dict):
            for row in models.values():
                if isinstance(row, dict):
                    record = InstalledModel.from_dict(row)
                    if record.model_id:
                        self._records[record.model_id] = record
        return self

    def save(self) -> None:
        payload = {
            "version": REGISTRY_VERSION,
            "updated_at": time.time(),
            "roots": list(self._roots),
            "models": {key: value.to_dict() for key, value in self._records.items()},
        }
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(self.path.suffix + ".tmp")
            temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(self.path)
        except OSError as exc:
            raise ModelRegistryError(f"Could not save the model registry: {exc}") from exc

    def _ensure_loaded(self) -> None:
        if not self._loaded:
            self.load()

    # ---- roots -------------------------------------------------------
    @property
    def roots(self) -> tuple[str, ...]:
        self._ensure_loaded()
        return tuple(self._roots)

    def remember_root(self, root: str | Path) -> bool:
        self._ensure_loaded()
        value = normalize_root(root)
        if value in self._roots:
            return False
        self._roots.append(value)
        del self._roots[:-MAX_ROOTS]
        return True

    def records(self) -> dict[str, InstalledModel]:
        self._ensure_loaded()
        return dict(self._records)

    def record_for(self, model_id: str) -> InstalledModel | None:
        self._ensure_loaded()
        return self._records.get(str(model_id))

    # ---- scanning ----------------------------------------------------
    @staticmethod
    def scan_files(roots: Iterable[str | Path]) -> tuple[dict[str, list[Path]], dict[str, Path]]:
        """Index file names under the roots. Returns (files, partials)."""
        files: dict[str, list[Path]] = {}
        partials: dict[str, Path] = {}
        seen_roots: set[str] = set()
        for root in roots:
            try:
                root_path = Path(root).expanduser().resolve()
            except OSError:
                continue
            key = str(root_path).casefold()
            if key in seen_roots or not root_path.is_dir():
                continue
            seen_roots.add(key)
            for current, dirs, names in os.walk(root_path):
                dirs[:] = [item for item in dirs if item not in SKIP_DIRS and not item.startswith(".")]
                for name in names:
                    lowered = name.casefold()
                    path = Path(current) / name
                    if lowered.endswith(".part"):
                        partials.setdefault(lowered[: -len(".part")], path)
                        continue
                    if lowered.endswith((".tmp", ".importing", ".backup")):
                        continue
                    files.setdefault(lowered, []).append(path)
        return files, partials

    def _candidate_roots(self, primary_root: str | Path, extra_roots: Iterable[str | Path] = ()) -> list[str]:
        ordered: list[str] = []
        for root in (primary_root, *extra_roots, *self._roots):
            if not root:
                continue
            value = normalize_root(root)
            if value not in ordered:
                ordered.append(value)
        return ordered

    def reconcile(
        self,
        model_groups: Mapping[str, Sequence[Sequence[str]]],
        filenames: Mapping[str, str],
        primary_root: str | Path,
        extra_roots: Iterable[str | Path] = (),
        expected_sizes: Mapping[str, int] | None = None,
    ) -> dict[str, InstalledModel]:
        """Match every model group against disk and persist the result."""
        self._ensure_loaded()
        expected_sizes = dict(expected_sizes or {})
        previous = dict(self._records)
        roots = self._candidate_roots(primary_root, extra_roots)
        primary = normalize_root(primary_root)
        self.remember_root(primary)
        for root in roots:
            self.remember_root(root)
        files, partials = self.scan_files(roots)
        self.last_scan_roots = tuple(root for root in roots if Path(root).is_dir())
        relinked: list[str] = []
        records: dict[str, InstalledModel] = {}
        for model_id, groups in model_groups.items():
            found: dict[str, ComponentLocation] = {}
            missing: list[str] = []
            partial: list[str] = []
            old = previous.get(model_id)
            for group in groups:
                chosen: Path | None = None
                for key in group:
                    size = expected_sizes.get(key)
                    if old and key in old.components:
                        stored = Path(old.components[key].path)
                        if _acceptable_file(stored, size):
                            chosen = stored
                            break
                    filename = filenames.get(key)
                    if not filename:
                        continue
                    matches = files.get(filename.casefold())
                    if matches:
                        usable = [item for item in matches if _acceptable_file(item, size)]
                        if usable:
                            chosen = sorted(usable, key=lambda item: (not _is_under(item, primary), str(item)))[0]
                            break
                if chosen is None:
                    for key in group:
                        filename = filenames.get(key)
                        if not filename:
                            continue
                        if filename.casefold() in partials:
                            partial.append(filename)
                            break
                        if files.get(filename.casefold()):
                            # The file exists but its size is wrong or too small.
                            partial.append(f"{filename} (damaged or incomplete)")
                            break
                    missing.append(" or ".join(filenames.get(key, key) for key in group))
                    continue
                key = group[0]
                if old and key in old.components and old.components[key].path != str(chosen):
                    relinked.append(model_id)
                try:
                    stat = chosen.stat()
                except OSError:
                    missing.append(" or ".join(filenames.get(item, item) for item in group))
                    continue
                found[key] = ComponentLocation(key, str(chosen), stat.st_size, stat.st_mtime_ns)
                if old and key in old.components:
                    stored = old.components[key]
                    if stored.path != str(chosen):
                        relinked.append(model_id)
            if not found:
                status = STATUS_NOT_INSTALLED
            elif missing:
                status = STATUS_PARTIAL
            else:
                status = STATUS_INSTALLED
            indexed = bool(found) and all(_is_under(Path(item.path), primary) for item in found.values())
            records[model_id] = InstalledModel(
                model_id=model_id,
                status=status,
                components=found,
                missing=tuple(missing),
                partial=tuple(dict.fromkeys(partial)),
                indexed=indexed,
                roots=tuple(sorted({str(Path(item.path).parent) for item in found.values()})),
                updated_at=time.time(),
            )
        self._records = records
        self.last_relinked = tuple(dict.fromkeys(relinked))
        self.save()
        return records

    # ---- helpers -----------------------------------------------------
    def find_existing(
        self,
        filename: str,
        expected_size: int | None = None,
        exclude_roots: Iterable[str | Path] = (),
    ) -> Path | None:
        """Look for an already downloaded copy before a new download starts."""
        self._ensure_loaded()
        excluded = {normalize_root(root).casefold() for root in exclude_roots if root}
        files, _partials = self.scan_files(self._roots)
        for path in files.get(str(filename).casefold(), ()):
            if not _acceptable_file(path, expected_size):
                continue
            if any(_is_under(path, root) for root in excluded):
                continue
            return path
        return None

    def path_for_component(self, key: str) -> Path | None:
        """Return a recorded file for a component key if it still exists."""
        self._ensure_loaded()
        for record in self._records.values():
            item = record.components.get(str(key))
            if item is None:
                continue
            path = Path(item.path)
            if path.is_file() and path.stat().st_size > 0:
                return path
        return None

    def link_existing(self, model_id: str, key: str, path: str | Path) -> None:
        """Store a component that the user pointed at or that was found elsewhere."""
        self._ensure_loaded()
        record = self._records.get(model_id)
        if record is None:
            return
        target = Path(path)
        try:
            stat = target.stat()
        except OSError:
            return
        record.components[key] = ComponentLocation(key, str(target.resolve()), stat.st_size, stat.st_mtime_ns)
        record.missing = tuple(item for item in record.missing if key not in item)
        record.status = STATUS_INSTALLED if not record.missing else STATUS_PARTIAL
        record.updated_at = time.time()
        self.save()
