from __future__ import annotations



import hashlib
import json

import os

import time

from dataclasses import dataclass

from pathlib import Path

from urllib.parse import urlsplit


import requests

from PySide6.QtCore import QThread, Signal

from mossstudio.model_manager import (
    check_download_space,
    huggingface_file_url,
    validate_direct_download_url,
    validate_download_authorization,
    require_d_drive,
)




@dataclass(frozen=True)

class ModelFile:

    key: str

    label: str

    repo: str

    filename: str

    folder: str

    sha256: str | None = None

    remote_path: str | None = None

    direct_url: str | None = None

    role: str | None = None

    local_path: str | None = None

    active: bool = False

    expected_size: int | None = None

    revision: str = "main"

    requires_auth: bool = False

    requires_license: bool = False

    license_accepted: bool = False

    model_format: str | None = None

    repository_layout: bool = False

    license: str | None = None

    git_oid: str | None = None


    @property

    def url(self):

        return self.direct_url or huggingface_file_url(self.repo, self.revision, self.remote_path or self.filename)





MODEL_FILES = [

    ModelFile("translator_ar_en", "Offline Arabic → English Translator (78 MB) — Optional", "", "translate-ar_en-1_0.argosmodel", "translations", direct_url="https://data.argosopentech.com/argospm/v1/translate-ar_en-1_0.argosmodel"),

    ModelFile("base", "MOSS Image SFT Q4_K_S (3.46 GB)", "axiomofmind/Moss-Image-SFT-GGUF", "MOSS-Image-SFT-Q4_K_S.gguf", "diffusion", "2AA25EBEFA78AC0AA243E7FB29DC0B8FC47D0367D5161EA87EF753BED130AB1B"),

    ModelFile("base_q8", "MOSS Image SFT Q8_0 (5.71 GB)", "axiomofmind/Moss-Image-SFT-GGUF", "MOSS-Image-SFT-Q8_0.gguf", "diffusion", "8349EBDD643F2C66DA6B25789DB7DF3CC708A86C051C56207FDE699156BFAD8E"),

    ModelFile("original_lora", "Original LoRA F16 (70.9 MiB)", "axiomofmind/Moss-image-nsfw-uncensored-lora-GGUF", "MOSS-Image-NSFW-Uncensored-LoRA-F16.gguf", "loras", "2C3E044A3331A94416ED91610CCD5135DF0F79F0CB3D5DB5983DE0FB5DFA5603"),

    ModelFile("alt_lora", "Alternative 1750 LoRA F16 (70.9 MiB)", "axiomofmind/Moss-image-nsfw-uncensored-lora-GGUF", "MOSS-Image-NSFW-Uncensored-LoRA-Alternative-1750-F16.gguf", "loras", "6366D060B9653C5B72C0694238A09B01787F3CA610E7F27AF051A5AED8FFF7D8"),

    ModelFile("qwen", "Qwen3.5-9B Q4_K_M (5.68 GB)", "unsloth/Qwen3.5-9B-GGUF", "Qwen3.5-9B-Q4_K_M.gguf", "text_encoder", "03B74727A860A56338E042C4420BB3F04B2FEC5734175F4CB9FA853DAF52B7E8"),

    ModelFile("vae", "FLUX.2 VAE (336 MB)", "Comfy-Org/MOSS-Image", "flux2-vae.safetensors", "vae", "868FE7B343CC8F3A19DBCFC AFBC3D5F888802BE3F89BD81B65B3621A066CE8F3".replace(" ", ""), remote_path="vae/flux2-vae.safetensors"),

    ModelFile("tokenizer", "MOSS tokenizer.json", "OpenMOSS-Team/MOSS-Image-Base", "tokenizer.json", "tokenizer", "06B9509352D2AF50381AB2247E083B80D32D5C0ABA91C272CA9FF729B6A0E523", remote_path="tokenizer/tokenizer.json"),

    # Optional full instruction-edit stack (independent from the MOSS text-to-image stack).

    ModelFile("edit_diffusion", "Qwen Image Edit 2509 Q4_K_S (12.2 GB) — Image Editing", "unsloth/Qwen-Image-Edit-2509-GGUF", "qwen-image-edit-2509-Q4_K_S.gguf", "optional/qwen_image_edit", "D1164C7C2E5B720286C5964E54D3B25C3F4CD6E1FD94198C1EA898A38B15F43E"),

    ModelFile("edit_llm", "Qwen2.5-VL 7B Q4_K_M — Text and Image Encoder", "ggml-org/Qwen2.5-VL-7B-Instruct-GGUF", "Qwen2.5-VL-7B-Instruct-Q4_K_M.gguf", "optional/qwen_vl", "9258BF05B12686D097FF3B6B18D968AB393649780AA2B3CD67FEC43D50554392"),

    ModelFile("edit_vision", "Qwen2.5-VL mmproj Q8_0 — Vision Encoder", "ggml-org/Qwen2.5-VL-7B-Instruct-GGUF", "mmproj-Qwen2.5-VL-7B-Instruct-Q8_0.gguf", "optional/qwen_vl", "2DDB555391BAE966E412DEAB9E07B58AFA18BCC06930BA0F1C78A3695AB9E506"),

    ModelFile("edit_vae", "Qwen Image VAE (254 MB) — Image Editing", "Qwen/Qwen-Image", "diffusion_pytorch_model.safetensors", "optional/qwen_image_vae", "0C8BC8B758C649ABEF9EA407B95408389A3B2F610D0D10FCB054FE171D0A8344", remote_path="vae/diffusion_pytorch_model.safetensors"),

    ModelFile("upscaler", "Real-ESRGAN x4plus (67 MB) — 4× Upscaler", "amd/realesrgan-x4plus", "RealESRGAN_x4plus.pth", "optional/upscaler", "4FA0D38905F75AC06EB49A7951B426670021BE3018265FD191D2125DF9D682F1"),

    ModelFile("lustify_sdxl", "LUSTIFY v2 SDXL — Photorealistic NSFW/SFW (6.94 GB)", "shootstuff/LUSTIFY-v2.0", "lustifySDXLNSFWSFW_v20.safetensors", "sdxl", "34CAF7F4FCCF4456545D9628248A6F833B7C4F5AC4778EDF3F4B912FB25DA329", expected_size=6938043264),

    ModelFile("realcore_pony", "RealCore Pony v2.0 — SDXL checkpoint (6.94 GB)", "rityak/RealCore_Pony", "RealCore_Pony_v20.safetensors", "sdxl", "9147C8C1BB14D13CCE45C833ADC9E29305EE12A131139B61EF4B9CF389C6BCD1", direct_url="https://huggingface.co/rityak/RealCore_Pony/resolve/main/RealCore_Pony_v20.safetensors?download=true", role="sdxl", expected_size=6938160794),

    ModelFile("pony_v6", "Pony Diffusion V6 XL — SDXL checkpoint (6.94 GB)", "civitai", "ponyDiffusionV6XL_v6StartWithThisOne.safetensors", "sdxl", "67AB2FD8EC439A89B3FEDB15CC65F54336AF163C7EB5E4F2ACC98F090A29B0B3", direct_url="https://civitai.com/api/download/models/290640?fileId=228616", role="sdxl", expected_size=6938041050),

    # Qwen-Image-2.1-Turbo (Quantized Fast 8-Step)

    ModelFile("qwen_turbo_diffusion", "Qwen-Image-2.1-Turbo Q4_K_M (8-Step Fast) (4.63 GB)", "abenzerps/Qwen-Image-2.1-Turbo-Quantized", "qwen-image-2.1-turbo-Q4_K_M.gguf", "optional/qwen_turbo", "14BE42DDC6E324682DD8E073AB32A0A4B3B8CD93657D6EC419DAE3CC5F22EF78", role="qwen_turbo"),

    ModelFile("qwen_turbo_diffusion_q8", "Qwen-Image-2.1-Turbo Q8_0 High-Precision (8.04 GB)", "abenzerps/Qwen-Image-2.1-Turbo-Quantized", "qwen-image-2.1-turbo-Q8_0.gguf", "optional/qwen_turbo", "9C2FD9B645811AE5F2B41E60ADEE832510A23929BC05BD6F8CC48D34A17B079E", role="qwen_turbo"),

    ModelFile("qwen_turbo_encoder", "Qwen3-VL 8B Int8 — Text & Vision Encoder (8.70 GB)", "abenzerps/Qwen-Image-2.1-Turbo-Quantized", "qwen3vl_8b_int8_convrot.safetensors", "optional/qwen_turbo", "8BFD0F6E12ABF2D2D697ECC888E5E90B0D6741D6708F05799F53AFA560452E8F", remote_path="text_encoders/qwen3vl_8b_int8_convrot.safetensors", role="qwen_turbo"),

    ModelFile("qwen_turbo_vae", "Qwen-Image-2.1 VAE BF16 (254 MB)", "abenzerps/Qwen-Image-2.1-Turbo-Quantized", "qwen_image_2.1_vae_bf16.safetensors", "optional/qwen_turbo", "BB21F7473051E1AC368515DD3F2E15CD44D7A11748EE8823E1DDCA3E4876B7C9", remote_path="vae/qwen_image_2.1_vae_bf16.safetensors", role="qwen_turbo"),

    # PrunaAI P-H3-Image (Fast 8-Step MiniMax-H3 / Ref2VA)

    ModelFile("p_h3_diffusion", "P-H3-Image W4A8 (Fast 8-Step) — PrunaAI (12.4 GB)", "PrunaAI/P-H3-Image-Comfy", "p-h3-image_w4a8.safetensors", "optional/p_h3_image", "12EA30D6FDE736DD69EF16658CE9438823A06E351AC3FA335CC4A3CE6BB17A43", remote_path="diffusion_models/p-h3-image_w4a8.safetensors", role="p_h3_image", expected_size=13362068864),

    ModelFile("p_h3_text_encoder", "P-H3-Image Text Encoder W4A8 (3.33 GB)", "PrunaAI/P-H3-Image-Comfy", "p-h3-image_text_encoder_w4a8.safetensors", "optional/p_h3_image", "D4AE62D48E1DE846DD55FC975623434E9326DF3449601C4E15BEA8B3CCD67293", remote_path="text_encoders/p-h3-image_text_encoder_w4a8.safetensors", role="p_h3_image", expected_size=3575536021),

    ModelFile("p_h3_vae", "P-H3-Image VAE BF16 (5.18 GB)", "PrunaAI/P-H3-Image-Comfy", "p-h3-image_vae_bf16.safetensors", "optional/p_h3_image", "A1F2A7A98D0F2D1E761656FC5701DD43D7CF46D1BBDAA5D866A3E961E97487D7", remote_path="vae/p-h3-image_vae_bf16.safetensors", role="p_h3_image", expected_size=5559036680),

    ModelFile("p_h3_upsampler", "P-H3-Image Prompt Upsampler W4A8 (6.26 GB)", "PrunaAI/P-H3-Image-Comfy", "p-h3-image_prompt_upsampler_w4a8.safetensors", "optional/p_h3_image", "74B206C0E3133AA0D1983FD8658C1526A53863CDCCA5184538388E927F4E989B", remote_path="text_encoders/p-h3-image_prompt_upsampler_w4a8.safetensors", role="p_h3_image", expected_size=6724096116),

    ModelFile("p_h3_lora", "P-H3-Image LoRA BF16 (1.82 GB)", "PrunaAI/P-H3-Image-Comfy", "p-h3-image_lora_bf16.safetensors", "optional/p_h3_image", "0E9013AE2873E3415DCB7BB59A9677293BDBDB6F663E138A79BB9BDCED00EA61", remote_path="loras/p-h3-image_lora_bf16.safetensors", role="p_h3_image", expected_size=1956195360),

    # Open Apache-2.0 model families supported by stable-diffusion.cpp.
    ModelFile("z_image_diffusion", "Z-Image-Turbo Q4_K GGUF (3.86 GB)", "leejet/Z-Image-Turbo-GGUF", "z_image_turbo-Q4_K.gguf", "optional/z_image", role="z_image", expected_size=3864250304),
    ModelFile("z_image_encoder", "Qwen3-4B-Instruct-2507 Q4_K_M (2.50 GB)", "unsloth/Qwen3-4B-Instruct-2507-GGUF", "Qwen3-4B-Instruct-2507-Q4_K_M.gguf", "optional/z_image", role="z_image", expected_size=2497281120),
    ModelFile("z_image_vae", "Z-Image FLUX VAE (335 MB)", "Comfy-Org/z_image_turbo", "ae.safetensors", "optional/z_image", role="z_image", remote_path="split_files/vae/ae.safetensors", expected_size=335304388),

    ModelFile("flux2_klein_diffusion", "FLUX.2 Klein 4B Q4_0 GGUF (2.46 GB)", "leejet/FLUX.2-klein-4B-GGUF", "flux-2-klein-4b-Q4_0.gguf", "optional/flux2_klein", role="flux2_klein", expected_size=2460378560),
    ModelFile("flux2_klein_encoder", "Qwen3-4B Q4_K_M (2.50 GB)", "unsloth/Qwen3-4B-GGUF", "Qwen3-4B-Q4_K_M.gguf", "optional/flux2_klein", role="flux2_klein", expected_size=2497281312),
    ModelFile("flux2_klein_vae", "FLUX.2 VAE (336 MB)", "Comfy-Org/flux2-klein-4B", "flux2-vae.safetensors", "optional/flux2_klein", role="flux2_klein", remote_path="split_files/vae/flux2-vae.safetensors", expected_size=336211292),

    ModelFile("flux1_schnell_diffusion", "FLUX.1 Schnell Q4_0 GGUF (6.69 GB)", "second-state/FLUX.1-schnell-GGUF", "flux1-schnell-Q4_0.gguf", "optional/flux1_schnell", role="flux1_schnell", expected_size=6688845536),
    ModelFile("flux1_schnell_clip", "CLIP-L Q8_0 GGUF (131 MB)", "second-state/FLUX.1-schnell-GGUF", "clip_l-Q8_0.gguf", "optional/flux1_schnell", role="flux1_schnell", expected_size=130769600),
    ModelFile("flux1_schnell_t5", "T5-XXL Q4_K GGUF (2.75 GB)", "second-state/FLUX.1-schnell-GGUF", "t5xxl-Q4_K.gguf", "optional/flux1_schnell", role="flux1_schnell", expected_size=2752844256),
    ModelFile("flux1_schnell_vae", "FLUX VAE ae.safetensors (335 MB)", "second-state/FLUX.1-schnell-GGUF", "ae.safetensors", "optional/flux1_schnell", role="flux1_schnell", expected_size=335304388),

    # Wan2.2 image-to-video (Wan-AI/Wan2.2-I2V-A14B, Apache-2.0) with the
    # lopi999/Wan2.2-I2V_General-NSFW-LoRA high-noise and low-noise adapters.
    ModelFile("wan22_i2v_high", "Wan2.2 I2V High-Noise Q2_K (4.94 GB)", "QuantStack/Wan2.2-I2V-A14B-GGUF", "Wan2.2-I2V-A14B-HighNoise-Q2_K.gguf", "video/wan22_i2v", "8426C0C02A2878F4F20C28A620A1516787045A7A56301F5B6A1D91198C15A8C1", remote_path="HighNoise/Wan2.2-I2V-A14B-HighNoise-Q2_K.gguf", role="wan22_i2v", expected_size=5300957696),
    ModelFile("wan22_i2v_low", "Wan2.2 I2V Low-Noise Q2_K (4.94 GB)", "QuantStack/Wan2.2-I2V-A14B-GGUF", "Wan2.2-I2V-A14B-LowNoise-Q2_K.gguf", "video/wan22_i2v", "384B33BFEBF1E3277ABC2373B9D55D9672E49F3CFA92887161A6C72DD479EC5D", remote_path="LowNoise/Wan2.2-I2V-A14B-LowNoise-Q2_K.gguf", role="wan22_i2v", expected_size=5300957696),
    ModelFile("wan22_i2v_encoder", "umt5-xxl Text Encoder Q3_K_S (2.66 GB)", "city96/umt5-xxl-encoder-gguf", "umt5-xxl-encoder-Q3_K_S.gguf", "video/wan22_i2v", "F64F8D6DC4D8A24276DF69D0CCEA789AAE686F7417950A41E6568C30CB478A5C", role="wan22_i2v", expected_size=2858489696),
    ModelFile("wan22_i2v_vae", "Wan2.1 VAE (242 MB)", "QuantStack/Wan2.2-I2V-A14B-GGUF", "Wan2.1_VAE.safetensors", "video/wan22_i2v", "2FC39D31359A4B0A64F55876D8FF7FA8D780956AE2CB13463B0223E15148976B", remote_path="VAE/Wan2.1_VAE.safetensors", role="wan22_i2v", expected_size=253815318),
    ModelFile("wan22_i2v_lora_high", "NSFW LoRA High-Noise e8 (585 MB)", "lopi999/Wan2.2-I2V_General-NSFW-LoRA", "NSFW-22-H-e8.safetensors", "video/wan22_i2v/loras", "34E2144D3CD65360F97D09CCBE03E1C39A096DF6C9234AF5FE3899D1B63CDA39", role="wan22_i2v", expected_size=613516752, revision="aeef17d7fa51d753ab7d1004ddb4f218a95d756d"),
    ModelFile("wan22_i2v_lora_low", "NSFW LoRA Low-Noise e8 (585 MB)", "lopi999/Wan2.2-I2V_General-NSFW-LoRA", "NSFW-22-L-e8.safetensors", "video/wan22_i2v/loras", "D6B783742F4D5FD63A0223AE1D5BF64FC995A6B408480AC2A00528AE0D4146DB", role="wan22_i2v", expected_size=613516752, revision="aeef17d7fa51d753ab7d1004ddb4f218a95d756d"),

]



SDXL_MODEL_KEYS = ("lustify_sdxl", "realcore_pony", "pony_v6")

TURBO_MODEL_KEYS = ("qwen_turbo", "p_h3_image")

FAST_8STEP_MODEL_KEYS = ("qwen_turbo", "p_h3_image")



MODEL_SUITES = [
    {
        "id": "wan22_i2v",
        "title": "🎬 Wan2.2 I2V 14B + NSFW LoRA (video from an image)",
        "badge": "Video • CPU engine: very slow • 12 GB+ VRAM recommended",
        "min_vram_gb": 0, "recommended_vram_gb": 24, "min_ram_gb": 8, "family": "wan22_i2v", "steps": 8, "cfg": 3.5,
        "width": 832, "height": 480, "frames": 33, "fps": 16,
        "desc": "Image-to-video with Wan2.2 I2V A14B (high-noise and low-noise Q2_K GGUF), umt5-xxl encoder, Wan2.1 VAE and the lopi999 NSFW LoRA for both experts. Attach a source image, then generate: the output is an .mp4 file. On the CPU engine this takes a long time per clip; a strong NVIDIA GPU is recommended.",
        "keys": ["wan22_i2v_high", "wan22_i2v_low", "wan22_i2v_encoder", "wan22_i2v_vae", "wan22_i2v_lora_high", "wan22_i2v_lora_low"],
    },
    {
        "id": "z_image",
        "title": "⚡ Z-Image-Turbo (Apache 2.0 • 8 Steps)",
        "badge": "Low VRAM • 6 GB minimum / 8 GB recommended",
        "min_vram_gb": 6, "recommended_vram_gb": 8, "min_ram_gb": 16, "family": "z_image", "steps": 8, "cfg": 1.0,
        "desc": "Open-weight Apache-2.0 text-to-image family supported by the bundled engine. Q4_K diffusion + Q4_K_M Qwen3 encoder; about 6 GB VRAM and 16 GB system RAM minimum for this app's configuration. CPU offload reduces VRAM use but may slow generation.",
        "keys": ["z_image_diffusion", "z_image_encoder", "z_image_vae"],
    },
    {
        "id": "flux2_klein",
        "title": "✨ FLUX.2 Klein 4B (Apache 2.0 • 4 Steps)",
        "badge": "Mid-range • 8 GB minimum / 13 GB recommended",
        "min_vram_gb": 8, "recommended_vram_gb": 13, "min_ram_gb": 16, "family": "flux2_klein", "steps": 4, "cfg": 1.0,
        "desc": "Open Apache-2.0 4B model for text-to-image and reference-image editing. Quantized Q4_0 diffusion, Q4_K_M Qwen3 encoder and FLUX.2 VAE. About 8 GB VRAM and 16 GB system RAM minimum; publisher recommends about 13 GB VRAM. CPU offload may reduce speed.",
        "keys": ["flux2_klein_diffusion", "flux2_klein_encoder", "flux2_klein_vae"],
    },
    {
        "id": "flux1_schnell",
        "title": "⚡ FLUX.1 Schnell (Apache 2.0 • 1–4 Steps)",
        "badge": "Mid-range • 8 GB minimum / 12 GB recommended",
        "min_vram_gb": 8, "recommended_vram_gb": 12, "min_ram_gb": 16, "family": "flux1_schnell", "steps": 4, "cfg": 1.0,
        "desc": "Open Apache-2.0 distilled FLUX model for fast text-to-image, run with the 4-step Schnell schedule. Uses GGUF conversions (Q4_0 diffusion, Q8 CLIP-L and Q4_K T5-XXL) with CPU offload. About 8 GB VRAM and 16 GB system RAM minimum for this app's configuration.",
        "keys": ["flux1_schnell_diffusion", "flux1_schnell_clip", "flux1_schnell_t5", "flux1_schnell_vae"],
    },
    {
        "id": "qwen_turbo",
        "min_vram_gb": 8, "recommended_vram_gb": 12, "min_ram_gb": 16,
        "title": "⚡ Qwen-Image-2.1-Turbo Suite (Ultra-Fast 8-Step Generation)",
        "badge": "Ultra Fast • 8 Steps",
        "desc": "Independent standalone suite: requires only downloading the Text & Vision Encoder, VAE, and ONE diffusion checkpoint (either Q4_K_M Fast or Q8_0 High Precision). Enables immediate image generation and editing without downloading any other suites.",
        "keys": ["qwen_turbo_diffusion", "qwen_turbo_diffusion_q8", "qwen_turbo_encoder", "qwen_turbo_vae"],
    },
    {
        "id": "p_h3_image",
        "min_vram_gb": 21, "recommended_vram_gb": 24,
        "title": "⚡ PrunaAI P-H3-Image Suite (ComfyUI Format — W4A8)",
        "badge": "ComfyUI Required • 21GB VRAM minimum at 8 MP",
        "desc": "This suite is not runnable by this app's stable-diffusion.cpp engine. Its W4A8 files use ComfyUI-native quantization, and the official 8 MP workflow peaks at about 21GB VRAM. Use a current ComfyUI build with a GPU that has sufficient free VRAM. A stronger GPU alone will not add support to this app's engine. Qwen Image 2.1 Turbo is the supported fast option in this app; its speed depends on GPU, free VRAM, resolution, and settings.",
        "keys": ["p_h3_diffusion", "p_h3_text_encoder", "p_h3_vae", "p_h3_upsampler", "p_h3_lora"],
    },
    {
        "id": "moss",
        "min_vram_gb": 8, "recommended_vram_gb": 12, "min_ram_gb": 16,
        "title": "🎨 MOSS Image Base Suite (with NSFW LoRA)",
        "badge": "Standalone Base Model",
        "desc": "Original standalone package: requires downloading MOSS Base (Q4 or Q8), Qwen3.5-9B encoder, FLUX VAE, and NSFW LoRA. Produces photorealistic and stylized images.",
        "keys": ["base", "base_q8", "qwen", "vae", "tokenizer", "alt_lora", "original_lora"],
    },
    {
        "id": "sdxl",
        "min_vram_gb": 6, "recommended_vram_gb": 8, "min_ram_gb": 8,
        "title": "💎 SDXL All-in-One Checkpoints (Single Standalone File per Model)",
        "badge": "Single File Ready to Generate",
        "desc": "Self-contained checkpoints: each file contains the full diffusion model, text encoders, and VAE. Downloading just ONE checkpoint enables immediate image generation without companion files.",
        "keys": ["lustify_sdxl", "realcore_pony", "pony_v6"],
    },
    {
        "id": "qwen_edit",
        "min_vram_gb": 12, "recommended_vram_gb": 16, "min_ram_gb": 16,
        "title": "✏️ Qwen Image Edit 2509 Suite (Prompt-Based Image Editing)",
        "badge": "Image-to-Image & Reference Editing",
        "desc": "Specialized editing package: modifies existing photos based on prompt instructions (Ref2VA). Requires downloading its 4 companion files.",
        "keys": ["edit_diffusion", "edit_llm", "edit_vision", "edit_vae"],
    },
    {
        "id": "utilities",
        "title": "🛠️ Optional Utilities & Enhancers",
        "badge": "Optional for All Models",
        "desc": "Complementary tools: Offline Arabic-English translator and Real-ESRGAN 4x upscaler.",
        "keys": ["translator_ar_en", "upscaler"],
    },
]







def format_bytes(n: float) -> str:

    value=float(n)

    for unit in ("B","KB","MB","GB","TB"):

        if value < 1024 or unit=="TB": return f"{value:.1f} {unit}"

        value/=1024





def sha256_file(path: Path) -> str:

    digest=hashlib.sha256()

    with path.open("rb") as f:

        for block in iter(lambda:f.read(4*1024*1024),b""): digest.update(block)

    return digest.hexdigest().upper()


def git_blob_sha1_file(path: Path) -> str:

    size=path.stat().st_size
    digest=hashlib.sha1()
    digest.update(f"blob {size}\0".encode("ascii"))
    with path.open("rb") as stream:
        for block in iter(lambda:stream.read(4*1024*1024),b""): digest.update(block)
    return digest.hexdigest().upper()


def validate_model_file_structure(path: Path) -> tuple[bool, str]:
    """Validate GGUF magic header or SafeTensors JSON header structure."""
    if not path.is_file():
        return False, "File does not exist."
    size = path.stat().st_size
    if size < 1024:
        return False, f"File is too small ({size} bytes)."
    suffix = path.suffix.lower()
    try:
        with path.open("rb") as stream:
            if suffix == ".gguf":
                magic = stream.read(4)
                if magic != b"GGUF":
                    return False, "Invalid GGUF header."
            elif suffix == ".safetensors":
                header_len_bytes = stream.read(8)
                if len(header_len_bytes) < 8:
                    return False, "Truncated SafeTensors header length."
                header_len = int.from_bytes(header_len_bytes, "little")
                if header_len <= 0 or header_len > 64 * 1024 * 1024 or 8 + header_len > size:
                    return False, "Invalid SafeTensors header length."
                header_raw = stream.read(header_len)
                json.loads(header_raw.decode("utf-8"))
    except Exception as exc:
        return False, f"Corrupt model header: {exc}"
    return True, "Valid model structure."


def matches_model_file_integrity(path: Path, spec: ModelFile) -> bool:

    if spec.sha256:
        return sha256_file(path)==spec.sha256.upper()
    if spec.git_oid:
        return git_blob_sha1_file(path)==spec.git_oid.upper()
    return False


class VerifyWorker(QThread):

    # Byte counts routinely exceed signed 32-bit limits for model files.

    progress=Signal(object,object)

    completed=Signal(bool,str)



    def __init__(self,path:Path,expected_sha256:str|None,expected_git_oid:str|None=None):

        super().__init__(); self.path=path; self.expected_sha256=expected_sha256.upper() if expected_sha256 else None; self.expected_git_oid=expected_git_oid.upper() if expected_git_oid else None



    def run(self):

        try:

            total=self.path.stat().st_size

            if not self.expected_sha256 and not self.expected_git_oid:
                self.completed.emit(False,"No trusted source hash is available for this file."); return
            digest=hashlib.sha256() if self.expected_sha256 else hashlib.sha1()
            if self.expected_git_oid:
                digest.update(f"blob {total}\0".encode("ascii"))
            done=0

            with self.path.open("rb") as stream:

                for block in iter(lambda:stream.read(4*1024*1024),b""):

                    digest.update(block); done+=len(block); self.progress.emit(done,total)

            actual=digest.hexdigest().upper()
            expected=self.expected_sha256 or self.expected_git_oid
            if actual==expected:
                self.completed.emit(True,"SHA-256 verified" if self.expected_sha256 else "Git blob SHA-1 verified against the pinned Hugging Face revision")
            else:
                algorithm="SHA-256" if self.expected_sha256 else "Git blob SHA-1"
                self.completed.emit(False,f"{algorithm} mismatch (expected {expected}; got {actual})")

        except Exception as exc:

            self.completed.emit(False,f"Verification failed: {exc}")





class DownloadWorker(QThread):

    # Use Python objects for byte counters so files larger than 2 GiB do not

    # overflow Qt's 32-bit C++ int signal argument.

    progress=Signal(object,object,float)

    completed=Signal(bool,str)

    status=Signal(str)



    def __init__(self,spec:ModelFile,target:Path,access_token:str|None=None):
        super().__init__(); self.spec=spec; self.target=target; self.access_token=access_token; self.pause_requested=False; self.cancel_requested=False; self.response=None

    def pause(self):
        self.pause_requested=True
        if self.response is not None:
            try: self.response.close()
            except Exception: pass

    def cancel(self):
        self.cancel_requested=True
        if self.response is not None:
            try: self.response.close()
            except Exception: pass

    def run(self):
        try:
            require_d_drive(self.target)
            self.target.parent.mkdir(parents=True,exist_ok=True)
            validate_download_authorization(
                requires_auth=self.spec.requires_auth,
                has_token=bool(self.access_token),
                requires_license=self.spec.requires_license,
                license_accepted=self.spec.license_accepted,
            )
            source_url=validate_direct_download_url(self.spec.url)
            if self.spec.requires_auth and urlsplit(source_url).hostname!="huggingface.co":
                raise ValueError("Hugging Face authorization is only allowed for huggingface.co sources.")
            if self.cancel_requested:
                self.completed.emit(False,"Download cancelled; partial data was preserved.")
                return
            part=self.target.with_name(self.target.name+".part")
            def install_part():
                backup=None
                if self.target.exists():
                    backup=self.target.with_name(self.target.name+f".backup-{int(time.time())}")
                    self.target.replace(backup)
                try: part.replace(self.target)
                except Exception:
                    if backup and backup.exists() and not self.target.exists(): backup.replace(self.target)
                    raise

            if self.target.exists():
                has_hash=bool(self.spec.sha256 or self.spec.git_oid)
                is_valid=matches_model_file_integrity(self.target,self.spec) if has_hash else False
                if not has_hash and self.spec.expected_size:
                    is_valid=self.target.stat().st_size==self.spec.expected_size

                if not is_valid and (has_hash or self.spec.expected_size):

                    self.status.emit("Existing file failed its registered source integrity check; preserving it while downloading a verified copy.")

                elif is_valid:

                    self.completed.emit(True,"File exists and source integrity is valid" if has_hash else ("File exists and exact source size matches; source hash is unavailable" if self.spec.expected_size else "File exists; no trusted checksum is available")); return

                elif not has_hash and not self.spec.expected_size:
                    struct_ok, _ = validate_model_file_structure(self.target)
                    if struct_ok:
                        self.completed.emit(True,"File exists; no trusted checksum is available"); return
                    self.status.emit("Existing file failed structure validation; replacing with a fresh download.")

            check_download_space(
                self.target,
                self.spec.expected_size,
                part.stat().st_size if part.is_file() else 0,
            )

            headers_base = {

                "Accept-Encoding": "identity",

                "Cache-Control": "no-cache",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            }
            if self.access_token and urlsplit(source_url).hostname == "huggingface.co":
                headers_base["Authorization"]=f"Bearer {self.access_token}"
            retries=0; range_restart_used=False; max_retries=6
            while not self.pause_requested and not self.cancel_requested:
                downloaded=part.stat().st_size if part.exists() else 0
                headers=dict(headers_base)
                if downloaded: headers["Range"]=f"bytes={downloaded}-"

                response=None

                try:

                    self.status.emit(f"Downloading/resuming at {format_bytes(downloaded)}…")

                    response=requests.get(self.spec.url,headers=headers,stream=True,timeout=(20,90),allow_redirects=True)

                    self.response=response

                    if response.status_code==416 and downloaded:

                        response.close(); self.response=None

                        if (self.spec.sha256 or self.spec.git_oid) and part.is_file() and matches_model_file_integrity(part,self.spec):

                            install_part(); self.progress.emit(part.stat().st_size if part.exists() else self.target.stat().st_size,self.target.stat().st_size,0.0)

                            self.completed.emit(True,"Recovered complete partial file; SHA-256 verified"); return

                        if self.spec.expected_size and downloaded==self.spec.expected_size:

                            install_part(); self.progress.emit(self.target.stat().st_size,self.target.stat().st_size,0.0)

                            self.completed.emit(True,"Recovered complete partial file; exact source size verified (source SHA-256 unavailable)"); return

                        if not range_restart_used and part.exists():

                            stale=part.with_name(part.name+f".stale-{int(time.time())}"); part.replace(stale)

                            range_restart_used=True; retries=0

                            self.status.emit(f"Server rejected the old resume offset; saved it as {stale.name} and restarted safely.")

                            continue

                        raise IOError("Server rejected the resume offset; partial data was preserved.")

                    response.raise_for_status()

                    content_range=response.headers.get("Content-Range","")

                    if downloaded and response.status_code==206:

                        if not content_range.startswith(f"bytes {downloaded}-"):

                            response.close(); self.response=None

                            if not range_restart_used and part.exists():

                                stale=part.with_name(part.name+f".stale-{int(time.time())}"); part.replace(stale)

                                range_restart_used=True; retries=0

                                self.status.emit(f"Server returned a different byte range; saved the old partial file as {stale.name} and restarted.")

                                continue

                            raise IOError(f"Unexpected resume range: {content_range or 'not supplied'}")

                    elif downloaded:

                        # Server ignored Range. Keep the old partial before safely restarting from byte zero.

                        stale=part.with_name(part.name+f".stale-{int(time.time())}"); part.replace(stale)

                        downloaded=0

                    if response.status_code not in (200,206):

                        raise IOError(f"Unexpected HTTP status {response.status_code}")

                    total=0

                    if "/" in content_range:

                        tail=content_range.rsplit("/",1)[-1].strip()

                        if tail.isdigit(): total=int(tail)

                    content_length=response.headers.get("Content-Length")

                    if not total and content_length and content_length.isdigit():

                        total=downloaded+int(content_length) if response.status_code==206 else int(content_length)

                    expected_total=total or self.spec.expected_size
                    check_download_space(self.target,expected_total,downloaded)
                    mode="ab" if downloaded and response.status_code==206 else "wb"
                    done=downloaded; started=time.monotonic(); last=started

                    last_sync=done
                    last_space_check=done

                    with part.open(mode) as stream:

                        for chunk in response.iter_content(1024*1024):

                            if self.cancel_requested:
                                stream.flush(); os.fsync(stream.fileno()); self.completed.emit(False,"Download cancelled; partial data was preserved and can be resumed."); return

                            if self.pause_requested:

                                stream.flush(); os.fsync(stream.fileno()); self.completed.emit(False,"Download paused; partial data is saved and can be resumed."); return

                            if chunk:

                                if expected_total is not None and done+len(chunk)>expected_total:
                                    raise IOError("The source exceeded its advertised size; partial data was preserved.")

                                stream.write(chunk); done+=len(chunk); now=time.monotonic()

                                if done-last_space_check>=8*1024*1024:
                                    stream.flush()
                                    check_download_space(self.target,expected_total,done)
                                    last_space_check=done

                                if now-last>=0.2:

                                    stream.flush(); self.progress.emit(done,total,done/max(now-started,0.001)); last=now

                                if done-last_sync>=8*1024*1024:

                                    stream.flush(); os.fsync(stream.fileno()); last_sync=done

                    response.close(); self.response=None

                    self.progress.emit(done,total,done/max(time.monotonic()-started,0.001))

                    if self.pause_requested:

                        self.completed.emit(False,"Download paused; partial data is saved and can be resumed."); return

                    if total and done!=total:

                        raise ConnectionError(f"Incomplete response: {format_bytes(done)} of {format_bytes(total)} received; the partial file remains resumable.")

                    if self.spec.expected_size and part.stat().st_size!=self.spec.expected_size:

                        self.completed.emit(False,f"Incomplete source file: {format_bytes(part.stat().st_size)} of {format_bytes(self.spec.expected_size)}. Partial data remains resumable."); return

                    if not self.spec.expected_size and not (self.spec.sha256 or self.spec.git_oid):
                        struct_ok, struct_msg = validate_model_file_structure(part)
                        if not struct_ok:
                            failed=part.with_name(part.name+f".failed-{int(time.time())}"); part.replace(failed)
                            self.completed.emit(False,f"Downloaded file failed structure validation ({struct_msg}). Preserved as {failed.name}."); return

                    if (self.spec.sha256 or self.spec.git_oid) and not matches_model_file_integrity(part,self.spec):

                        failed=part.with_name(part.name+f".failed-{int(time.time())}"); part.replace(failed)

                        self.completed.emit(False,f"Source hash mismatch. Data was preserved as {failed.name}; the existing model was not removed."); return

                    install_part()

                    message=("Download and SHA-256 verification complete" if self.spec.sha256 else "Download and pinned Git blob hash verification complete") if (self.spec.sha256 or self.spec.git_oid) else ("Download complete; exact source size verified but source hash is unavailable" if self.spec.expected_size else "Download complete; source size and hash are unverified")

                    self.completed.emit(True,message); return

                except requests.HTTPError as exc:

                    if response is not None and response.status_code in (401,403):

                        self.completed.emit(False,"The model host denied access. Check that the model is public and its license or access requirements are satisfied."); return

                    if response is not None and response.status_code in (404,410):

                        self.completed.emit(False,f"The source file is unavailable (HTTP {response.status_code}). Open the model source page and check the current file path."); return

                    error=str(exc)

                except (requests.RequestException,TimeoutError,ConnectionError,OSError) as exc:

                    error=str(exc)

                except Exception as exc:

                    self.completed.emit(False,f"Download stopped safely; partial data was preserved: {exc}"); return

                finally:

                    if response is not None:

                        try: response.close()

                        except Exception: pass

                    self.response=None

                for possible_url in (source_url,getattr(response,"url",None) if response is not None else None):
                    if possible_url:
                        parsed=urlsplit(possible_url)
                        safe_url=f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
                        error=error.replace(possible_url,safe_url)

                if self.cancel_requested:
                    self.completed.emit(False,"Download cancelled; partial data was preserved and can be resumed."); return

                if self.pause_requested:

                    self.completed.emit(False,"Download paused; partial data is saved and can be resumed."); return

                retries+=1

                if retries>max_retries:

                    self.completed.emit(False,f"Network retries exhausted; partial data remains saved for Resume. Last error: {error}"); return

                delay=min(2**(retries-1),30)

                saved=part.stat().st_size if part.exists() else 0

                self.status.emit(f"Connection interrupted; retry {retries}/{max_retries} in {delay}s from {format_bytes(saved)}. Partial data is preserved.")

                for _ in range(delay*5):

                    if self.pause_requested or self.cancel_requested: break

                    time.sleep(0.2)

            if self.cancel_requested:
                self.completed.emit(False,"Download cancelled; partial data was preserved and can be resumed.")
            else:
                self.completed.emit(False,"Download paused; partial data is saved and can be resumed.")

        except Exception as exc:

            self.completed.emit(False,f"Download could not start: {exc}")



