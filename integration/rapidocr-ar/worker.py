"""Persistent CPU-only bridge to RapidOCR with pinned local Arabic ONNX models.

Reads one JSON request per line from stdin and writes one JSON response per line.
The model files and RapidOCR package are local; no download or network access happens.
"""
import json
import os
import sys
import time
import traceback

if hasattr(sys.stdin, "reconfigure"):
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="strict")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("MKL_NUM_THREADS", "2")
os.environ.setdefault("ORT_DISABLE_TELEMETRY", "1")

_model_dir = None
_engine = None


def send(payload):
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def build_engine(model_dir, use_cls=False, lang="arabic", engine_type="onnxruntime"):
    from rapidocr import EngineType, RapidOCR

    engine_map = {
        "onnxruntime": EngineType.ONNXRUNTIME,
        "openvino": getattr(EngineType, "OPENVINO", EngineType.ONNXRUNTIME),
        "paddle": getattr(EngineType, "PADDLE", EngineType.ONNXRUNTIME),
        "torch": getattr(EngineType, "TORCH", EngineType.ONNXRUNTIME),
    }
    selected_engine = engine_map.get(str(engine_type).lower(), EngineType.ONNXRUNTIME)
    params = {
        "Global.use_cls": bool(use_cls),
        "Det.engine_type": selected_engine,
        "Det.model_path": str(model_dir / "detection/v3/det.onnx"),
        "Rec.engine_type": selected_engine,
        "Rec.lang_type": lang,
        "Rec.model_path": str(model_dir / "languages/arabic/rec.onnx"),
        "Rec.rec_keys_path": str(model_dir / "languages/arabic/dict.txt"),
    }
    return RapidOCR(params=params)


def recognize(image, use_cls=False, lang="arabic", engine_type="onnxruntime"):
    global _engine
    started = time.perf_counter()
    if _engine is None:
        _engine = build_engine(_model_dir, use_cls=use_cls, lang=lang, engine_type=engine_type)
    result = _engine(image)
    txts = list(result.txts or [])
    scores = list(result.scores or [])
    boxes = None if result.boxes is None else result.boxes.tolist()
    lines = []
    for index, text in enumerate(txts):
        if not text or not text.strip():
            continue
        x0 = y0 = 0.0
        x1 = y1 = 0.0
        if boxes is not None and index < len(boxes):
            points = boxes[index]
            xs = [float(p[0]) for p in points]
            ys = [float(p[1]) for p in points]
            x0, x1 = min(xs), max(xs)
            y0, y1 = min(ys), max(ys)
        lines.append({
            "text": text,
            "box": [x0, y0, x1, y1],
            "conf": float(scores[index]) if index < len(scores) else 0.0,
        })
    return {
        "ok": True,
        "text": "\n".join(line["text"] for line in lines),
        "lines": lines,
        "seconds": round(time.perf_counter() - started, 3),
    }


def main():
    global _model_dir
    from pathlib import Path

    if len(sys.argv) < 2:
        raise SystemExit("usage: worker.py <model_dir>")
    _model_dir = Path(sys.argv[1])
    from rapidocr.utils.utils import validate_rtl_dependency
    validate_rtl_dependency()
    send({"ok": True, "ready": True})
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
            if request.get("verify"):
                global _engine
                if _engine is None:
                    _engine = build_engine(_model_dir)
                send({"ok": True, "verified": True})
                continue
            send(recognize(
                request["image"],
                use_cls=bool(request.get("use_cls", False)),
                lang=str(request.get("lang", "arabic")),
                engine_type=str(request.get("engine_type", "onnxruntime")),
            ))
        except Exception as exc:
            send({"ok": False, "error": f"{type(exc).__name__}: {exc}",
                  "trace": traceback.format_exc(limit=4)})


if __name__ == "__main__":
    main()
