import json
import tempfile
import unittest
from pathlib import Path

from mossstudio.downloads import validate_model_file_structure


class DownloadIntegrityTests(unittest.TestCase):
    def test_rejects_one_byte_placeholder_gguf(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "placeholder.gguf"
            p.write_bytes(b"\x00")
            ok, msg = validate_model_file_structure(p)
            self.assertFalse(ok)
            self.assertIn("too small", msg)

    def test_rejects_invalid_gguf_header(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad.gguf"
            p.write_bytes(b"HTML" + b"\x00" * 2048)
            ok, msg = validate_model_file_structure(p)
            self.assertFalse(ok)
            self.assertIn("Invalid GGUF header", msg)

    def test_accepts_valid_gguf_header(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "good.gguf"
            p.write_bytes(b"GGUF" + b"\x00" * 2048)
            ok, _ = validate_model_file_structure(p)
            self.assertTrue(ok)

    def test_safetensors_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.safetensors"
            bad.write_bytes((99999999).to_bytes(8, "little") + b"{}" + b"\x00" * 2048)
            ok, _ = validate_model_file_structure(bad)
            self.assertFalse(ok)

            header = json.dumps({"__metadata__": {"format": "pt"}}).encode("utf-8")
            good = Path(tmp) / "good.safetensors"
            good.write_bytes(len(header).to_bytes(8, "little") + header + b"\x00" * 2048)
            ok, _ = validate_model_file_structure(good)
            self.assertTrue(ok)


if __name__ == "__main__":
    unittest.main()
