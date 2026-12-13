import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from mossstudio.hardware import (
    CompatibilityStatus,
    GPUDevice,
    HardwareInventory,
    _probe_nvidia_gpus,
    assess_backend_compatibility,
    hardware_snapshot,
)
from mossstudio.resource_manager import (
    ResourceManager,
    ResourceManagerError,
    ResourceRequest,
    append_recovery_advice,
    estimate_model_memory,
    provider_resource_policy,
    recovery_plan,
)


_MIB = 1024**2
_GIB = 1024**3


def inventory(
    *,
    ram_total: int = 16 * _GIB,
    ram_available: int = 8 * _GIB,
    gpu_free: int | None = 4 * _GIB,
    gpu_total: int | None = 4 * _GIB,
    compute_capability: str | None = "3.0",
    driver_version: str | None = "390.87",
    cpu_usage: float = 20,
) -> HardwareInventory:
    gpus = (
        GPUDevice(
            name="Quadro K3100M",
            vendor="NVIDIA",
            compute_capability=compute_capability,
            driver_version=driver_version,
            total_vram_bytes=gpu_total,
            free_vram_bytes=gpu_free,
        ),
    ) if gpu_total is not None else ()
    return HardwareInventory(
        system="Windows",
        cpu_name="Intel",
        cpu_architecture="AMD64",
        physical_cpu_cores=4,
        logical_cpu_cores=8,
        cpu_usage_percent=cpu_usage,
        ram_total_bytes=ram_total,
        ram_available_bytes=ram_available,
        ram_used_bytes=ram_total - ram_available,
        ram_usage_percent=100 * (ram_total - ram_available) / ram_total,
        gpus=gpus,
    )


class ResourceManagerTests(unittest.TestCase):
    def test_model_memory_estimate_is_an_explicit_lower_bound(self):
        estimate = estimate_model_memory((100, 250))
        self.assertEqual(estimate.weight_file_bytes, 350)
        self.assertEqual(estimate.known_bytes, 350)
        self.assertTrue(estimate.is_lower_bound)

        measured = estimate_model_memory((100,), runtime_overhead_bytes=50)
        self.assertEqual(measured.known_bytes, 150)
        self.assertFalse(measured.is_lower_bound)

        with self.assertRaises(ValueError):
            estimate_model_memory((-1,))

    def test_quadro_capability_is_separate_from_runtime_validation(self):
        hardware = inventory()
        unsupported = assess_backend_compatibility(
            "cuda",
            hardware,
            minimum_compute_capability="5.0",
        )
        self.assertEqual(unsupported.status, CompatibilityStatus.REQUIREMENTS_NOT_MET)

        unknown = assess_backend_compatibility("cuda", hardware)
        self.assertEqual(unknown.status, CompatibilityStatus.UNKNOWN)
        self.assertIn("runtime probing is required", unknown.details)
        self.assertEqual(
            assess_backend_compatibility("cpu", hardware).status,
            CompatibilityStatus.REQUIREMENTS_MET,
        )

        display = hardware_snapshot(inventory=hardware)
        self.assertEqual(display["GPU architecture"], "SM 30")
        self.assertEqual(display["VRAM"], "4.0 GB")
        self.assertEqual(display["RAM available"], "8.0 GB")
        self.assertIn("provider runtime probe", display["Backend compatibility"])

    def test_gpu_probe_keeps_known_memory_when_driver_lacks_compute_capability(self):
        executable = Path(r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe")
        base_query = SimpleNamespace(
            returncode=0,
            stdout="Quadro K3100M, 427.60, 4096, 43, 4053, 0\n",
            stderr="",
        )
        capability_query = SimpleNamespace(
            returncode=2,
            stdout="",
            stderr='Field "compute_cap" is not a valid field to query.\n',
        )
        with (
            mock.patch("mossstudio.hardware._nvidia_smi_candidates", return_value=(executable,)),
            mock.patch(
                "mossstudio.hardware.subprocess.run",
                side_effect=(base_query, capability_query),
            ),
        ):
            devices, errors = _probe_nvidia_gpus()

        self.assertEqual(len(devices), 1)
        self.assertEqual(devices[0].driver_version, "427.60")
        self.assertIsNone(devices[0].compute_capability)
        self.assertEqual(devices[0].total_vram_bytes, 4096 * _MIB)
        detected = replace(inventory(), gpus=devices)
        self.assertEqual(
            assess_backend_compatibility(
                "cuda",
                detected,
                minimum_compute_capability="3.0",
            ).status,
            CompatibilityStatus.UNKNOWN,
        )
        self.assertTrue(any("did not report compute capability" in error for error in errors))

    def test_scheduler_reserves_and_releases_configured_capacity(self):
        manager = ResourceManager(
            max_concurrent_jobs=2,
            snapshot_provider=inventory,
        )
        first = manager.reserve(ResourceRequest("job-1", "stable-diffusion.cpp", "moss"))
        second = manager.reserve(ResourceRequest("job-2", "ideogram4.6", "ideogram-fp8"))
        self.assertEqual(manager.status().active_jobs, 2)

        with self.assertRaisesRegex(ResourceManagerError, "capacity is reached"):
            manager.reserve(ResourceRequest("job-3", "stable-diffusion.cpp", "moss"))

        self.assertTrue(first.release())
        self.assertFalse(first.release())
        third = manager.reserve(ResourceRequest("job-3", "stable-diffusion.cpp", "moss"))
        self.assertEqual(manager.status().active_jobs, 2)
        self.assertTrue(second.release())
        self.assertTrue(third.release())
        self.assertEqual(manager.status().active_jobs, 0)

    def test_pressure_serializes_jobs_without_gpu_based_download_policy(self):
        pressured = inventory(ram_available=800 * _MIB, gpu_free=200 * _MIB)
        manager = ResourceManager(
            max_concurrent_jobs=2,
            snapshot_provider=lambda: pressured,
        )
        first = manager.reserve(ResourceRequest("job-1", "stable-diffusion.cpp", "moss"))
        self.assertEqual(manager.status().effective_capacity, 1)
        assessment = manager.assess(
            ResourceRequest("job-2", "stable-diffusion.cpp", "moss")
        )
        self.assertFalse(assessment.allowed)
        self.assertEqual(assessment.effective_capacity, 1)
        self.assertTrue(any("serialized" in warning for warning in assessment.warnings))
        first.release()

        critically_low_ram = inventory(ram_available=400 * _MIB)
        unsafe_manager = ResourceManager(snapshot_provider=lambda: critically_low_ram)
        with self.assertRaisesRegex(ResourceManagerError, "reserved for host stability"):
            unsafe_manager.reserve(ResourceRequest("job-3", "stable-diffusion.cpp", "moss"))

    def test_model_size_is_reported_but_not_treated_as_a_fit_guarantee(self):
        with tempfile.TemporaryDirectory() as temporary:
            model_file = Path(temporary) / "large-model.gguf"
            model_file.write_bytes(b"x" * 2048)
            manager = ResourceManager(snapshot_provider=inventory)
            assessment = manager.assess(
                ResourceRequest(
                    "large-model-job",
                    "stable-diffusion.cpp",
                    "large-model",
                    (model_file,),
                )
            )
        self.assertTrue(assessment.allowed)
        self.assertEqual(assessment.estimate.weight_file_bytes, 2048)
        self.assertTrue(assessment.estimate.is_lower_bound)

    def test_provider_memory_controls_are_evidence_gated(self):
        stable = provider_resource_policy("stable-diffusion.cpp")
        ideogram = provider_resource_policy("ideogram4.6")
        wangp = provider_resource_policy("wangp")
        self.assertEqual(stable.offload_modes, ("cpu",))
        self.assertEqual(ideogram.offload_modes, ())
        self.assertEqual(wangp.integration_status, "placeholder")
        self.assertEqual(wangp.offload_modes, ())
        self.assertIsNone(provider_resource_policy("unregistered"))

    def test_oom_recovery_is_advisory_and_provider_specific(self):
        stable = recovery_plan("stable-diffusion.cpp", "CUDA error: out of memory")
        self.assertTrue(stable.memory_pressure)
        self.assertTrue(any("CPU offload" in action for action in stable.actions))
        advice = append_recovery_advice("generation failed", stable.actions)
        self.assertIn("Suggested recovery:", advice)
        self.assertIn("CPU offload", advice)
        self.assertEqual(append_recovery_advice("generation failed", ()), "generation failed")
        self.assertFalse(
            recovery_plan("ideogram4.6", "model loaded successfully").memory_pressure
        )
        ideogram = recovery_plan("ideogram4.6", "out of memory")
        self.assertTrue(ideogram.memory_pressure)
        self.assertTrue(any("No Ideogram offload" in action for action in ideogram.actions))
        self.assertFalse(recovery_plan("wangp", "unrelated provider error").memory_pressure)


if __name__ == "__main__":
    unittest.main()
