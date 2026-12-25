import base64, json, subprocess, time, urllib.request, socket, ctypes
from pathlib import Path

root = Path(r"D:\App Window\MOSS OCR Studio")
server = root / "data/runtimes/llama-cpp/b13435-cpu/llama-server.exe"
gguf = root / "data/models/paddleocr-vl-1.8-gguf/PaddleOCR-VL-1.8-GGUF.gguf"
mmproj = root / "data/models/paddleocr-vl-1.8-gguf/PaddleOCR-VL-1.8-GGUF-mmproj.gguf"
image = root / "work/pdf-fixtures/ocr-sample.jpg"
b64 = base64.b64encode(image.read_bytes()).decode()

class MS(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

def free_mb():
    m = MS(); m.dwLength = ctypes.sizeof(MS)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return round(m.ullAvailPhys / 1048576, 1)

configs = [
    ("standard-lowmem-ctx4096", ["--ctx-size", "4096", "--parallel", "1", "--batch-size", "512", "--ubatch-size", "256", "--cache-type-k", "q8_0", "--cache-type-v", "q8_0"]),
    ("lowmem-img512-ctx4096", ["--ctx-size", "4096", "--parallel", "1", "--batch-size", "512", "--ubatch-size", "256", "--cache-type-k", "q8_0", "--cache-type-v", "q8_0", "--image-max-tokens", "512"]),
    ("lowmem-img512-ctx2048", ["--ctx-size", "2048", "--parallel", "1", "--batch-size", "512", "--ubatch-size", "256", "--cache-type-k", "q8_0", "--cache-type-v", "q8_0", "--image-max-tokens", "512"]),
]
results = []
for label, extra in configs:
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    args = [str(server), "-m", str(gguf), "--mmproj", str(mmproj), "--special", "--temp", "0", "--threads", "4", "-ngl", "0", "--no-mmproj-offload", "--host", "127.0.0.1", "--port", str(port), *extra]
    p = subprocess.Popen(args, cwd=str(server.parent), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)
    entry = {"label": label}
    try:
        t0 = time.time(); ok = False
        while time.time() - t0 < 90:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
                    if r.status == 200:
                        ok = True; break
            except Exception:
                time.sleep(0.5)
        entry["healthy"] = ok
        if not ok:
            results.append(entry); continue
        body = {"model": "paddleocr", "temperature": 0, "max_tokens": 256, "messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64}}, {"type": "text", "text": "OCR:"}]}]}
        req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
        t1 = time.time()
        with urllib.request.urlopen(req, timeout=300) as r:
            data = json.loads(r.read().decode())
        elapsed = round(time.time() - t1, 1)
        text = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
        entry.update({"elapsed_s": elapsed, "usage": data.get("usage", {}), "text": text, "text_len": len(text), "free_mb": free_mb()})
        results.append(entry)
    except Exception as exc:
        entry["error"] = repr(exc)
        results.append(entry)
    finally:
        p.terminate()
        try:
            p.wait(timeout=10)
        except Exception:
            p.kill()
        time.sleep(0.7)
    (root / "work/llama-config-results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
print("done")
