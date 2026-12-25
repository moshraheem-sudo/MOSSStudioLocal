"""Persistent CPU-only bridge to the original Waraqa full-page Arabic pipeline.

Reads one JSON request per line from stdin and writes one JSON response per line.
Models and code are local; no download or network access happens.
"""
import contextlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

if hasattr(sys.stdin, "reconfigure"):
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="strict")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

PAGE_HEADER = re.compile(r"^\s*---\s*(?:ص|p|page)\s*\d+\s*---\s*$", re.IGNORECASE | re.MULTILINE)


def send(payload):
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def clean_text(text):
    text = PAGE_HEADER.sub("", text)
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines).strip()


def main():
    if len(sys.argv) < 2:
        raise SystemExit("usage: worker.py <model_dir>")
    model_dir = Path(sys.argv[1])
    from waraqa.book.convert import convert, load_models_from_paths, resolve_model_paths

    paths = resolve_model_paths(model_dir=model_dir, english=True)
    # Loading is delayed until the first request so startup errors can be reported cleanly.
    models = None
    send({"ok": True, "ready": True})
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
            if request.get("verify"):
                if models is None:
                    with contextlib.redirect_stdout(sys.stderr):
                        models = load_models_from_paths(paths, threads=1)
                send({"ok": True, "verified": True})
                continue
            if models is None:
                with contextlib.redirect_stdout(sys.stderr):
                    models = load_models_from_paths(paths, threads=1)
            image = request["image"]
            started = time.perf_counter()
            output = tempfile.mkdtemp(prefix="moss-waraqa-")
            try:
                with contextlib.redirect_stdout(sys.stderr):
                    result = convert(image, output, models=models, workers=1)
                text = ""
                if result.text is not None:
                    text = clean_text(Path(result.text).read_text(encoding="utf-8"))
                send({"ok": True, "text": text, "seconds": round(time.perf_counter() - started, 3)})
            finally:
                shutil.rmtree(output, ignore_errors=True)
        except Exception as exc:
            send({"ok": False, "error": f"{type(exc).__name__}: {exc}",
                  "trace": traceback.format_exc(limit=4)})


if __name__ == "__main__":
    main()
