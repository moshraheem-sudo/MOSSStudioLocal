"""Run one real PaddleOCR-VL Document Parsing (PP-DocLayoutV4 + llama.cpp --special) request.

Starts the verified llama-server and the original upstream workbench on loopback ports,
creates a session with the input image, and calls POST /api/sessions/{id}/ocr task=parse.
Enforces the same adaptive memory gates as probe_direct_mode.py and always stops the
processes it started.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import socket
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
START_SCRIPT = ROOT / "integration/paddle-vl/Start-Workbench.ps1"
DATA_ROOT = ROOT / "data"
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


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def stop_owned(process: subprocess.Popen) -> None:
    try:
        parent = psutil.Process(process.pid)
        children = parent.children(recursive=True)
        for child in children:
            try:
                child.terminate()
            except psutil.Error:
                pass
        try:
            parent.terminate()
        except psutil.Error:
            pass
        _, alive = psutil.wait_procs([*children, parent], timeout=5)
        for item in alive:
            try:
                item.kill()
            except psutil.Error:
                pass
    except psutil.NoSuchProcess:
        pass


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--max-tokens", type=int, default=1024)
    args = parser.parse_args()
    if not all(p.is_file() for p in (MODEL, PROJECTOR, SERVER, args.input, START_SCRIPT)):
        raise FileNotFoundError("A verified runtime, model, projector, input, or workbench script is missing")
    input_sha256 = hashlib.sha256(args.input.read_bytes()).hexdigest()
    total, available, total_commit, available_commit = memory()
    ram_reserve, commit_reserve = reserve(total), reserve(total_commit)
    measured_server_budget = max(MODEL.stat().st_size + PROJECTOR.stat().st_size + 256 * 1024**2,
                                 2 * 1024**3)
    if available < ram_reserve + measured_server_budget or available_commit < commit_reserve + measured_server_budget:
        print(json.dumps({"task": "parse", "status": "BLOCKED", "free_ram": available,
                          "ram_reserve": ram_reserve, "server_budget": measured_server_budget,
                          "input_sha256": input_sha256}))
        return 2

    result: dict = {
        "task": "parse",
        "input": str(args.input),
        "input_sha256": input_sha256,
        "model_bytes": MODEL.stat().st_size,
        "projector_bytes": PROJECTOR.stat().st_size,
        "runtime": "llama.cpp b13435-cpu + PP-DocLayoutV4 + PaddleOCR-VL-1.8-GGUF",
        "special_tokens": True,
        "threads": 2,
        "context": 4096,
    }
    llama_port, web_port = free_port(), free_port()
    logs = ROOT / "integration/paddle-vl"
    processes: list[subprocess.Popen] = []
    done = threading.Event()
    tripped = threading.Event()
    minimum_ram, minimum_commit, peak_rss = available, available_commit, 0

    def watch() -> None:
        nonlocal minimum_ram, minimum_commit, peak_rss
        while not done.wait(0.25):
            _, free_ram, _, free_commit = memory()
            minimum_ram = min(minimum_ram, free_ram)
            minimum_commit = min(minimum_commit, free_commit)
            for proc in list(processes):
                try:
                    peak_rss = max(peak_rss, psutil.Process(proc.pid).memory_info().rss)
                except psutil.Error:
                    pass
            if free_ram < ram_reserve or free_commit < commit_reserve:
                tripped.set()
                for proc in list(processes):
                    stop_owned(proc)
                return

    monitor = threading.Thread(target=watch, daemon=True)
    monitor.start()
    started = time.perf_counter()
    try:
        with (logs / "probe-parse-llama.log").open("w", encoding="utf-8") as llama_log, \
             (logs / "probe-parse-workbench.log").open("w", encoding="utf-8") as web_log:
            llama_cmd = [str(SERVER), "-m", str(MODEL), "--mmproj", str(PROJECTOR),
                         "--special", "--ctx-size", "4096", "--temp", "0", "--threads", "2",
                         "-ngl", "0", "--no-mmproj-offload", "--host", "127.0.0.1",
                         "--port", str(llama_port)]
            llama = subprocess.Popen(llama_cmd, cwd=ROOT, stdout=llama_log, stderr=subprocess.STDOUT)
            processes.append(llama)
            base = f"http://127.0.0.1:{llama_port}"
            for _ in range(360):
                if tripped.is_set():
                    raise RuntimeError("Adaptive memory reserve crossed during model load")
                if llama.poll() is not None:
                    raise RuntimeError(f"llama-server exited {llama.returncode}")
                try:
                    if requests.get(base + "/health", timeout=1).ok:
                        break
                except requests.RequestException:
                    pass
                time.sleep(1)
            else:
                raise TimeoutError("llama-server health timed out")
            result["load_seconds"] = round(time.perf_counter() - started, 3)

            web_cmd = [
                "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(START_SCRIPT),
                "-Backend", "llama-cpp", "-ServerUrl", base, "-DataRoot", str(DATA_ROOT),
                "-Port", str(web_port),
            ]
            web = subprocess.Popen(web_cmd, cwd=ROOT, stdout=web_log, stderr=subprocess.STDOUT)
            processes.append(web)
            web_base = f"http://127.0.0.1:{web_port}"
            for _ in range(120):
                if tripped.is_set():
                    raise RuntimeError("Adaptive memory reserve crossed during workbench startup")
                if web.poll() is not None:
                    raise RuntimeError(f"workbench exited {web.returncode}")
                try:
                    if requests.get(web_base + "/api/health", timeout=1).ok:
                        break
                except requests.RequestException:
                    pass
                time.sleep(1)
            else:
                raise TimeoutError("workbench health timed out")
            with args.input.open("rb") as handle:
                session = requests.post(web_base + "/api/sessions",
                                        files={"file": (args.input.name, handle)},
                                        timeout=120)
            session.raise_for_status()
            session_id = session.json()["id"]
            inference_start = time.perf_counter()
            response = requests.post(
                f"{web_base}/api/sessions/{session_id}/ocr",
                json={"page": 1, "task": "parse", "max_tokens": args.max_tokens, "force": True},
                timeout=900,
            )
            response.raise_for_status()
            payload = response.json()
            result["inference_seconds"] = round(time.perf_counter() - inference_start, 3)
            result["output"] = payload.get("text") or ""
            result["text"] = payload.get("text") or ""
            result["markdown"] = payload.get("markdown") or ""
            result["regions"] = payload.get("regions") or []
            result["region_labels"] = sorted({str(r.get("label")) for r in result["regions"]})
            result["elapsed_seconds"] = payload.get("elapsed_seconds")
            result["model"] = payload.get("model")
            has_markdown = bool(result["text"].strip())
            has_regions = len(result["regions"]) > 0
            result["status"] = "PASS" if has_markdown and has_regions else "FAIL_INCOMPLETE"
    except Exception as exc:
        result["status"] = "BLOCKED_MEMORY" if tripped.is_set() else "FAIL"
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        done.set()
        for proc in reversed(processes):
            stop_owned(proc)
        monitor.join(timeout=3)
        result.update({"peak_server_rss_bytes": peak_rss,
                       "minimum_available_ram_bytes": minimum_ram,
                       "minimum_available_commit_bytes": minimum_commit,
                       "ram_reserve_bytes": ram_reserve,
                       "commit_reserve_bytes": commit_reserve})
        output = logs / "probe-parse-result.json"
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({k: v for k, v in result.items() if k not in ("output", "text", "markdown", "regions")},
                         ensure_ascii=False))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
