"""Download pinned official Hugging Face model snapshots and verify publisher objects."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import requests
from huggingface_hub import snapshot_download


ROOT = Path(__file__).resolve().parents[2]
MODEL_ROOT = ROOT / "data" / "models"
SPECS = (
    ("PaddlePaddle/PP-DocLayoutV4", "pp-doclayoutv4"),
    ("PaddlePaddle/PaddleOCR-VL-1.8", "paddleocr-vl-1.8"),
)
GGUF_SPEC = ("PaddlePaddle/PaddleOCR-VL-1.8-GGUF", "paddleocr-vl-1.8-gguf")


def digest_file(path: Path, algorithm: str, git_blob: bool = False) -> str:
    digest = hashlib.new(algorithm)
    if git_blob:
        digest.update(f"blob {path.stat().st_size}\0".encode())
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    for repo, folder in ((GGUF_SPEC,) if "--gguf-only" in sys.argv else SPECS):
        response = requests.get(f"https://huggingface.co/api/models/{repo}", timeout=30)
        response.raise_for_status()
        revision = response.json()["sha"]
        tree_response = requests.get(
            f"https://huggingface.co/api/models/{repo}/tree/{revision}",
            params={"recursive": "true", "expand": "true"},
            timeout=30,
        )
        tree_response.raise_for_status()
        files = [entry for entry in tree_response.json() if entry.get("type") == "file"]
        target = MODEL_ROOT / folder
        target.mkdir(parents=True, exist_ok=True)
        print(f"Downloading {repo}@{revision}: {sum(e['size'] for e in files):,} bytes", flush=True)
        snapshot_download(repo_id=repo, revision=revision, local_dir=target)
        manifest = []
        for entry in files:
            path = target / entry["path"]
            if not path.is_file() or path.stat().st_size != entry["size"]:
                raise RuntimeError(f"Missing or wrong size: {path}")
            expected = entry.get("lfs", {}).get("oid")
            if expected:
                actual = digest_file(path, "sha256")
                if actual != expected:
                    raise RuntimeError(f"Publisher SHA-256 mismatch: {path}")
            else:
                expected = entry["oid"]
                actual = digest_file(path, "sha1", git_blob=True)
                if actual != expected:
                    raise RuntimeError(f"Publisher Git object mismatch: {path}")
            manifest.append({
                "path": entry["path"],
                "bytes": entry["size"],
                "publisher_object": expected,
                "sha256": digest_file(path, "sha256"),
            })
        record = {"repo": repo, "revision": revision, "files": manifest}
        (target / "mdocr-source-manifest.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8"
        )
        print(f"Verified {len(manifest)} files in {target}", flush=True)


if __name__ == "__main__":
    main()
