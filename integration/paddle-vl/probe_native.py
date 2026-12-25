"""Offline, resource-bounded native pipeline probe using verified local models."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import psutil


root = Path(__file__).resolve().parents[2]
process = psutil.Process()
start = time.perf_counter()
result = {"backend": "native", "device": "cpu", "loaded": False}
try:
    from paddleocr import PaddleOCRVL

    pipeline = PaddleOCRVL(
        pipeline_version="v1.8",
        layout_detection_model_dir=str(root / "data/models/pp-doclayoutv4"),
        vl_rec_model_dir=str(root / "data/models/paddleocr-vl-1.8"),
        vl_rec_backend="native",
        device="cpu",
        use_queues=False,
    )
    result["loaded"] = True
except Exception as exc:
    result["error"] = f"{type(exc).__name__}: {exc}"
finally:
    result["seconds"] = round(time.perf_counter() - start, 3)
    result["rss_bytes"] = process.memory_info().rss
    print("MDOCR_PROBE_RESULT=" + json.dumps(result), flush=True)
