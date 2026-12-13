import subprocess
import unittest
from pathlib import Path

from mossstudio.downloads import MODEL_FILES, MODEL_SUITES
from mossstudio.engine import build_generation_args


ROOT = Path(__file__).resolve().parents[1]
ENGINE = next(
    (path for path in (ROOT / "engine" / "sd-cli.exe", ROOT / "engine" / "cuda" / "sd-cli.exe") if path.is_file()),
    None,
)


class ModelFamilyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if ENGINE is None:
            raise unittest.SkipTest("Install the stable-diffusion.cpp runtime with install.bat first.")
        result = subprocess.run([str(ENGINE), "--help"], capture_output=True, text=True, timeout=30)
        if result.returncode not in (0, 1):
            raise RuntimeError(f"Could not inspect {ENGINE} --help (exit {result.returncode})")
        cls.help_text = result.stdout + result.stderr

    def test_every_suite_file_key_exists(self):
        keys = {spec.key for spec in MODEL_FILES}
        for suite in MODEL_SUITES:
            for key in suite["keys"]:
                self.assertIn(key, keys, f"{suite['id']} refers to missing {key}")

    def test_new_families_have_complete_downloads_and_vram_tiers(self):
        keys = {spec.key for spec in MODEL_FILES}
        for family in ("z_image", "flux2_klein", "flux1_schnell"):
            suite = next(item for item in MODEL_SUITES if item["id"] == family)
            self.assertLessEqual(suite["min_vram_gb"], suite["recommended_vram_gb"])
            self.assertTrue(all(key in keys for key in suite["keys"]))

    def test_cli_arguments_for_added_families(self):
        paths = {spec.key: ROOT / "models" / spec.folder / spec.filename for spec in MODEL_FILES}
        for family in ("z_image", "flux2_klein", "flux1_schnell"):
            args, _ = build_generation_args(paths, {
                "model_family": family, "width": 1024, "height": 1024,
                "steps": 8 if family == "z_image" else 4, "cfg": 1.0,
                "sampler": "euler", "scheduler": "simple", "offload": True,
            }, "test prompt", str(ROOT / "out.png"), self.help_text)
            self.assertIn("--diffusion-model", args)
            self.assertIn("-o", args)
            self.assertIn("--offload-to-cpu", args)
            if family == "flux1_schnell":
                self.assertIn("--clip_l", args)
                self.assertIn("--t5xxl", args)
            if family == "flux2_klein":
                self.assertIn("--vae-format", args)

    def test_p_h3_does_not_fake_engine_support(self):
        with self.assertRaisesRegex(RuntimeError, "ComfyUI-only"):
            build_generation_args({}, {"model_family": "p_h3_image"}, "prompt", "out.png", self.help_text)


if __name__ == "__main__":
    unittest.main()
