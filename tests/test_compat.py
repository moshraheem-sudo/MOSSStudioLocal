import unittest

from mossstudio.compat import (
    Availability,
    EngineCapabilities,
    ExecutionMode,
    Hardware,
    assess,
    engine_args_for_mode,
)
from mossstudio.model_catalog import definition
from mossstudio.model_registry import STATUS_INSTALLED, STATUS_PARTIAL, ComponentLocation, InstalledModel

CPU_ENGINE = EngineCapabilities(
    "sd-cli.exe",
    True,
    flags=frozenset({"--backend", "--offload-to-cpu", "--mmap", "vid_gen", "--lora-model-dir", "--upscale-model"}),
    gpu_devices=(),
)
GPU_ENGINE = EngineCapabilities(
    "sd-cli-cuda.exe",
    True,
    flags=CPU_ENGINE.flags,
    gpu_devices=("CUDA0",),
)
CPU_ONLY_HARDWARE = Hardware(ram_gb=15.9, vram_gb=4.0, cores=8, gpu_name="Quadro K3100M")


def installed(model_id: str, *, status: str = STATUS_INSTALLED, indexed: bool = True, missing=()) -> InstalledModel:
    model = definition(model_id)
    components = {
        key: ComponentLocation(key, f"D:/models/{key}.bin", 1024, 1)
        for key in (model.component_keys if model else ())
    }
    return InstalledModel(model_id, status=status, components=components, missing=tuple(missing), indexed=indexed)


class CompatibilityTests(unittest.TestCase):
    def test_missing_engine_is_not_ready(self):
        result = assess(definition("moss"), installed("moss"), EngineCapabilities("", False), CPU_ONLY_HARDWARE)
        self.assertEqual(result.status, Availability.NEEDS_DEPENDENCIES)
        self.assertFalse(result.runnable)

    def test_missing_component_files_reports_exact_group(self):
        record = installed("moss", status=STATUS_PARTIAL, missing=("tokenizer.json",))
        result = assess(definition("moss"), record, CPU_ENGINE, CPU_ONLY_HARDWARE)
        self.assertEqual(result.status, Availability.MISSING_COMPONENTS)
        self.assertIn("tokenizer.json", result.detail)

    def test_not_installed_model_is_not_ready(self):
        result = assess(definition("moss"), InstalledModel("moss"), CPU_ENGINE, CPU_ONLY_HARDWARE)
        self.assertEqual(result.status, Availability.NOT_INSTALLED)
        self.assertFalse(result.runnable)

    def test_cpu_mode_allows_video_model_without_vram_gate(self):
        result = assess(definition("wan22_i2v"), installed("wan22_i2v"), CPU_ENGINE, CPU_ONLY_HARDWARE, ExecutionMode.CPU)
        self.assertTrue(result.runnable)
        self.assertEqual(result.status, Availability.READY_SLOW)
        self.assertEqual(result.backend, "cpu")

    def test_auto_mode_uses_cpu_when_engine_has_no_gpu(self):
        result = assess(definition("moss"), installed("moss"), CPU_ENGINE, CPU_ONLY_HARDWARE, ExecutionMode.AUTO)
        self.assertTrue(result.runnable)
        self.assertIn(result.status, (Availability.READY_CPU_ONLY, Availability.READY_SLOW))

    def test_gpu_mode_is_incompatible_without_gpu_backend(self):
        result = assess(definition("moss"), installed("moss"), CPU_ENGINE, CPU_ONLY_HARDWARE, ExecutionMode.GPU)
        self.assertEqual(result.status, Availability.INCOMPATIBLE)
        self.assertFalse(result.runnable)

    def test_low_vram_gpu_uses_offload_in_hybrid_mode(self):
        result = assess(definition("moss"), installed("moss"), GPU_ENGINE, CPU_ONLY_HARDWARE, ExecutionMode.HYBRID)
        self.assertTrue(result.runnable)
        self.assertEqual(result.status, Availability.READY_SLOW)

    def test_gpu_mode_with_enough_vram_is_ready(self):
        hardware = Hardware(ram_gb=32, vram_gb=24, cores=16, gpu_name="RTX 4090")
        result = assess(definition("moss"), installed("moss"), GPU_ENGINE, hardware, ExecutionMode.GPU)
        self.assertEqual(result.status, Availability.READY)
        self.assertTrue(result.runnable)

    def test_insufficient_ram_blocks_cpu_execution(self):
        hardware = Hardware(ram_gb=8, vram_gb=0, cores=4, gpu_name="")
        result = assess(definition("moss"), installed("moss"), CPU_ENGINE, hardware, ExecutionMode.CPU)
        self.assertEqual(result.status, Availability.INCOMPATIBLE)

    def test_comfyui_model_is_never_ready(self):
        result = assess(definition("p_h3_image"), installed("p_h3_image"), CPU_ENGINE, CPU_ONLY_HARDWARE)
        self.assertEqual(result.status, Availability.UNSUPPORTED_ENGINE)
        self.assertFalse(result.runnable)

    def test_files_outside_model_folder_are_reported_not_indexed(self):
        result = assess(definition("moss"), installed("moss", indexed=False), CPU_ENGINE, CPU_ONLY_HARDWARE)
        self.assertEqual(result.status, Availability.NOT_INDEXED)
        self.assertTrue(result.runnable)

    def test_ideoogram_runtime_missing_is_a_dependency(self):
        result = assess(
            definition("ideogram_46_nf4"),
            InstalledModel("ideogram_46_nf4", status=STATUS_INSTALLED),
            CPU_ENGINE,
            Hardware(ram_gb=32, vram_gb=24, cores=16, gpu_name="RTX 4090"),
            runtime_ready=False,
        )
        self.assertEqual(result.status, Availability.NEEDS_DEPENDENCIES)

    def test_execution_mode_maps_to_engine_options(self):
        self.assertEqual(engine_args_for_mode("cpu", CPU_ENGINE)["compute_backend"], "cpu")
        self.assertTrue(engine_args_for_mode("hybrid", GPU_ENGINE)["offload"])
        self.assertEqual(engine_args_for_mode("gpu", GPU_ENGINE)["compute_backend"], "gpu")


if __name__ == "__main__":
    unittest.main()
