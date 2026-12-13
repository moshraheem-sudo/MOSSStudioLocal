import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mossstudio.storage import initialize_storage


ROOT = Path(__file__).resolve().parents[1]


class StorageTests(unittest.TestCase):
    def test_legacy_data_is_copied_and_internal_paths_are_remapped(self):
        with tempfile.TemporaryDirectory(prefix="moss-storage-test-", dir=ROOT) as temporary:
            base = Path(temporary)
            legacy = base / "legacy"
            data = base / "data"
            cache = base / "cache"
            (legacy / "models").mkdir(parents=True)
            (legacy / "models" / "weights.gguf").write_bytes(b"preserve")
            original_config = {
                "model_dir": str(legacy / "models"),
                "output_dir": str(legacy / "library"),
                "custom_setting": "unchanged",
            }
            settings_file = legacy / "settings.json"
            settings_file.write_text(json.dumps(original_config), encoding="utf-8")

            with mock.patch.dict(os.environ):
                initialized_data, initialized_cache = initialize_storage(data, cache, legacy)

            migrated = json.loads((data / "settings.json").read_text(encoding="utf-8"))
            self.assertEqual(initialized_data, data.resolve())
            self.assertEqual(initialized_cache, cache.resolve())
            self.assertEqual(migrated["model_dir"], str(data / "models"))
            self.assertEqual(migrated["output_dir"], str(data / "library"))
            self.assertEqual(migrated["custom_setting"], "unchanged")
            self.assertEqual((data / "models" / "weights.gguf").read_bytes(), b"preserve")
            self.assertEqual(json.loads(settings_file.read_text(encoding="utf-8")), original_config)
            self.assertTrue(legacy.is_dir())
            self.assertEqual(Path(os.environ.get("MOSS_STUDIO_DATA_DIR", str(data))).drive.upper(), "D:")

    def test_non_d_storage_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "must be on D:"):
            initialize_storage(Path("C:/MOSSStudioLocal/data"), ROOT / "cache")


if __name__ == "__main__":
    unittest.main()
