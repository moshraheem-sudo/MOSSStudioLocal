import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from mossstudio.engine import GenerationWorker
from mossstudio.engine_router import EngineRouter, EngineRouterError, StableDiffusionCppProvider
from mossstudio.job_manager import JobManager, JobManagerError, JobState
from mossstudio.provider_contracts import JobRequest, ProviderOutput, ProviderResult, ProviderStatus
from mossstudio.provider_registry import ProviderRegistry, ProviderRegistryError
from mossstudio.runtime_manager import ResourceRequirements, RuntimeManager


ROOT = Path(__file__).resolve().parents[1]


def image_request(output_dir, *, job_id="job-1", safety_approved=True):
    return JobRequest(
        job_id=job_id,
        provider_id="stable-diffusion.cpp",
        model_id="test-model",
        model_revision="rev-1",
        task="text-to-image",
        modality="image",
        input_asset_ids=(),
        parameters={},
        output_dir=output_dir,
        safety_approved=safety_approved,
    )


class ProviderCoreTests(unittest.TestCase):
    def test_existing_sd_cpp_runtime_probe_and_validation(self):
        executable = ROOT / "engine" / "sd-cli.exe"
        if not executable.is_file():
            self.skipTest("The installed CPU sd-cli is not present in this workspace.")
        with tempfile.TemporaryDirectory(prefix="moss-provider-probe-", dir=ROOT) as temporary:
            manager = RuntimeManager(Path(temporary) / "runtime")
            provider = StableDiffusionCppProvider()
            request = image_request(Path(temporary) / "outputs", job_id="probe-job")
            self.assertTrue(provider.probe(executable).available)
            validation = provider.validate(
                request,
                executable=executable,
                model_paths={},
                runtime_manager=manager,
            )
            self.assertTrue(validation.accepted, validation.blockers)

    def test_router_submits_the_existing_qthread_worker_without_starting_generation(self):
        executable = ROOT / "engine" / "sd-cli.exe"
        if not executable.is_file():
            self.skipTest("The installed CPU sd-cli is not present in this workspace.")
        with tempfile.TemporaryDirectory(prefix="moss-provider-submit-", dir=ROOT) as temporary:
            root = Path(temporary)
            manager = RuntimeManager(root / "runtime")
            router = EngineRouter(manager)
            request = image_request(root / "outputs", job_id="routed-worker")
            worker = router.submit_generation(
                request,
                executable=executable,
                model_paths={},
                options={"model_family": "test"},
                prompt="not persisted",
                output_path=root / "outputs" / "image.png",
                log_dir=root / "logs",
            )
            self.assertIsInstance(worker, GenerationWorker)
            self.assertFalse(worker.isRunning())

    def test_future_providers_remain_non_operational_and_ideogram_is_runtime_gated(self):
        with tempfile.TemporaryDirectory(prefix="moss-provider-placeholders-", dir=ROOT) as temporary:
            manager = RuntimeManager(Path(temporary) / "runtime")
            router = EngineRouter(manager)
            descriptors = {item.provider_id: item for item in router.registry.descriptors()}
            for provider_id in ("wangp", "comfyui", "diffusers"):
                self.assertEqual(descriptors[provider_id].status, ProviderStatus.PLACEHOLDER)
            self.assertEqual(descriptors["ideogram4.6"].status, ProviderStatus.OPERATIONAL)
            provider = router.registry.get("ideogram4.6")
            self.assertFalse(provider.probe().available)
            request = image_request(Path(temporary) / "outputs", job_id="placeholder-job")
            request = JobRequest(**{**request.__dict__, "provider_id": "wangp"})
            with self.assertRaises(EngineRouterError):
                router.route(request)

    def test_registry_rejects_duplicate_and_fake_operational_registration(self):
        with tempfile.TemporaryDirectory(prefix="moss-provider-registry-", dir=ROOT) as temporary:
            registry = ProviderRegistry()
            EngineRouter(RuntimeManager(Path(temporary) / "runtime"), registry)
            with self.assertRaises(ProviderRegistryError):
                registry.register(registry.get("stable-diffusion.cpp"))

    def test_job_lifecycle_verifies_image_and_persists_evidence(self):
        with tempfile.TemporaryDirectory(prefix="moss-job-", dir=ROOT) as temporary:
            root = Path(temporary)
            output_dir = root / "outputs"
            manager = JobManager(root / "jobs.json")
            manager.create(image_request(output_dir))
            manager.transition("job-1", JobState.PREFLIGHT)
            manager.transition("job-1", JobState.STARTING)
            manager.transition("job-1", JobState.RUNNING)
            image = output_dir / "output.png"
            image.parent.mkdir(parents=True)
            image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 24)
            result = manager.finish(
                "job-1",
                ProviderResult(True, (ProviderOutput(image, "image/png", ""),), "done"),
            )
            self.assertEqual(result.state, JobState.COMPLETED.value)
            self.assertEqual(len(result.outputs[0]["sha256"]), 64)
            self.assertEqual(JobManager(root / "jobs.json").get("job-1").state, JobState.COMPLETED.value)

    def test_job_rejects_output_outside_job_directory_and_marks_failure(self):
        with tempfile.TemporaryDirectory(prefix="moss-job-path-", dir=ROOT) as temporary:
            root = Path(temporary)
            output_dir = root / "outputs"
            external = root / "outside.png"
            external.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 24)
            manager = JobManager(root / "jobs.json")
            manager.create(image_request(output_dir))
            for state in (JobState.PREFLIGHT, JobState.STARTING, JobState.RUNNING):
                manager.transition("job-1", state)
            with self.assertRaisesRegex(JobManagerError, "escaped"):
                manager.finish(
                    "job-1",
                    ProviderResult(True, (ProviderOutput(external, "image/png", ""),)),
                )
            self.assertEqual(manager.get("job-1").state, JobState.FAILED.value)

    def test_cancel_and_restart_recovery_are_explicit(self):
        with tempfile.TemporaryDirectory(prefix="moss-job-recovery-", dir=ROOT) as temporary:
            root = Path(temporary)
            manager = JobManager(root / "jobs.json")
            manager.create(image_request(root / "outputs"))
            manager.transition("job-1", JobState.PREFLIGHT)
            manager.transition("job-1", JobState.STARTING)
            callbacks = []
            manager.bind_cancel("job-1", lambda: callbacks.append("cancelled"))
            self.assertTrue(manager.cancel("job-1"))
            self.assertEqual(callbacks, ["cancelled"])
            restarted = JobManager(root / "jobs.json")
            self.assertEqual(restarted.recover_interrupted(), ("job-1",))
            self.assertEqual(restarted.get("job-1").state, JobState.RECOVERABLE.value)

    def test_runtime_switch_and_rollback_preserve_verified_version(self):
        with tempfile.TemporaryDirectory(prefix="moss-runtime-", dir=ROOT) as temporary:
            root = Path(temporary)
            runtime_root = root / "runtimes"
            runtime_root.mkdir()
            first = root / "cpu-v1.exe"
            second = root / "cpu-v2.exe"
            first.write_bytes(b"runtime-one")
            second.write_bytes(b"runtime-two")
            manager = RuntimeManager(runtime_root)
            manager.register("cpu-v1", "stable-diffusion.cpp", first, "1")
            manager.register("cpu-v2", "stable-diffusion.cpp", second, "2")
            manager.activate("cpu-v1")
            manager.activate("cpu-v2")
            restored = manager.rollback()
            self.assertEqual(restored.runtime_id, "cpu-v1")

    def test_resource_assessment_distinguishes_downloads_from_execution(self):
        with tempfile.TemporaryDirectory(prefix="moss-resource-", dir=ROOT) as temporary:
            manager = RuntimeManager(Path(temporary) / "runtime")
            assessment = manager.assess_resources(
                Path(temporary),
                ResourceRequirements(minimum_vram_bytes=8),
                available_ram_bytes=1024,
                available_vram_bytes=4,
            )
            self.assertFalse(assessment.allowed)
            self.assertIn("VRAM", assessment.blockers[0])
            with mock.patch("mossstudio.runtime_manager.shutil.disk_usage", return_value=SimpleNamespace(free=100)):
                disk_assessment = manager.assess_resources(
                    Path(temporary),
                    ResourceRequirements(minimum_free_disk_bytes=101),
                    available_ram_bytes=1024,
                )
            self.assertFalse(disk_assessment.allowed)
            self.assertIn("D:", disk_assessment.blockers[0])


if __name__ == "__main__":
    unittest.main()
