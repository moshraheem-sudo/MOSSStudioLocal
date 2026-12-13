path = r'mossstudio\downloads.py'
with open(path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

start_idx = None
for i in range(120, len(lines)):
    if 'MODEL_SUITES = [' in lines[i]:
        start_idx = i
        break

end_idx = None
for i in range(start_idx, len(lines)):
    if lines[i].strip() == ']':
        end_idx = i
        break

print(f"Replacing lines {start_idx+1} to {end_idx+1}")

english_suites = """MODEL_SUITES = [
    {
        "id": "qwen_turbo",
        "title": "⚡ Qwen-Image-2.1-Turbo Suite (Ultra-Fast 8-Step Generation)",
        "badge": "Ultra Fast • 8 Steps",
        "desc": "Independent standalone suite: requires only downloading the Text & Vision Encoder, VAE, and ONE diffusion checkpoint (either Q4_K_M Fast or Q8_0 High Precision). Enables immediate image generation and editing without downloading any other suites.",
        "keys": ["qwen_turbo_diffusion", "qwen_turbo_diffusion_q8", "qwen_turbo_encoder", "qwen_turbo_vae"],
    },
    {
        "id": "p_h3_image",
        "title": "⚡ PrunaAI P-H3-Image Suite (ComfyUI Format — W4A8)",
        "badge": "ComfyUI Only • Requires 21GB VRAM",
        "desc": "Notice: These files are packed in ComfyUI's proprietary comfy_quant (asym_w4a8) format and require at least 21GB VRAM with Python. The standalone C++ engine does not unpack ComfyUI formats. For ultra-fast 8-step generation compatible with RTX 4070, please use the Qwen-Image-2.1-Turbo suite above.",
        "keys": ["p_h3_diffusion", "p_h3_text_encoder", "p_h3_vae", "p_h3_upsampler", "p_h3_lora"],
    },
    {
        "id": "moss",
        "title": "🎨 MOSS Image Base Suite (with NSFW LoRA)",
        "badge": "Standalone Base Model",
        "desc": "Original standalone package: requires downloading MOSS Base (Q4 or Q8), Qwen3.5-9B encoder, FLUX VAE, and NSFW LoRA. Produces photorealistic and stylized images.",
        "keys": ["base", "base_q8", "qwen", "vae", "tokenizer", "alt_lora", "original_lora"],
    },
    {
        "id": "sdxl",
        "title": "💎 SDXL All-in-One Checkpoints (Single Standalone File per Model)",
        "badge": "Single File Ready to Generate",
        "desc": "Self-contained checkpoints: each file contains the full diffusion model, text encoders, and VAE. Downloading just ONE checkpoint enables immediate image generation without companion files.",
        "keys": ["lustify_sdxl", "realcore_pony", "pony_v6"],
    },
    {
        "id": "qwen_edit",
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
        "keys": ["translator_ar_en", "upscaler_realesrgan"],
    },
]\n"""

new_lines = lines[:start_idx] + [english_suites] + lines[end_idx+1:]
with open(path, 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print("SUCCESS: mossstudio/downloads.py updated with pure English")

