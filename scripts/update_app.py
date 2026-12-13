import os

path = 'app.py'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

target1 = '''        is_qwen_turbo=selected_model=="qwen_turbo"
        is_p_h3=selected_model=="p_h3_image"'''

replacement1 = '''        is_qwen_turbo=selected_model=="qwen_turbo"
        is_p_h3=selected_model=="p_h3_image"
        if is_p_h3:
            msg = QMessageBox(self)
            msg.setWindowTitle("⚠️ توافق موديل PrunaAI P-H3-Image")
            msg.setIcon(QMessageBox.Icon.Warning)
            msg.setText(
                "<h3>موديل PrunaAI P-H3-Image مخصص حصرياً لبيئة ComfyUI</h3>"
                "<p>• ملفات هذا الموديل (W4A8) مكممة بصيغة <b>comfy_quant (asym_w4a8)</b> الخاصة بنودات ComfyUI وتتطلب <b>21GB VRAM</b> ومحرك بايثون.</p>"
                "<p>• محرك C++ المستقل لتطبيقنا (sd-cli) يرفض هذه الملفات تلقائياً نظراً لأن تكميم ComfyUI يغير أبعاد المصفوفات الحسابية.</p>"
                "<hr>"
                "<p><b>✅ الحل الفوري للتوليد فائق السرعة في 8 خطوات (بسرعة 4 ثوانٍ):</b></p>"
                "<p>استخدم موديل <b>⚡ Qwen-Image-2.1-Turbo (8 Steps Fast)</b> المصمم بصيغة GGUF المتوافقة 100% مع كرت RTX 4070 وبدون أي مشاكل.</p>"
            )
            btn_switch = msg.addButton("🔄 التبديل إلى Qwen-Turbo والبدء فوراً", QMessageBox.ButtonRole.AcceptRole)
            btn_cancel = msg.addButton("إلغاء", QMessageBox.ButtonRole.RejectRole)
            msg.exec()
            if msg.clickedButton() == btn_switch:
                idx = self.model_selector.findData("qwen_turbo")
                if idx >= 0:
                    self.model_selector.setCurrentIndex(idx)
                    self.generate_image()
            return'''

target2 = '''            key=keys.get(text.lower())
            if not key: self.telegram_worker.send_text(chat_id,"Unknown model key. Use /model to see available options."); return'''

replacement2 = '''            key=keys.get(text.lower())
            if not key: self.telegram_worker.send_text(chat_id,"Unknown model key. Use /model to see available options."); return
            if key == "p_h3_image":
                self.telegram_worker.send_text(chat_id, "⚠️ موديل PrunaAI P-H3-Image مخصص حصرياً لبيئة ComfyUI (بصيغة W4A8 وتتطلب 21GB VRAM).\\nتم تحويل اختيارك تلقائياً إلى ⚡ Qwen-Image-2.1-Turbo (فائق السرعة في 8 خطوات المتوافق 100%).")
                key = "qwen_turbo"'''

c_norm = content.replace('\r\n', '\n')
t1_norm = target1.replace('\r\n', '\n')
r1_norm = replacement1.replace('\r\n', '\n')
t2_norm = target2.replace('\r\n', '\n')
r2_norm = replacement2.replace('\r\n', '\n')

assert t1_norm in c_norm, "Target 1 not found"
c_norm = c_norm.replace(t1_norm, r1_norm, 1)

assert t2_norm in c_norm, "Target 2 not found"
c_norm = c_norm.replace(t2_norm, r2_norm, 1)

with open(path, 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(c_norm.replace('\n', '\r\n'))

print("SUCCESS: app.py updated cleanly")

