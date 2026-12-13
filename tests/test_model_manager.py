import hashlib
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from mossstudio.downloads import DownloadWorker, ModelFile, git_blob_sha1_file, matches_model_file_integrity
from mossstudio.model_manager import (
    IDEOGRAM_46_VARIANTS,
    DownloadAuthorizationError,
    ExecutionValidation,
    ExecutionValidationRegistry,
    InsufficientDiskSpaceError,
    LocalImportCancelledError,
    ModelManagerError,
    ModelStatus,
    assess_hardware_compatibility,
    check_download_space,
    huggingface_file_url,
    import_local_model,
    model_statuses,
    validate_direct_download_url,
    validate_download_authorization,
    validate_huggingface_file_manifest,
)


ROOT = Path(__file__).resolve().parents[1]


class ModelManagerTests(unittest.TestCase):
    def test_four_gb_gpu_does_not_block_large_model_download_eligibility(self):
        limited, warnings = assess_hardware_compatibility(
            minimum_vram_gb=24,
            minimum_ram_gb=16,
            detected_vram_gb=4,
            detected_ram_gb=8,
        )
        self.assertTrue(limited)
        self.assertEqual(len(warnings), 2)

        with tempfile.TemporaryDirectory(prefix="moss-large-download-", dir=ROOT) as temporary:
            target = Path(temporary) / "ideogram-bf16.safetensors"
            free_space = 40_000_000_000
            check_download_space(
                target,
                expected_size=38_000_000_000,
                reserve_bytes=0,
                disk_usage=lambda _path: SimpleNamespace(free=free_space),
            )

    def test_insufficient_disk_space_is_reported_before_transfer(self):
        with tempfile.TemporaryDirectory(prefix="moss-space-check-", dir=ROOT) as temporary:
            with self.assertRaises(InsufficientDiskSpaceError):
                check_download_space(
                    Path(temporary) / "model.gguf",
                    expected_size=1_000,
                    reserve_bytes=100,
                    disk_usage=lambda _path: SimpleNamespace(free=1_099),
                )

    def test_model_paths_are_restricted_to_d_drive(self):
        with self.assertRaisesRegex(ModelManagerError, "must stay on D"):
            check_download_space(Path("C:/models/model.gguf"), expected_size=1, reserve_bytes=0)

    def test_huggingface_manifest_supports_nested_multifile_repositories(self):
        files = validate_huggingface_file_manifest(
            "owner/model-repo",
            "release/v1",
            ["transformer/model-00001-of-00002.safetensors", "transformer/model-00002-of-00002.safetensors", "config.json"],
        )
        self.assertEqual(len(files), 3)
        self.assertIn(
            "/resolve/release/v1/transformer/model-00001-of-00002.safetensors?",
            huggingface_file_url("owner/model-repo", "release/v1", files[0]),
        )
        with self.assertRaises(ModelManagerError):
            validate_huggingface_file_manifest("owner/model-repo", "main", ["../outside.gguf"])

    def test_gated_download_requires_token_and_license_acceptance(self):
        with self.assertRaises(DownloadAuthorizationError):
            validate_download_authorization(
                requires_auth=True,
                has_token=False,
                requires_license=True,
                license_accepted=False,
            )
        with self.assertRaises(DownloadAuthorizationError):
            validate_download_authorization(
                requires_auth=True,
                has_token=True,
                requires_license=True,
                license_accepted=False,
            )
        validate_download_authorization(
            requires_auth=True,
            has_token=True,
            requires_license=True,
            license_accepted=True,
        )

    def test_direct_urls_require_https_and_reject_credential_query_parameters(self):
        self.assertEqual(
            validate_direct_download_url("https://example.test/model.gguf?download=true"),
            "https://example.test/model.gguf?download=true",
        )
        with self.assertRaises(ModelManagerError):
            validate_direct_download_url("http://example.test/model.gguf")
        for query in ("access_token=secret", "X-Amz-Signature=secret", "sig=secret", "x-goog-credential=secret"):
            with self.subTest(query=query), self.assertRaisesRegex(ModelManagerError, "Credential-bearing"):
                validate_direct_download_url(f"https://example.test/model.gguf?{query}")

    def test_ideogram_variants_are_registered_without_runtime_or_file_manifests(self):
        self.assertEqual({variant.weight_format for variant in IDEOGRAM_46_VARIANTS}, {"BF16", "FP8", "NF4"})
        self.assertTrue(all(variant.requires_auth and variant.requires_license for variant in IDEOGRAM_46_VARIANTS))
        self.assertTrue(all(variant.runtime_id is None for variant in IDEOGRAM_46_VARIANTS))

    def test_hugging_face_git_blob_oid_verifies_regular_repository_files(self):
        with tempfile.TemporaryDirectory(prefix="moss-git-blob-", dir=ROOT) as temporary:
            path = Path(temporary) / "config.json"
            path.write_bytes(b'{"model":"test"}')
            spec = ModelFile(
                key="custom_config",
                label="Repository config",
                repo="owner/model",
                filename="config.json",
                folder="repository",
                git_oid=git_blob_sha1_file(path),
            )
            self.assertTrue(matches_model_file_integrity(path, spec))
            path.write_bytes(b'{"model":"changed"}')
            self.assertFalse(matches_model_file_integrity(path, spec))

    def test_ready_requires_matching_verified_execution_and_integrity(self):
        evidence = ExecutionValidation(
            variant_id="z_image",
            asset_fingerprint="assets-1",
            provider_id="stable-diffusion.cpp",
            runtime_fingerprint="runtime-1",
            hardware_fingerprint="hardware-1",
            test_kind="smoke_generation",
            passed=True,
            output_sha256=hashlib.sha256(b"generated image").hexdigest(),
        )
        self.assertTrue(evidence.verifies(
            variant_id="z_image",
            asset_fingerprint="assets-1",
            provider_id="stable-diffusion.cpp",
            runtime_fingerprint="runtime-1",
            hardware_fingerprint="hardware-1",
        ))
        self.assertFalse(evidence.verifies(
            variant_id="z_image",
            asset_fingerprint="changed-assets",
            provider_id="stable-diffusion.cpp",
            runtime_fingerprint="runtime-1",
            hardware_fingerprint="hardware-1",
        ))
        self.assertIn(ModelStatus.UNTESTED, model_statuses(
            downloaded=True,
            runtime_available=True,
            hardware_limited=False,
            unsupported=False,
            integrity_verified=False,
            execution_verified=True,
        ))
        self.assertIn(ModelStatus.READY, model_statuses(
            downloaded=True,
            runtime_available=True,
            hardware_limited=False,
            unsupported=False,
            integrity_verified=True,
            execution_verified=True,
        ))
        self.assertNotIn(ModelStatus.READY, model_statuses(
            downloaded=True,
            runtime_available=True,
            hardware_limited=True,
            unsupported=False,
            integrity_verified=True,
            execution_verified=True,
        ))
        self.assertIn(ModelStatus.RUNTIME_REQUIRED, model_statuses(
            downloaded=True,
            runtime_available=False,
            hardware_limited=False,
            unsupported=False,
            integrity_verified=False,
            execution_verified=False,
        ))
        self.assertIn(ModelStatus.UNSUPPORTED, model_statuses(
            downloaded=True,
            runtime_available=True,
            hardware_limited=False,
            unsupported=True,
            integrity_verified=False,
            execution_verified=False,
        ))
        self.assertNotIn(ModelStatus.READY, model_statuses(
            downloaded=True,
            runtime_available=True,
            hardware_limited=False,
            unsupported=True,
            integrity_verified=True,
            execution_verified=True,
        ))

    def test_validation_registry_persists_evidence_on_d(self):
        evidence = ExecutionValidation(
            variant_id="model",
            asset_fingerprint="assets",
            provider_id="provider",
            runtime_fingerprint="runtime",
            hardware_fingerprint="hardware",
            test_kind="smoke_generation",
            passed=True,
            output_sha256=hashlib.sha256(b"output").hexdigest(),
        )
        with tempfile.TemporaryDirectory(prefix="moss-validation-", dir=ROOT) as temporary:
            registry = ExecutionValidationRegistry(Path(temporary) / "validations.json")
            registry.record(evidence)
            self.assertTrue(registry.has_verified_execution(
                variant_id="model",
                asset_fingerprint="assets",
                provider_id="provider",
                runtime_fingerprint="runtime",
                hardware_fingerprint="hardware",
            ))
            self.assertFalse(registry.has_verified_execution(
                variant_id="model",
                asset_fingerprint="changed",
                provider_id="provider",
                runtime_fingerprint="runtime",
                hardware_fingerprint="hardware",
            ))

    def test_local_import_copies_to_d_and_preserves_source(self):
        with tempfile.TemporaryDirectory(prefix="moss-local-import-", dir=ROOT) as temporary:
            root = Path(temporary)
            source = root / "outside" / "local.gguf"
            source.parent.mkdir()
            source.write_bytes(b"local model")
            imported = import_local_model(source, root / "models", "custom_test")
            self.assertEqual(imported.drive.upper(), "D:")
            self.assertEqual(imported.read_bytes(), b"local model")
            self.assertEqual(source.read_bytes(), b"local model")

    def test_cancelled_local_import_preserves_original_and_no_partial_destination(self):
        with tempfile.TemporaryDirectory(prefix="moss-local-cancel-", dir=ROOT) as temporary:
            root = Path(temporary)
            source = root / "local.gguf"
            source.write_bytes(b"model bytes")
            with self.assertRaises(LocalImportCancelledError):
                import_local_model(source, root / "models", "custom_cancel", lambda _done, _total: True)
            self.assertEqual(source.read_bytes(), b"model bytes")
            self.assertFalse((root / "models" / "custom" / "imports" / "custom_cancel" / "local.gguf").exists())

    def test_download_worker_uses_hf_token_and_verifies_checksum(self):
        data = b"safe-model"
        spec = ModelFile(
            key="gated",
            label="Gated model",
            repo="owner/model",
            filename="model.gguf",
            folder="custom/gated",
            sha256=hashlib.sha256(data).hexdigest(),
            expected_size=len(data),
            requires_auth=True,
            requires_license=True,
            license_accepted=True,
        )

        class FakeResponse:
            status_code = 200
            headers = {"Content-Length": str(len(data))}
            url = spec.url

            def raise_for_status(self):
                return None

            def iter_content(self, _chunk_size):
                yield data

            def close(self):
                return None

        with tempfile.TemporaryDirectory(prefix="moss-download-worker-", dir=ROOT) as temporary:
            target = Path(temporary) / "model.gguf"
            completed = []
            worker = DownloadWorker(spec, target, access_token="secret-read-token")
            worker.completed.connect(lambda ok, message: completed.append((ok, message)))
            with mock.patch("mossstudio.downloads.requests.get", return_value=FakeResponse()) as get:
                worker.run()
            self.assertTrue(completed[0][0], completed[0][1])
            self.assertEqual(target.read_bytes(), data)
            self.assertEqual(get.call_args.kwargs["headers"]["Authorization"], "Bearer secret-read-token")

    def test_download_cancellation_preserves_partial_file(self):
        data = b"first"

        class FakeResponse:
            status_code = 200
            headers = {"Content-Length": "10"}
            url = "https://example.test/model.gguf"

            def __init__(self, worker):
                self.worker = worker

            def raise_for_status(self):
                return None

            def iter_content(self, _chunk_size):
                yield data
                self.worker.cancel()
                yield b"later"

            def close(self):
                return None

        spec = ModelFile(
            key="cancel",
            label="Cancel model",
            repo="",
            filename="model.gguf",
            folder="custom/cancel",
            direct_url="https://example.test/model.gguf",
            expected_size=10,
        )
        with tempfile.TemporaryDirectory(prefix="moss-download-cancel-", dir=ROOT) as temporary:
            target = Path(temporary) / "model.gguf"
            completed = []
            worker = DownloadWorker(spec, target, access_token="must-not-leak")
            response = FakeResponse(worker)
            worker.completed.connect(lambda ok, message: completed.append((ok, message)))
            with mock.patch("mossstudio.downloads.requests.get", return_value=response) as get:
                worker.run()
            self.assertFalse(completed[0][0])
            self.assertIn("cancelled", completed[0][1].lower())
            self.assertEqual(target.with_name("model.gguf.part").read_bytes(), data)
            self.assertFalse(target.exists())
            self.assertNotIn("Authorization", get.call_args.kwargs["headers"])

    def test_download_resumes_partial_file_and_verifies_final_checksum(self):
        initial = b"first-"
        remainder = b"rest"
        expected = initial + remainder
        spec = ModelFile(
            key="resume",
            label="Resume model",
            repo="",
            filename="model.gguf",
            folder="custom/resume",
            direct_url="https://example.test/model.gguf",
            sha256=hashlib.sha256(expected).hexdigest(),
            expected_size=len(expected),
        )

        class FakeResponse:
            status_code = 206
            headers = {"Content-Range": f"bytes {len(initial)}-{len(expected) - 1}/{len(expected)}", "Content-Length": str(len(remainder))}
            url = "https://example.test/model.gguf"

            def raise_for_status(self):
                return None

            def iter_content(self, _chunk_size):
                yield remainder

            def close(self):
                return None

        with tempfile.TemporaryDirectory(prefix="moss-download-resume-", dir=ROOT) as temporary:
            target = Path(temporary) / "model.gguf"
            target.with_name("model.gguf.part").write_bytes(initial)
            completed = []
            worker = DownloadWorker(spec, target)
            worker.completed.connect(lambda ok, message: completed.append((ok, message)))
            with mock.patch("mossstudio.downloads.requests.get", return_value=FakeResponse()) as get:
                worker.run()
            self.assertTrue(completed[0][0], completed[0][1])
            self.assertEqual(target.read_bytes(), expected)
            self.assertEqual(get.call_args.kwargs["headers"]["Range"], f"bytes={len(initial)}-")


if __name__ == "__main__":
    unittest.main()
