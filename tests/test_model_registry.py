import json
import tempfile
import unittest
from pathlib import Path

from mossstudio.model_registry import (
    STATUS_INSTALLED,
    STATUS_NOT_INSTALLED,
    STATUS_PARTIAL,
    ModelRegistry,
)

GROUPS = {
    "moss": (("base", "base_q8"), ("qwen",), ("vae",), ("tokenizer",)),
    "wan22_i2v": (
        ("wan22_i2v_high",),
        ("wan22_i2v_low",),
        ("wan22_i2v_encoder",),
        ("wan22_i2v_vae",),
    ),
}

FILES = {
    "base": "MOSS-Image-SFT-Q4_K_S.gguf",
    "base_q8": "MOSS-Image-SFT-Q8_0.gguf",
    "qwen": "Qwen3.5-9B-Q4_K_M.gguf",
    "vae": "flux2-vae.safetensors",
    "tokenizer": "tokenizer.json",
    "wan22_i2v_high": "High.gguf",
    "wan22_i2v_low": "Low.gguf",
    "wan22_i2v_encoder": "umt5.gguf",
    "wan22_i2v_vae": "wan-vae.safetensors",
}


class ModelRegistryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        base = Path(self.temporary.name)
        self.models = base / "models"
        self.other = base / "moved"
        self.models.mkdir()
        self.other.mkdir()
        self.registry_path = base / "registry" / "model_registry.json"

    def tearDown(self):
        self.temporary.cleanup()

    def _write(self, root: Path, folder: str, key: str, size: int = 8192):
        path = root / folder / FILES[key]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * size)
        return path

    def _full_moss(self, root: Path):
        return [self._write(root, "diffusion", "base"), self._write(root, "text_encoder", "qwen"), self._write(root, "vae", "vae"), self._write(root, "tokenizer", "tokenizer")]

    def test_installed_model_is_indexed_and_persisted(self):
        self._full_moss(self.models)
        registry = ModelRegistry(self.registry_path)
        registry.reconcile(GROUPS, FILES, self.models)
        record = registry.record_for("moss")
        self.assertEqual(record.status, STATUS_INSTALLED)
        self.assertTrue(record.indexed)
        self.assertTrue(self.registry_path.is_file())
        reloaded = ModelRegistry(self.registry_path).load()
        self.assertEqual(reloaded.record_for("moss").status, STATUS_INSTALLED)
        self.assertEqual(reloaded.record_for("wan22_i2v").status, STATUS_NOT_INSTALLED)

    def test_partial_model_reports_exact_missing_group(self):
        self._write(self.models, "diffusion", "base")
        self._write(self.models, "text_encoder", "qwen")
        registry = ModelRegistry(self.registry_path)
        registry.reconcile(GROUPS, FILES, self.models)
        record = registry.record_for("moss")
        self.assertEqual(record.status, STATUS_PARTIAL)
        self.assertTrue(any("flux2-vae.safetensors" in item for item in record.missing))
        self.assertTrue(any("tokenizer.json" in item for item in record.missing))

    def test_moved_files_are_relinked_without_download(self):
        paths = self._full_moss(self.other)
        registry = ModelRegistry(self.registry_path)
        registry.reconcile(GROUPS, FILES, self.models, extra_roots=[self.other])
        record = registry.record_for("moss")
        self.assertEqual(record.status, STATUS_INSTALLED)
        self.assertFalse(record.indexed)
        self.assertTrue(all(Path(item.path).name != "" for item in record.components.values()))
        self.assertEqual(registry.find_existing(FILES["base"]), paths[0])

    def test_file_moved_after_first_scan_is_found_in_remembered_root(self):
        self._full_moss(self.models)
        registry = ModelRegistry(self.registry_path)
        registry.reconcile(GROUPS, FILES, self.models)
        moved = self.models / "diffusion" / FILES["base"]
        target = self.other / "diffusion" / FILES["base"]
        target.parent.mkdir(parents=True, exist_ok=True)
        moved.replace(target)
        registry.reconcile(GROUPS, FILES, self.models, extra_roots=[self.other])
        record = registry.record_for("moss")
        self.assertEqual(record.status, STATUS_INSTALLED)
        self.assertEqual(Path(record.components["base"].path), target)

    def test_partial_file_is_detected(self):
        part = self.models / "diffusion" / (FILES["base"] + ".part")
        part.parent.mkdir(parents=True, exist_ok=True)
        part.write_bytes(b"x" * 16)
        registry = ModelRegistry(self.registry_path)
        registry.reconcile(GROUPS, FILES, self.models)
        record = registry.record_for("moss")
        self.assertEqual(record.status, STATUS_NOT_INSTALLED)
        self.assertIn(FILES["base"], record.partial)

    def test_corrupt_registry_file_does_not_crash(self):
        self.registry_path.parent.mkdir(parents=True, exist_ok=True)
        self.registry_path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(Exception):
            ModelRegistry(self.registry_path).load()

    def test_registry_json_is_versioned(self):
        self._full_moss(self.models)
        registry = ModelRegistry(self.registry_path)
        registry.reconcile(GROUPS, FILES, self.models)
        payload = json.loads(self.registry_path.read_text(encoding="utf-8"))
        self.assertEqual(payload["version"], 1)
        self.assertIn("moss", payload["models"])


if __name__ == "__main__":
    unittest.main()
