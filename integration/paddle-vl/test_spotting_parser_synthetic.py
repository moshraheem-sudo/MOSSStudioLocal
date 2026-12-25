"""Unit tests for upstream parse_spotting_output() using clearly labeled SYNTHETIC LOC-token fixtures.

These tests verify parser correctness, coordinate normalization (0..1000 -> pixel space),
polygon vs rectangle decoding, Arabic/English/mixed text preservation, and fallback behavior.
They DO NOT constitute real model inference results.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

UPSTREAM = Path(__file__).resolve().parent / "upstream"
if str(UPSTREAM) not in sys.path:
    sys.path.insert(0, str(UPSTREAM))

from app import parse_spotting_output  # noqa: E402


class TestSpottingParserSynthetic(unittest.TestCase):
    def test_synthetic_rect_4_coords_english(self) -> None:
        raw = "SYNTHETIC_HELLO<|LOC_100|><|LOC_200|><|LOC_500|><|LOC_260|>"
        regions, md = parse_spotting_output(raw, width=1000, height=1000)
        self.assertEqual(len(regions), 1)
        self.assertEqual(regions[0]["text"], "SYNTHETIC_HELLO")
        self.assertEqual(
            regions[0]["points"],
            [[100.0, 200.0], [500.0, 200.0], [500.0, 260.0], [100.0, 260.0]],
        )
        self.assertIn("SYNTHETIC_HELLO", md)

    def test_synthetic_polygon_8_coords_arabic_rtl(self) -> None:
        raw = "مرحبا بالعالم<|LOC_800|><|LOC_100|><|LOC_200|><|LOC_100|><|LOC_200|><|LOC_180|><|LOC_800|><|LOC_180|>"
        regions, md = parse_spotting_output(raw, width=1200, height=800)
        self.assertEqual(len(regions), 1)
        self.assertEqual(regions[0]["text"], "مرحبا بالعالم")
        self.assertEqual(len(regions[0]["points"]), 4)
        self.assertEqual(regions[0]["points"][0], [960.0, 80.0])
        self.assertEqual(regions[0]["points"][2], [240.0, 144.0])
        self.assertIn("مرحبا بالعالم", md)

    def test_synthetic_mixed_reading_order(self) -> None:
        raw = "\n".join([
            "عنوان عربي<|LOC_500|><|LOC_50|><|LOC_900|><|LOC_100|>",
            "English Line 2<|LOC_100|><|LOC_150|><|LOC_600|><|LOC_200|>",
        ])
        regions, md = parse_spotting_output(raw, width=1000, height=1000)
        self.assertEqual(len(regions), 2)
        self.assertEqual(regions[0]["index"], 1)
        self.assertEqual(regions[1]["index"], 2)
        self.assertEqual(regions[0]["text"], "عنوان عربي")
        self.assertEqual(regions[1]["text"], "English Line 2")
        self.assertEqual(md, "عنوان عربي\n\nEnglish Line 2")

    def test_missing_loc_tokens_returns_no_fabricated_regions(self) -> None:
        raw = "Plain text without location tokens"
        regions, md = parse_spotting_output(raw, width=1000, height=1000)
        self.assertEqual(regions, [])
        self.assertEqual(md, "Plain text without location tokens")


if __name__ == "__main__":
    unittest.main(verbosity=2)
