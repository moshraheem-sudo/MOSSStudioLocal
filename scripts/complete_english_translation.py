import re

path = 'app.py'
with open(path, 'r', encoding='utf-8') as f:
    text = f.read()

replacements = [
    # UI Buttons and form rows in Telegram Tab
    ('open_user_folder_btn=QPushButton("📁 Open User\'s Folder (فتح مجلد المستخدم)")',
     'open_user_folder_btn=QPushButton("📁 Open User\'s Folder")'),
    ('open_user_folder_btn.setToolTip("يفتح في مستكشف ويندوز مجلد الصور الفعلي الخاص بهذا المستخدم المحدد")',
     'open_user_folder_btn.setToolTip("Open selected user image folder in Windows Explorer")'),
    ('approve_all_request_btn=QPushButton("✅ Approve All (موافقة للكل)")',
     'approve_all_request_btn=QPushButton("✅ Approve All")'),
    ('approve_all_request_btn.setToolTip("الموافقة على جميع طلبات الانضمام المعلقة دفعة واحدة وتفعيلهم")',
     'approve_all_request_btn.setToolTip("Approve all pending join requests at once")'),
    ('approve_request_btn=QPushButton("Approve Selected (موافقة للمحدد)")',
     'approve_request_btn=QPushButton("Approve Selected")'),
    ('reject_request_btn=QPushButton("Reject Selected (رفض)")',
     'reject_request_btn=QPushButton("Reject Selected")'),
    ('self.telegram_concurrency.setSuffix(" concurrent users / بالتوازي")',
     'self.telegram_concurrency.setSuffix(" concurrent tasks")'),
    ('self.auto_detect_concurrency_btn=QPushButton("⚡ كشف وضبط تلقائي للمواصفات")',
     'self.auto_detect_concurrency_btn=QPushButton("⚡ Auto-Detect & Optimize")'),
    ('self.auto_detect_concurrency_btn.setToolTip("فحص مواصفات المعالج والرام وكرت الشاشة وتحديد أفضل عدد مستخدمين بالتوازي")',
     'self.auto_detect_concurrency_btn.setToolTip("Analyze hardware specs and optimize concurrent tasks")'),
    ('settings_form.addRow("Concurrent image tasks (الإنتاج المتزامن):",self.telegram_concurrency)',
     'settings_form.addRow("Concurrent image tasks:", self.telegram_concurrency)'),

    # Tray Menu
    ('self.tray.setToolTip("MOSS Studio Local — يعمل في الخلفية قرب الساعة")',
     'self.tray.setToolTip("MOSS Studio Local — Running in system tray")'),
    ('open_action=menu.addAction("📁 فتح نافذة التطبيق")',
     'open_action=menu.addAction("📁 Open MOSS Studio")'),
    ('self.tray_stop_action=menu.addAction("🤖 إيقاف/تشغيل بوت التلغرام")',
     'self.tray_stop_action=menu.addAction("🤖 Toggle Telegram Bot")'),
    ('exit_action=menu.addAction("❌ إغلاق التطبيق نهائياً")',
     'exit_action=menu.addAction("❌ Exit Application")'),
    ('self.tray.setToolTip("MOSS Studio Local — جاهز في الخلفية")',
     'self.tray.setToolTip("MOSS Studio Local — Ready in background")'),
    ('self.tray.showMessage("MOSS Studio - طلب انضمام جديد",',
     'self.tray.showMessage("MOSS Studio - New Join Request",'),

    # Hardware detection advisor text
    ('f"💡 كشف المواصفات: {tier} | الأقصى الموصى به: {rec_concurrency} مهام متزامنة"',
     'f"💡 Hardware Profile: {tier} | Recommended limit: {rec_concurrency} concurrent task(s)"'),
    ('f"يدعم حتى 50 مستخدم بالتوازي للأجهزة والسيرفرات الفائقة"',
     'f"Supports up to 50 concurrent tasks for server hardware"'),
    ('f"• المعالج: {self.device_info.get(\'CPU cores\', \'\')}\\n"',
     'f"• CPU: {self.device_info.get(\'CPU cores\', \'\')}\\n"'),
    ('f"• الذاكرة (RAM): {self.device_info.get(\'RAM total\', \'\')}\\n"',
     'f"• RAM: {self.device_info.get(\'RAM total\', \'\')}\\n"'),
    ('f"• كارت الشاشة (GPU): {self.device_info.get(\'GPU\', \'\')} ({self.device_info.get(\'VRAM\', \'\')})\\n"',
     'f"• GPU: {self.device_info.get(\'GPU\', \'\')} ({self.device_info.get(\'VRAM\', \'\')})\\n"'),
    ('f"المواصفات المكتشفة:\\n"', 'f"Detected Specifications:\\n"'),
    ('f"\\nالتوصية الذكية:\\n"', 'f"\\nSmart Recommendation:\\n"'),
    ('f"• تم ضبط مهام التوليد المتزامنة تلقائياً إلى: {rec_concurrency} مهام في نفس الوقت.\\n"',
     'f"• Concurrent generation tasks automatically set to: {rec_concurrency} concurrent task(s).\\n"'),
    ('f"• تصنيف الجهاز: {tier}\\n"', 'f"• System Tier: {tier}\\n"'),
    ('f"• السبب: {rec_reason}\\n\\n"', 'f"• Reason: {rec_reason}\\n\\n"'),
    ('f"ملاحظة: يمكنك تغيير هذا الرقم يدوياً في أي وقت حسب رغبتك (يدعم حتى 50 مستخدم بالتوازي).\\n"',
     'f"Note: You can adjust this value manually at any time (supports up to 50 concurrent tasks).\\n"'),

    # Image notification on completion
    ('f"🔔 صورة جديدة تم إنتاجها للمستخدم:\\n"', 'f"🔔 New image generated for user:\\n"'),
    ('f"👤 المستخدم: {user_name}\\n"', 'f"👤 User: {user_name}\\n"'),
    ('f"🆔 المعرّف (Chat ID): {user_id}\\n"', 'f"🆔 Chat ID: {user_id}\\n"'),
    ('f"📁 المسار: {dest_path}"', 'f"📁 Path: {dest_path}"'),

    # Telegram bot remaining messages
    ('f"👤 الاسم: <b>{display_name}</b>\\n"', 'f"👤 Name: <b>{display_name}</b>\\n"'),
    ('f"🆔 المعرف (Chat ID): <code>{chat_id}</code>\\n"', 'f"🆔 Chat ID: <code>{chat_id}</code>\\n"'),
    ('f"📅 التاريخ: {req_data[\'requested_at\']}\\n\\n"', 'f"📅 Date: {req_data[\'requested_at\']}\\n\\n"'),
    ('f"👇 يمكنك الموافقة أو الرفض عبر الأزرار أدناه:"', 'f"👇 You can approve or reject using the buttons below:"'),
    ('{"text": "❌ رفض", "callback_data": f"admin_reject:{uid}"}', '{"text": "❌ Reject", "callback_data": f"admin_reject:{uid}"}'),
    ('{"text": "✅ موافقة على جميع الطلبات المعلقة", "callback_data": "admin_approve_all"}',
     '{"text": "✅ Approve All Pending Requests", "callback_data": "admin_approve_all"}'),
    ('{"text": "📦 تنزيل كافة الصور (لكافة المستخدمين)", "callback_data": "download_all"}',
     '{"text": "📦 Download All Images (All Users)", "callback_data": "download_all"}'),
    ('self.telegram_worker.send_text(chat_id,"تم التأكيد. اختر إنشاء صورة ثم أرسل الوصف."',
     'self.telegram_worker.send_text(chat_id,"Confirmed. Choose Create Image and send your prompt."'),
    ('self.telegram_worker.send_text(chat_id, "عذراً، هذا الإجراء مخصص للأدمن فقط.")',
     'self.telegram_worker.send_text(chat_id, "Sorry, this action is restricted to Admin.")'),
    ('self.telegram_worker.send_text(chat_id, "✅ لا توجد أي طلبات انضمام معلقة حالياً.")',
     'self.telegram_worker.send_text(chat_id, "✅ No pending requests at the moment.")'),
    ('text_req = f"👤 مستخدم: {uname}\\n🆔 المعرف: <code>{uid}</code>\\n📅 التاريخ: {req.get(\'requested_at\', \'N/A\')}"',
     'text_req = f"👤 User: {uname}\\n🆔 Chat ID: <code>{uid}</code>\\n📅 Date: {req.get(\'requested_at\', \'N/A\')}"'),
    ('self.telegram_worker.send_text(chat_id, "لا توجد أي صور محفوظة لك بعد لتنزيلها.")',
     'self.telegram_worker.send_text(chat_id, "You do not have any images saved to download yet.")'),
    ('self.telegram_worker.send_text(chat_id, f"المستخدم {uname} ({target_user}) لا يملك أي صور بعد.")',
     'self.telegram_worker.send_text(chat_id, f"User {uname} ({target_user}) does not have any images yet.")'),
    ('self.telegram_worker.send_text(chat_id, f"جاري تجهيز أرشيف صور المستخدم {uname} وإرساله إليك...")',
     'self.telegram_worker.send_text(chat_id, f"Preparing image archive for {uname}...")'),
    ('self.telegram_worker.send_text(chat_id,"اضغط تأكيد الاستخدام أولاً.")',
     'self.telegram_worker.send_text(chat_id,"Please confirm lawful use first.")'),
    ('message="اضغط زر «تأكيد الاستخدام» أولاً للسماح بالتوليد عن بعد."',
     'message="Please confirm lawful use via the consent button first."'),
    ('f"المستخدم {uname} ({chat_id}) لا يملك أي صور بعد."',
     'f"User {uname} ({chat_id}) does not have any images yet."'),
    ('f"جاري تجهيز أرشيف صورك وإرساله إليك..."',
     'f"Preparing your image archive..."'),
    ('self.telegram_worker.send_text(chat_id,"تم التأكيد. اختر إنشاء صورة ثم أرسل الوصف.\\nConfirmed. Choose Create Image and send your prompt.")',
     'self.telegram_worker.send_text(chat_id,"Confirmed. Choose Create Image and send your prompt.")'),
]

for old, new in replacements:
    if old in text:
        text = text.replace(old, new)

# Clean remaining Guide Card lines if any
old_bullet1 = '• لتوليد الصور، لست بحاجة لتحميل جميع الموديلات (حجمها الإجمالي يتجاوز 50GB)!\n'
old_bullet2 = '• الموديلات أدناه مرتبة في «عائلات مستقلة ومفصولة بخطوط واضحة»، يكفيك اختيار عائلة واحدة فقط تناسب إمكانيات جهازك وتحميل ملفاتها، وستتمكن من إنشاء الصور فوراً.\n'
old_bullet3 = '• للسرعة القصوى: اختر عائلة Qwen-Image-2.1-Turbo أو PrunaAI P-H3-Image (8 خطوات فقط).\n'
old_bullet4 = '• للسهولة بدون مشفرات خارجية: اختر أي موديل فردي من عائلة SDXL (ملف واحد كامل All-in-One).'

for b in [old_bullet1, old_bullet2, old_bullet3, old_bullet4]:
    text = text.replace(b, '')

# Iraqi style prompt regexes - translate comments/terms
text = text.replace('ستايل\\s*عراقي', 'iraqi_style')
text = text.replace('ريف|ريفي|قرية|قرى|قريه', 'countryside')

# Punctuation check
text = text.replace('word.endswith((".","!","?","؟","。","\\n"))', 'word.endswith((".","!","?",".","\\n"))')

with open(path, 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(text)

print("SUCCESS: complete_english_translation applied")

