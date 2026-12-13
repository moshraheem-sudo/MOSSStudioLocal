import os

path = r'mossstudio\downloads.py'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# Replace MODEL_SUITES with clean English
suites_target = '''MODEL_SUITES = [
    {
        "id": "qwen_turbo",
        "title": "⚡ عائلة Qwen-Image-2.1-Turbo (توليد فائق السرعة في 8 خطوات فقط)",
        "badge": "سريع جداً • 8 خطوات",
        "desc": "عائلة متكاملة مستقلة: تحتاج فقط لتحميل ملف المشفر (Text & Vision Encoder) وملف VAE وأحد ملفي التوليد (إما Q4_K_M السريع أو Q8_0 عالي الدقة). بمجرد تحميلها تتمكن فوراً من توليد وتعديل الصور دون الحاجة لباقي الموديلات.",
        "keys": ["qwen_turbo_diffusion", "qwen_turbo_diffusion_q8", "qwen_turbo_encoder", "qwen_turbo_vae"],
    },
    {
        "id": "p_h3_image",
        "title": "⚡ عائلة PrunaAI P-H3-Image (مخصص لـ ComfyUI — W4A8)",
        "badge": "خاص بـ ComfyUI • يتطلب 21GB VRAM",
        "desc": "⚠️ تنبيه مهم: هذه الملفات مكممة بصيغة comfy_quant (asym_w4a8) الخاصة ببيئة ComfyUI وتتطلب كرت 21GB VRAM على الأقل. محرك C++ المستقل لا يدعم صيغ ComfyUI المدمجة. إذا كنت تبحث عن توليد فائق السرعة في 8 خطوات متوافق مع كرت RTX 4070، يرجى استخدام عائلة Qwen-Image-2.1-Turbo أعلاه المتوافقة 100%.",
        "keys": ["p_h3_diffusion", "p_h3_text_encoder", "p_h3_vae", "p_h3_upsampler", "p_h3_lora"],
    },
    {
        "id": "moss",
        "title": "🎨 عائلة MOSS Image الأساسية (مع LoRA غير المحجوب)",
        "badge": "الموديل الأساسي المستقل",
        "desc": "الحزمة الأصلية المستقلة: لتشغيل هذه العائلة يلزم تحميل ملفات (MOSS Base Q4 أو Q8 + مشفر Qwen3.5-9B + FLUX VAE + NSFW LoRA). تولد صوراً واقعية وفنية فائقة الدقة.",
        "keys": ["base", "base_q8", "qwen", "vae", "tokenizer", "alt_lora", "original_lora"],
    },
    {
        "id": "sdxl",
        "title": "💎 موديلات SDXL الشاملة (ملف واحد مستقل لكل موديل — All-in-One)",
        "badge": "ملف واحد فقط يكفي للتوليد",
        "desc": "ميزة هذه الموديلات: كل موديل عبارة عن ملف Checkpoint واحد مدمج وشامل (يحتوي داخله على الموديل والمشفرات والـ VAE). يكفيك اختيار وتحميل أي موديل واحد منها فقط للبدء فوراً دون الحاجة لأي ملفات إضافية.",
        "keys": ["lustify_sdxl", "realcore_pony", "pony_v6"],
    },
    {
        "id": "qwen_edit",
        "title": "✏️ عائلة Qwen Image Edit 2509 (تحرير وتعديل الصور بالأوامر)",
        "badge": "لتعديل وتحرير الصور بالوصف",
        "desc": "حزمة متخصصة في تعديل الصور الموجودة بالوصف النصي (Ref2VA). تحتاج إلى تحميل ملفاتها الأربعة معاً.",
        "keys": ["edit_diffusion", "edit_llm", "edit_vision", "edit_vae"],
    },
    {
        "id": "utilities",
        "title": "🛠️ الأدوات والمحسّنات الاختيارية (Optional Utilities)",
        "badge": "اختياري لجميع الموديلات",
        "desc": "أدوات مكملة اختيارية تعمل مع جميع العائلات: المترجم المحلي (عربي-إنجليزي) ومكبر الصور 4x بتقنية Real-ESRGAN.",
        "keys": ["translator_ar_en", "upscaler_realesrgan"],
    },
]'''

suites_replacement = '''MODEL_SUITES = [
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
]'''

c_norm = content.replace('\r\n', '\n')
s_target_norm = suites_target.replace('\r\n', '\n')
s_repl_norm = suites_replacement.replace('\r\n', '\n')

assert s_target_norm in c_norm, "suites_target not found in downloads.py"
c_norm = c_norm.replace(s_target_norm, s_repl_norm, 1)

with open(path, 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(c_norm.replace('\n', '\r\n'))

print("SUCCESS: downloads.py updated with pure English")

