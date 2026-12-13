import os

path = r'mossstudio\downloads.py'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

target = '''    {
        "id": "p_h3_image",
        "title": "⚡ عائلة PrunaAI P-H3-Image (توليد سريع مكمم في 8 خطوات)",
        "badge": "سريع جداً • 8 خطوات • MiniMax-H3",
        "desc": "عائلة مكممة فائقة السرعة بمعمارية MiniMax-H3: تحتاج لتحميل (Diffusion W4A8 + Text Encoder W4A8 + VAE BF16). تدعم التوليد السريع والتعديل المتعدد للصور المرجعية (Ref2VA). لا يلزم تحميل العائلات الأخرى.",
        "keys": ["p_h3_diffusion", "p_h3_text_encoder", "p_h3_vae", "p_h3_upsampler", "p_h3_lora"],
    },'''

replacement = '''    {
        "id": "p_h3_image",
        "title": "⚡ عائلة PrunaAI P-H3-Image (مخصص لـ ComfyUI — W4A8)",
        "badge": "خاص بـ ComfyUI • يتطلب 21GB VRAM",
        "desc": "⚠️ تنبيه مهم: هذه الملفات مكممة بصيغة comfy_quant (asym_w4a8) الخاصة ببيئة ComfyUI وتتطلب كرت 21GB VRAM على الأقل. محرك C++ المستقل لا يدعم صيغ ComfyUI المدمجة. إذا كنت تبحث عن توليد فائق السرعة في 8 خطوات متوافق مع كرت RTX 4070، يرجى استخدام عائلة Qwen-Image-2.1-Turbo أعلاه المتوافقة 100%.",
        "keys": ["p_h3_diffusion", "p_h3_text_encoder", "p_h3_vae", "p_h3_upsampler", "p_h3_lora"],
    },'''

c_norm = content.replace('\r\n', '\n')
t_norm = target.replace('\r\n', '\n')
r_norm = replacement.replace('\r\n', '\n')

if t_norm in c_norm:
    c_norm = c_norm.replace(t_norm, r_norm, 1)
    with open(path, 'w', encoding='utf-8', newline='\r\n') as f:
        f.write(c_norm.replace('\n', '\r\n'))
    print("SUCCESS")
else:
    print("TARGET NOT FOUND")

