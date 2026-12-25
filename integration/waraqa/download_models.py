"""Install publisher-pinned Waraqa ONNX files outside the application bundle."""
import hashlib
import json
import os
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = json.loads((Path(__file__).with_name("model-manifest.json")).read_text(encoding="utf-8-sig"))
DEST = ROOT / "data" / "models" / "waraqa"


def digest(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


for item in MANIFEST["files"]:
    path = DEST / item["path"]
    if path.is_file() and path.stat().st_size == item["size"] and digest(path) == item["sha256"]:
        print(f"VERIFIED existing {item['path']}", flush=True)
        continue
    path.parent.mkdir(parents=True, exist_ok=True)
    stage = path.with_suffix(path.suffix + ".part")
    url = f"https://huggingface.co/{MANIFEST['repo']}/resolve/{MANIFEST['revision']}/{item['path']}"
    print(f"Downloading {item['path']} ({item['size']} bytes)", flush=True)
    try:
        with urlopen(url, timeout=60) as source, stage.open("wb") as output:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                output.write(chunk)
        if stage.stat().st_size != item["size"] or digest(stage) != item["sha256"]:
            raise RuntimeError(f"Publisher size or SHA-256 mismatch: {item['path']}")
        os.replace(stage, path)
        print(f"VERIFIED {item['path']}", flush=True)
    finally:
        stage.unlink(missing_ok=True)
