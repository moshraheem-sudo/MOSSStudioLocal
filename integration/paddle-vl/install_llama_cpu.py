"""Install a pinned official llama.cpp Windows CPU release after SHA-256 verification."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import zipfile
from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parents[2]
TAG = "b13435"
ASSET = f"llama-{TAG}-bin-win-cpu-x64.zip"
EXPECTED_SIZE = 27614131
EXPECTED_SHA256 = "370cb8d2d0c1735a5fb83eec6d4a6916f39566b9fbb864baee9f0d409b47189c"
URL = f"https://github.com/ggml-org/llama.cpp/releases/download/{TAG}/{ASSET}"
TARGET = ROOT / "data/runtimes/llama-cpp" / f"{TAG}-cpu"
ARCHIVE = ROOT / "data/paddle-vl/packages" / ASSET


def main() -> None:
    ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
    if not ARCHIVE.exists():
        temporary = ARCHIVE.with_suffix(".part")
        digest = hashlib.sha256()
        size = 0
        with requests.get(URL, stream=True, timeout=60) as response:
            response.raise_for_status()
            with temporary.open("wb") as output:
                for chunk in response.iter_content(1024 * 1024):
                    if not chunk:
                        continue
                    output.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)
        if size != EXPECTED_SIZE or digest.hexdigest() != EXPECTED_SHA256:
            raise RuntimeError("llama.cpp archive size or publisher SHA-256 mismatch")
        temporary.replace(ARCHIVE)
    elif ARCHIVE.stat().st_size != EXPECTED_SIZE or hashlib.file_digest(
        ARCHIVE.open("rb"), "sha256"
    ).hexdigest() != EXPECTED_SHA256:
        raise RuntimeError("Existing llama.cpp archive failed publisher verification")

    with zipfile.ZipFile(ARCHIVE) as archive:
        bad = archive.testzip()
        if bad:
            raise RuntimeError(f"llama.cpp ZIP CRC failed: {bad}")
        for item in archive.infolist():
            relative = Path(item.filename.replace("\\", "/"))
            if relative.is_absolute() or ".." in relative.parts:
                raise RuntimeError(f"Unsafe ZIP entry: {item.filename}")
        TARGET.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="llama-stage-", dir=TARGET.parent) as stage:
            archive.extractall(stage)
            if not list(Path(stage).rglob("llama-server.exe")):
                raise RuntimeError("Release lacks llama-server.exe")
            if TARGET.exists():
                raise RuntimeError(f"Target already exists: {TARGET}")
            shutil.move(stage, TARGET)
    record = {"url": URL, "bytes": EXPECTED_SIZE, "sha256": EXPECTED_SHA256}
    (TARGET / "mdocr-source-manifest.json").write_text(json.dumps(record, indent=2))
    print(f"Verified llama.cpp {TAG} at {TARGET}")


if __name__ == "__main__":
    main()
