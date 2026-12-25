"""Real, offline Waraqa full-page Arabic probe with local official models."""
import json
import time
from pathlib import Path

from waraqa.book.convert import convert, resolve_model_paths

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "data" / "models" / "waraqa"
SOURCE = ROOT / "work" / "pdf-fixtures" / "arabic-offline.png"
OUTPUT = ROOT / "integration" / "waraqa" / "probe-output"

paths = resolve_model_paths(model_dir=MODELS, english=False)
started = time.perf_counter()
result = convert(SOURCE, OUTPUT, model_paths=paths, workers=1)
text = result.text.read_text(encoding="utf-8") if result.text else ""
report = {"source": str(SOURCE), "text": text, "seconds": round(time.perf_counter() - started, 3)}
(OUTPUT / "probe-result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False), flush=True)
