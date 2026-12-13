from __future__ import annotations

import json
import os
import shutil
from pathlib import Path


DEFAULT_DATA_ROOT = Path(os.environ.get("MOSS_STUDIO_DATA_DIR", r"D:\MOSSStudioLocal\data"))
DEFAULT_CACHE_ROOT = Path(os.environ.get("MOSS_STUDIO_CACHE_DIR", r"D:\MOSSStudioLocal\cache"))
LEGACY_DATA_ROOT = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "MOSSStudioLocal"


def _require_d_drive(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    if resolved.drive.upper() != "D:":
        raise ValueError(f"MOSS Studio data and cache paths must be on D:; got {resolved}")
    return resolved


def _remap_legacy_settings(settings_path: Path, legacy_root: Path, data_root: Path) -> None:
    try:
        config = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(config, dict):
        return

    changed = False
    for key in ("engine", "model_dir", "output_dir", "telegram_output_dir", "telegram_inbox_dir"):
        value = config.get(key)
        if not isinstance(value, str) or not value:
            continue
        path = Path(value).expanduser()
        if not path.is_absolute():
            continue
        try:
            relative = path.resolve().relative_to(legacy_root.resolve())
        except ValueError:
            continue
        config[key] = str(data_root / relative)
        changed = True

    if changed:
        temporary = settings_path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(settings_path)


def _copy_legacy_data(data_root: Path, legacy_root: Path) -> None:
    if data_root.exists() or not legacy_root.is_dir() or data_root == legacy_root:
        return

    staging = data_root.with_name(data_root.name + ".migration")
    if staging.exists() and not staging.is_dir():
        raise OSError(f"Cannot migrate existing app data; staging path is not a directory: {staging}")

    required_bytes = 0
    for source in legacy_root.rglob("*"):
        if source.is_file():
            staged = staging / source.relative_to(legacy_root)
            if not staged.is_file() or staged.stat().st_size != source.stat().st_size:
                required_bytes += source.stat().st_size
    free_bytes = shutil.disk_usage(data_root.parent).free
    if required_bytes > free_bytes:
        raise OSError(
            f"Not enough free space on D: to preserve existing MOSS Studio data "
            f"({required_bytes} bytes required; {free_bytes} bytes free)."
        )

    data_root.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(legacy_root, staging, dirs_exist_ok=True, copy_function=shutil.copy2)
    _remap_legacy_settings(staging / "settings.json", legacy_root, data_root)
    staging.replace(data_root)


def initialize_storage(
    data_root: Path | None = None,
    cache_root: Path | None = None,
    legacy_root: Path | None = None,
) -> tuple[Path, Path]:
    data = _require_d_drive(Path(data_root or os.environ.get("MOSS_STUDIO_DATA_DIR", DEFAULT_DATA_ROOT)))
    cache = _require_d_drive(Path(cache_root or os.environ.get("MOSS_STUDIO_CACHE_DIR", DEFAULT_CACHE_ROOT)))
    legacy = Path(legacy_root or LEGACY_DATA_ROOT).expanduser().resolve()

    data.parent.mkdir(parents=True, exist_ok=True)
    _copy_legacy_data(data, legacy)
    data.mkdir(parents=True, exist_ok=True)

    cache_paths = {
        "PIP_CACHE_DIR": cache / "pip",
        "HF_HOME": cache / "huggingface",
        "HUGGINGFACE_HUB_CACHE": cache / "huggingface" / "hub",
        "TORCH_HOME": cache / "torch",
        "XDG_CACHE_HOME": cache / "xdg",
        "PYTHONPYCACHEPREFIX": cache / "pycache",
        "TEMP": cache / "tmp",
        "TMP": cache / "tmp",
    }
    cache.mkdir(parents=True, exist_ok=True)
    for variable, path in cache_paths.items():
        path.mkdir(parents=True, exist_ok=True)
        os.environ[variable] = str(path)

    os.environ["MOSS_STUDIO_DATA_DIR"] = str(data)
    os.environ["MOSS_STUDIO_CACHE_DIR"] = str(cache)
    return data, cache
