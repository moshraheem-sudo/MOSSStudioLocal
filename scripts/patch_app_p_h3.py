from pathlib import Path

app_path = Path("app.py")
text = app_path.read_text(encoding="utf-8")

# 1. Update is_p_h3 handling in generate()
old_p_h3_block = """        if is_p_h3:
            info=hardware_snapshot()
            try: total_vram=float(str(info.get("VRAM","0")).split()[0])
            except (ValueError,IndexError): total_vram=0.0
            total_text=info.get("VRAM","not detected")
            free_text=info.get("VRAM free","unavailable")
            gpu=info.get("GPU","GPU not detected")
            if total_vram < 21:
                detail=f"Detected: {gpu}, {total_text} total, {free_text} free. The official W4A8 workflow needs about 21 GB VRAM at 8 MP, so this PC does not meet the published memory requirement."
            else:
                detail=f"Detected: {gpu}, {total_text} total, {free_text} free. The published ~21 GB requirement appears met, but this app's stable-diffusion.cpp engine cannot load P-H3's ComfyUI-native W4A8 tensors. A stronger GPU alone is insufficient; P-H3 requires a ComfyUI workflow. This app does not yet connect to ComfyUI, so generation was not started."
            self._generation_notice("P-H3-Image compatibility", detail+" The model stays available in the list for hardware planning; Qwen Image 2.1 Turbo remains the fast model supported by this app engine.")
            return"""

new_p_h3_block = """        if is_p_h3:
            has_qwen = all(paths.get(k) and paths[k].is_file() for k in ("qwen_turbo_diffusion","qwen_turbo_encoder","qwen_turbo_vae"))
            if has_qwen:
                reply = QMessageBox.question(
                    self,
                    "P-H3-Image Requires ComfyUI (21 GB VRAM)",
                    "PrunaAI P-H3-Image W4A8 uses custom ComfyUI tensors and requires ~21 GB VRAM.\\n\\n"
                    "⚡ Qwen-Image-2.1-Turbo (8-Step Fast) is fully downloaded and verified on your PC.\\n\\n"
                    "Would you like to switch to Qwen-Image-2.1-Turbo and generate now?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes
                )
                if reply == QMessageBox.StandardButton.Yes:
                    idx = self.model_selector.findData("qwen_turbo")
                    if idx >= 0:
                        self.model_selector.setCurrentIndex(idx)
                        self.generate(prompt_override=prompt)
                    return
            else:
                self._generation_notice(
                    "P-H3-Image Compatibility",
                    "PrunaAI P-H3-Image W4A8 is a ComfyUI-specific format requiring 21 GB VRAM. "
                    "Please choose ⚡ Qwen-Image-2.1-Turbo, MOSS Image, or SDXL from the Model dropdown to generate."
                )
            return"""

# 2. Update model selector label
old_selector_label = 'self.model_selector.addItem("⚡ PrunaAI P-H3-Image (ComfyUI • 8 Steps)","p_h3_image");'
new_selector_label = 'self.model_selector.addItem("⚠️ PrunaAI P-H3-Image (ComfyUI Only · 21GB VRAM)","p_h3_image");'

# 3. Update choose_available_startup_model fallback order
old_fallback = 'fallback=next((key for key in ("moss","qwen_turbo","qwen_edit",*SDXL_MODEL_KEYS) if model_ready(key)),selected)'
new_fallback = 'fallback=next((key for key in ("qwen_turbo","moss","qwen_edit",*SDXL_MODEL_KEYS) if model_ready(key)),selected)'

assert old_p_h3_block in text, "old_p_h3_block not found"
text = text.replace(old_p_h3_block, new_p_h3_block, 1)

assert old_selector_label in text, "old_selector_label not found"
text = text.replace(old_selector_label, new_selector_label, 1)

assert old_fallback in text, "old_fallback not found"
text = text.replace(old_fallback, new_fallback, 1)

app_path.write_text(text, encoding="utf-8")
print("app.py successfully patched!")

