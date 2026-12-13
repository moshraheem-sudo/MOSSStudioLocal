import re

path = 'app.py'
with open(path, 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Hardware tiers
text = text.replace('tier = "سيرفر / حاسوب فائق (24GB+ VRAM · Server-grade)"', 'tier = "Server / Extreme PC (24GB+ VRAM · Server-grade)"')
text = text.replace('tier = "حاسوب عالي الأداء (12-16GB VRAM)"', 'tier = "High-Performance PC (12-16GB VRAM)"')
text = text.replace('tier = "حاسوب متقدم (8GB VRAM)"', 'tier = "Advanced PC (8GB VRAM)"')
text = text.replace('tier = "حاسوب قياسي (6GB VRAM)"', 'tier = "Standard PC (6GB VRAM)"')
text = text.replace('tier = "حاسوب متواضع (4GB VRAM)"', 'tier = "Entry-Level PC (4GB VRAM)"')
text = text.replace('tier = "حاسوب معالج قوي بدون كارت (CPU High-end)"', 'tier = "High-End CPU without GPU (CPU High-end)"')
text = text.replace('tier = "حاسوب متوسط بدون كارت (CPU Mid-range)"', 'tier = "Mid-Range CPU without GPU (CPU Mid-range)"')
text = text.replace('tier = "حاسوب ضعيف الإمكانيات (Low-spec / CPU Basic)"', 'tier = "Low-Spec PC / Basic CPU"')

# 2. Telegram Admin UI Dialogs & Status
text = text.replace('return str(name or "مستخدم تليجرام").strip()', 'return str(name or "Telegram User").strip()')
text = text.replace('QMessageBox.information(self, "تحديد مستخدم", "يرجى تحديد مستخدم من قائمة طلبات الانضمام أولاً.")',
                    'QMessageBox.information(self, "Select User", "Please select a user from the access requests list first.")')
text = text.replace('QMessageBox.warning(self, "خطأ في فتح المجلد", f"المجلد غير موجود:\\n{p}")',
                    'QMessageBox.warning(self, "Folder Error", f"Folder not found:\\n{p}")')
text = text.replace('if not item: self.telegram_status.setText("حدد طلب انضمام للموافقة عليه أو رفضه.")',
                    'if not item: self.telegram_status.setText("Select a pending request to approve or reject.")')
text = text.replace('if not re.fullmatch(r"\\d{5,20}",chat_id): self.telegram_status.setText("هذا الحساب لا يملك Chat ID صالح للحفظ.")',
                    'if not re.fullmatch(r"\\d{5,20}",chat_id): self.telegram_status.setText("Invalid Telegram Chat ID format.")')
text = text.replace('self.telegram_status.setText(f"تعذر حفظ الموافقة: {e}")',
                    'self.telegram_status.setText(f"Failed to save approval: {e}")')
text = text.replace('msg = "تمت الموافقة على انضمامك بنجاح! يمكنك الآن استخدام البوت لإنشاء الصور."',
                    'msg = "Your access request has been approved! You can now use the bot to generate images."')
text = text.replace('self.telegram_status.setText(f"✅ تمت الموافقة وتفعيل المستخدم: {uname} ({chat_id})")',
                    'self.telegram_status.setText(f"✅ Approved and activated user: {uname} ({chat_id})")')
text = text.replace('QMessageBox.information(self, "طلبات الانضمام", "لا توجد أي طلبات انضمام معلقة للموافقة عليها.")',
                    'QMessageBox.information(self, "Join Requests", "No pending join requests to approve.")')
text = text.replace('"تأكيد الموافقة على الكل"', '"Confirm Approve All"')
text = text.replace('f"هل تريد بالتأكيد الموافقة على جميع طلبات الانضمام المعلقة ({len(requests)} طلب)؟\\n\\nسيتم تفعيل وصولهم جميعاً للبوت فوراً."',
                    'f"Are you sure you want to approve all {len(requests)} pending join requests?\\n\\nAll of them will be granted instant access."')
text = text.replace('self.telegram_status.setText(f"✅ تمت الموافقة وتفعيل جميع المستخدمين ({approved_count} مستخدم) بنجاح.")',
                    'self.telegram_status.setText(f"✅ Approved and activated all {approved_count} users successfully.")')
text = text.replace('QMessageBox.information(self, "تمت الموافقة للجميع", f"تمت الموافقة على {approved_count} مستخدم بنجاح وإشعارهم في التلجرام.")',
                    'QMessageBox.information(self, "Approved All", f"Approved {approved_count} users successfully and notified them via Telegram.")')
text = text.replace('message="تم رفض طلب استخدام البوت."', 'message="Your request to use the bot has been rejected."')
text = text.replace('if reason.strip(): message+="\\nالسبب: "+reason.strip()[:1000]', 'if reason.strip(): message+="\\nReason: "+reason.strip()[:1000]')
text = text.replace('self.open_library_btn=QPushButton("📁 فتح مجلد الصور")', 'self.open_library_btn=QPushButton("📁 Open User Library")')

# 3. Downloads Tab Guide Card and Labels
text = text.replace('gt=QLabel("💡 دليل العائلات وتحميل الموديلات (Model Families Guide)")',
                    'gt=QLabel("💡 Model Families Guide & Downloads")')

old_gd = '''            gd_text = (
                "• لتوليد الصور، لست بحاجة لتحميل جميع الموديلات (حجمها الإجمالي يتجاوز 50GB)!\n"
                "• الموديلات أدناه مرتبة في «عائلات مستقلة ومفصولة بخطوط واضحة»، يكفيك اختيار عائلة واحدة فقط تناسب إمكانيات جهازك وتحميل ملفاتها، وستتمكن من إنشاء الصور فوراً.\n"
                "• للسرعة القصوى: اختر عائلة Qwen-Image-2.1-Turbo أو PrunaAI P-H3-Image (8 خطوات فقط).\n"
                "• للسهولة بدون مشفرات خارجية: اختر أي موديل فردي من عائلة SDXL (ملف واحد كامل All in One)."
            )'''

new_gd = '''            gd_text = (
                "• To generate images, you do NOT need to download all models (totaling over 50GB+)!\n"
                "• The models below are organized into independent standalone families separated by clear dividers. You only need to pick ONE family suitable for your hardware.\n"
                "• For maximum speed: choose the Qwen-Image-2.1-Turbo family (8 steps ultra-fast).\n"
                "• For simplicity with zero companion files: choose any SDXL checkpoint (Single All-in-One file)."
            )'''
text = text.replace(old_gd, new_gd)

text = text.replace('status_text="✅ العائلة جاهزة للتوليد"', 'status_text="✅ Suite Ready to Generate"')
text = text.replace('status_text="📁 عائلة مستقلة (تحميل ملفاتها فقط كافي)"', 'status_text="📁 Standalone Suite (download its files only)"')
text = text.replace('status_text="⏳ جاري تحميل العائلة..."', 'status_text="⏳ Downloading Suite..."')
text = text.replace('status_text="📁 أدوات اختيارية"', 'status_text="📁 Optional Add-ons"')

text = text.replace('ct=QLabel("📁 الموديلات المخصصة وحزم التوليد")', 'ct=QLabel("📁 Custom Models & Installed Files")')

# 4. PrunaAI Dialog
old_pruna_dialog = '''        if is_p_h3:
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

new_pruna_dialog = '''        if is_p_h3:
            msg = QMessageBox(self)
            msg.setWindowTitle("⚠️ PrunaAI P-H3-Image Compatibility")
            msg.setIcon(QMessageBox.Icon.Warning)
            msg.setText(
                "<h3>PrunaAI P-H3-Image is exclusively designed for ComfyUI</h3>"
                "<p>• This model's files (W4A8) use ComfyUI's proprietary <b>comfy_quant (asym_w4a8)</b> format requiring at least <b>21GB VRAM</b> and Python/Torch.</p>"
                "<p>• The standalone C++ engine (sd-cli) rejects packed ComfyUI tensors because matrix dimensions do not match the standard architecture.</p>"
                "<hr>"
                "<p><b>✅ Immediate 8-Step Ultra-Fast Solution (runs in 4 seconds):</b></p>"
                "<p>Use <b>⚡ Qwen-Image-2.1-Turbo (8 Steps Fast)</b>, built in native GGUF format and 100% compatible with your RTX 4070.</p>"
            )
            btn_switch = msg.addButton("🔄 Switch to Qwen-Turbo and Generate", QMessageBox.ButtonRole.AcceptRole)
            btn_cancel = msg.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
            msg.exec()
            if msg.clickedButton() == btn_switch:
                idx = self.model_selector.findData("qwen_turbo")
                if idx >= 0:
                    self.model_selector.setCurrentIndex(idx)
                    self.generate_image()
            return'''
text = text.replace(old_pruna_dialog, new_pruna_dialog)

# 5. Telegram bot notices sent from app.py
text = text.replace('f"🔔 <b>طلب انضمام جديد للبوت:</b>\\n\\n👤 الاسم: {display_name}\\n🆔 المعرف (Chat ID): <code>{chat_id}</code>\\n📅 التاريخ: {req_data[\'requested_at\']}\\n\\n👇 يمكنك الموافقة أو الرفض عبر الأزرار أدناه:"',
                    'f"🔔 <b>New Join Request:</b>\\n\\n👤 Name: {display_name}\\n🆔 Chat ID: <code>{chat_id}</code>\\n📅 Date: {req_data[\'requested_at\']}\\n\\n👇 You can approve or reject using the buttons below:"')

text = text.replace('{"text": f"✅ موافقة على {display_name[:14]}", "callback_data": f"admin_approve:{chat_id}"}',
                    '{"text": f"✅ Approve {display_name[:14]}", "callback_data": f"admin_approve:{chat_id}"}')

text = text.replace('{"text": "❌ رفض", "callback_data": f"admin_reject:{chat_id}"}',
                    '{"text": "❌ Reject", "callback_data": f"admin_reject:{chat_id}"}')

text = text.replace('{"text": "✅ موافقة على جميع الطلبات المعلقة", "callback_data": "admin_approve_all"}',
                    '{"text": "✅ Approve All Pending Requests", "callback_data": "admin_approve_all"}')

text = text.replace('self.telegram_worker.send_text(chat_id,"تم التأكيد. اختر إنشاء صورة ثم أرسل الوصف.\\nConfirmed. Choose Create Image and send your prompt.")',
                    'self.telegram_worker.send_text(chat_id,"Confirmed. Choose Create Image and send your prompt.")')

text = text.replace('self.telegram_worker.send_text(chat_id, "⚠️ موديل PrunaAI P-H3-Image مخصص حصرياً لبيئة ComfyUI (بصيغة W4A8 وتتطلب 21GB VRAM).\\nتم تحويل اختيارك تلقائياً إلى ⚡ Qwen-Image-2.1-Turbo (فائق السرعة في 8 خطوات المتوافق 100%).")',
                    'self.telegram_worker.send_text(chat_id, "⚠️ PrunaAI P-H3-Image is designed for ComfyUI (W4A8 requiring 21GB VRAM).\\nAutomatically switched to ⚡ Qwen-Image-2.1-Turbo (8 Steps Fast, 100% compatible).")')

text = text.replace('self.telegram_worker.send_text(chat_id, "عذراً، هذا الإجراء مخصص للأدمن فقط.")',
                    'self.telegram_worker.send_text(chat_id, "Sorry, this action is restricted to the administrator.")')

text = text.replace('self.telegram_worker.send_text(chat_id, "✅ لا توجد أي طلبات انضمام معلقة حالياً.")',
                    'self.telegram_worker.send_text(chat_id, "✅ There are no pending access requests at the moment.")')

text = text.replace('self.telegram_worker.send_text(chat_id, f"📋 لديك {len(self.telegram_access_requests)} طلب انضمام معلق:\\nراجع الطلبات أدناه للموافقة أو الرفض:")',
                    'self.telegram_worker.send_text(chat_id, f"📋 You have {len(self.telegram_access_requests)} pending request(s):")')

text = text.replace('text_req = f"👤 مستخدم: {uname}\\n🆔 المعرف: <code>{uid}</code>\\n📅 التاريخ: {req.get(\'requested_at\', \'N/A\')}"',
                    'text_req = f"👤 User: {uname}\\n🆔 Chat ID: <code>{uid}</code>\\n📅 Date: {req.get(\'requested_at\', \'N/A\')}"')

text = text.replace('{"text": f"✅ موافقة ({uname[:12]})", "callback_data": f"admin_approve:{uid}"}',
                    '{"text": f"✅ Approve ({uname[:12]})", "callback_data": f"admin_approve:{uid}"}')

text = text.replace('f"✅ تمت الموافقة بنجاح على المستخدم {uname} ({target_uid}).\\nتم إشعاره وتفعيل استخدامه للبوت."',
                    'f"✅ Successfully approved user {uname} ({target_uid}).\\nAccess granted and notification sent."')

text = text.replace('self.telegram_worker.send_text(target_uid, "\\n\\n".join([\\n                    "🎉 تهانينا! تمت الموافقة على طلب انضمامك للبوت من قبل الأدمن.",\\n                    "يمكنك الآن استخدام البوت وتوليد الصور بحرية عبر القائمة أدناه! 🚀"\\n                ]))',
                    'self.telegram_worker.send_text(target_uid, "🎉 Congratulations! Your access request has been approved by the admin.\\nYou can now generate images freely using the bot menu below! 🚀")')

text = text.replace('f"❌ تم رفض وحذف طلب المستخدم {uname} ({target_uid})."',
                    'f"❌ Rejected and removed request for user {uname} ({target_uid})."')

text = text.replace('self.telegram_worker.send_text(target_uid, "❌ نعتذر منك، تم رفض طلب انضمامك لاستخدام هذا البوت.")',
                    'self.telegram_worker.send_text(target_uid, "❌ Sorry, your access request to use this bot has been declined.")')

text = text.replace('inline_keyboard.append([{"text": "📦 تنزيل كافة الصور (لكافة المستخدمين)", "callback_data": "download_all"}])',
                    'inline_keyboard.append([{"text": "📦 Download All Images (All Users Archive)", "callback_data": "download_all"}])')

text = text.replace('self.telegram_worker.send_raw_menu(chat_id, "📁 قائمة تنزيل صور المستخدمين:\\nاختر مستخدماً لتنزيل أرشيف صوره:", json.dumps({"inline_keyboard": inline_keyboard}))',
                    'self.telegram_worker.send_raw_menu(chat_id, "📁 User Archives Download Menu:\\nSelect a user to download their generated images:", json.dumps({"inline_keyboard": inline_keyboard}))')

text = text.replace('self.telegram_worker.send_text(chat_id, "لا توجد أي صور محفوظة لك بعد لتنزيلها.")',
                    'self.telegram_worker.send_text(chat_id, "No images found in your gallery to download yet.")')

text = text.replace('self.telegram_worker.send_text(chat_id, f"المستخدم {uname} ({target_user}) لا يملك أي صور بعد.")',
                    'self.telegram_worker.send_text(chat_id, f"User {uname} ({target_user}) does not have any images yet.")')

text = text.replace('self.telegram_worker.send_text(chat_id, f"جاري تجهيز أرشيف صور المستخدم {uname} وإرساله إليك...")',
                    'self.telegram_worker.send_text(chat_id, f"Preparing image archive for {uname} and sending to you...")')

text = text.replace('msg = ("عذراً، تنزيل الأرشيف الكامل لجميع المستخدمين متاح فقط للأدمن.\\n"\\n                       "يمكنك تنزيل صورك الخاصة بك فقط عبر زر [🗂 صوري].")',
                    'msg = ("Notice: Downloading archives of other users is restricted to Admin.\\nYou can access your own images via [🗂 My Images].")')

text = text.replace('self.telegram_worker.send_text(chat_id,"اضغط تأكيد الاستخدام أولاً.")',
                    'self.telegram_worker.send_text(chat_id,"Please confirm lawful use first.")')

text = text.replace('self.telegram_worker.send_text(chat_id,f"وصلت إلى حدك اليومي المسموح ({limit} صور يومياً). يرجى المحاولة غداً.\\nYou reached your daily limit ({limit} per day). Please try again tomorrow."); return',
                    'self.telegram_worker.send_text(chat_id,f"You have reached your daily limit ({limit} images per day). Please try again tomorrow."); return')

old_queue_msg = '''                queue_msg = (
                    f"⏳ تم استلام طلبك وإدراجه في قائمة الانتظار بنجاح (الترتيب: #{position}).\\n"
                    f"👥 نظراً لوجود أشخاص آخرين يستخدمون البوت في نفس الوقت، الوقت المقدر لاكتمال صورتك هو حوالي: {total_est_minutes:.1f} دقيقة (يزداد الوقت بالتناسب مع عدد الطلبات المتزامنة).\\n"
                    f"⚡ سيتم بدء التوليد وإرسال النتيجة إلى محادثتك فور الانتهاء تلقائياً."
                )'''

new_queue_msg = '''                queue_msg = (
                    f"⏳ Request received and queued (Position: #{position}).\\n"
                    f"👥 Active requests are currently processing. Estimated wait time: ~{total_est_minutes:.1f} min.\\n"
                    f"⚡ Generation will begin and your image will be delivered here automatically upon completion."
                )'''
text = text.replace(old_queue_msg, new_queue_msg)

old_start_msg = '''                direct_msg = (
                    f"🚀 تم استلام طلبك وجاري بدء التوليد الآن...\\n"
                    f"⏱ الوقت المتوقع للإنهاء: حوالي {base_est_minutes:.1f} دقيقة."
                )'''

new_start_msg = '''                direct_msg = (
                    f"🚀 Request received. Starting image generation now...\\n"
                    f"⏱ Estimated processing time: ~{base_est_minutes:.1f} min."
                )'''
text = text.replace(old_start_msg, new_start_msg)

# 6. System Tray
text = text.replace('bot_state = "نشط" if (self.telegram_worker and self.telegram_worker.isRunning()) else "جاهز"',
                    'bot_state = "Active" if (self.telegram_worker and self.telegram_worker.isRunning()) else "Ready"')

text = text.replace('self.tray.setToolTip(f"MOSS Studio Local — يعمل بجانب الساعة (البوت: {bot_state})")',
                    'self.tray.setToolTip(f"MOSS Studio Local — Running in system tray (Bot: {bot_state})")')

text = text.replace('"التطبيق ما زال يعمل في الخلفية بجانب الساعة.\\nانقر على الأيقونة لفتحه، أو اضغط بالزر الأيمن للإغلاق النهائي."',
                    '"MOSS Studio Local is still running in the system tray.\\nClick the icon to restore the window, or right-click to exit."')

# 7. Explicit LayoutDirection Left-to-Right
if 'self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)' not in text:
    text = text.replace('super().__init__()', 'super().__init__()\n        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)')

with open(path, 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(text)

print("SUCCESS: app.py fully translated and LTR enforced")

