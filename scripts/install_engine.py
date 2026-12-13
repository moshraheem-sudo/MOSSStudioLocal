from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parents[1]
RELEASE_API = "https://api.github.com/repos/leejet/stable-diffusion.cpp/releases/latest"


def get_assets(backend: str) -> tuple[dict, list[dict]]:
    response = requests.get(RELEASE_API, headers={"User-Agent": "MOSS-Studio-Local"}, timeout=(20, 60))
    response.raise_for_status()
    release = response.json()
    if backend == "cpu":
        patterns = (r"win-cpu-x64\.zip$",)
    else:
        patterns = (r"win-cuda12-x64\.zip$", r"^cudart-sd-bin-win-cu12-x64\.zip$")
    selected = [
        next((asset for asset in release["assets"] if re.search(pattern, asset["name"])), None)
        for pattern in patterns
    ]
    if any(asset is None for asset in selected):
        raise RuntimeError(f"Official {backend.upper()} Windows assets were not found in release {release['tag_name']}.")
    for asset in selected:
        if not asset.get("size") or not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", asset.get("digest", "")):
            raise RuntimeError(f"Official release asset lacks a verifiable size or SHA-256 digest: {asset['name']}")
    return release, selected


def check_cuda_host() -> None:
    candidates = [
        shutil.which("nvidia-smi"),
        r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe",
        r"C:\Windows\System32\nvidia-smi.exe",
    ]
    executable = next((path for path in candidates if path and Path(path).is_file()), None)
    if not executable:
        raise RuntimeError("CUDA installation was refused: nvidia-smi is unavailable; use the CPU runtime.")
    result = subprocess.run([executable], capture_output=True, text=True, timeout=10)
    if result.returncode:
        raise RuntimeError("CUDA installation was refused: NVIDIA driver query failed.")
    match = re.search(r"CUDA Version:\s*(\d+)\.(\d+)", result.stdout + result.stderr)
    if not match or int(match.group(1)) < 12:
        raise RuntimeError("CUDA 12 compatibility was not reported by the installed NVIDIA driver.")
    print(f"NVIDIA CUDA runtime capability reported as {match.group(1)}.{match.group(2)}", flush=True)


def download_asset(session: requests.Session, asset: dict, cache_dir: Path) -> Path:
    target = cache_dir / asset["name"]
    part = target.with_suffix(target.suffix + ".part")
    expected_size = int(asset["size"])
    expected_hash = asset["digest"].split(":", 1)[1].upper()

    for attempt in range(5):
        offset = part.stat().st_size if part.is_file() else 0
        if offset > expected_size:
            stale = part.with_name(part.name + f".stale-{int(time.time())}")
            part.replace(stale)
            offset = 0
        headers = {"Range": f"bytes={offset}-", "Cache-Control": "no-cache"} if offset else {}
        try:
            with session.get(asset["browser_download_url"], headers=headers, stream=True, timeout=(30, 120)) as response:
                if response.status_code == 416 and offset == expected_size:
                    pass
                else:
                    response.raise_for_status()
                    append = offset > 0 and response.status_code == 206
                    if append and not response.headers.get("Content-Range", "").startswith(f"bytes {offset}-"):
                        raise IOError("Release server returned an unexpected resume range.")
                    if offset and not append:
                        offset = 0
                    mode = "ab" if append else "wb"
                    done = offset
                    with part.open(mode) as stream:
                        for chunk in response.iter_content(2 * 1024 * 1024):
                            if chunk:
                                stream.write(chunk)
                                done += len(chunk)
                                if done and done % (100 * 1024 * 1024) < len(chunk):
                                    print(f"  {asset['name']}: {done / 1e6:.0f}/{expected_size / 1e6:.0f} MB", flush=True)

            if not part.is_file() or part.stat().st_size != expected_size:
                raise IOError(f"Incomplete release asset: {part.stat().st_size if part.exists() else 0}/{expected_size} bytes.")
            digest = hashlib.sha256()
            with part.open("rb") as stream:
                for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
                    digest.update(block)
            if digest.hexdigest().upper() != expected_hash:
                failed = part.with_name(part.name + f".failed-{int(time.time())}")
                part.replace(failed)
                raise RuntimeError(f"SHA-256 mismatch for {asset['name']}; untrusted data preserved as {failed.name}.")
            part.replace(target)
            print(f"Verified {asset['name']} (SHA-256 {expected_hash})", flush=True)
            return target
        except RuntimeError:
            raise
        except Exception as exc:
            print(f"Download attempt {attempt + 1}/5 failed: {exc}", flush=True)
            if attempt == 4:
                raise
            time.sleep(2**attempt)

    raise RuntimeError(f"Could not download official release asset {asset['name']}.")


def install_backend(backend: str) -> None:
    if backend == "cuda":
        check_cuda_host()
    release, assets = get_assets(backend)
    engine_root = ROOT / "engine"
    destination = engine_root if backend == "cpu" else engine_root / "cuda"
    if (destination / "sd-cli.exe").is_file():
        raise RuntimeError(f"An engine is already installed at {destination / 'sd-cli.exe'}; refusing to overwrite it.")

    cache_root = Path(os.environ.get("MOSS_STUDIO_CACHE_DIR", r"D:\MOSSStudioLocal\cache")).resolve()
    if cache_root.drive.upper() != "D:":
        raise ValueError(f"Engine release archives must be cached on D:; got {cache_root}")
    cache_dir = cache_root / "engine-downloads"
    cache_dir.mkdir(parents=True, exist_ok=True)
    engine_root.mkdir(parents=True, exist_ok=True)

    session = requests.Session()
    session.headers.update({"User-Agent": "MOSS-Studio-Local", "Accept-Encoding": "identity"})
    archives = [download_asset(session, asset, cache_dir) for asset in assets]

    with tempfile.TemporaryDirectory(prefix=f"moss-engine-{backend}-", dir=cache_root) as temporary:
        work = Path(temporary)
        extracted = work / "extracted"
        extracted.mkdir()
        for archive in archives:
            with zipfile.ZipFile(archive) as package:
                bad_member = package.testzip()
                if bad_member:
                    raise RuntimeError(f"Corrupt ZIP member in {archive.name}: {bad_member}")
                package.extractall(extracted)

        executable = next(extracted.rglob("sd-cli.exe"), None)
        if executable is None:
            raise RuntimeError(f"The verified {backend.upper()} release contains no sd-cli.exe.")

        payload = work / "payload"
        payload.mkdir()
        for source in extracted.rglob("*"):
            if not source.is_file():
                continue
            try:
                relative = source.relative_to(executable.parent)
            except ValueError:
                relative = source.relative_to(extracted)
            target = payload / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists() and target.read_bytes() != source.read_bytes():
                raise RuntimeError(f"Conflicting runtime files in official archives: {relative}")
            if not target.exists():
                shutil.copy2(source, target)

        destination.mkdir(parents=True, exist_ok=True)
        files = [path for path in payload.rglob("*") if path.is_file()]
        conflicts = [path.relative_to(payload) for path in files if (destination / path.relative_to(payload)).exists()]
        if conflicts:
            raise RuntimeError(f"Refusing to overwrite existing runtime files: {', '.join(map(str, conflicts[:5]))}")
        for source in files:
            target = destination / source.relative_to(payload)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)

    if not (destination / "sd-cli.exe").is_file():
        raise RuntimeError(f"Engine installation did not create {destination / 'sd-cli.exe'}.")
    print(f"Installed official stable-diffusion.cpp {release['tag_name']} ({backend.upper()}) at {destination}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Install a SHA-256-verified official stable-diffusion.cpp Windows runtime.")
    parser.add_argument("--backend", choices=("cpu", "cuda"), required=True)
    args = parser.parse_args()
    install_backend(args.backend)


if __name__ == "__main__":
    main()
