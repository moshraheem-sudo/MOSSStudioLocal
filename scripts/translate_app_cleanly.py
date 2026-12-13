import re

path = 'app.py'
with open(path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

new_lines = []
i = 0
n = len(lines)

while i < n:
    line = lines[i]
    stripped = line.strip()

    # 1. Guide card
    if 'gd_text = (' in line:
        new_lines.append('        gd_text = (\n')
        new_lines.append('            "• To generate images, you do NOT need to download all models (totaling over 50GB+)!\n"\n')
        new_lines.append('            "• The models below are organized into independent standalone families separated by clear dividers. You only need to pick ONE family suitable for your hardware.\n"\n')
        new_lines.append('            "• For maximum speed: choose the Qwen-Image-2.1-Turbo family (8 steps ultra-fast).\n"\n')
        new_lines.append('            "• For simplicity with zero companion files: choose any SDXL checkpoint (Single All-in-One file)."\n')
        new_lines.append('        )\n')
        # Skip until the closing parenthesis
        i += 1
        while i < n and ')' not in lines[i]:
            i += 1
        i += 1
        continue

    # 2. Guide title
    if 'gt=QLabel(' in line and 'دليل العائلات' in line:
        new_lines.append('        gt=QLabel("💡 Model Families Guide & Downloads")\n')
        i += 1
        continue

    # 3. Custom models title
    if 'ct=QLabel(' in line and 'الموديلات المخصصة' in line:
        new_lines.append('        ct=QLabel("📁 Custom Models & Installed Files")\n')
        i += 1
        continue

    # 4. Status text for suites
    if 'status_text=' in line and ('العائلة جاهزة' in line or 'Suite Ready' in line or 'غير محملة' in line):
        new_lines.append('            status_text = "✅ Suite Ready to Generate" if is_ready else "📁 Standalone Suite (download its files only)"\n')
        i += 1
        continue

    # 5. Open library btn
    if 'open_library_btn=QPushButton(' in line and 'فتح مجلد' in line:
        new_lines.append('        self.open_library_btn=QPushButton("📁 Open User Library")\n')
        i += 1
        continue

    # 6. Hardware tiers
    if 'tier = "سيرفر' in line or '24GB+ VRAM' in line and 'tier =' in line:
        new_lines.append('            tier = "Server / Extreme PC (24GB+ VRAM · Server-grade)"\n')
        i += 1
        continue
    if 'tier = "حاسوب عالي الأداء' in line:
        new_lines.append('            tier = "High-Performance PC (12-16GB VRAM)"\n')
        i += 1
        continue
    if 'tier = "حاسوب متقدم' in line:
        new_lines.append('            tier = "Advanced PC (8GB VRAM)"\n')
        i += 1
        continue
    if 'tier = "حاسوب قياسي' in line:
        new_lines.append('            tier = "Standard PC (6GB VRAM)"\n')
        i += 1
        continue
    if 'tier = "حاسوب متواضع' in line:
        new_lines.append('            tier = "Entry-Level PC (4GB VRAM)"\n')
        i += 1
        continue
    if 'tier = "حاسوب معالج قوي' in line:
        new_lines.append('            tier = "High-End CPU without GPU (CPU High-end)"\n')
        i += 1
        continue
    if 'tier = "حاسوب متوسط بدون كارت' in line:
        new_lines.append('            tier = "Mid-Range CPU without GPU (CPU Mid-range)"\n')
        i += 1
        continue
    if 'tier = "حاسوب ضعيف الإمكانيات' in line:
        new_lines.append('            tier = "Low-Spec PC / Basic CPU"\n')
        i += 1
        continue

    # 7. Telegram admin dialogs in Desktop UI
    if 'QMessageBox.information(self, "تحديد مستخدم"' in line:
        new_lines.append('        QMessageBox.information(self, "Select User", "Please select a user from the access requests list first.")\n')
        i += 1
        continue
    if 'QMessageBox.warning(self, "خطأ في فتح المجلد"' in line:
        new_lines.append('            QMessageBox.warning(self, "Folder Error", f"Folder not found:\\n{p}")\n')
        i += 1
        continue
    if 'if not item: self.telegram_status.setText("حدد طلب' in line:
        new_lines.append('        if not item: self.telegram_status.setText("Select a pending request to approve or reject.")\n')
        i += 1
        continue
    if 'self.telegram_status.setText("هذا الحساب لا يملك Chat ID' in line:
        new_lines.append('        if not re.fullmatch(r"\\d{5,20}",chat_id): self.telegram_status.setText("Invalid Telegram Chat ID format.")\n')
        i += 1
        continue
    if 'self.telegram_status.setText(f"تعذر حفظ الموافقة' in line:
        new_lines.append('            self.telegram_status.setText(f"Failed to save approval: {e}")\n')
        i += 1
        continue
    if 'msg = "تمت الموافقة على انضمامك بنجاح' in line:
        new_lines.append('            msg = "Your access request has been approved! You can now use the bot to generate images."\n')
        i += 1
        continue
    if 'self.telegram_status.setText(f"✅ تمت الموافقة وتفعيل المستخدم' in line:
        new_lines.append('            self.telegram_status.setText(f"✅ Approved and activated user: {uname} ({chat_id})")\n')
        i += 1
        continue
    if 'QMessageBox.information(self, "طلبات الانضمام"' in line:
        new_lines.append('            QMessageBox.information(self, "Join Requests", "No pending join requests to approve.")\n')
        i += 1
        continue
    if '"تأكيد الموافقة على الكل"' in line:
        new_lines.append('            ret = QMessageBox.question(self, "Confirm Approve All",\n')
        new_lines.append('                                       f"Are you sure you want to approve all {len(requests)} pending requests?\\n\\nAll of them will be granted instant access.",\n')
        new_lines.append('                                       QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,\n')
        new_lines.append('                                       QMessageBox.StandardButton.Yes)\n')
        # Skip the old question call lines
        i += 1
        while i < n and 'QMessageBox.StandardButton.Yes)' not in lines[i]:
            i += 1
        i += 1
        continue
    if 'self.telegram_status.setText(f"✅ تمت الموافقة وتفعيل جميع المستخدمين' in line:
        new_lines.append('            self.telegram_status.setText(f"✅ Approved and activated all {approved_count} users successfully.")\n')
        i += 1
        continue
    if 'QMessageBox.information(self, "تمت الموافقة للجميع"' in line:
        new_lines.append('            QMessageBox.information(self, "Approved All", f"Approved {approved_count} users successfully and notified them via Telegram.")\n')
        i += 1
        continue
    if 'message="تم رفض طلب استخدام البوت."' in line:
        new_lines.append('        message="Your request to use the bot has been rejected."\n')
        i += 1
        continue
    if 'message+="\\nالسبب: "+reason.strip()' in line:
        new_lines.append('        if reason.strip(): message+="\\nReason: "+reason.strip()[:1000]\n')
        i += 1
        continue

    # 8. PrunaAI P-H3-Image Dialog
    if 'if is_p_h3:' in line and i + 1 < n and ('msg = QMessageBox(self)' in lines[i+1] or 'msg = QMessageBox(self)' in lines[i+2]):
        new_lines.append('        if is_p_h3:\n')
        new_lines.append('            msg = QMessageBox(self)\n')
        new_lines.append('            msg.setWindowTitle("⚠️ PrunaAI P-H3-Image Compatibility")\n')
        new_lines.append('            msg.setIcon(QMessageBox.Icon.Warning)\n')
        new_lines.append('            msg.setText(\n')
        new_lines.append('                "<h3>PrunaAI P-H3-Image is exclusively designed for ComfyUI</h3>"\n')
        new_lines.append('                "<p>• This model\'s files (W4A8) use ComfyUI\'s proprietary <b>comfy_quant (asym_w4a8)</b> format requiring at least <b>21GB VRAM</b> and Python/Torch.</p>"\n')
        new_lines.append('                "<p>• The standalone C++ engine (sd-cli) rejects packed ComfyUI tensors because matrix dimensions do not match the standard architecture.</p>"\n')
        new_lines.append('                "<hr>"\n')
        new_lines.append('                "<p><b>✅ Immediate 8-Step Ultra-Fast Solution (runs in 4 seconds):</b></p>"\n')
        new_lines.append('                "<p>Use <b>⚡ Qwen-Image-2.1-Turbo (8 Steps Fast)</b>, built in native GGUF format and 100% compatible with your RTX 4070.</p>"\n')
        new_lines.append('            )\n')
        new_lines.append('            btn_switch = msg.addButton("🔄 Switch to Qwen-Turbo and Generate", QMessageBox.ButtonRole.AcceptRole)\n')
        new_lines.append('            btn_cancel = msg.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)\n')
        new_lines.append('            msg.exec()\n')
        new_lines.append('            if msg.clickedButton() == btn_switch:\n')
        new_lines.append('                idx = self.model_selector.findData("qwen_turbo")\n')
        new_lines.append('                if idx >= 0:\n')
        new_lines.append('                    self.model_selector.setCurrentIndex(idx)\n')
        new_lines.append('                    self.generate_image()\n')
        new_lines.append('            return\n')
        # Skip until the return of this block
        i += 1
        while i < n and lines[i].strip() != 'return':
            i += 1
        i += 1
        continue

    # 9. System Tray
    if 'bot_state =' in line and ('نشط' in line or 'Active' in line):
        new_lines.append('        bot_state = "Active" if (self.telegram_worker and self.telegram_worker.isRunning()) else "Ready"\n')
        i += 1
        continue
    if 'self.tray.setToolTip(' in line and ('يعمل بجانب الساعة' in line or 'system tray' in line):
        new_lines.append('        self.tray.setToolTip(f"MOSS Studio Local — Running in system tray (Bot: {bot_state})")\n')
        i += 1
        continue
    if 'التطبيق ما زال يعمل في الخلفية' in line or 'is still running in the system tray' in line:
        new_lines.append('            self.tray.showMessage("MOSS Studio Local",\n')
        new_lines.append('                                   "MOSS Studio Local is still running in the system tray.\\nClick the icon to restore the window, or right-click to exit.",\n')
        new_lines.append('                                   QSystemTrayIcon.MessageIcon.Information, 4000)\n')
        i += 1
        while i < n and '4000)' not in lines[i]:
            i += 1
        i += 1
        continue

    # 10. Telegram Bot text messages generated in app.py
    if '🔔 طلب انضمام جديد' in line or 'طلب انضمام جديد للبوت' in line:
        new_lines.append('            self.tray.showMessage("MOSS Studio - New Join Request", f"New user request from {display_name} ({chat_id})", QSystemTrayIcon.MessageIcon.Information, 5000)\n')
        i += 1
        continue

    if 'طلب انضمام جديد للبوت:' in line:
        new_lines.append('            admin_text = (\n')
        new_lines.append('                f"🔔 <b>New Join Request:</b>\\n\\n"\n')
        new_lines.append('                f"👤 Name: <b>{display_name}</b>\\n"\n')
        new_lines.append('                f"🆔 Chat ID: <code>{chat_id}</code>\\n"\n')
        new_lines.append('                f"📅 Date: {req_data[\'requested_at\']}\\n\\n"\n')
        new_lines.append('                f"👇 You can approve or reject using the buttons below:"\n')
        new_lines.append('            )\n')
        i += 1
        while i < n and '👇' in lines[i]:
            i += 1
        continue

    if 'موافقة على جميع الطلبات' in line:
        new_lines.append('                    {"text": "✅ Approve All Pending Requests", "callback_data": "admin_approve_all"}\n')
        i += 1
        continue

    if 'قائمة تنزيل صور المستخدمين' in line:
        new_lines.append('            self.telegram_worker.send_raw_menu(chat_id, "📁 User Archives Download Menu:\\nSelect a user to download their generated images:", json.dumps({"inline_keyboard": inline_keyboard}))\n')
        i += 1
        continue

    if 'تنزيل كافة الصور (لكافة المستخدمين)' in line:
        new_lines.append('        inline_keyboard.append([{"text": "📦 Download All Images (All Users Archive)", "callback_data": "download_all"}])\n')
        i += 1
        continue

    if 'تهانينا! تمت الموافقة على طلب انضمامك' in line:
        new_lines.append('                self.telegram_worker.send_text(target_uid, "🎉 Congratulations! Your access request has been approved by the admin.\\nYou can now generate images freely using the bot menu below! 🚀")\n')
        i += 1
        while i < n and '🚀' in lines[i]:
            i += 1
        continue

    if 'نعتذر منك، تم رفض طلب انضمامك' in line:
        new_lines.append('                self.telegram_worker.send_text(target_uid, "❌ Sorry, your access request to use this bot has been declined.")\n')
        i += 1
        continue

    if 'تم استلام طلبك وإدراجه في قائمة الانتظار' in line:
        new_lines.append('                queue_msg = (\n')
        new_lines.append('                    f"⏳ Request received and queued (Position: #{position}).\\n"\n')
        new_lines.append('                    f"👥 Active requests are currently processing. Estimated wait time: ~{total_est_minutes:.1f} min.\\n"\n')
        new_lines.append('                    f"⚡ Generation will begin and your image will be delivered here automatically upon completion."\n')
        new_lines.append('                )\n')
        i += 1
        while i < n and ('⚡' in lines[i] or 'دقيقة' in lines[i]):
            i += 1
        continue

    if 'تم استلام طلبك وجاري بدء التوليد الآن' in line:
        new_lines.append('                direct_msg = (\n')
        new_lines.append('                    f"🚀 Request received. Starting image generation now...\\n"\n')
        new_lines.append('                    f"⏱ Estimated processing time: ~{base_est_minutes:.1f} min."\n')
        new_lines.append('                )\n')
        i += 1
        while i < n and ('⏱' in lines[i] or 'دقيقة' in lines[i]):
            i += 1
        continue

    if 'اضغط تأكيد الاستخدام أولاً' in line:
        new_lines.append('                self.telegram_worker.send_text(chat_id, "Please confirm lawful use first.")\n')
        i += 1
        continue

    if 'اضغط زر «تأكيد الاستخدام» أولاً' in line:
        new_lines.append('            message="Please confirm lawful use via the consent button first."\n')
        i += 1
        continue

    if 'Creating your image /' in line:
        new_lines.append('        return f"🖼 Creating your image..."\n')
        i += 1
        continue

    if 'تم فحص مواصفات الجهاز ذاتياً' in line:
        new_lines.append('            self.concurrency_advisor_lbl.setText(f"System profile: {tier} — Recommended concurrency: up to {rec_concurrency} tasks ({rec_reason}).")\n')
        i += 1
        while i < n and 'rec_reason' in lines[i]:
            i += 1
        continue

    new_lines.append(line)
    i += 1

with open(path, 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print("Finished processing app.py line by line")

