"""Compare RapidOCR Arabic output with default visual reorder and raw logical text."""
import json, sys, time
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
engine = RapidOCR(params=params)
r = engine(str(IMAGE))
print("DEFAULT txts:", [repr(x) for x in (r.txts or [])])
print("DEFAULT boxes:", None if r.boxes is None else r.boxes.tolist())
print("scores:", list(r.scores or []))

# Now disable visual reorder and run fresh engine
import rapidocr.ch_ppocr_rec.main as rec_main
rec_main.reorder_bidi_for_display = lambda texts: tuple(texts)
engine2 = RapidOCR(params=params)
r2 = engine2(str(IMAGE))
print("RAW txts:", [repr(x) for x in (r2.txts or [])])
print("RAW boxes:", None if r2.boxes is None else r2.boxes.tolist())
print("RAW scores:", list(r2.scores or []))
out = {"default_txts": list(r.txts or []), "raw_txts": list(r2.txts or []),
       "raw_boxes": None if r2.boxes is None else r2.boxes.tolist()}
(ROOT / "integration/rapidocr-ar/probe2-result.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
