import json, os, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
PY = ROOT / "data/runtimes/ocrgraft-py312/python.exe"

def run(name, script, args, image, extra_path):
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = str(ROOT / extra_path)
    p = subprocess.Popen([str(PY), "-u", str(ROOT / script), *args], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", env=env)
    ready = p.stdout.readline().strip()
    print(name, "READY:", ready)
    req = {"image": str(ROOT / image)}
    if name == "rapidocr":
        req = {"image": str(ROOT / image)}
    t = time.time()
    p.stdin.write(json.dumps(req, ensure_ascii=False) + "\n"); p.stdin.flush()
    line = p.stdout.readline().strip()
    print(name, "RESULT:", line[:1000])
    p.stdin.close()
    try: p.wait(timeout=5)
    except Exception:
        p.kill()
    err = p.stderr.read()
    if err.strip():
        print(name, "STDERR:", err[-800:])
    print(name, "elapsed", round(time.time()-t, 2))

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "both"
    image = sys.argv[2] if len(sys.argv) > 2 else "work/pdf-fixtures/arabic-offline.png"
    if which in ("both", "waraqa"):
        run("waraqa", "integration/waraqa/worker.py", [str(ROOT / "data/models/waraqa")], image, "data/runtimes/waraqa-py312/site-packages")
    if which in ("both", "rapid"):
        run("rapidocr", "integration/rapidocr-ar/worker.py", [str(ROOT / "data/models/rapidocr-ar")], image, "data/runtimes/rapidocr-ar-py312/site-packages")
