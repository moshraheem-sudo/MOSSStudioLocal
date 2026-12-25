"""Output-quality helpers for the PaddleOCR-VL workbench.

This module is dependency-light so the behaviour can be unit-tested without
loading the OCR pipeline or any model weights.
"""
from __future__ import annotations

import re

DEFAULT_REPETITION_PENALTY = 1.08
MIN_REPETITION_PENALTY = 1.05
MAX_REPETITION_PENALTY = 1.15
DEFAULT_MIN_REPEATS = 5
DEFAULT_MAX_UNIT = 40
DEFAULT_MAX_NEW_TOKENS = 2048

# EOS tokens can be exposed as text when llama.cpp is started with --special.
END_TOKEN_RE = re.compile(
    r"(?:</s>|<\|endoftext\|>|<\|eot_id\|>|<\|im_end\|>|<\|end\|>)\s*$",
    re.IGNORECASE,
)
ANY_SPECIAL_RE = re.compile(
    r"</s>|<s>|<pad>|<unk>|<\|[^|\r\n]{1,64}\|>",
    re.IGNORECASE,
)
KEEP_LOC_SPECIAL_RE = re.compile(
    r"</s>|<s>|<pad>|<unk>|<\|(?!LOC_\d+\|)[^|\r\n]{1,64}\|>",
    re.IGNORECASE,
)
LOC_TAG_RE = re.compile(r"<\|LOC_\d+\|>", re.IGNORECASE)

# Layout labels that are usually figures, icons, or application chrome. They
# are optional to omit for text-oriented Document Parsing output.
TEXT_ONLY_IGNORE_LABELS = (
    "figure",
    "figure_caption",
    "figure_title",
    "image",
    "chart",
    "chart_title",
    "seal",
    "icon",
    "logo",
    "header",
    "header_image",
    "footer",
    "footer_image",
    "aside_text",
    "number",
    "footnote",
)


def clamp_repetition_penalty(value: float | None) -> float:
    try:
        parsed = float(value) if value is not None else DEFAULT_REPETITION_PENALTY
    except (TypeError, ValueError):
        parsed = DEFAULT_REPETITION_PENALTY
    return max(MIN_REPETITION_PENALTY, min(MAX_REPETITION_PENALTY, parsed))


def strip_end_tokens(text: str | None) -> str:
    """Remove trailing EOS tokens repeatedly without touching inner text."""
    value = (text or "").strip()
    while True:
        cleaned = END_TOKEN_RE.sub("", value.rstrip()).strip()
        if cleaned == value:
            return value
        value = cleaned


def strip_special_tokens(text: str | None, keep_loc: bool = False) -> str:
    """Remove special-token artefacts. keep_loc preserves <|LOC_n|> for spotting."""
    value = strip_end_tokens(text)
    value = (KEEP_LOC_SPECIAL_RE if keep_loc else ANY_SPECIAL_RE).sub("", value)
    return strip_end_tokens(value)


def sanitize_model_text(text: str | None, keep_loc: bool = False) -> str:
    return strip_special_tokens(text, keep_loc=keep_loc).strip()


def _has_alpha(text: str) -> bool:
    return any(ch.isalpha() for ch in text)


def find_repetition(
    text: str | None,
    min_repeats: int = DEFAULT_MIN_REPEATS,
    max_unit: int = DEFAULT_MAX_UNIT,
):
    """Return (start, end, unit) for the first repeated span, or None.

    Only units containing a letter are considered, so numeric values, decimals,
    Markdown rules (-----), table separators (| --- |), and blank runs are not
    mistaken for degeneration loops.
    """
    if not text:
        return None
    min_repeats = max(2, int(min_repeats))
    max_unit = max(1, int(max_unit))
    # Keep the scan bounded for pathological outputs; normal pages are tiny.
    sample = text[-500_000:]
    pattern = re.compile(
        r"(.{1,%d}?)\1{%d,}" % (max_unit, min_repeats - 1),
        re.DOTALL,
    )
    for match in pattern.finditer(sample):
        unit = match.group(1)
        if _has_alpha(unit):
            return match.start(), match.end(), unit
    return None


def detect_repetition(text: str | None, min_repeats: int = DEFAULT_MIN_REPEATS) -> bool:
    return find_repetition(text, min_repeats=min_repeats) is not None


def quality_key(text: str | None):
    """Lower is better: no repetition first, then shorter repeated span, then longer text."""
    cleaned = text or ""
    span = find_repetition(cleaned)
    if span is None:
        return (0, 0, -len(cleaned))
    return (1, span[1] - span[0], -len(cleaned))


class RepetitionDetector:
    """Streaming tail detector: stop as soon as the tail is a unit repeated N times."""

    def __init__(
        self,
        min_repeats: int = DEFAULT_MIN_REPEATS,
        max_unit: int = DEFAULT_MAX_UNIT,
    ) -> None:
        self.min_repeats = max(2, int(min_repeats))
        self.max_unit = max(1, int(max_unit))
        self.triggered = False
        self.trigger_unit = ""
        self.trigger_size = 0

    def check(self, text: str | None) -> bool:
        value = text or ""
        n = len(value)
        max_size = min(self.max_unit, n // self.min_repeats)
        for size in range(1, max_size + 1):
            unit = value[-size:]
            if not _has_alpha(unit):
                continue
            matched = True
            for k in range(1, self.min_repeats):
                end = n - size * k
                start = end - size
                if start < 0 or value[start:end] != unit:
                    matched = False
                    break
            if matched:
                self.triggered = True
                self.trigger_unit = unit
                self.trigger_size = size
                return True
        return False

    def trim_trailing(self, text: str | None) -> str:
        value = text or ""
        if not self.triggered or self.trigger_size <= 0:
            return value
        size = self.trigger_size
        unit = self.trigger_unit
        n = len(value)
        count = 0
        while n - size * (count + 1) >= 0:
            end = n - size * count if count else n
            start = end - size
            if value[start:end] != unit:
                break
            count += 1
        if count <= 1:
            return value
        return value[: n - size * (count - 1)]


def dynamic_max_tokens(
    width: int | None,
    height: int | None,
    task: str = "ocr",
    cap: int | None = DEFAULT_MAX_NEW_TOKENS,
) -> int:
    """Derive a generation budget from image/region megapixels and the OCR task."""
    try:
        w = max(1, int(width or 1))
        h = max(1, int(height or 1))
    except (TypeError, ValueError):
        w, h = 1, 1
    megapixels = max(0.05, min(40.0, w * h / 1_000_000.0))
    key = (task or "ocr").lower()
    minimum = {
        "spotting": 512,
        "table": 384,
        "formula": 256,
        "chart": 384,
        "seal": 128,
        "parse": 512,
    }.get(key, 256)
    per_megapixel = {
        "spotting": 384,
        "table": 512,
        "formula": 320,
        "chart": 384,
        "seal": 160,
        "parse": 768,
    }.get(key, 384)
    budget = int(minimum + per_megapixel * megapixels)
    hard_cap = int(cap) if cap and int(cap) > 0 else DEFAULT_MAX_NEW_TOKENS
    return max(64, min(hard_cap, max(minimum, budget)))


def prompt_task_for_label(label: str | None) -> str:
    value = (label or "").lower()
    if "formula" in value:
        return "formula"
    if "table" in value:
        return "table"
    if "chart" in value:
        return "chart"
    if "seal" in value:
        return "seal"
    if "spotting" in value:
        return "spotting"
    return "ocr"


def unique_labels(labels) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in labels or []:
        label = str(item).strip().lower()
        if label and label not in seen:
            seen.add(label)
            result.append(label)
    return result
