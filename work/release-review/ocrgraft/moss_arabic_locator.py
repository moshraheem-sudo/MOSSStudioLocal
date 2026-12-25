"""Independent Arabic+English ocrgraft locator using Tesseract 5 TSV word bounding boxes.

Preserves original ocrgraft untouched. No fabricated coordinates: every Word box comes
directly from Tesseract level-5 TSV output.

Relocatable: finds the model/runtime data directory from MOSS_DATA_DIR, then from
well-known folders relative to this file or its parent installation root.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

from PIL.Image import Image

from ocrgraft.models import Box, Line, Word


def _data_roots() -> list[Path]:
    roots: list[Path] = []
    env = os.environ.get("MOSS_DATA_DIR", "").strip()
    if env:
        roots.append(Path(env))
    here = Path(__file__).resolve()
    # Installed layout: <root>/ocrgraft/moss_arabic_locator.py -> <root> is the data root.
    # Development layout: <project>/integration/ocrgraft/moss_arabic_locator.py -> <project>/data.
    for base in (here.parent, here.parents[1] if len(here.parents) > 1 else here.parent):
        roots.append(base)
        roots.append(base / "data")
    if len(here.parents) > 2:
        roots.append(here.parents[2] / "data")
    seen: set[str] = set()
    out: list[Path] = []
    for r in roots:
        key = str(r).lower()
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


def _candidates() -> list[tuple[Path, Path | None]]:
    """Return candidate (tesseract_exe, tessdata_dir) pairs in preference order."""
    pairs: list[tuple[Path, Path | None]] = []
    env_exe = os.environ.get("MOSS_TESSERACT_EXE", "").strip()
    env_tess = os.environ.get("MOSS_TESSDATA_PREFIX", "").strip() or os.environ.get("TESSDATA_PREFIX", "").strip()
    if env_exe:
        exe = Path(env_exe)
        tess = Path(env_tess) if env_tess else None
        if tess is None:
            for d in _data_roots():
                for sub in ("tessdata", "models/Tesseract/tessdata", "models/Tesseract-OCR/tessdata"):
                    if (d / sub).is_dir():
                        tess = d / sub
                        break
                if tess:
                    break
        pairs.append((exe, tess))
    for root in _data_roots():
        exe_dirs = [
            root / "runtimes" / "tesseract",
            root / "models" / "Tesseract",
            root / "models" / "Tesseract-OCR",
            root / "tools" / "tesseract",
        ]
        tess_dirs = [
            root / "runtimes" / "tesseract" / "tessdata",
            root / "models" / "Tesseract" / "tessdata",
            root / "models" / "Tesseract-OCR" / "tessdata",
            root / "tools" / "tesseract" / "tessdata_best",
            root / "tools" / "tesseract" / "standard",
            root / "tools" / "tesseract" / "tessdata_fast",
            root / "tools" / "tesseract" / "tessdata",
        ]
        for exe_dir in exe_dirs:
            exe = exe_dir / "tesseract.exe"
            if not exe.is_file():
                continue
            for td in tess_dirs:
                if td.is_dir() and ((td / "ara.traineddata").is_file() or (td / "eng.traineddata").is_file()):
                    pairs.append((exe, td))
                    break
    env_tess_dir = Path(env_tess) if env_tess else None
    if env_tess_dir is not None:
        for exe, td in list(pairs):
            if td is None:
                pairs.append((exe, env_tess_dir))
    return pairs


@lru_cache(maxsize=8)
def _probe_languages(exe: str, tessdata: str) -> tuple[str, ...]:
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    if tessdata:
        env["TESSDATA_PREFIX"] = tessdata
    try:
        proc = subprocess.run(
            [exe, "--list-langs"],
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ()
    if proc.returncode != 0:
        return ()
    langs: list[str] = []
    for line in proc.stdout.splitlines():
        word = line.strip()
        if word and " " not in word and ":" not in word:
            langs.append(word)
    return tuple(langs)


def find_tesseract() -> tuple[Path, Path, str]:
    """Return a verified (executable, tessdata directory, language argument).

    A file name alone is not enough: the executable must run, report its languages,
    and offer at least one of the Arabic/English traineddata files we need.
    """
    checked: list[str] = []
    for exe, tessdata in _candidates():
        if not exe.is_file():
            continue
        td = str(tessdata) if tessdata is not None else ""
        langs = set(_probe_languages(str(exe), td))
        if not langs:
            checked.append(f"{exe} (cannot run --list-langs with tessdata={td or 'default'})")
            continue
        chosen = [lang for lang in ("ara", "eng") if lang in langs]
        if not chosen:
            checked.append(f"{exe} (ara/eng traineddata missing in {td})")
            continue
        return exe, Path(td) if td else Path(exe).parent, "+".join(chosen)
    raise RuntimeError(
        "No working Tesseract 5 installation with ara/eng traineddata was found. Tried: "
        + ("; ".join(checked) if checked else "no tesseract.exe candidates")
    )


def locate_arabic_eng(image: Image) -> list[Line]:
    exe, tessdata, language = find_tesseract()
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    if tessdata.is_dir():
        env["TESSDATA_PREFIX"] = str(tessdata)

    timeout = float(os.environ.get("OCRGRAFT_TESS_TIMEOUT", "180"))
    with tempfile.TemporaryDirectory(prefix="moss-tess-loc-") as td:
        img_path = Path(td) / "page.png"
        image.save(img_path, format="PNG")
        cmd = [str(exe), str(img_path), "stdout", "--oem", "1", "-l", language, "tsv"]
        try:
            proc = subprocess.run(
                cmd,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"Tesseract TSV timed out after {timeout:.0f}s") from exc
        if proc.returncode != 0:
            raise RuntimeError(f"Tesseract TSV failed (exit {proc.returncode}): {proc.stderr.strip()}")

    grouped: dict[tuple[int, int, int], list[tuple[int, Word, float]]] = {}
    header_seen = False
    for row in proc.stdout.splitlines():
        if not row.strip():
            continue
        if row.startswith("level\t"):
            header_seen = True
            continue
        parts = row.split("\t", 11)
        if len(parts) < 12:
            continue
        if parts[0] != "5":
            continue
        text = parts[11].strip()
        if not text:
            continue
        try:
            conf = float(parts[10])
        except ValueError:
            conf = -1.0
        if conf < 0:
            continue
        try:
            block_num, par_num, line_num, word_num = int(parts[2]), int(parts[3]), int(parts[4]), int(parts[5])
            left, top, width, height = int(parts[6]), int(parts[7]), int(parts[8]), int(parts[9])
        except ValueError:
            continue
        if width <= 0 or height <= 0:
            continue
        key = (block_num, par_num, line_num)
        grouped.setdefault(key, []).append(
            (
                word_num,
                Word(text=text, box=Box(x0=float(left), y0=float(top), x1=float(left + width), y1=float(top + height))),
                conf,
            )
        )
    if not header_seen and proc.stdout.strip():
        raise RuntimeError("Tesseract TSV output had no header row; output was not usable.")

    lines: list[Line] = []
    for key in sorted(grouped.keys()):
        entries = sorted(grouped[key], key=lambda item: item[0])
        words = [item[1] for item in entries]
        if not words:
            continue
        x0 = min(w.box.x0 for w in words)
        y0 = min(w.box.y0 for w in words)
        x1 = max(w.box.x1 for w in words)
        y1 = max(w.box.y1 for w in words)
        score = max(0.0, min(1.0, sum(item[2] for item in entries) / (100.0 * len(entries))))
        lines.append(Line(words=words, box=Box(x0=x0, y0=y0, x1=x1, y1=y1), score=score))
    return lines
