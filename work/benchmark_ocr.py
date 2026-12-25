"""Phase 5 OCR benchmark: CER/WER, seconds/page, peak RAM per installed engine.

Input: a folder of page images plus matching ground-truth .txt files (same stem,
or a separate --truth folder). CER/WER are never estimated from synthetic data.
If you do not have your own 15-20 sample pages, use a reference corpus such as
https://github.com/OpenITI/OCR_GS_Data and pass 15-20 page images + transcripts.

Run with the embedded Python runtime (has cv2/numpy/PIL):
  data/runtimes/ocrgraft-py312/python.exe work/benchmark_ocr.py --images <dir> --truth <dir>

Every installed engine is tested in four variants:
  enhance scan off/on (deskew, grayscale, illumination normalization, median
  denoise, small-image upscale) x Arabic post-processor off/on.

PaddleOCR-VL is optional and only run when RAM allows and its workspace HTTP URL
is supplied (--paddleocr-vl-url or MOSS_PADDLEVL_URL); this script does not start
a workspace by itself.
"""
from __future__ import annotations

import argparse
import base64
import ctypes
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.request
import uuid
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "work"))
try:
    from score import cer, wer
except Exception:  # pragma: no cover
    cer = wer = None

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}

try:
    import cv2
    import numpy as np
    from PIL import Image
except Exception as _import_error:  # pragma: no cover
    cv2 = np = Image = None
    _CV_IMPORT_ERROR = _import_error

# ----------------------------------------------------------------------------
# Arabic post-processor (Python mirror of ArabicTextPostProcessor.cs defaults:
# strip_diacritics=False, merge_wrapped_lines=True, convert_digits=False,
# search_mode=False). Protected spans (code, inline code, URLs) are untouched.
# ----------------------------------------------------------------------------
_PROTECTED = re.compile(r"```[\s\S]*?```|`[^`\r\n]*`|https?://[^\s<>]+", re.IGNORECASE)
_ARABIC_PUNCT = re.compile(r"[ \t]*([،؛؟])[ \t]*")
_BRACKET_SPACE = re.compile(r"[ \t]+(?=[\)\]\}])|(?<=[\(\{\[])[ \t]+")


def _is_arabic(c: str) -> bool:
    o = ord(c)
    return 0x0600 <= o <= 0x06FF or 0x0750 <= o <= 0x077F or 0x08A0 <= o <= 0x08FF


def _should_join(prev: str, cur: str) -> bool:
    return (len(prev) > 0 and len(cur) > 0 and _is_arabic(prev[-1]) and _is_arabic(cur[0])
            and not prev.endswith("؟") and not prev.endswith("؛")
            and not cur.startswith("-") and not cur.startswith("•"))


def _process_plain(text: str, strip_diacritics=False, merge=True, convert_digits=False, search=False) -> str:
    out = []
    for c in text:
        o = ord(c)
        if 0x202A <= o <= 0x202E or o == 0x0640:  # stray bidi controls + tatweel
            continue
        if strip_diacritics and 0x064B <= o <= 0x065F:
            continue
        if 0xFB50 <= o <= 0xFDFF or 0xFE70 <= o <= 0xFEFF:
            out.append(unicodedata.normalize("NFKC", c))
        elif convert_digits and "0" <= c <= "9":
            out.append(chr(0x0660 + ord(c) - 48))
        else:
            out.append(c)
    result = "".join(out)
    if not any(_is_arabic(c) for c in result):
        return result

    def _punct(m: re.Match) -> str:
        if m.start() > 0 and m.end() < len(result):
            prev = result[m.start() - 1]
            nxt = result[min(len(result) - 1, m.end())]
            if _is_arabic(prev) or _is_arabic(nxt):
                return m.group(1) + " "
        return m.group(0)

    result = _ARABIC_PUNCT.sub(_punct, result)
    result = _BRACKET_SPACE.sub("", result)
    if merge:
        lines = result.replace("\r\n", "\n").split("\n")
        merged = []
        for line in lines:
            if merged and _should_join(merged[-1].rstrip(), line.lstrip()):
                merged[-1] = merged[-1] + " " + line
            else:
                merged.append(line)
        result = "\n".join(merged)
    if search:
        result = (result.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
                  .replace("ى", "ي").replace("ة", "ه"))
    return result


def arabic_postprocess(text: str, **kwargs) -> str:
    if not text:
        return text
    parts, last = [], 0
    for m in _PROTECTED.finditer(text):
        parts.append(_process_plain(text[last:m.start()], **kwargs))
        parts.append(m.group(0))
        last = m.end()
    parts.append(_process_plain(text[last:], **kwargs))
    return "".join(parts)


# ----------------------------------------------------------------------------
# Enhance scan (Python mirror of ScanEnhancer.cs): bounded upscale of small
# images, grayscale, projection-profile deskew, local illumination
# normalization, 3x3 median denoise, robust contrast stretch.
# ----------------------------------------------------------------------------
def _otsu(gray: "np.ndarray") -> int:
    hist = np.bincount(gray.ravel(), minlength=256).astype(np.float64)
    total = gray.size
    sum_all = np.dot(np.arange(256), hist)
    sum_b, w_b, best, threshold = 0.0, 0.0, -1.0, 128
    for i in range(256):
        w_b += hist[i]
        if w_b == 0:
            continue
        w_f = total - w_b
        if w_f == 0:
            break
        sum_b += i * hist[i]
        m_b = sum_b / w_b
        m_f = (sum_all - sum_b) / w_f
        between = w_b * w_f * (m_b - m_f) ** 2
        if between > best:
            best, threshold = between, i
    return threshold


def estimate_skew(gray: "np.ndarray") -> float:
    h, w = gray.shape
    threshold = _otsu(gray)
    step = max(1, int((w * h / 60000.0) ** 0.5))
    ys, xs = np.where(gray[::step, ::step] <= threshold)
    count = len(xs)
    sampled = ((w + step - 1) // step) * ((h + step - 1) // step)
    if count < 40 or count > sampled * 0.65:
        return 0.0
    xs = (xs * step).astype(np.float64)
    ys = (ys * step).astype(np.float64)
    half = w / 2.0

    def score(angle: float) -> float:
        tan = np.tan(np.deg2rad(angle))
        rows = np.rint(ys - (xs - half) * tan).astype(np.int64) + h
        rows = rows[(rows >= 0) & (rows < h * 3)]
        hist = np.bincount(rows, minlength=h * 3).astype(np.float64)
        return float(np.dot(hist, hist))

    candidates = [-6, -5, -4, -3, -2, -1.5, -1, -0.5, 0, 0.5, 1, 1.5, 2, 3, 4, 5, 6]
    best_angle, best_score = 0.0, -1.0
    for a in candidates:
        s = score(a)
        if s > best_score:
            best_score, best_angle = s, a
    a = best_angle - 0.4
    while a <= best_angle + 0.4 + 1e-9:
        s = score(a)
        if s > best_score:
            best_score, best_angle = s, a
        a += 0.1
    return round(best_angle, 1)


def enhance_scan(image: "Image.Image") -> "Image.Image":
    """Returns an enhanced RGB PIL image for OCR (classic CPU processing only)."""
    if cv2 is None:
        raise RuntimeError(f"OpenCV/numpy/PIL unavailable in this Python: {_CV_IMPORT_ERROR}")
    rgb = np.array(image.convert("RGB"))
    src = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    h, w = src.shape[:2]
    # 1) upscale small images only
    scale = 1.0
    if w < 1200 or h < 700:
        dpi = image.info.get("dpi", (96, 96))
        dpi_x = dpi[0] if isinstance(dpi, (tuple, list)) and dpi else dpi
        try:
            dpi_x = float(dpi_x)
        except Exception:
            dpi_x = 96.0
        if 48 <= dpi_x < 200:
            scale = 300.0 / dpi_x
        if w < 800 or h < 500:
            scale = max(scale, min(2.0, 1200.0 / max(1, w)))
        if scale > 1.0 and (w * h * scale * scale) > 12_000_000:
            scale = (12_000_000.0 / (w * h)) ** 0.5
        scale = min(3.0, max(1.0, scale))
        if scale < 1.05:
            scale = 1.0
    if scale > 1.0:
        src = cv2.resize(src, (int(round(w * scale)), int(round(h * scale))), interpolation=cv2.INTER_CUBIC)
    # 2) grayscale + deskew
    gray = cv2.cvtColor(src, cv2.COLOR_BGR2GRAY)
    angle = estimate_skew(gray)
    if abs(angle) >= 0.4:
        hh, ww = gray.shape
        rad = np.deg2rad(angle)
        cos, sin = abs(np.cos(rad)), abs(np.sin(rad))
        nw = int(np.ceil(ww * cos + hh * sin))
        nh = int(np.ceil(ww * sin + hh * cos))
        matrix = cv2.getRotationMatrix2D((ww / 2.0, hh / 2.0), angle, 1.0)
        matrix[0, 2] += (nw - ww) / 2.0
        matrix[1, 2] += (nh - hh) / 2.0
        gray = cv2.warpAffine(gray, matrix, (nw, nh), flags=cv2.INTER_CUBIC,
                              borderMode=cv2.BORDER_CONSTANT, borderValue=255)
    # 3) illumination normalization (local box background)
    hh, ww = gray.shape
    radius = max(12, max(ww, hh) // 24)
    background = cv2.blur(gray.astype(np.float32), (2 * radius + 1, 2 * radius + 1),
                          borderType=cv2.BORDER_REFLECT)
    background = np.maximum(background, 1.0)
    normalized = np.clip(gray.astype(np.float32) * 255.0 / background, 0, 255).astype(np.uint8)
    # 4) 3x3 median denoise
    denoised = cv2.medianBlur(normalized, 3)
    # 5) contrast stretch at 0.5 / 99.5 percentiles
    flat = denoised.ravel()
    low = int(np.percentile(flat, 0.5))
    high = int(np.percentile(flat, 99.5))
    if high > low and high - low >= 12:
        stretched = np.clip((denoised.astype(np.float32) - low) * (255.0 / (high - low)), 0, 255).astype(np.uint8)
    else:
        stretched = denoised
    return Image.fromarray(stretched, mode="L").convert("RGB")


# ----------------------------------------------------------------------------
# Windows process peak RAM + available RAM helpers (ctypes; no extra modules)
# ----------------------------------------------------------------------------
class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def peak_working_set_mb(pid: int | None) -> float | None:
    if os.name != "nt" or not pid:
        return None
    try:
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not h:
            return None
        try:
            pmc = _PROCESS_MEMORY_COUNTERS()
            pmc.cb = ctypes.sizeof(pmc)
            if ctypes.windll.psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
                return round(pmc.PeakWorkingSetSize / 1048576.0, 1)
        finally:
            ctypes.windll.kernel32.CloseHandle(h)
    except Exception:
        pass
    return None


def available_ram_gb() -> float | None:
    if os.name != "nt":
        return None
    try:
        status = _MEMORYSTATUSEX()
        status.dwLength = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status.ullAvailPhys / 1073741824.0
    except Exception:
        pass
    return None


# ----------------------------------------------------------------------------
# Worker wrappers
# ----------------------------------------------------------------------------
class _StderrDrain:
    def __init__(self, stream):
        self.lines = deque(maxlen=30)
        self._stream = stream
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        try:
            for line in iter(self._stream.readline, ""):
                if line.strip():
                    self.lines.append(line.rstrip())
        except Exception:
            pass

    def tail(self) -> str:
        return " | ".join(self.lines)[-1200:]


class PythonWorker:
    """Runs integration/<engine>/worker.py over its JSONL protocol."""

    def __init__(self, engine: str, python: Path, script: Path, model_dir: Path, overlays: list[Path]):
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["OMP_NUM_THREADS"] = "2"
        env["MKL_NUM_THREADS"] = "2"
        env["ORT_DISABLE_TELEMETRY"] = "1"
        existing = env.get("PYTHONPATH", "")
        paths = [str(p) for p in overlays if p.is_dir()]
        if existing:
            paths.append(existing)
        if paths:
            env["PYTHONPATH"] = os.pathsep.join(paths)
        self.engine = engine
        self.proc = subprocess.Popen([str(python), "-u", str(script), str(model_dir)],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                     bufsize=1, env=env, cwd=str(ROOT))
        self.stderr = _StderrDrain(self.proc.stderr)
        ready = self.proc.stdout.readline().strip()
        if not ready:
            raise RuntimeError(f"{engine} worker did not report ready: {self.stderr.tail() or 'no stderr'}")
        data = json.loads(ready)
        if not data.get("ready"):
            raise RuntimeError(f"{engine} worker not ready: {ready[:300]}")

    def ocr(self, image_path: Path) -> tuple[str, float]:
        self.proc.stdin.write(json.dumps({"image": str(image_path)}, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline().strip()
        if not line:
            raise RuntimeError(f"{self.engine} worker closed stdout: {self.stderr.tail() or 'no stderr'}")
        data = json.loads(line)
        if not data.get("ok"):
            raise RuntimeError(f"{self.engine} OCR failed: {str(data.get('error'))[:400]}")
        text = data.get("text") or ""
        if self.engine == "rapidocr" and data.get("lines"):
            ordered = group_boxes_to_lines(data["lines"])
            if ordered:
                text = ordered
        return text, float(data.get("seconds") or 0.0)

    def close(self):
        try:
            if self.proc.stdin:
                self.proc.stdin.close()
        except Exception:
            pass
        try:
            self.proc.kill()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=5)
        except Exception:
            pass

    def peak_mb(self) -> float | None:
        return peak_working_set_mb(self.proc.pid)


def group_boxes_to_lines(lines: list[dict], factor: float = 0.6) -> str:
    """Mirror of TextTools.GroupBoxesToLines for RapidOCR boxes."""
    boxes = []
    for line in lines:
        text = str(line.get("text") or "").strip()
        if not text:
            continue
        b = line.get("box") or [0, 0, 0, 0]
        try:
            x0, y0, x1, y1 = [float(v) for v in b[:4]]
        except Exception:
            x0 = y0 = x1 = y1 = 0.0
        boxes.append({"text": text, "cx": (x0 + x1) / 2.0, "cy": (y0 + y1) / 2.0,
                      "h": max(1.0, abs(y1 - y0)), "x0": min(x0, x1), "x1": max(x0, x1)})
    if not boxes:
        return ""
    avg_h = sum(b["h"] for b in boxes) / len(boxes)
    threshold = max(2.0, avg_h * factor)
    boxes.sort(key=lambda b: b["cy"])
    rows, current, anchor = [], [boxes[0]], boxes[0]["cy"]
    for box in boxes[1:]:
        if abs(box["cy"] - anchor) <= threshold:
            current.append(box)
            anchor = (anchor + box["cy"]) / 2.0
        else:
            rows.append(current)
            current, anchor = [box], box["cy"]
    rows.append(current)
    out = []
    for row in rows:
        by_x = sorted(row, key=lambda b: b["x0"])
        segments = [[by_x[0]]]
        for i in range(1, len(by_x)):
            if by_x[i]["x0"] - segments[-1][-1]["x1"] > avg_h * 4:
                segments.append([])
            segments[-1].append(by_x[i])
        for segment in segments:
            arabic = sum(1 for s in segment for ch in s["text"] if _is_arabic(ch))
            latin = sum(1 for s in segment for ch in s["text"] if ("a" <= ch.lower() <= "z"))
            ordered = sorted(segment, key=lambda s: s["cx"], reverse=(arabic > 0 and arabic >= latin))
            out.append(" ".join(s["text"] for s in ordered))
    return "\n".join(line for line in out if line)


class RustWorker:
    """Runs the staged Rust/Tauri worker (moss-ocr-studio.exe --worker) for existing engines."""

    def __init__(self, exe: Path, data_dir: Path):
        env = os.environ.copy()
        env["MOSS_DATA_DIR"] = str(data_dir)
        env["ORT_DISABLE_TELEMETRY"] = "1"
        self.proc = subprocess.Popen([str(exe), "--worker"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True, encoding="utf-8", bufsize=1,
                                     env=env, cwd=str(ROOT))
        self.stderr = _StderrDrain(self.proc.stderr)

    def call(self, request: dict) -> dict:
        self.proc.stdin.write(json.dumps(request) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline().strip()
        if not line:
            raise RuntimeError(f"Rust worker closed stdout: {self.stderr.tail() or 'no stderr'}")
        return json.loads(line)

    def ocr(self, image: "Image.Image", kind: str, profile: str | None = None) -> tuple[str, float]:
        rgba = image.convert("RGBA")
        payload = base64.b64encode(rgba.tobytes()).decode("ascii")
        req = {"cmd": "ocr_image", "data": payload, "width": rgba.width, "height": rgba.height}
        if kind == "paddle":
            req = {"cmd": "ocr_paddle", "profile": profile or "ar", "data": payload,
                   "width": rgba.width, "height": rgba.height}
        elif kind == "tesseract":
            req = {"cmd": "ocr_tesseract", "variant": profile or "fast", "data": payload,
                   "width": rgba.width, "height": rgba.height}
        t = time.perf_counter()
        reply = self.call(req)
        elapsed = time.perf_counter() - t
        if not reply.get("ok"):
            raise RuntimeError(str(reply.get("error") or "Rust worker failed")[:400])
        result = reply.get("result") or {}
        text = result.get("text") if isinstance(result, dict) else str(result)
        return str(text or ""), elapsed

    def close(self):
        try:
            self.proc.kill()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=5)
        except Exception:
            pass

    def peak_mb(self) -> float | None:
        return peak_working_set_mb(self.proc.pid)


class PaddleVlClient:
    """Optional HTTP client for an already-running PaddleOCR-VL workspace."""

    def __init__(self, base_url: str):
        self.base = base_url.rstrip("/")

    def _multipart(self, filename: str, content: bytes):
        boundary = "----mossbench" + uuid.uuid4().hex
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
                f"Content-Type: image/png\r\n\r\n").encode("utf-8") + content + f"\r\n--{boundary}--\r\n".encode("utf-8")
        return body, f"multipart/form-data; boundary={boundary}"

    def ocr(self, image: "Image.Image") -> tuple[str, float]:
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        body, ctype = self._multipart("page.png", buf.getvalue())
        req = urllib.request.Request(f"{self.base}/api/sessions", data=body, method="POST",
                                     headers={"Content-Type": ctype})
        t = time.perf_counter()
        with urllib.request.urlopen(req, timeout=600) as resp:
            session = json.loads(resp.read().decode("utf-8"))
        sid = session.get("id")
        if not sid:
            raise RuntimeError("PaddleOCR-VL workspace did not return a session id")
        payload = json.dumps({"page": 1, "task": "ocr", "max_tokens": 2048, "force": True}).encode("utf-8")
        req2 = urllib.request.Request(f"{self.base}/api/sessions/{sid}/ocr", data=payload, method="POST",
                                      headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req2, timeout=1800) as resp2:
            result = json.loads(resp2.read().decode("utf-8"))
        elapsed = time.perf_counter() - t
        text = result.get("text") or result.get("markdown") or ""
        return str(text), elapsed


# ----------------------------------------------------------------------------
# Engine metadata / probes
# ----------------------------------------------------------------------------
ENGINE_ORDER = ["waraqa", "rapidocr", "ocria", "paddle", "paddle-en", "sq-tiny", "sq-small", "sq-medium",
                "tess-fast", "tess-best", "tess-standard", "paddleocr-vl"]

ENGINE_INFO = {
    "waraqa": {"label": "Arabic Books (light) · Waraqa", "license": "Apache-2.0 (code + weights)",
               "min_free_ram_gb": 1.75, "ram_hint_gb": 0.6},
    "rapidocr": {"label": "Fast general (light) · RapidOCR", "license": "Apache-2.0 (code + weights)",
                 "min_free_ram_gb": 1.25, "ram_hint_gb": 0.3},
    "ocria": {"label": "OCRia-nano 1.5", "license": "see model card", "min_free_ram_gb": 2.0, "ram_hint_gb": 1.0},
    "paddle": {"label": "PaddleOCR PP-OCRv5 Arabic", "license": "Apache-2.0", "min_free_ram_gb": 2.0, "ram_hint_gb": 1.0},
    "paddle-en": {"label": "PaddleOCR PP-OCRv5 English", "license": "Apache-2.0", "min_free_ram_gb": 2.0, "ram_hint_gb": 1.0},
    "sq-tiny": {"label": "Squiddle PP-OCRv6 Tiny", "license": "Apache-2.0", "min_free_ram_gb": 2.0, "ram_hint_gb": 1.0},
    "sq-small": {"label": "Squiddle PP-OCRv6 Small", "license": "Apache-2.0", "min_free_ram_gb": 2.0, "ram_hint_gb": 1.0},
    "sq-medium": {"label": "Squiddle PP-OCRv6 Medium", "license": "Apache-2.0", "min_free_ram_gb": 2.0, "ram_hint_gb": 1.0},
    "tess-fast": {"label": "Tesseract Arabic Fast", "license": "Apache-2.0", "min_free_ram_gb": 0.5, "ram_hint_gb": 0.2},
    "tess-best": {"label": "Tesseract Arabic Best", "license": "Apache-2.0", "min_free_ram_gb": 0.5, "ram_hint_gb": 0.2},
    "tess-standard": {"label": "Tesseract Standard", "license": "Apache-2.0", "min_free_ram_gb": 0.5, "ram_hint_gb": 0.2},
    "paddleocr-vl": {"label": "PaddleOCR-VL-1.8 (workspace, RAM-gated)", "license": "Apache-2.0",
                     "min_free_ram_gb": 4.0, "ram_hint_gb": 3.5},
}

DATA_DIR = Path(os.environ.get("MOSS_DATA_DIR", str(ROOT / "data")))
PYTHON = DATA_DIR / "runtimes" / "ocrgraft-py312" / "python.exe"
WARAQA_MANIFEST = ROOT / "integration" / "waraqa" / "model-manifest.json"
RAPID_MANIFEST = ROOT / "integration" / "rapidocr-ar" / "model-manifest.json"


def _manifest(spec: dict, directory: Path) -> tuple[bool, int]:
    ok, total = True, 0
    for f in spec["files"]:
        path = directory / f["path"]
        total += int(f["size"])
        if not path.is_file() or path.stat().st_size != int(f["size"]):
            ok = False
    return ok, total


def _worker_exe() -> Path | None:
    candidates = [os.environ.get("MOSS_RUST_WORKER")]
    candidates += [str(ROOT / "distribution" / "win-x64-next" / "moss-ocr-studio.exe"),
                   str(ROOT / "src-tauri" / "target" / "release" / "moss-ocr-studio.exe"),
                   str(ROOT / "src-tauri" / "target" / "x86_64-pc-windows-msvc" / "release" / "moss-ocr-studio.exe")]
    for c in candidates:
        if c and Path(c).is_file():
            return Path(c)
    return None


def probe_engine(name: str) -> dict:
    """Returns installed/license/size metadata; never launches an engine here."""
    info = dict(ENGINE_INFO[name])
    info["engine"] = name
    info["installed"] = False
    info["download_size_bytes"] = None
    info["reason"] = ""
    if name == "waraqa":
        manifest = json.loads(WARAQA_MANIFEST.read_text(encoding="utf-8"))
        ok, total = _manifest(manifest, DATA_DIR / "models" / "waraqa")
        overlay = DATA_DIR / "runtimes" / "waraqa-py312" / "site-packages"
        info["download_size_bytes"] = total
        info["installed"] = ok and PYTHON.is_file() and overlay.is_dir() and (ROOT / "integration" / "waraqa" / "worker.py").is_file()
        if not info["installed"]:
            info["reason"] = "Waraqa model files or embedded runtime overlay are missing"
    elif name == "rapidocr":
        manifest = json.loads(RAPID_MANIFEST.read_text(encoding="utf-8"))
        ok, total = _manifest(manifest, DATA_DIR / "models" / "rapidocr-ar")
        overlay = DATA_DIR / "runtimes" / "rapidocr-ar-py312" / "site-packages"
        info["download_size_bytes"] = total
        info["installed"] = ok and PYTHON.is_file() and (overlay / "bidi").is_dir() and (ROOT / "integration" / "rapidocr-ar" / "worker.py").is_file()
        if not info["installed"]:
            info["reason"] = "RapidOCR model files or python-bidi overlay are missing"
    elif name == "paddleocr-vl":
        models = DATA_DIR / "models" / "paddleocr-vl-1.8-gguf"
        gguf = models / "PaddleOCR-VL-1.8-GGUF.gguf"
        mmproj = models / "PaddleOCR-VL-1.8-GGUF-mmproj.gguf"
        layout = DATA_DIR / "models" / "pp-doclayoutv4" / "inference.pdiparams"
        info["installed"] = gguf.is_file() and mmproj.is_file() and layout.is_file()
        if gguf.is_file():
            info["download_size_bytes"] = sum(p.stat().st_size for p in [gguf, mmproj, layout] if p.is_file())
        if not info["installed"]:
            info["reason"] = "PaddleOCR-VL model files are not installed"
    else:
        exe = _worker_exe()
        if exe is None:
            info["reason"] = "Rust worker executable is not built/present"
            return info
        try:
            w = RustWorker(exe, DATA_DIR)
            try:
                if name in ("ocria",):
                    reply = w.call({"cmd": "status"})
                    state = ""
                    if reply.get("ok"):
                        res = reply.get("result") or {}
                        state = str((res.get("model") or {}).get("state") or "")
                    info["installed"] = state not in ("", "missing", "corrupted")
                    if not info["installed"]:
                        info["reason"] = f"OCRia model state: {state or 'missing'}"
                elif name in ("paddle", "paddle-en", "sq-tiny", "sq-small", "sq-medium"):
                    profile = {"paddle": "ar", "paddle-en": "en", "sq-tiny": "sq-tiny",
                               "sq-small": "sq-small", "sq-medium": "sq-medium"}[name]
                    reply = w.call({"cmd": "paddle_status", "profile": profile})
                    res = reply.get("result") or {} if reply.get("ok") else {}
                    info["installed"] = bool(res.get("installed"))
                    if not info["installed"]:
                        info["reason"] = f"PaddleOCR profile '{profile}' is not installed"
                elif name.startswith("tess-"):
                    variant = name[5:]
                    reply = w.call({"cmd": "tesseract_status"})
                    res = reply.get("result") or {} if reply.get("ok") else {}
                    info["installed"] = bool((res.get(variant) or {}).get("installed"))
                    if not info["installed"]:
                        info["reason"] = f"Tesseract '{variant}' is not installed"
            finally:
                w.close()
        except Exception as exc:
            info["reason"] = f"probe failed: {exc}"
    return info


# ----------------------------------------------------------------------------
# Benchmark
# ----------------------------------------------------------------------------
def discover_pages(images_dir: Path, truth_dir: Path) -> tuple[list[tuple[Path, Path]], list[str]]:
    pairs, missing = [], []
    for img in sorted(images_dir.iterdir()):
        if not img.is_file() or img.suffix.lower() not in IMAGE_EXTS:
            continue
        txt = truth_dir / (img.stem + ".txt")
        if txt.is_file():
            pairs.append((img, txt))
        else:
            missing.append(f"{img.name} -> {txt.name}")
    return pairs, missing


def _open_image(path: Path) -> "Image.Image":
    if Image is None:
        raise RuntimeError(f"PIL unavailable: {_CV_IMPORT_ERROR}")
    img = Image.open(path)
    img.load()
    return img


def _evaluate_texts(raw_texts: list[str], enhance_times: list[float], engine_times: list[float],
                    truths: list[str], post: bool) -> dict:
    cers, wers, total_seconds = [], [], []
    total_edit_chars = total_chars = total_edit_words = total_words = 0
    for raw, et, ot, truth in zip(raw_texts, enhance_times, engine_times, truths):
        t = time.perf_counter()
        text = arabic_postprocess(raw) if post else raw
        post_time = time.perf_counter() - t
        cers.append(cer(truth, text))
        wers.append(wer(truth, text))
        total_seconds.append(et + ot + post_time)
    if not cers:
        return {"cer": None, "wer": None, "seconds_per_page": None}
    return {
        "cer": round(sum(cers) / len(cers), 4),
        "wer": round(sum(wers) / len(wers), 4),
        "cer_max": round(max(cers), 4),
        "wer_max": round(max(wers), 4),
        "seconds_per_page": round(sum(total_seconds) / len(total_seconds), 3),
    }


def _run_engine(name: str, pairs: list[tuple[Path, Path]], truths: list[str], args) -> dict:
    info = probe_engine(name)
    info["variants"] = []
    if not info.get("installed"):
        return info
    free = available_ram_gb()
    need = info["min_free_ram_gb"]
    if free is not None and free < need and not args.ignore_ram_guard:
        info["skipped"] = f"RAM guard: needs at least {need:.2f} GB free RAM, only {free:.2f} GB available; not run (no engine substitution)."
        return info
    if name == "paddleocr-vl":
        url = args.paddleocr_vl_url or os.environ.get("MOSS_PADDLEVL_URL")
        if not url:
            info["skipped"] = "PaddleOCR-VL is optional: start its workspace and pass --paddleocr-vl-url (only run when RAM allows)."
            return info
    tempdir = Path(tempfile.mkdtemp(prefix="moss-bench-"))
    try:
        for enhance in (False, True):
            worker = None
            try:
                if name == "waraqa":
                    manifest = json.loads(WARAQA_MANIFEST.read_text(encoding="utf-8"))
                    worker = PythonWorker("waraqa", PYTHON, ROOT / "integration" / "waraqa" / "worker.py",
                                          DATA_DIR / "models" / "waraqa",
                                          [DATA_DIR / "runtimes" / "waraqa-py312" / "site-packages"])
                elif name == "rapidocr":
                    worker = PythonWorker("rapidocr", PYTHON, ROOT / "integration" / "rapidocr-ar" / "worker.py",
                                          DATA_DIR / "models" / "rapidocr-ar",
                                          [DATA_DIR / "runtimes" / "rapidocr-ar-py312" / "site-packages"])
                elif name == "paddleocr-vl":
                    url = args.paddleocr_vl_url or os.environ.get("MOSS_PADDLEVL_URL")
                    worker = PaddleVlClient(url)
                else:
                    exe = _worker_exe()
                    if exe is None:
                        raise RuntimeError("Rust worker executable is not present")
                    worker = RustWorker(exe, DATA_DIR)

                raw_texts, engine_times, enhance_times = [], [], []
                for index, (img_path, _truth_path) in enumerate(pairs):
                    image = _open_image(img_path)
                    et = 0.0
                    if enhance:
                        t0 = time.perf_counter()
                        image = enhance_scan(image)
                        et = time.perf_counter() - t0
                    if isinstance(worker, PythonWorker):
                        # Python workers take an image path.
                        out_path = img_path
                        if enhance:
                            out_path = tempdir / f"{img_path.stem}-enh-{uuid.uuid4().hex[:6]}.png"
                            image.save(out_path, format="PNG")
                        text, ot = worker.ocr(out_path)
                        if out_path != img_path and out_path.exists():
                            out_path.unlink()
                    elif isinstance(worker, PaddleVlClient):
                        text, ot = worker.ocr(image)
                    else:
                        if name == "ocria":
                            text, ot = worker.ocr(image, "ocria")
                        elif name.startswith("paddle") or name.startswith("sq-"):
                            profile = {"paddle": "ar", "paddle-en": "en"}.get(name, name)
                            text, ot = worker.ocr(image, "paddle", profile)
                        else:
                            text, ot = worker.ocr(image, "tesseract", name[5:])
                    raw_texts.append(text)
                    engine_times.append(ot)
                    enhance_times.append(et)
                peak = worker.peak_mb()
                close_note = None
                if peak is None and name == "paddleocr-vl":
                    close_note = "peak RAM not measured for an externally started workspace"
                elif peak is None:
                    close_note = "peak RAM unavailable"
                for post in (False, True):
                    metrics = _evaluate_texts(raw_texts, enhance_times, engine_times, truths, post)
                    info["variants"].append({
                        "enhance_scan": enhance,
                        "arabic_postprocess": post,
                        "pages": len(pairs),
                        "peak_ram_mb": peak,
                        **metrics,
                        **({"note": close_note} if close_note else {}),
                    })
            except Exception as exc:
                for post in (False, True):
                    info["variants"].append({"enhance_scan": enhance, "arabic_postprocess": post,
                                             "pages": len(pairs), "error": str(exc)[:600]})
            finally:
                if worker is not None:
                    worker.close()
    finally:
        try:
            for p in tempdir.glob("*"):
                p.unlink()
            tempdir.rmdir()
        except Exception:
            pass
    return info


def _print_table(results: list[dict]):
    print("\nEngine | Variant (Enhance scan / Arabic post) | Pages | CER | WER | s/page | Peak RAM MB")
    print("-" * 104)
    for r in results:
        if r.get("skipped"):
            print(f"{r['label']} | SKIPPED: {r['skipped']}")
            continue
        if not r.get("variants"):
            print(f"{r['label']} | NOT INSTALLED: {r.get('reason', '')}")
            continue
        for v in r["variants"]:
            variant = f"{'Enhance ON ' if v['enhance_scan'] else 'Enhance OFF'} / {'Arabic post ON ' if v['arabic_postprocess'] else 'Arabic post OFF'}"
            if "error" in v:
                print(f"{r['label']} | {variant} | {v['pages']} | ERROR: {v['error']}")
            else:
                peak = "n/a" if v.get("peak_ram_mb") is None else f"{v['peak_ram_mb']:.0f}"
                print(f"{r['label']} | {variant} | {v['pages']} | {v['cer']:.4f} | {v['wer']:.4f} | {v['seconds_per_page']:.3f} | {peak}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--images", help="Folder of page images (png/jpg/tif/bmp/webp)")
    parser.add_argument("--truth", help="Folder of ground-truth .txt files (default: --images folder)")
    parser.add_argument("--engines", default=",".join(ENGINE_ORDER),
                        help="Comma list of engines to test (default: all supported)")
    parser.add_argument("--out", default=str(ROOT / "work" / "benchmark_phase5_results.json"))
    parser.add_argument("--min-pages", type=int, default=15,
                        help="Require at least this many image/truth pairs (default 15; spec asks for 15-20 pages)")
    parser.add_argument("--allow-fewer", action="store_true", help="Allow fewer than --min-pages (smoke tests only)")
    parser.add_argument("--max-pages", type=int, default=0, help="Limit number of pages processed (0 = all)")
    parser.add_argument("--paddleocr-vl-url", default="", help="Optional already-running PaddleOCR-VL workspace URL")
    parser.add_argument("--ignore-ram-guard", action="store_true", help="Skip the polite free-RAM refusal (not recommended)")
    parser.add_argument("--list-engines", action="store_true", help="Print installed/supported engines and exit")
    args = parser.parse_args(argv)

    if cer is None or wer is None:
        print("ERROR: work/score.py (CER/WER helpers) could not be imported.", file=sys.stderr)
        return 2

    if args.list_engines:
        print(f"Data dir: {DATA_DIR}")
        print(f"Embedded Python: {PYTHON} (exists={PYTHON.is_file()})")
        print(f"Rust worker: {_worker_exe()}")
        for name in ENGINE_ORDER:
            p = probe_engine(name)
            status = "installed" if p["installed"] else f"not installed ({p['reason']})"
            size = "n/a" if p["download_size_bytes"] is None else f"{p['download_size_bytes']/1048576.0:.1f} MiB"
            print(f"{name:14} | {p['label']} | license: {p['license']} | download: {size} | {status}")
        free = available_ram_gb()
        print(f"Available RAM now: {'n/a' if free is None else f'{free:.2f} GB'}")
        return 0

    if not args.images:
        parser.print_help()
        print("\nERROR: --images is required. Provide 15-20 page images plus matching ground-truth .txt files.", file=sys.stderr)
        return 2
    images_dir = Path(args.images)
    truth_dir = Path(args.truth) if args.truth else images_dir
    if not images_dir.is_dir():
        print(f"ERROR: images folder not found: {images_dir}", file=sys.stderr)
        return 2
    if not truth_dir.is_dir():
        print(f"ERROR: ground-truth folder not found: {truth_dir}", file=sys.stderr)
        return 2

    pairs, missing = discover_pages(images_dir, truth_dir)
    if missing:
        print("ERROR: missing ground-truth .txt for:\n  " + "\n  ".join(missing[:20]), file=sys.stderr)
        print("Provide matching <image-stem>.txt transcripts (e.g. from a 15-20 page sample or "
              "https://github.com/OpenITI/OCR_GS_Data). No synthetic ground truth is generated.", file=sys.stderr)
        return 2
    if not pairs:
        print("ERROR: no image + .txt pairs found.", file=sys.stderr)
        return 2
    if len(pairs) < args.min_pages and not args.allow_fewer:
        print(f"ERROR: only {len(pairs)} image/truth pair(s) found; the benchmark asks for "
              f"{args.min_pages}-20 sample pages. Add pages or pass --allow-fewer for a smoke test only.", file=sys.stderr)
        return 2
    if args.max_pages and args.max_pages > 0:
        pairs = pairs[:args.max_pages]
    for _img, truth_path in pairs:
        truth_text = truth_path.read_text(encoding="utf-8-sig")
        if not truth_text.strip():
            print(f"WARNING: ground truth is empty: {truth_path}", file=sys.stderr)
        if "\ufffd" in truth_text:
            print(f"WARNING: ground truth contains U+FFFD replacement characters: {truth_path}", file=sys.stderr)

    truths = [truth_path.read_text(encoding="utf-8-sig") for _img, truth_path in pairs]
    engines = [e.strip() for e in args.engines.split(",") if e.strip()]
    unknown = [e for e in engines if e not in ENGINE_INFO]
    if unknown:
        print(f"ERROR: unknown engine(s): {', '.join(unknown)}. Supported: {', '.join(ENGINE_ORDER)}", file=sys.stderr)
        return 2

    print(f"Benchmarking {len(pairs)} page(s) from {images_dir} against ground truth in {truth_dir}")
    print(f"Reference corpus option: https://github.com/OpenITI/OCR_GS_Data (use your own 15-20 pages when available)")
    results = []
    for name in engines:
        print(f"Running engine: {name} ...", flush=True)
        results.append(_run_engine(name, pairs, truths, args))
    report = {
        "generatedUtc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "imagesDir": str(images_dir),
        "truthDir": str(truth_dir),
        "pages": [img.name for img, _ in pairs],
        "engines": results,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    _print_table(results)
    print(f"\nSaved: {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
