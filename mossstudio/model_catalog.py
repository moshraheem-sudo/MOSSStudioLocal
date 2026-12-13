"""Model capability catalog.

One place that says what every model can do, which component files it needs,
and which base model or engine it depends on. The UI reads this catalog instead
of guessing from download suites or from where a file was installed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

TASK_TEXT_TO_IMAGE = "text-to-image"
TASK_IMAGE_EDIT = "image-edit"
TASK_IMAGE_TO_IMAGE = "image-to-image"
TASK_TEXT_TO_VIDEO = "text-to-video"
TASK_IMAGE_TO_VIDEO = "image-to-video"
TASK_UPSCALE = "upscale"
TASK_LORA = "lora"

TASK_LABELS = {
    TASK_TEXT_TO_IMAGE: "Image",
    TASK_IMAGE_EDIT: "Edit",
    TASK_IMAGE_TO_IMAGE: "Img2Img",
    TASK_TEXT_TO_VIDEO: "Video",
    TASK_IMAGE_TO_VIDEO: "Image-to-Video",
    TASK_UPSCALE: "Upscale",
    TASK_LORA: "LoRA",
}

# Model groups used by the generation-window filter.
FILTER_IMAGE = "image"
FILTER_EDIT = "edit"
FILTER_VIDEO = "video"
FILTER_ALL = "all"

FILTER_LABELS = (
    ("Image generation", FILTER_IMAGE),
    ("Image editing", FILTER_EDIT),
    ("Video generation", FILTER_VIDEO),
    ("All models (advanced)", FILTER_ALL),
)

FILTER_TASKS = {
    FILTER_IMAGE: (TASK_TEXT_TO_IMAGE,),
    FILTER_EDIT: (TASK_IMAGE_EDIT, TASK_IMAGE_TO_IMAGE),
    FILTER_VIDEO: (TASK_TEXT_TO_VIDEO, TASK_IMAGE_TO_VIDEO),
}


@dataclass(frozen=True)
class ModelDefinition:
    model_id: str
    label: str
    family: str
    # Each component group is a tuple of file keys; any one key satisfies it.
    components: tuple[tuple[str, ...], ...]
    tasks: tuple[str, ...]
    engine: str = "sd-cli"  # sd-cli | comfyui | ideogram
    profile: str = "image"  # image | video | utility
    base_model: str | None = None
    optional_components: tuple[str, ...] = ()
    min_ram_gb: float = 0.0
    min_vram_gb: float = 0.0
    recommended_vram_gb: float = 0.0
    slow_on_cpu: bool = False
    needs_source_image: bool = False
    supports_offload: bool = True
    note: str = ""

    @property
    def component_keys(self) -> tuple[str, ...]:
        return tuple(key for group in self.components for key in group)

    @property
    def required_groups(self) -> tuple[tuple[str, ...], ...]:
        return self.components

    def supports(self, task: str) -> bool:
        return task in self.tasks

    @property
    def task_text(self) -> str:
        return ", ".join(TASK_LABELS[task] for task in self.tasks if task in TASK_LABELS) or "Utility"


@dataclass(frozen=True)
class AdapterDefinition:
    key: str
    label: str
    base_model: str
    family: str
    min_ram_gb: float = 0.0

    @property
    def task_text(self) -> str:
        return TASK_LABELS[TASK_LORA]


MODEL_DEFINITIONS: tuple[ModelDefinition, ...] = (
    ModelDefinition(
        "ideogram_46_bf16",
        "Ideogram 4.6 Dev BF16",
        "ideogram",
        (),
        (TASK_TEXT_TO_IMAGE, TASK_IMAGE_EDIT),
        engine="ideogram",
        min_ram_gb=38,
        min_vram_gb=38,
        recommended_vram_gb=48,
        needs_source_image=False,
        supports_offload=False,
        note="38 GB BF16 weights. Requires the Ideogram runtime, an accepted license and a saved token.",
    ),
    ModelDefinition(
        "ideogram_46_fp8",
        "Ideogram 4.6 Dev FP8",
        "ideogram",
        (),
        (TASK_TEXT_TO_IMAGE, TASK_IMAGE_EDIT),
        engine="ideogram",
        min_vram_gb=24,
        recommended_vram_gb=32,
        supports_offload=False,
        note="21 GB FP8 weights. The publisher recommends about 24 GB GPU memory.",
    ),
    ModelDefinition(
        "ideogram_46_nf4",
        "Ideogram 4.6 Dev NF4",
        "ideogram",
        (),
        (TASK_TEXT_TO_IMAGE, TASK_IMAGE_EDIT),
        engine="ideogram",
        min_vram_gb=14,
        recommended_vram_gb=24,
        supports_offload=False,
        note="14 GB NF4 weights. CUDA or ROCm is required.",
    ),
    ModelDefinition(
        "moss",
        "MOSS Image Base Suite",
        "moss",
        (("base", "base_q8"), ("qwen",), ("vae",), ("tokenizer",)),
        (TASK_TEXT_TO_IMAGE, TASK_IMAGE_TO_IMAGE, TASK_IMAGE_EDIT),
        base_model=None,
        optional_components=("alt_lora", "original_lora"),
        min_ram_gb=16,
        min_vram_gb=8,
        recommended_vram_gb=12,
        note="Base diffusion model, Qwen text encoder, FLUX VAE and tokenizer. LoRA files attach to this base.",
    ),
    ModelDefinition(
        "z_image",
        "Z-Image-Turbo",
        "z_image",
        (("z_image_diffusion",), ("z_image_encoder",), ("z_image_vae",)),
        (TASK_TEXT_TO_IMAGE,),
        min_ram_gb=16,
        min_vram_gb=6,
        recommended_vram_gb=8,
        slow_on_cpu=True,
        note="8-step Apache-2.0 text-to-image family.",
    ),
    ModelDefinition(
        "flux2_klein",
        "FLUX.2 Klein 4B",
        "flux2_klein",
        (("flux2_klein_diffusion",), ("flux2_klein_encoder",), ("flux2_klein_vae",)),
        (TASK_TEXT_TO_IMAGE, TASK_IMAGE_TO_IMAGE, TASK_IMAGE_EDIT),
        min_ram_gb=16,
        min_vram_gb=8,
        recommended_vram_gb=13,
        slow_on_cpu=True,
        note="4-step model for text-to-image and reference-image editing.",
    ),
    ModelDefinition(
        "flux1_schnell",
        "FLUX.1 Schnell",
        "flux1_schnell",
        (("flux1_schnell_diffusion",), ("flux1_schnell_clip",), ("flux1_schnell_t5",), ("flux1_schnell_vae",)),
        (TASK_TEXT_TO_IMAGE,),
        min_ram_gb=16,
        min_vram_gb=8,
        recommended_vram_gb=12,
        slow_on_cpu=True,
        note="Distilled 1-4 step FLUX model.",
    ),
    ModelDefinition(
        "qwen_turbo",
        "Qwen-Image 2.1 Turbo",
        "qwen_turbo",
        (("qwen_turbo_diffusion", "qwen_turbo_diffusion_q8"), ("qwen_turbo_encoder",), ("qwen_turbo_vae",)),
        (TASK_TEXT_TO_IMAGE, TASK_IMAGE_TO_IMAGE, TASK_IMAGE_EDIT),
        min_ram_gb=16,
        min_vram_gb=8,
        recommended_vram_gb=12,
        slow_on_cpu=True,
        note="8-step model. One diffusion checkpoint (Q4_K_M or Q8_0) is enough.",
    ),
    ModelDefinition(
        "lustify_sdxl",
        "LUSTIFY v2.0 SDXL",
        "sdxl",
        (("lustify_sdxl",),),
        (TASK_TEXT_TO_IMAGE, TASK_IMAGE_TO_IMAGE),
        min_ram_gb=8,
        min_vram_gb=6,
        recommended_vram_gb=8,
        note="Self-contained SDXL checkpoint. It needs no companion files.",
    ),
    ModelDefinition(
        "realcore_pony",
        "RealCore Pony v2.0 SDXL",
        "sdxl",
        (("realcore_pony",),),
        (TASK_TEXT_TO_IMAGE, TASK_IMAGE_TO_IMAGE),
        min_ram_gb=8,
        min_vram_gb=6,
        recommended_vram_gb=8,
        note="Self-contained SDXL checkpoint. It needs no companion files.",
    ),
    ModelDefinition(
        "pony_v6",
        "Pony Diffusion V6 XL",
        "sdxl",
        (("pony_v6",),),
        (TASK_TEXT_TO_IMAGE, TASK_IMAGE_TO_IMAGE),
        min_ram_gb=8,
        min_vram_gb=6,
        recommended_vram_gb=8,
        note="Self-contained SDXL checkpoint. It needs no companion files.",
    ),
    ModelDefinition(
        "qwen_edit",
        "Qwen Image Edit 2509",
        "qwen_edit",
        (("edit_diffusion",), ("edit_llm",), ("edit_vision",), ("edit_vae",)),
        (TASK_IMAGE_EDIT, TASK_IMAGE_TO_IMAGE),
        min_ram_gb=16,
        min_vram_gb=12,
        recommended_vram_gb=16,
        needs_source_image=True,
        slow_on_cpu=True,
        note="Editing model. It needs a source image and the vision projector file.",
    ),
    ModelDefinition(
        "p_h3_image",
        "PrunaAI P-H3-Image",
        "p_h3_image",
        (("p_h3_diffusion",), ("p_h3_text_encoder",), ("p_h3_vae",)),
        (TASK_TEXT_TO_IMAGE, TASK_IMAGE_EDIT),
        engine="comfyui",
        min_vram_gb=21,
        recommended_vram_gb=24,
        slow_on_cpu=False,
        supports_offload=False,
        note="W4A8 ComfyUI files. This app engine cannot load them.",
    ),
    ModelDefinition(
        "wan22_i2v",
        "Wan2.2 I2V 14B + NSFW LoRA",
        "wan22_i2v",
        (
            ("wan22_i2v_high",),
            ("wan22_i2v_low",),
            ("wan22_i2v_encoder",),
            ("wan22_i2v_vae",),
        ),
        (TASK_IMAGE_TO_VIDEO,),
        profile="video",
        optional_components=("wan22_i2v_lora_high", "wan22_i2v_lora_low"),
        min_ram_gb=8,
        min_vram_gb=12,
        recommended_vram_gb=24,
        slow_on_cpu=True,
        needs_source_image=True,
        note="Image-to-video: high-noise and low-noise experts, text encoder, VAE and two LoRA adapters.",
    ),
    ModelDefinition(
        "upscaler",
        "Real-ESRGAN x4plus",
        "utilities",
        (("upscaler",),),
        (TASK_UPSCALE,),
        profile="utility",
        supports_offload=False,
        note="Image upscaling model for the engine upscale mode.",
    ),
    ModelDefinition(
        "translator_ar_en",
        "Offline Arabic to English Translator",
        "utilities",
        (("translator_ar_en",),),
        (),
        profile="utility",
        supports_offload=False,
        note="Local prompt translator. No GPU is needed.",
    ),
)

ADAPTER_DEFINITIONS: tuple[AdapterDefinition, ...] = (
    AdapterDefinition("alt_lora", "MOSS NSFW LoRA (Alternative 1750)", "moss", "moss"),
    AdapterDefinition("original_lora", "MOSS NSFW LoRA (Original)", "moss", "moss"),
    AdapterDefinition("wan22_i2v_lora_high", "Wan2.2 NSFW LoRA High-Noise", "wan22_i2v", "wan22_i2v"),
    AdapterDefinition("wan22_i2v_lora_low", "Wan2.2 NSFW LoRA Low-Noise", "wan22_i2v", "wan22_i2v"),
    AdapterDefinition("p_h3_lora", "P-H3-Image LoRA", "p_h3_image", "p_h3_image"),
)

_BY_ID = {item.model_id: item for item in MODEL_DEFINITIONS}
_ADAPTER_BY_KEY = {item.key: item for item in ADAPTER_DEFINITIONS}


def definition(model_id: str) -> ModelDefinition | None:
    return _BY_ID.get(str(model_id))


def adapter_for_component(key: str) -> AdapterDefinition | None:
    return _ADAPTER_BY_KEY.get(str(key))


def model_definitions() -> tuple[ModelDefinition, ...]:
    return MODEL_DEFINITIONS


def models_for_filter(filter_key: str) -> tuple[ModelDefinition, ...]:
    if filter_key == FILTER_ALL or filter_key not in FILTER_TASKS:
        return MODEL_DEFINITIONS
    wanted = FILTER_TASKS[filter_key]
    return tuple(item for item in MODEL_DEFINITIONS if any(task in wanted for task in item.tasks))


def models_for_task(task: str) -> tuple[ModelDefinition, ...]:
    return tuple(item for item in MODEL_DEFINITIONS if item.supports(task))


def component_filenames(specs: Iterable[object]) -> dict[str, str]:
    """Map component key to the file name the download catalog expects."""
    names: dict[str, str] = {}
    for spec in specs:
        key = getattr(spec, "key", None)
        filename = getattr(spec, "filename", None)
        if key and filename:
            names[str(key)] = str(filename)
    return names


def model_groups(definitions: Iterable[ModelDefinition] | None = None) -> dict[str, tuple[tuple[str, ...], ...]]:
    return {item.model_id: item.required_groups for item in (definitions or MODEL_DEFINITIONS)}


def required_component_keys(definitions: Iterable[ModelDefinition] | None = None) -> tuple[str, ...]:
    keys: list[str] = []
    for item in definitions or MODEL_DEFINITIONS:
        for key in item.component_keys:
            if key not in keys:
                keys.append(key)
    return tuple(keys)


def group_missing_filename_label(group: tuple[str, ...], filenames: dict[str, str]) -> str:
    names = [filenames.get(key, key) for key in group]
    return " or ".join(names)
