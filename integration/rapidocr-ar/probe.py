"""Offline Arabic PP-OCRv3 ONNX probe through RapidOCR's original pipeline."""
import json
import time
from pathlib import Path

from rapidocr import EngineType, RapidOCR

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "data" / "models" / "rapidocr-ar"
IMAGE = ROOT / "work" / "pdf-fixtures" / "arabic-offline.png"
params = {
    "Global.use_cls": False,
    "Det.engine_type": EngineType.ONNXRUNTIME,
    "Det.model_path": str(MODELS / "detection/v3/det.onnx"),
    "Rec.engine_type": EngineType.ONNXRUNTIME,
    "Rec.lang_type": "arabic",
    "Rec.model_path": str(MODELS / "languages/arabic/rec.onnx"),
    "Rec.rec_keys_path": str(MODELS / "languages/arabic/dict.txt"),
}
started = time.perf_counter()
engine = RapidOCR(params=params)
result = engine(str(IMAGE))
text = "\n".join(result.txts or [])
report = {"text": text, "seconds": round(time.perf_counter() - started, 3),
          "scores": list(result.scores) if result.scores is not None else []}
(ROOT / "integration/rapidocr-ar/probe-result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False), flush=True)
