"""Run one real PaddleOCR-VL llama.cpp mode with adaptive memory stop gates."""
from __future__ import annotations

import argparse
import base64
import ctypes
import hashlib
import json
import mimetypes
import subprocess
import threading
import time
from pathlib import Path

import psutil
import requests


ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "data/models/paddleocr-vl-1.8-gguf/PaddleOCR-VL-1.8-GGUF.gguf"
PROJECTOR = ROOT / "data/models/paddleocr-vl-1.8-gguf/PaddleOCR-VL-1.8-GGUF-mmproj.gguf"
SERVER = ROOT / "data/runtimes/llama-cpp/b13435-cpu/llama-server.exe"
RESERVE_MIN = 1024**3
RESERVE_MAX = 4 * 1024**3


class MemoryStatus(ctypes.Structure):
    _fields_ = [
        ("length", ctypes.c_ulong), ("load", ctypes.c_ulong),
        ("total_physical", ctypes.c_ulonglong), ("available_physical", ctypes.c_ulonglong),
        ("total_pagefile", ctypes.c_ulonglong), ("available_pagefile", ctypes.c_ulonglong),
        ("total_virtual", ctypes.c_ulonglong), ("available_virtual", ctypes.c_ulonglong),
        ("available_extended", ctypes.c_ulonglong),
    ]


def memory() -> tuple[int, int, int, int]:
    status = MemoryStatus()
    status.length = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise OSError("Windows memory status unavailable")
    return (status.total_physical, status.available_physical,
            status.total_pagefile, status.available_pagefile)


def reserve(total: int) -> int:
    return max(RESERVE_MIN, min(int(total * 0.2), RESERVE_MAX))


def stop_owned(process: subprocess.Popen) -> None:
    try:
        parent = psutil.Process(process.pid)
        children = parent.children(recursive=True)
        for child in children:
            child.terminate()
        parent.terminate()
        _, alive = psutil.wait_procs([*children, parent], timeout=3)
        for item in alive:
            item.kill()
    except psutil.NoSuchProcess:
        pass


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--task", choices=["ocr", "spotting", "formula", "table", "chart"], required=True)
    parser.add_argument("--port", type=int, default=8791)
    args = parser.parse_args()
    if not all(p.is_file() for p in (MODEL, PROJECTOR, SERVER, args.input)):
        raise FileNotFoundError("A verified runtime, model, projector, or input is missing")
    input_bytes = args.input.read_bytes()
    input_sha256 = hashlib.sha256(input_bytes).hexdigest()
    total, available, total_commit, available_commit = memory()
    ram_reserve, commit_reserve = reserve(total), reserve(total_commit)
    # This reduced-context, single-request probe keeps the same official model weights.
    measured_server_budget = max(MODEL.stat().st_size + PROJECTOR.stat().st_size + 256 * 1024**2,
                                 2 * 1024**3)
    if available < ram_reserve + measured_server_budget or available_commit < commit_reserve + measured_server_budget:
        print(json.dumps({"status": "BLOCKED", "free_ram": available,
                          "ram_reserve": ram_reserve, "server_budget": measured_server_budget}))
        return 2

    prompts = {"ocr": "OCR:", "spotting": "Spotting:", "formula": "Formula Recognition:",
               "table": "Table Recognition:", "chart": "Chart Recognition:"}
    log_path = ROOT / "integration/paddle-vl/direct-mode-server.log"
    minimum_ram = available
    minimum_commit = available_commit
    peak_rss = 0
    tripped = threading.Event()
    done = threading.Event()
    with log_path.open("w", encoding="utf-8") as log:
        command = [str(SERVER), "-m", str(MODEL), "--mmproj", str(PROJECTOR),
                   "--special",
                   "--ctx-size", "2048", "--temp", "0", "--threads", "2", "-ngl", "0",
                   "--no-mmproj-offload", "--host", "127.0.0.1", "--port", str(args.port)]
        process = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)

        def watch() -> None:
            nonlocal minimum_ram, minimum_commit, peak_rss
            while not done.wait(0.2):
                _, free_ram, _, free_commit = memory()
                minimum_ram = min(minimum_ram, free_ram)
                minimum_commit = min(minimum_commit, free_commit)
                try:
                    peak_rss = max(peak_rss, psutil.Process(process.pid).memory_info().rss)
                except psutil.NoSuchProcess:
                    return
                if free_ram < ram_reserve or free_commit < commit_reserve:
                    tripped.set()
                    stop_owned(process)
                    return

        monitor = threading.Thread(target=watch, daemon=True)
        monitor.start()
        started = time.perf_counter()
        result: dict = {
            "task": args.task,
            "input": str(args.input),
            "input_sha256": input_sha256,
            "model_sha256": hashlib.file_digest(MODEL.open("rb"), "sha256").hexdigest(),
            "model_bytes": MODEL.stat().st_size,
            "projector_bytes": PROJECTOR.stat().st_size,
            "runtime": "llama.cpp b13435-cpu",
            "special_tokens": True,
            "context": 2048,
            "threads": 2,
        }
        try:
            base = f"http://127.0.0.1:{args.port}"
            for _ in range(180):
                if tripped.is_set():
                    raise RuntimeError("Adaptive memory reserve crossed during model load")
                if process.poll() is not None:
                    raise RuntimeError(f"llama-server exited {process.returncode}")
                try:
                    if requests.get(base + "/health", timeout=1).ok:
                        break
                except requests.RequestException:
                    pass
                time.sleep(1)
            else:
                raise TimeoutError("llama-server health timed out")
            result["load_seconds"] = round(time.perf_counter() - started, 3)
            media = mimetypes.guess_type(args.input.name)[0] or "image/png"
            data_url = f"data:{media};base64,{base64.b64encode(input_bytes).decode()}"
            payload = {"model": MODEL.name, "temperature": 0, "max_tokens": 512,
                       # Same order as the original upstream workbench: image first, then prompt text.
                       "messages": [{"role": "user", "content": [
                           {"type": "image_url", "image_url": {"url": data_url}},
                           {"type": "text", "text": prompts[args.task]}
                       ]}]}
            inference_start = time.perf_counter()
            response = requests.post(base + "/v1/chat/completions", json=payload, timeout=240)
            response.raise_for_status()
            result["inference_seconds"] = round(time.perf_counter() - inference_start, 3)
            result["output"] = response.json()["choices"][0]["message"]["content"]
            import re
            result["loc_token_count"] = len(re.findall(r"<\|LOC_\d+\|>", result["output"]))
            result["status"] = "INFERENCE_OK_UNVERIFIED" if result["output"] else "FAIL_EMPTY"
        except Exception as exc:
            result["status"] = "BLOCKED_MEMORY" if tripped.is_set() else "FAIL"
            result["error"] = f"{type(exc).__name__}: {exc}"
        finally:
            done.set()
            stop_owned(process)
            monitor.join(timeout=3)
            result.update({"peak_server_rss_bytes": peak_rss,
                           "minimum_available_ram_bytes": minimum_ram,
                           "minimum_available_commit_bytes": minimum_commit,
                           "ram_reserve_bytes": ram_reserve,
                           "commit_reserve_bytes": commit_reserve})
            output = ROOT / "integration/paddle-vl" / f"probe-{args.task}-result.json"
            output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps({k: v for k, v in result.items() if k != "output"}, ensure_ascii=False))
        return 0 if result["status"] == "INFERENCE_OK_UNVERIFIED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
