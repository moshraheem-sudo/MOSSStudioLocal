"""Cross-platform PaddleOCR-VL-1.8 Web Workbench (PP-DocLayoutV4 + pluggable VLM backend)."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import os
import platform
import re
import shutil
import threading
import time
import urllib.error
import urllib.request
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from output_quality import (
    DEFAULT_MAX_NEW_TOKENS,
    DEFAULT_REPETITION_PENALTY,
    MAX_REPETITION_PENALTY,
    RepetitionDetector,
    TEXT_ONLY_IGNORE_LABELS,
    clamp_repetition_penalty,
    detect_repetition,
    dynamic_max_tokens,
    find_repetition,
    prompt_task_for_label,
    quality_key,
    sanitize_model_text,
    strip_end_tokens,
    strip_special_tokens,
    unique_labels,
)

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
DATA = Path(os.environ.get("PADDLEOCR_WEB_DATA", ROOT / "data")).resolve()
VENDOR = Path(os.environ.get("PADDLEOCR_VENDOR_DIR", ROOT / "vendor")).resolve()

SAMPLE_IMAGE = Path(
    os.environ.get("PADDLEOCR_SAMPLE_IMAGE", ROOT / "samples/sat-page.png")
).resolve()
SAMPLE_PDF = Path(
    os.environ.get(
        "PADDLEOCR_SAMPLE_PDF",
        ROOT / "samples/sat-practice-test-1-math-pages-01-06.pdf",
    )
).resolve()

BACKEND_ALIASES: dict[str, str] = {
    "mlx": "mlx-vlm-server",
    "mlx-vlm": "mlx-vlm-server",
    "mlx-vlm-server": "mlx-vlm-server",
    "vllm": "vllm-server",
    "vllm-server": "vllm-server",
    "sglang": "sglang-server",
    "sglang-server": "sglang-server",
    "fastdeploy": "fastdeploy-server",
    "fastdeploy-server": "fastdeploy-server",
    "llama-cpp": "llama-cpp-server",
    "llama.cpp": "llama-cpp-server",
    "llamacpp": "llama-cpp-server",
    "llama-cpp-server": "llama-cpp-server",
    "native": "native",
}

BACKEND_LABELS: dict[str, str] = {
    "mlx-vlm-server": "MLX Metal",
    "vllm-server": "vLLM",
    "sglang-server": "SGLang",
    "fastdeploy-server": "FastDeploy",
    "llama-cpp-server": "llama.cpp",
    "native": "Native",
}

SERVER_BACKENDS = {
    "mlx-vlm-server",
    "vllm-server",
    "sglang-server",
    "fastdeploy-server",
    "llama-cpp-server",
}


def resolve_backend() -> str:
    raw = (os.environ.get("PADDLEOCR_VL_BACKEND") or "").strip().lower()
    if raw and raw != "auto":
        resolved = BACKEND_ALIASES.get(raw)
        if not resolved:
            supported = ", ".join(sorted(BACKEND_LABELS.keys()))
            raise ValueError(f"Unsupported PADDLEOCR_VL_BACKEND={raw!r}. Choose from: {supported}")
        return resolved

    is_apple_silicon = platform.system() == "Darwin" and platform.machine().lower() in {"arm64", "aarch64"}
    if os.environ.get("PADDLEOCR_VL_URL"):
        return "mlx-vlm-server" if is_apple_silicon else "vllm-server"
    if os.environ.get("PADDLEOCR_MLX_URL"):
        return "mlx-vlm-server"
    return "mlx-vlm-server" if is_apple_silicon else "native"


def resolve_allowed_hosts() -> list[str]:
    raw = (os.environ.get("PADDLEOCR_ALLOWED_HOSTS") or "").strip()
    if raw:
        return [h.strip() for h in raw.split(",") if h.strip()]
    web_host = (os.environ.get("PADDLEOCR_WEB_HOST") or "127.0.0.1").strip()
    if web_host in {"0.0.0.0", "::", "*"}:
        return ["*"]
    hosts = ["127.0.0.1", "localhost"]
    if web_host not in hosts:
        hosts.append(web_host)
    return hosts


VL_BACKEND = resolve_backend()
VL_BACKEND_LABEL = os.environ.get("PADDLEOCR_VL_BACKEND_LABEL") or BACKEND_LABELS[VL_BACKEND]
VL_SERVER_URL = (
    os.environ.get("PADDLEOCR_VL_URL")
    or os.environ.get("PADDLEOCR_MLX_URL")
    or "http://127.0.0.1:8111"
).rstrip("/")
VL_API_KEY = (os.environ.get("PADDLEOCR_VL_API_KEY") or "").strip() or None
PADDLE_DEVICE = (os.environ.get("PADDLEOCR_DEVICE") or "").strip() or None

_DEFAULT_LOCAL_MODEL = ROOT / "models/PaddleOCR-VL-1.8"
_EXPLICIT_MODEL_NAME = (os.environ.get("PADDLEOCR_VL_MODEL_NAME") or "").strip() or None
_EXPLICIT_MODEL_PATH = (os.environ.get("PADDLEOCR_MODEL_PATH") or "").strip() or None

if _EXPLICIT_MODEL_NAME:
    MODEL_NAME: str | None = _EXPLICIT_MODEL_NAME
elif _EXPLICIT_MODEL_PATH:
    MODEL_NAME = _EXPLICIT_MODEL_PATH
elif VL_BACKEND == "mlx-vlm-server":
    MODEL_NAME = str(_DEFAULT_LOCAL_MODEL) if _DEFAULT_LOCAL_MODEL.is_dir() else "PaddlePaddle/PaddleOCR-VL-1.8"
elif VL_BACKEND == "native":
    MODEL_NAME = str(_DEFAULT_LOCAL_MODEL) if _DEFAULT_LOCAL_MODEL.is_dir() else None
else:
    # For remote/external OpenAI-compatible servers (vLLM/SGLang/llama.cpp/FastDeploy),
    # allow auto-discovery from /v1/models unless explicitly configured.
    MODEL_NAME = None

MODEL_LABEL = os.environ.get("PADDLEOCR_MODEL_LABEL", "PaddleOCR-VL-1.8")
PRELOAD = os.environ.get("PADDLEOCR_PRELOAD", "1") != "0"
MAX_BYTES = 32 * 1024 * 1024
MAX_PDF_PAGES = 50
PDF_DPI = int(os.environ.get("PADDLEOCR_PDF_DPI", "180"))
ALLOWED_HOSTS = resolve_allowed_hosts()

LOG = logging.getLogger("uvicorn.error")

VLM_PROMPTS: dict[str, str] = {
    "ocr": "OCR:",
    "spotting": "Spotting:",
    "formula": "Formula Recognition:",
    "table": "Table Recognition:",
    "chart": "Chart Recognition:",
    "seal": "Seal Recognition:",
}
ALL_TASKS = ("parse", *VLM_PROMPTS.keys())

LOC_TAG_RE = re.compile(r"<\|LOC_(\d+)\|>")
# With llama.cpp --special, the EOS token (for example </s>) can follow the final
# LOC token. Accept that trailing end token so real Spotting polygons still parse.
END_TOKEN_RE = re.compile(r"(?:</s>|<\|endoftext\|>|<\|eot_id\|>|<\|im_end\|>|<\|end\|>)\s*$")
SPOTTING_LINE_RE = re.compile(r"^(.*?)((?:<\|LOC_\d+\|>){4,})\s*(?:</s>|<\|endoftext\|>|<\|eot_id\|>|<\|im_end\|>|<\|end\|>)?\s*$")
IMG_SRC_HTML_RE = re.compile(r'(<img\b[^>]*?\bsrc=["\'])(imgs/[^"\']+)(["\'])')
IMG_SRC_MD_RE = re.compile(r"(!\[[^\]]*\]\()(imgs/[^)]+)(\))")

IMAGE_MEDIA_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


class PaddleVL18Engine:
    """Two-stage PaddleOCR-VL-1.8 (PP-DocLayoutV4 + pluggable VLM backend) + direct VLM modes."""

    def __init__(
        self,
        backend: str,
        backend_label: str,
        server_url: str,
        model_name: str | None,
        model_label: str,
        api_key: str | None = None,
        device: str | None = None,
    ) -> None:
        self.backend = backend
        self.backend_label = backend_label
        self.server_url = server_url.rstrip("/")
        self.model_name = model_name
        self.model_label = model_label
        self.api_key = api_key
        self.device = device
        self._discovered_model: str | None = None
        self._pipeline = None
        self._lock = threading.Lock()
        self._loading = False
        self._load_error: str | None = None

    @property
    def uses_server(self) -> bool:
        return self.backend in SERVER_BACKENDS

    @property
    def server_root(self) -> str:
        url = self.server_url.rstrip("/")
        if url.endswith("/v1"):
            return url[:-3].rstrip("/")
        return url

    @property
    def openai_base_url(self) -> str:
        url = self.server_url.rstrip("/")
        if url.endswith("/v1"):
            return url
        return f"{url}/v1"

    @property
    def pipeline_server_url(self) -> str:
        if self.backend == "mlx-vlm-server":
            return f"{self.server_root}/"
        return self.openai_base_url

    @property
    def pipeline_loaded(self) -> bool:
        return self._pipeline is not None

    def _auth_headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = dict(extra or {})
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _probe_models_endpoint(self) -> tuple[bool, bool, str | None, str | None]:
        """Probe OpenAI-compatible GET /v1/models. Returns (reachable, ready, model_id, error)."""
        req = urllib.request.Request(
            f"{self.openai_base_url}/models",
            headers=self._auth_headers(),
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=2.5) as resp:
                raw = resp.read().decode("utf-8", errors="replace").strip()
                data = json.loads(raw) if raw else {}
                items = data.get("data") if isinstance(data, dict) else None
                if isinstance(items, list) and items:
                    loaded_items = [m for m in items if isinstance(m, dict) and m.get("loaded") is True]
                    chosen = loaded_items[0] if loaded_items else items[0]
                    model_id = chosen.get("id") if isinstance(chosen, dict) else None
                    if model_id:
                        self._discovered_model = str(model_id)
                    if any(isinstance(m, dict) and "loaded" in m for m in items):
                        return True, bool(loaded_items), self._discovered_model, None
                    return True, True, self._discovered_model, None
                return True, True, self._discovered_model, None
        except urllib.error.HTTPError as exc:
            # 503 (e.g. llama-server loading model) means server is reachable but not ready yet.
            if exc.code == 503:
                return True, False, None, f"HTTP {exc.code}"
            return False, False, None, f"HTTP {exc.code}"
        except Exception as exc:
            return False, False, None, str(exc)

    def _probe_health_endpoint(self) -> tuple[bool, bool, str | None]:
        """Probe GET /health (supported by mlx_vlm, vLLM, SGLang, llama.cpp)."""
        req = urllib.request.Request(
            f"{self.server_root}/health",
            headers=self._auth_headers(),
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=2.5) as resp:
                raw = resp.read().decode("utf-8", errors="replace").strip()
                if not raw:
                    # vLLM /health returns empty 200 OK when ready.
                    return True, True, None
                try:
                    data = json.loads(raw)
                except ValueError:
                    return True, True, None
                if isinstance(data, dict):
                    if "loaded_models" in data or "model_ready" in data:
                        loaded = bool(data.get("model_ready")) or bool(data.get("loaded_models"))
                        return True, loaded, None
                    status = str(data.get("status") or "").lower()
                    if status in {"ok", "healthy", "ready"}:
                        return True, True, None
                    if status in {"loading", "starting", "loading model"}:
                        return True, False, None
                return True, True, None
        except urllib.error.HTTPError as exc:
            if exc.code == 503:
                return True, False, f"HTTP {exc.code}"
            return False, False, f"HTTP {exc.code}"
        except Exception as exc:
            return False, False, str(exc)

    def vlm_health(self) -> dict:
        if not self.uses_server:
            return {"reachable": True, "ready": True, "backend": self.backend}

        if self.backend == "mlx-vlm-server":
            reachable, ready, err = self._probe_health_endpoint()
            if reachable:
                return {"reachable": True, "ready": ready, "backend": self.backend}
            m_reach, m_ready, _, m_err = self._probe_models_endpoint()
            return {
                "reachable": m_reach,
                "ready": m_ready,
                "backend": self.backend,
                "error": m_err or err,
            }

        m_reach, m_ready, _, m_err = self._probe_models_endpoint()
        if m_reach and m_ready:
            return {"reachable": True, "ready": True, "backend": self.backend}

        h_reach, h_ready, h_err = self._probe_health_endpoint()
        if h_reach:
            return {"reachable": True, "ready": h_ready, "backend": self.backend}

        return {
            "reachable": m_reach,
            "ready": False,
            "backend": self.backend,
            "error": m_err or h_err,
        }

    def resolve_request_model(self) -> str:
        if self.model_name:
            return self.model_name
        if self._discovered_model:
            return self._discovered_model
        _, _, model_id, _ = self._probe_models_endpoint()
        return model_id or self.model_label

    def ensure_pipeline(self) -> None:
        if self._pipeline is not None:
            return
        with self._lock:
            if self._pipeline is not None:
                return
            self._loading = True
            self._load_error = None
            t0 = time.perf_counter()
            try:
                os.environ.setdefault("PADDLE_PDX_MODEL_SOURCE", "BOS")
                os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
                from paddleocr import PaddleOCRVL

                kwargs: dict = {
                    "pipeline_version": "v1.8",
                    "vl_rec_backend": self.backend,
                }
                layout_dir = os.environ.get("PADDLEOCR_LAYOUT_MODEL_PATH", "").strip()
                if layout_dir:
                    if not Path(layout_dir).is_dir():
                        raise FileNotFoundError(f"Layout model directory not found: {layout_dir}")
                    kwargs["layout_detection_model_dir"] = layout_dir
                if self.device:
                    kwargs["device"] = self.device

                if self.uses_server:
                    kwargs["vl_rec_server_url"] = self.pipeline_server_url
                    if self.model_name:
                        kwargs["vl_rec_api_model_name"] = self.model_name
                    if self.api_key:
                        kwargs["vl_rec_api_key"] = self.api_key
                    LOG.info(
                        "Initializing PaddleOCRVL v1.8 (PP-DocLayoutV4 + %s @ %s)",
                        self.backend,
                        self.pipeline_server_url,
                    )
                else:
                    if self.model_name and Path(self.model_name).is_dir():
                        kwargs["vl_rec_model_dir"] = self.model_name
                    LOG.info(
                        "Initializing PaddleOCRVL v1.8 (PP-DocLayoutV4 + native%s)",
                        f" on {self.device}" if self.device else "",
                    )

                self._pipeline = PaddleOCRVL(**kwargs)
                LOG.info("PaddleOCRVL v1.8 ready in %.2fs", time.perf_counter() - t0)
            except Exception as exc:
                self._load_error = str(exc)
                LOG.exception("Failed to initialize PaddleOCRVL v1.8")
                raise
            finally:
                self._loading = False

    def _blocks_to_raw_text(self, res) -> str:
        blocks = res.get("parsing_res_list") if hasattr(res, "get") else None
        if not blocks:
            return ""
        parts: list[str] = []
        for blk in blocks:
            content = getattr(blk, "content", None)
            if content is None and isinstance(blk, dict):
                content = blk.get("block_content") or blk.get("content")
            if content:
                text = strip_special_tokens(str(content)).strip()
                if text:
                    parts.append(text)
        return "\n\n".join(parts).strip()

    def _call_server_once(
        self,
        image_path: Path,
        prompt: str,
        max_tokens: int,
        repetition_penalty: float,
        timeout: int = 300,
    ) -> dict:
        """Stream one chat completion over SSE and stop on degenerate repetition."""
        b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
        payload = {
            "model": self.resolve_request_model(),
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
            "temperature": 0.0,
            "max_tokens": int(max_tokens),
            "stream": True,
            "stream_options": {"include_usage": True},
            "repetition_penalty": repetition_penalty,
            "repeat_penalty": repetition_penalty,
            "repeat_last_n": 128,
        }
        req = urllib.request.Request(
            f"{self.openai_base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=self._auth_headers({"Content-Type": "application/json", "Accept": "text/event-stream"}),
            method="POST",
        )
        detector = RepetitionDetector()
        pieces: list[str] = []
        raw_text = ""
        gen_tokens = 0
        finish_reason: str | None = None
        stopped = False
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                content_type = ""
                try:
                    content_type = (resp.headers.get("Content-Type") or "").lower()
                except Exception:
                    content_type = ""
                if "application/json" in content_type:
                    body = resp.read().decode("utf-8", errors="replace")
                    data = json.loads(body)
                    choices = data.get("choices") or []
                    raw_text = (choices[0].get("message", {}).get("content", "") if choices else "").strip()
                    usage = data.get("usage") or {}
                    gen_tokens = int(usage.get("completion_tokens") or 0)
                    if choices:
                        finish_reason = choices[0].get("finish_reason")
                    if detect_repetition(raw_text):
                        stopped = True
                        detector.triggered = True
                else:
                    for raw_line in resp:
                        line = raw_line.decode("utf-8", errors="replace").strip() if isinstance(raw_line, bytes) else str(raw_line).strip()
                        if not line or line.startswith(":"):
                            continue
                        if line.startswith("data:"):
                            data_text = line[5:].strip()
                        elif line.startswith("{"):
                            data_text = line
                        else:
                            continue
                        if data_text == "[DONE]":
                            break
                        try:
                            event = json.loads(data_text)
                        except json.JSONDecodeError:
                            continue
                        error = event.get("error") if isinstance(event, dict) else None
                        if error:
                            detail = error.get("message") if isinstance(error, dict) else str(error)
                            raise HTTPException(502, f"VLM server ({self.backend_label}) error: {detail}")
                        choices = event.get("choices") or []
                        if choices and isinstance(choices[0], dict):
                            choice = choices[0]
                            delta = choice.get("delta")
                            if isinstance(delta, dict):
                                piece = delta.get("content") or ""
                            else:
                                piece = choice.get("text") or ""
                                if not piece and isinstance(choice.get("message"), dict):
                                    piece = choice.get("message", {}).get("content") or ""
                            if piece:
                                pieces.append(str(piece))
                                raw_text = "".join(pieces)
                                if str(piece).strip():
                                    gen_tokens += 1
                            reason = choice.get("finish_reason")
                            if reason:
                                finish_reason = str(reason)
                        usage = event.get("usage") or {}
                        if isinstance(usage, dict) and usage.get("completion_tokens"):
                            gen_tokens = int(usage.get("completion_tokens") or gen_tokens)
                        timings = event.get("timings") or {}
                        if isinstance(timings, dict) and timings.get("predicted_n"):
                            gen_tokens = int(timings.get("predicted_n") or gen_tokens)
                        if detector.check(raw_text):
                            stopped = True
                            raw_text = detector.trim_trailing(raw_text)
                            break
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                502,
                f"VLM server ({self.backend_label}) request failed: {exc}",
            ) from exc
        elapsed = max(0.0, time.perf_counter() - t0)
        if stopped and not raw_text:
            raw_text = detector.trim_trailing("".join(pieces))
        return {
            "raw_text": raw_text,
            "generation_tokens": gen_tokens,
            "finish_reason": finish_reason,
            "repetition_stopped": stopped,
            "elapsed_seconds": elapsed,
        }

    def _generate_vlm_once(
        self,
        image_path: Path,
        task: str,
        max_tokens: int,
        repetition_penalty: float,
    ) -> dict:
        """Run one VLM request for a direct mode or a retried layout region."""
        if task not in VLM_PROMPTS:
            raise HTTPException(400, f"Unsupported task: {task}")
        if self.uses_server:
            return self._call_server_once(
                image_path,
                VLM_PROMPTS[task],
                max_tokens,
                repetition_penalty,
            )
        self.ensure_pipeline()
        with self._lock:
            t0 = time.perf_counter()
            try:
                pages = list(
                    self._pipeline.predict(
                        str(image_path),
                        use_layout_detection=False,
                        prompt_label=task,
                        max_new_tokens=int(max_tokens),
                        repetition_penalty=repetition_penalty,
                    )
                )
            except Exception as exc:
                raise HTTPException(502, f"Native PaddleOCR-VL inference failed: {exc}") from exc
            elapsed = time.perf_counter() - t0
        if not pages:
            raise HTTPException(500, "PaddleOCR-VL-1.8 native backend returned no output.")
        res = pages[0]
        raw_text = self._blocks_to_raw_text(res)
        # Native spotting keeps resolved text boxes separately from the raw blocks.
        spotting_text = ""
        if task == "spotting":
            spotting_res = res.get("spotting_res") if hasattr(res, "get") else None
            if isinstance(spotting_res, dict) and spotting_res.get("rec_texts"):
                spotting_text = "\n".join(str(t).strip() for t in (spotting_res.get("rec_texts") or []) if str(t).strip())
        return {
            "raw_text": raw_text,
            "spotting_text": spotting_text,
            "generation_tokens": 0,
            "finish_reason": None,
            "repetition_stopped": False,
            "elapsed_seconds": elapsed,
            "pipeline_result": res,
        }

    def _run_full_parse_impl(
        self,
        image_path: Path,
        out_dir: Path,
        asset_url_prefix: str,
        *,
        repetition_penalty: float = DEFAULT_REPETITION_PENALTY,
        max_tokens: int = DEFAULT_MAX_NEW_TOKENS,
        ignore_figures: bool = False,
    ) -> dict:
        self.ensure_pipeline()
        penalty = clamp_repetition_penalty(repetition_penalty)

        if out_dir.exists():
            shutil.rmtree(out_dir, ignore_errors=True)
        out_dir.mkdir(parents=True, exist_ok=True)

        with Image.open(image_path) as img:
            width, height = img.size

        base_ignore = []
        try:
            base_ignore = list(getattr(self._pipeline, "markdown_ignore_labels", []) or [])
        except Exception:
            base_ignore = []
        ignore_labels = unique_labels(base_ignore)
        if ignore_figures:
            ignore_labels = unique_labels([*ignore_labels, *TEXT_ONLY_IGNORE_LABELS])
        budget = dynamic_max_tokens(width, height, "parse", max_tokens)

        predict_kwargs: dict = {
            "repetition_penalty": penalty,
            "max_new_tokens": budget,
        }
        if ignore_labels:
            predict_kwargs["markdown_ignore_labels"] = ignore_labels

        with self._lock:
            t0 = time.perf_counter()
            try:
                pages = list(self._pipeline.predict(str(image_path), **predict_kwargs))
            except Exception as exc:
                raise HTTPException(502, f"PaddleOCR-VL Document Parsing failed: {exc}") from exc
            elapsed = time.perf_counter() - t0
            if not pages:
                raise HTTPException(500, "PaddleOCR-VL-1.8 returned no pages.")
            res = pages[0]
            try:
                res.save_to_markdown(save_path=str(out_dir))
                res.save_to_json(save_path=str(out_dir))
            except Exception:
                try:
                    res.save_to_json(save_path=str(out_dir))
                    res.save_to_markdown(save_path=str(out_dir))
                except Exception:
                    # Keep any output already written so partial results survive.
                    pass

        blocks = res.get("parsing_res_list") if hasattr(res, "get") else []
        retry_events: list[dict] = []
        retry_tokens = 0
        repetition_detected = False
        repetition_stopped = False
        partial_regions: list[int] = []
        changed_blocks = False

        def clean_markdown_file() -> tuple[str, dict]:
            md_files = sorted(out_dir.glob("*.md"))
            json_files = sorted(out_dir.glob("*_res.json"))
            text = md_files[0].read_text(encoding="utf-8") if md_files else ""
            cleaned = strip_special_tokens(text).strip()
            if md_files and cleaned != text:
                md_files[0].write_text(cleaned, encoding="utf-8")
            parsed = json.loads(json_files[0].read_text(encoding="utf-8")) if json_files else {}
            return cleaned, parsed

        raw_md, parsed_json = clean_markdown_file()

        # Region-level guard: if a layout block degenerated, retry that region once
        # with a higher repetition penalty, a lower token budget, and a slightly
        # expanded crop. Keep whichever text is better and flag a still-bad partial.
        def block_field(block, name: str, default=None):
            if isinstance(block, dict):
                return block.get(name, default)
            return getattr(block, name, default)

        def set_block_content(block, value: str) -> bool:
            try:
                if isinstance(block, dict):
                    block["block_content"] = value
                    block["content"] = value
                else:
                    setattr(block, "content", value)
                return True
            except Exception:
                return False

        if blocks:
            with Image.open(image_path) as page_img:
                page_rgb = page_img.convert("RGB")
                region_limit = min(len(blocks), 12)
                for idx, block in enumerate(list(blocks)[:region_limit]):
                    block_label = str(block_field(block, "label", "") or block_field(block, "block_label", "") or "text")
                    if ignore_figures and block_label.lower() in TEXT_ONLY_IGNORE_LABELS:
                        continue
                    content = str(block_field(block, "content", "") or block_field(block, "block_content", "") or "")
                    cleaned_content = strip_special_tokens(content).strip()
                    span = find_repetition(cleaned_content)
                    if span is None:
                        continue
                    repetition_detected = True
                    bbox = block_field(block, "bbox", None) or block_field(block, "block_bbox", None)
                    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
                        partial_regions.append(idx + 1)
                        continue
                    x1, y1, x2, y2 = [float(v) for v in bbox]
                    bw, bh = max(1.0, x2 - x1), max(1.0, y2 - y1)
                    pad_x, pad_y = max(4.0, bw * 0.04), max(4.0, bh * 0.04)
                    crop_box = (
                        max(0, int(x1 - pad_x)),
                        max(0, int(y1 - pad_y)),
                        min(width, int(x2 + pad_x) + 1),
                        min(height, int(y2 + pad_y) + 1),
                    )
                    if crop_box[2] - crop_box[0] < 4 or crop_box[3] - crop_box[1] < 4:
                        partial_regions.append(idx + 1)
                        continue
                    crop_path = out_dir / f"_retry_region_{idx + 1}.png"
                    try:
                        page_rgb.crop(crop_box).save(crop_path, format="PNG")
                        retry_penalty = clamp_repetition_penalty(penalty + 0.04)
                        retry_budget = max(64, min(budget, int(budget * 0.6)))
                        retry_task = prompt_task_for_label(block_label)
                        retry_res = self._generate_vlm_once(
                            crop_path,
                            retry_task,
                            retry_budget,
                            retry_penalty,
                        )
                        retry_raw = strip_special_tokens(retry_res.get("raw_text", "")).strip()
                        original_text = cleaned_content
                        best_text = original_text
                        if retry_raw and quality_key(retry_raw) < quality_key(original_text):
                            best_text = retry_raw
                        still_bad = find_repetition(best_text) is not None
                        if best_text != original_text and set_block_content(block, best_text):
                            changed_blocks = True
                        retry_tokens += int(retry_res.get("generation_tokens") or 0)
                        if retry_res.get("repetition_stopped"):
                            repetition_stopped = True
                        retry_events.append(
                            {
                                "region": idx + 1,
                                "label": block_label,
                                "prompt": retry_task,
                                "retry_penalty": retry_penalty,
                                "retry_max_tokens": retry_budget,
                                "improved": best_text != original_text,
                                "still_repeating": still_bad,
                            }
                        )
                        if still_bad:
                            partial_regions.append(idx + 1)
                    except HTTPException:
                        partial_regions.append(idx + 1)
                    except Exception:
                        partial_regions.append(idx + 1)
                    finally:
                        try:
                            crop_path.unlink(missing_ok=True)
                        except Exception:
                            pass
        if changed_blocks:
            try:
                with self._lock:
                    res.save_to_markdown(save_path=str(out_dir))
                    res.save_to_json(save_path=str(out_dir))
                raw_md, parsed_json = clean_markdown_file()
            except Exception:
                # Keep the already-saved output if a second serialization is unsupported.
                raw_md, parsed_json = clean_markdown_file()

        imgs_dir = out_dir / "imgs"
        saved_imgs = (
            {p.name: f"{asset_url_prefix}/imgs/{p.name}" for p in imgs_dir.iterdir() if p.is_file()}
            if imgs_dir.is_dir()
            else {}
        )
        rendered_md = rewrite_image_urls(raw_md, asset_url_prefix)

        text_only_drop = set(TEXT_ONLY_IGNORE_LABELS) if ignore_figures else set()
        regions: list[dict] = []
        for idx, block in enumerate(parsed_json.get("parsing_res_list", [])):
            label = str(block.get("block_label") or "text")
            if label.lower() in text_only_drop:
                continue
            content = strip_special_tokens(str(block.get("block_content") or "")).strip()
            if content and find_repetition(content) is not None and idx + 1 not in partial_regions:
                partial_regions.append(idx + 1)
            quad = block.get("block_quad")
            bbox = block.get("block_bbox")
            points: list[list[float]] = []

            if isinstance(quad, list) and len(quad) >= 4:
                points = [[round(float(pt[0]), 1), round(float(pt[1]), 1)] for pt in quad]
            elif isinstance(bbox, list) and len(bbox) == 4:
                x1, y1, x2, y2 = [round(float(v), 1) for v in bbox]
                points = [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]

            image_url = None
            if isinstance(bbox, list) and len(bbox) == 4:
                ix1, iy1, ix2, iy2 = [int(round(float(v))) for v in bbox]
                candidate = f"img_in_{label}_box_{ix1}_{iy1}_{ix2}_{iy2}.jpg"
                if candidate in saved_imgs:
                    image_url = saved_imgs[candidate]
                else:
                    suffix = f"_{ix1}_{iy1}_{ix2}_{iy2}."
                    for fname, url in saved_imgs.items():
                        if suffix in fname:
                            image_url = url
                            break

            regions.append(
                {
                    "index": idx + 1,
                    "order": block.get("block_order"),
                    "label": label,
                    "text": content,
                    "points": points,
                    "bbox": bbox,
                    "image_url": image_url,
                }
            )

        any_partial = bool(partial_regions) or detect_repetition(raw_md)
        return {
            "task": "parse",
            "model": f"{self.model_label} + PP-DocLayoutV4 ({self.backend_label})",
            "text": raw_md,
            "markdown": rendered_md,
            "regions": regions,
            "cropped_images": list(saved_imgs.values()),
            "image_width": int(parsed_json.get("width") or width),
            "image_height": int(parsed_json.get("height") or height),
            "elapsed_seconds": round(elapsed, 3),
            "generation_tokens": retry_tokens,
            "generation_tps": 0.0,
            "max_new_tokens": budget,
            "repetition_penalty": penalty,
            "repetition_detected": repetition_detected or any_partial,
            "repetition_stopped": repetition_stopped,
            "retried": bool(retry_events),
            "retried_regions": retry_events,
            "partial": any_partial,
            "partial_regions": sorted(set(partial_regions)),
            "ignore_figures": bool(ignore_figures),
        }

    def run_full_parse(
        self,
        image_path: Path,
        out_dir: Path,
        asset_url_prefix: str,
        *,
        repetition_penalty: float = DEFAULT_REPETITION_PENALTY,
        max_tokens: int = DEFAULT_MAX_NEW_TOKENS,
        ignore_figures: bool = False,
    ) -> dict:
        return self._run_full_parse_impl(
            image_path,
            out_dir,
            asset_url_prefix,
            repetition_penalty=repetition_penalty,
            max_tokens=max_tokens,
            ignore_figures=ignore_figures,
        )

    def _run_vlm_direct_impl(
        self,
        image_path: Path,
        task: str,
        max_tokens: int = DEFAULT_MAX_NEW_TOKENS,
        repetition_penalty: float = DEFAULT_REPETITION_PENALTY,
    ) -> dict:
        if task not in VLM_PROMPTS:
            raise HTTPException(400, f"Unsupported task: {task}")

        with Image.open(image_path) as img:
            width, height = img.size

        penalty = clamp_repetition_penalty(repetition_penalty)
        budget = dynamic_max_tokens(width, height, task, max_tokens)
        first = self._generate_vlm_once(image_path, task, budget, penalty)
        first_raw = first.get("raw_text", "")
        if task == "spotting":
            first_for_check = strip_special_tokens(first_raw, keep_loc=True)
        else:
            first_for_check = strip_special_tokens(first_raw)
        first_bad = bool(first.get("repetition_stopped")) or detect_repetition(first_for_check)

        chosen = first
        chosen_raw = first_raw
        detected = first_bad
        stopped = bool(first.get("repetition_stopped"))
        retried = False
        retry_meta = None
        if first_bad:
            retried = True
            retry_penalty = clamp_repetition_penalty(penalty + 0.04)
            retry_budget = max(64, int(budget * 0.75))
            retry = self._generate_vlm_once(image_path, task, retry_budget, retry_penalty)
            retry_raw = retry.get("raw_text", "")
            retry_check = (
                strip_special_tokens(retry_raw, keep_loc=True)
                if task == "spotting"
                else strip_special_tokens(retry_raw)
            )
            if quality_key(retry_check) < quality_key(first_for_check):
                chosen = retry
                chosen_raw = retry_raw
            stopped = stopped or bool(retry.get("repetition_stopped"))
            retry_meta = {
                "repetition_penalty": retry_penalty,
                "max_new_tokens": retry_budget,
                "improved": chosen is not first,
                "still_repeating": detect_repetition(
                    strip_special_tokens(chosen_raw, keep_loc=task == "spotting")
                ),
            }

        spotting_text = chosen.get("spotting_text", "")
        raw_clean = strip_special_tokens(chosen_raw, keep_loc=(task == "spotting"))
        regions: list[dict] = []
        markdown_text = ""
        if task == "spotting":
            spotting_res = chosen.get("pipeline_result")
            if spotting_res is not None and hasattr(spotting_res, "get"):
                native_spotting = spotting_res.get("spotting_res")
                if isinstance(native_spotting, dict) and native_spotting.get("rec_texts") and native_spotting.get("rec_polys"):
                    texts = native_spotting.get("rec_texts") or []
                    polys = native_spotting.get("rec_polys") or []
                    clean_lines: list[str] = []
                    for txt, poly in zip(texts, polys):
                        clean = strip_special_tokens(str(txt)).strip()
                        if not clean:
                            continue
                        clean_lines.append(clean)
                        pts = [[round(float(p[0]), 1), round(float(p[1]), 1)] for p in poly]
                        if len(pts) >= 3:
                            regions.append(
                                {
                                    "index": len(regions) + 1,
                                    "label": "text",
                                    "text": clean,
                                    "points": pts,
                                    "image_url": None,
                                }
                            )
                    markdown_text = "\n\n".join(clean_lines)
                    if not raw_clean:
                        raw_clean = markdown_text
                else:
                    regions, markdown_text = parse_spotting_output(raw_clean, width, height)
            else:
                regions, markdown_text = parse_spotting_output(raw_clean, width, height)
        else:
            markdown_text = strip_special_tokens(raw_clean)

        final_text = strip_special_tokens(markdown_text if task == "spotting" else raw_clean)
        still_bad = detect_repetition(final_text)
        any_partial = bool(still_bad)
        gen_tokens = int(chosen.get("generation_tokens") or 0)
        elapsed = float(first.get("elapsed_seconds") or 0.0)
        if chosen is not first:
            elapsed += float(chosen.get("elapsed_seconds") or 0.0)
        else:
            elapsed += (0.0 if retry_meta is None else 0.0)
        if retry_meta is not None:
            # Include retry timing when available without changing the public shape.
            elapsed = max(elapsed, float(first.get("elapsed_seconds") or 0.0))
        tps = round(gen_tokens / elapsed, 1) if elapsed > 0 and gen_tokens > 0 else 0.0
        return {
            "task": task,
            "model": f"{self.model_label} ({self.backend_label})",
            "text": final_text,
            "markdown": final_text if task == "spotting" else markdown_text,
            "regions": regions,
            "cropped_images": [],
            "image_width": width,
            "image_height": height,
            "elapsed_seconds": round(elapsed, 3),
            "generation_tokens": gen_tokens,
            "generation_tps": tps,
            "max_new_tokens": budget,
            "repetition_penalty": penalty,
            "repetition_detected": bool(detected or any_partial),
            "repetition_stopped": bool(stopped),
            "retried": retried,
            "retry": retry_meta,
            "partial": any_partial,
            "partial_regions": [1] if any_partial else [],
        }

    def _run_vlm_native(self, image_path: Path, task: str, max_tokens: int, repetition_penalty: float = DEFAULT_REPETITION_PENALTY) -> dict:
        return self._run_vlm_direct_impl(image_path, task, max_tokens, repetition_penalty)

    def run_vlm_direct(
        self,
        image_path: Path,
        task: str,
        max_tokens: int = DEFAULT_MAX_NEW_TOKENS,
        repetition_penalty: float = DEFAULT_REPETITION_PENALTY,
    ) -> dict:
        return self._run_vlm_direct_impl(image_path, task, max_tokens, repetition_penalty)


def rewrite_image_urls(markdown: str, asset_url_prefix: str) -> str:
    prefix = asset_url_prefix.rstrip("/")
    updated = IMG_SRC_HTML_RE.sub(rf"\1{prefix}/\2\3", markdown)
    updated = IMG_SRC_MD_RE.sub(rf"\1{prefix}/\2\3", updated)
    return updated


def parse_spotting_output(
    raw_text: str,
    width: int,
    height: int,
) -> tuple[list[dict], str]:
    regions: list[dict] = []
    clean_lines: list[str] = []

    for line in raw_text.splitlines():
        line = END_TOKEN_RE.sub("", line.rstrip())
        match = SPOTTING_LINE_RE.match(line)
        if not match:
            stripped = LOC_TAG_RE.sub("", line).strip()
            if stripped:
                clean_lines.append(stripped)
            continue

        text = match.group(1).strip()
        coords = [int(v) for v in LOC_TAG_RE.findall(match.group(2))]
        points: list[list[float]] = []

        if len(coords) >= 6 and len(coords) % 2 == 0:
            for i in range(0, len(coords), 2):
                x = round(coords[i] / 1000.0 * width, 1)
                y = round(coords[i + 1] / 1000.0 * height, 1)
                points.append([x, y])
        elif len(coords) == 4:
            x1 = round(coords[0] / 1000.0 * width, 1)
            y1 = round(coords[1] / 1000.0 * height, 1)
            x2 = round(coords[2] / 1000.0 * width, 1)
            y2 = round(coords[3] / 1000.0 * height, 1)
            points = [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]

        if text:
            clean_lines.append(text)
            if points:
                regions.append(
                    {
                        "index": len(regions) + 1,
                        "label": "text",
                        "text": text,
                        "points": points,
                        "image_url": None,
                    }
                )

    return regions, "\n\n".join(clean_lines)


def render_pdf_pages(pdf_path: Path, pages_dir: Path) -> int:
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise HTTPException(500, "pypdfium2 is not installed; cannot render PDF pages.") from exc

    scale = PDF_DPI / 72.0
    try:
        doc = pdfium.PdfDocument(str(pdf_path))
    except Exception as exc:
        raise HTTPException(400, f"Could not read PDF file: {exc}") from exc

    try:
        total = min(len(doc), MAX_PDF_PAGES)
        if total == 0:
            raise HTTPException(400, "PDF contains no renderable pages.")
        for idx in range(total):
            page = doc[idx]
            try:
                bitmap = page.render(scale=scale)
                bitmap.to_pil().convert("RGB").save(
                    pages_dir / f"page-{idx + 1:05d}.png",
                    format="PNG",
                )
            finally:
                page.close()
        return total
    finally:
        doc.close()


def create_session_from_bytes(data: bytes, filename: str, request: Request) -> dict:
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File exceeds the 32 MB limit.")
    if not data:
        raise HTTPException(400, "Uploaded file is empty.")

    digest = hashlib.sha256(data).hexdigest()
    sessions_by_hash: dict[str, Path] = request.app.state.sessions_by_hash
    lock: threading.Lock = request.app.state.session_lock

    with lock:
        existing = sessions_by_hash.get(digest)
        if existing and (existing / "meta.json").is_file():
            meta = json.loads((existing / "meta.json").read_text(encoding="utf-8"))
            return {**meta, "filename": filename, "cached": True}

        sid = uuid4().hex
        folder = DATA / sid
        pages_dir = folder / "pages"
        pages_dir.mkdir(parents=True, exist_ok=True)

        if b"%PDF-" in data[:1024]:
            pdf_path = folder / "input.pdf"
            pdf_path.write_bytes(data)
            try:
                page_count = render_pdf_pages(pdf_path, pages_dir)
            except Exception:
                shutil.rmtree(folder, ignore_errors=True)
                raise
            kind = "pdf"
        else:
            try:
                with Image.open(io.BytesIO(data)) as img:
                    if img.width * img.height > 40_000_000:
                        raise HTTPException(413, "Image exceeds the 40-megapixel limit.")
                    img = ImageOps.exif_transpose(img).convert("RGB")
                    img.save(pages_dir / "page-00001.png", format="PNG")
            except HTTPException:
                shutil.rmtree(folder, ignore_errors=True)
                raise
            except Exception as exc:
                shutil.rmtree(folder, ignore_errors=True)
                raise HTTPException(400, "Please upload a valid PNG, JPG, WebP image, or PDF file.") from exc
            page_count = 1
            kind = "image"

        meta = {
            "id": sid,
            "filename": filename,
            "kind": kind,
            "page_count": page_count,
            "sha256": digest,
        }
        (folder / "meta.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        sessions_by_hash[digest] = folder
        return meta


engine = PaddleVL18Engine(
    backend=VL_BACKEND,
    backend_label=VL_BACKEND_LABEL,
    server_url=VL_SERVER_URL,
    model_name=MODEL_NAME,
    model_label=MODEL_LABEL,
    api_key=VL_API_KEY,
    device=PADDLE_DEVICE,
)


def _preload_worker() -> None:
    if engine.uses_server:
        for _ in range(90):
            if engine.vlm_health()["ready"]:
                break
            time.sleep(1.0)
    try:
        engine.ensure_pipeline()
    except Exception:
        # Error is already recorded on engine._load_error and logged; retry on demand.
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    DATA.mkdir(parents=True, exist_ok=True)
    app.state.session_lock = threading.Lock()
    app.state.sessions_by_hash = {}
    for meta_file in DATA.glob("*/meta.json"):
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            if meta.get("sha256") and (meta_file.parent / "pages/page-00001.png").is_file():
                app.state.sessions_by_hash[meta["sha256"]] = meta_file.parent
        except Exception:
            continue

    if PRELOAD:
        threading.Thread(
            target=_preload_worker,
            name="paddleocr-vl18-preload",
            daemon=True,
        ).start()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
if VENDOR.is_dir():
    app.mount("/vendor", StaticFiles(directory=VENDOR), name="vendor")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
def health():
    vlm = engine.vlm_health()
    return {
        "status": "ok",
        "backend": engine.backend,
        "backend_label": engine.backend_label,
        "device": engine.device or "auto",
        "model": engine.model_name or engine._discovered_model or engine.model_label,
        "model_label": engine.model_label,
        "pipeline_version": "v1.8",
        "layout_model": "PP-DocLayoutV4",
        "model_loaded": engine.pipeline_loaded and vlm["ready"],
        "pipeline_loaded": engine.pipeline_loaded,
        "vlm_ready": vlm["ready"],
        "mlx_ready": vlm["ready"],
        "loading": engine._loading or (vlm["reachable"] and not vlm["ready"]),
        "load_error": engine._load_error,
        "tasks": list(ALL_TASKS),
        "samples": {
            "sat_image": SAMPLE_IMAGE.is_file(),
            "sat_pdf": SAMPLE_PDF.is_file(),
        },
    }


@app.post("/api/sessions")
def create_session(request: Request, file: Annotated[UploadFile, File()]):
    filename = Path(file.filename or "upload.png").name
    data = file.file.read(MAX_BYTES + 1)
    return create_session_from_bytes(data, filename, request)


@app.post("/api/samples/{kind}")
def create_sample_session(kind: str, request: Request):
    mapping = {
        "sat-image": SAMPLE_IMAGE,
        "sat-pdf": SAMPLE_PDF,
    }
    path = mapping.get(kind)
    if path is None or not path.is_file():
        raise HTTPException(404, f"Sample file unavailable: {kind}")
    return create_session_from_bytes(path.read_bytes(), path.name, request)


def get_session_dir(session_id: UUID) -> Path:
    folder = DATA / session_id.hex
    if not (folder / "meta.json").is_file():
        raise HTTPException(404, "Session not found. Please upload the file again.")
    return folder


@app.get("/api/sessions/{session_id}/pages/{page}.png")
def get_page_image(session_id: UUID, page: int):
    folder = get_session_dir(session_id)
    img = folder / "pages" / f"page-{page:05d}.png"
    if page < 1 or not img.is_file():
        raise HTTPException(404, "Page image not found.")
    return FileResponse(img, media_type="image/png")


@app.get("/api/sessions/{session_id}/assets/{page_tag}/{asset_path:path}")
def get_parsed_asset(session_id: UUID, page_tag: str, asset_path: str):
    if not re.fullmatch(r"p\d{5}", page_tag):
        raise HTTPException(400, "Invalid page identifier.")
    folder = get_session_dir(session_id)
    root = (folder / f"parsed-{page_tag}").resolve()
    target = (root / asset_path).resolve()
    media_type = IMAGE_MEDIA_TYPES.get(target.suffix.lower())
    if not target.is_relative_to(root) or not target.is_file() or media_type is None:
        raise HTTPException(404, "Cropped image asset not found.")
    return FileResponse(target, media_type=media_type)


@app.get("/api/sessions/{session_id}/export-zip")
def export_session_zip(session_id: UUID, task: str = "parse"):
    folder = get_session_dir(session_id)
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    base = Path(meta.get("filename") or "result").stem
    buf = io.BytesIO()
    md_parts: list[str] = []

    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for page in range(1, int(meta.get("page_count", 1)) + 1):
            cache_file = folder / f"ocr-v18-p{page:05d}-{task}.json"
            if not cache_file.is_file():
                continue
            data = json.loads(cache_file.read_text(encoding="utf-8"))
            text = data.get("text") or ""
            if int(meta.get("page_count", 1)) > 1:
                md_parts.append(f"<!-- Page {page} -->\n{text}")
            else:
                md_parts.append(text)
            imgs_dir = folder / f"parsed-p{page:05d}" / "imgs"
            if imgs_dir.is_dir():
                for img_file in sorted(imgs_dir.iterdir()):
                    if img_file.is_file():
                        zf.write(img_file, arcname=f"imgs/{img_file.name}")
        zf.writestr(f"{base}.md", "\n\n---\n\n".join(md_parts))

    buf.seek(0)
    headers = {"Content-Disposition": f'attachment; filename="{base}-paddleocr-vl18.zip"'}
    return StreamingResponse(buf, media_type="application/zip", headers=headers)


class OcrRequest(BaseModel):
    page: int = Field(default=1, ge=1)
    task: str = Field(default="parse")
    max_tokens: int = Field(default=DEFAULT_MAX_NEW_TOKENS, ge=64, le=8192)
    repetition_penalty: float = Field(default=DEFAULT_REPETITION_PENALTY)
    ignore_figures: bool = Field(default=False)
    force: bool = Field(default=False)


@app.post("/api/sessions/{session_id}/ocr")
def run_ocr(session_id: UUID, payload: OcrRequest):
    if payload.task not in ALL_TASKS:
        raise HTTPException(400, f"Unsupported task: {payload.task}")
    folder = get_session_dir(session_id)
    img_path = folder / "pages" / f"page-{payload.page:05d}.png"
    if not img_path.is_file():
        raise HTTPException(404, f"Page {payload.page} not found.")

    penalty = clamp_repetition_penalty(payload.repetition_penalty)
    uses_defaults = (
        not payload.ignore_figures
        and abs(penalty - DEFAULT_REPETITION_PENALTY) < 1e-9
        and int(payload.max_tokens) == DEFAULT_MAX_NEW_TOKENS
    )
    cache_file = folder / f"ocr-v18-p{payload.page:05d}-{payload.task}.json"
    if not payload.force and uses_defaults and cache_file.is_file():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            cached["cached"] = True
            return cached
        except Exception:
            pass

    if payload.task == "parse":
        page_tag = f"p{payload.page:05d}"
        out_dir = folder / f"parsed-{page_tag}"
        asset_prefix = f"/api/sessions/{session_id.hex}/assets/{page_tag}"
        result = engine.run_full_parse(
            img_path,
            out_dir=out_dir,
            asset_url_prefix=asset_prefix,
            repetition_penalty=penalty,
            max_tokens=payload.max_tokens,
            ignore_figures=payload.ignore_figures,
        )
    else:
        result = engine.run_vlm_direct(
            img_path,
            task=payload.task,
            max_tokens=payload.max_tokens,
            repetition_penalty=penalty,
        )

    result["page"] = payload.page
    result["cached"] = False
    result.setdefault("repetition_penalty", penalty)
    result.setdefault("ignore_figures", bool(payload.ignore_figures))
    cache_file.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result
