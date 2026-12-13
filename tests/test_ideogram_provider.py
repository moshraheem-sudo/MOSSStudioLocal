import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mossstudio.ideogram_provider import (
    IDEOGRAM_PROVIDER_ID,
    Ideogram46Provider,
    IdeogramProviderError,
    build_ideogram_payload,
    ideogram_required_paths,
    validate_ideogram_dimensions,
)
from mossstudio.ideogram_runtime import IdeogramRuntimeManager
from mossstudio.model_manager import IDEOGRAM_46_VARIANTS
from mossstudio.provider_contracts import JobRequest, ProviderProbe


ROOT = Path(__file__).resolve().parents[1]


class IdeogramProviderTests(unittest.TestCase):
    def test_dimensions_and_reference_size_are_validated(self):
        validate_ideogram_dimensions(1024, 1024, has_references=False)
        validate_ideogram_dimensions(None, None, has_references=True)
        with self.assertRaisesRegex(IdeogramProviderError, "both output dimensions"):
            validate_ideogram_dimensions(None, 1024, has_references=True)
        with self.assertRaisesRegex(IdeogramProviderError, "multiples of 16"):
            validate_ideogram_dimensions(1000, 1024, has_references=False)
        with self.assertRaises(IdeogramProviderError):
            validate_ideogram_dimensions(4096, 512, has_references=False)

    def test_shard_index_requires_every_referenced_weight_file(self):
        with tempfile.TemporaryDirectory(prefix="moss-ideogram-shards-", dir=ROOT) as temporary:
            root = Path(temporary)
            text = root / "text_encoder"
            transformer = root / "transformer"
            text.mkdir()
            transformer.mkdir()
            (text / "model.safetensors.index.json").write_text(
                json.dumps({"weight_map": {"a": "model-00001-of-00002.safetensors", "b": "model-00002-of-00002.safetensors"}}),
                encoding="utf-8",
            )
            (text / "model-00001-of-00002.safetensors").write_bytes(b"first")
            (transformer / "diffusion_pytorch_model.safetensors").write_bytes(b"weights")
            with self.assertRaisesRegex(IdeogramProviderError, "missing indexed weight shards"):
                ideogram_required_paths(root, magic_prompt=False)
            (text / "model-00002-of-00002.safetensors").write_bytes(b"second")
            paths = ideogram_required_paths(root, magic_prompt=False)
            self.assertIn("text_encoder/model-00002-of-00002.safetensors", paths)
            self.assertIn("text_encoder/model.safetensors.index.json", paths)

    def test_payload_preserves_references_and_device_options(self):
        with tempfile.TemporaryDirectory(prefix="moss-ideogram-payload-", dir=ROOT) as temporary:
            root = Path(temporary)
            model_root = root / "models"
            model_root.mkdir()
            references = (root / "reference.png", root / "style.png")
            for reference in references:
                reference.write_bytes(b"not decoded in the provider preflight")
            payload = build_ideogram_payload(
                prompt="local test prompt",
                output_path=root / "outputs" / "result.png",
                model_root=model_root,
                references=references,
                options={
                    "width": 1024,
                    "height": 1024,
                    "seed": 42,
                    "magic_prompt": False,
                    "snapback": False,
                },
                device="cpu",
            )
            self.assertEqual(payload["references"], [str(reference.resolve()) for reference in references])
            self.assertEqual(payload["seed"], 42)
            self.assertFalse(payload["magic_prompt"])
            self.assertFalse(payload["snapback"])

    def test_isolated_runtime_cache_paths_stay_on_d_and_inherited_secrets_are_removed(self):
        with tempfile.TemporaryDirectory(prefix="moss-ideogram-env-", dir=ROOT) as temporary:
            root = Path(temporary)
            manager = IdeogramRuntimeManager(root / "runtime")
            source = root / "runtime" / "source"
            source.mkdir()
            with mock.patch.dict(
                "os.environ",
                {
                    "HF_TOKEN": "must-not-inherit",
                    "OPENAI_API_KEY": "must-not-inherit",
                    "CUSTOM_SERVICE_SECRET": "must-not-inherit",
                },
                clear=False,
            ):
                env = manager.child_environment(source)
            self.assertNotIn("HF_TOKEN", env)
            self.assertNotIn("OPENAI_API_KEY", env)
            self.assertNotIn("CUSTOM_SERVICE_SECRET", env)
            for name in (
                "HF_HOME","TORCH_HOME","XDG_CACHE_HOME","PIP_CACHE_DIR","CUDA_CACHE_PATH",
                "TEMP","TMP","HOME","USERPROFILE","LOCALAPPDATA","APPDATA",
            ):
                self.assertEqual(Path(env[name]).drive.upper(), "D:")

    def test_preflight_requires_opt_in_credentials_and_nf4_backend(self):
        with tempfile.TemporaryDirectory(prefix="moss-ideogram-preflight-", dir=ROOT) as temporary:
            root = Path(temporary)
            manager = IdeogramRuntimeManager(root / "runtime")
            provider = Ideogram46Provider(manager)
            provider.runtime_manager.probe = mock.Mock(
                return_value=ProviderProbe(True, backends=("cpu",), details="mocked import probe")
            )
            variant = next(item for item in IDEOGRAM_46_VARIANTS if item.weight_format == "NF4")
            request = JobRequest(
                job_id="ideogram-preflight",
                provider_id=IDEOGRAM_PROVIDER_ID,
                model_id=variant.variant_id,
                model_revision="main",
                task="text-to-image",
                modality="image",
                input_asset_ids=(),
                parameters={},
                output_dir=root / "outputs",
                safety_approved=False,
                network_policy="local_only",
            )
            result = provider.validate(
                request,
                model_root=root / "models",
                model_files=(),
                verified_models={},
                options={"width": 1024, "height": 1024},
                references=(),
                hive_text_key="",
                hive_visual_key="",
            )
            self.assertFalse(result.accepted)
            self.assertTrue(any("usage confirmation" in item for item in result.blockers))
            self.assertTrue(any("pinned Hugging Face revision" in item for item in result.blockers))
            self.assertTrue(any("Hive" in item for item in result.blockers))
            self.assertTrue(any("NF4" in item and "CUDA or ROCm" in item for item in result.blockers))
            self.assertTrue(any("text-encoder Safetensors weights" in item for item in result.blockers))


if __name__ == "__main__":
    unittest.main()
