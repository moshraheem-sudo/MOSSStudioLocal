#!/usr/bin/env python3
"""Cross-platform launcher for PaddleOCR-VL-1.8 Web Workbench (Windows / Linux / macOS)."""
from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _venv_python(venv_dir: Path) -> Path:
    if platform.system() == "Windows":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def _health_ready(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2.0) as resp:
            return resp.status == 200
    except Exception:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Launch PaddleOCR-VL-1.8 Web Workbench (cross-platform).",
    )
    parser.add_argument(
        "--backend",
        default=os.environ.get("PADDLEOCR_VL_BACKEND", "auto"),
        help="VLM backend: auto, mlx, vllm, sglang, fastdeploy, llama-cpp, native",
    )
    parser.add_argument(
        "--vl-url",
        default=os.environ.get("PADDLEOCR_VL_URL", ""),
        help="External OpenAI-compatible VLM server URL (e.g. http://127.0.0.1:8000/v1)",
    )
    parser.add_argument(
        "--api-key",
        default=os.environ.get("PADDLEOCR_VL_API_KEY", ""),
        help="Optional Bearer API key for the VLM server",
    )
    parser.add_argument(
        "--model",
        default=os.environ.get("PADDLEOCR_MODEL_PATH", ""),
        help="Local model directory or HuggingFace/API model name",
    )
    parser.add_argument(
        "--device",
        default=os.environ.get("PADDLEOCR_DEVICE", ""),
        help="PaddlePaddle device for PP-DocLayoutV4 / native mode (e.g. cpu, gpu:0)",
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("PADDLEOCR_WEB_HOST", "127.0.0.1"),
        help="Web UI bind host (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PADDLEOCR_WEB_PORT", "8780")),
        help="Web UI bind port (default: 8780)",
    )
    parser.add_argument(
        "--no-preload",
        action="store_true",
        help="Defer PP-DocLayoutV4 / native pipeline loading until the first request",
    )
    args = parser.parse_args()

    doc_py = _venv_python(ROOT / ".venv_doc")
    if not doc_py.is_file():
        doc_py = Path(sys.executable)

    env = os.environ.copy()
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    no_proxy = env.get("NO_PROXY", "")
    env["NO_PROXY"] = f"127.0.0.1,localhost{',' + no_proxy if no_proxy else ''}"
    env.setdefault("PADDLE_PDX_MODEL_SOURCE", "BOS")
    env.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")

    env["PADDLEOCR_VL_BACKEND"] = args.backend
    env["PADDLEOCR_WEB_HOST"] = args.host
    env["PADDLEOCR_WEB_PORT"] = str(args.port)
    if args.vl_url:
        env["PADDLEOCR_VL_URL"] = args.vl_url
    if args.api_key:
        env["PADDLEOCR_VL_API_KEY"] = args.api_key
    if args.model:
        env["PADDLEOCR_MODEL_PATH"] = args.model
    if args.device:
        env["PADDLEOCR_DEVICE"] = args.device
    if args.no_preload:
        env["PADDLEOCR_PRELOAD"] = "0"

    vlm_proc: subprocess.Popen | None = None
    is_apple_silicon = platform.system() == "Darwin" and platform.machine().lower() in {"arm64", "aarch64"}
    want_local_mlx = (
        is_apple_silicon
        and not args.vl_url
        and args.backend in {"auto", "mlx", "mlx-vlm", "mlx-vlm-server"}
    )

    if want_local_mlx:
        mlx_py = _venv_python(ROOT / ".venv_mlx")
        mlx_port = int(env.get("PADDLEOCR_VL_PORT", env.get("PADDLEOCR_MLX_PORT", "8111")))
        mlx_host = env.get("PADDLEOCR_VL_HOST", env.get("PADDLEOCR_MLX_HOST", "127.0.0.1"))
        mlx_url = f"http://{mlx_host}:{mlx_port}"
        env["PADDLEOCR_VL_URL"] = mlx_url
        model_dir = args.model or (
            str(ROOT / "models/PaddleOCR-VL-1.8")
            if (ROOT / "models/PaddleOCR-VL-1.8").is_dir()
            else "PaddlePaddle/PaddleOCR-VL-1.8"
        )
        env["PADDLEOCR_MODEL_PATH"] = model_dir
        if not _health_ready(f"{mlx_url}/health") and mlx_py.is_file():
            print(f"==> Starting mlx_vlm.server on {mlx_url} ...")
            vlm_proc = subprocess.Popen(
                [
                    str(mlx_py),
                    "-m",
                    "mlx_vlm.server",
                    "--host",
                    mlx_host,
                    "--port",
                    str(mlx_port),
                    "--trust-remote-code",
                    "--model",
                    model_dir,
                ],
                cwd=str(ROOT),
                env=env,
            )
            for _ in range(90):
                if _health_ready(f"{mlx_url}/health"):
                    break
                if vlm_proc.poll() is not None:
                    print("Error: mlx_vlm.server exited unexpectedly.", file=sys.stderr)
                    return 1
                time.sleep(1.0)

    print(f"==> Starting PaddleOCR-VL-1.8 Web Workbench: http://{args.host}:{args.port}")
    print(f"    Python:  {doc_py}")
    print(f"    Backend: {args.backend}")
    if env.get("PADDLEOCR_VL_URL"):
        print(f"    VLM URL: {env['PADDLEOCR_VL_URL']}")

    try:
        return subprocess.call(
            [str(doc_py), "-m", "uvicorn", "app:app", "--host", args.host, "--port", str(args.port)],
            cwd=str(ROOT),
            env=env,
        )
    except KeyboardInterrupt:
        return 0
    finally:
        if vlm_proc is not None and vlm_proc.poll() is None:
            vlm_proc.terminate()
            try:
                vlm_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                vlm_proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
