import re

path = 'app.py'
with open(path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

new_lines = []
for line in lines:
    # If the line contains Arabic characters, translate or sanitize it
    if re.search(r'[\u0600-\u06ff]', line):
        l = line

        # 1. Guide text bullets
        if 'لتوليد الصور' in l or 'الموديلات أدناه مرتبة' in l or 'للسرعة القصوى' in l or 'للسهولة بدون مشفرات' in l:
            # Drop obsolete Arabic bullets
            continue

        # 2. Hardware specs & Tier
        l = re.sub(r'سيرفر / حاسوب فائق [^"]*', 'Server / Extreme PC (24GB+ VRAM · Server-grade)', l)
        l = re.sub(r'حاسوب عالي الأداء [^"]*', 'High-Performance PC (12-16GB VRAM)', l)
        l = re.sub(r'حاسوب متقدم [^"]*', 'Advanced PC (8GB VRAM)', l)
        l = re.sub(r'حاسوب قياسي [^"]*', 'Standard PC (6GB VRAM)', l)
        l = re.sub(r'حاسوب متواضع [^"]*', 'Entry-Level PC (4GB VRAM)', l)
        l = re.sub(r'حاسوب معالج قوي [^"]*', 'High-End CPU without GPU (CPU High-end)', l)
        l = re.sub(r'حاسوب متوسط بدون كارت [^"]*', 'Mid-Range CPU without GPU (CPU Mid-range)', l)
        l = re.sub(r'حاسوب ضعيف الإمكانيات [^"]*', 'Low-Spec PC / Basic CPU', l)

        l = l.replace('💡 كشف المواصفات', '💡 Hardware Specs Detected')
        l = l.replace('الأقصى الموصى به', 'Recommended Concurrency')
        l = l.replace('مهام متزامنة', 'concurrent tasks')
        l = l.replace('يدعم حتى 50 مستخدم بالتوازي للأجهزة والسيرفرات الفائقة', 'Supports up to 50 concurrent tasks for server hardware')
        l = l.replace('تم فحص مواصفات الجهاز ذاتياً', 'Hardware specifications benchmarked successfully')
        l = l.replace('المواصفات المكتشفة:', 'Detected Specifications:')
        l = l.replace('• المعالج:', '• CPU:')
        l = l.replace('• الذاكرة (RAM):', '• RAM:')
        l = l.replace('• كارت الشاشة (GPU):', '• GPU:')
        l = l.replace('• كارت الشاشة:', '• GPU:')
        l = l.replace('• تصنيف الجهاز:', '• System Tier:')
        l = l.replace('التوصية الذكية:', 'Smart Recommendation:')
        l = l.replace('تم ضبط الإنتاج المتزامن تلقائياً إلى:', 'Concurrent generation set to:')
        l = l.replace('تم ضبط مهام التوليد المتزامنة تلقائياً إلى:', 'Concurrent generation set to:')
        l = l.replace('مهام في نفس الوقت.', 'concurrent tasks.')
        l = l.replace('• السبب:', '• Reason:')
        l = l.replace('ملاحظة: يمكنك تغيير هذا الرقم يدوياً في أي وقت حسب رغبتك (يدعم حتى 50 مستخدم بالتوازي).', 'Note: You can adjust this value manually at any time (supports up to 50 concurrent tasks).')

        # 3. UI Buttons
        l = l.replace('(فتح مجلد المستخدم)', '')
        l = l.replace('(موافقة للكل)', '')
        l = l.replace('(موافقة للمحدد)', '')
        l = l.replace('(رفض)', '')
        l = l.replace('/ بالتوازي', '')
        l = l.replace('(الإنتاج المتزامن)', '')
        l = l.replace('⚡ كشف وضبط تلقائي للمواصفات', '⚡ Auto-Detect & Optimize')
        l = l.replace('فحص مواصفات المعالج والرام وكرت الشاشة وتحديد أفضل عدد مستخدمين بالتوازي', 'Analyze hardware specs and optimize concurrent tasks')
        l = l.replace('يفتح في مستكشف ويندوز مجلد الصور الفعلي الخاص بهذا المستخدم المحدد', 'Open selected user image folder in Windows Explorer')
        l = l.replace('الموافقة على جميع طلبات الانضمام المعلقة دفعة واحدة وتفعيلهم', 'Approve all pending join requests at once')
        l = l.replace('فتح مجلد الصور', 'Open User Library')
        l = l.replace('دليل العائلات وتحميل الموديلات (Model Families Guide)', 'Model Families Guide & Downloads')
        l = l.replace('الموديلات المخصصة وحزم التوليد', 'Custom Models & Installed Files')

        # 4. Tray Tooltip & Actions
        l = l.replace('يعمل في الخلفية قرب الساعة', 'Running in system tray')
        l = l.replace('جاهز في الخلفية', 'Ready in background')
        l = l.replace('فتح نافذة التطبيق', 'Open MOSS Studio')
        l = l.replace('إيقاف/تشغيل بوت التلغرام', 'Toggle Telegram Bot')
        l = l.replace('إغلاق التطبيق نهائياً', 'Exit Application')
        l = l.replace('طلب انضمام جديد', 'New Join Request')

        # 5. Image & Request notifications
        l = l.replace('صورة جديدة تم إنتاجها للمستخدم:', 'New image generated for user:')
        l = l.replace('المستخدم:', 'User:')
        l = l.replace('المعرّف (Chat ID):', 'Chat ID:')
        l = l.replace('وقت الاستغراق:', 'Elapsed time:')
        l = l.replace('دقيقة', 'minutes')
        l = l.replace('الوصف / Prompt:', 'Prompt:')
        l = l.replace('تعديل صورة مرجعية', 'Image editing request')
        l = l.replace('اسم الملف:', 'Filename:')
        l = l.replace('مستخدم تليجرام', 'Telegram User')
        l = l.replace('مستخدم:', 'User:')
        l = l.replace('المعرف:', 'Chat ID:')
        l = l.replace('التاريخ:', 'Date:')
        l = l.replace('طلب انضمام جديد للبوت:', 'New Join Request:')
        l = l.replace('الاسم:', 'Name:')
        l = l.replace('يمكنك الموافقة أو الرفض عبر الأزرار أدناه:', 'You can approve or reject using the buttons below:')
        l = l.replace('موافقة على جميع الطلبات المعلقة', 'Approve All Pending Requests')
        l = l.replace('موافقة على', 'Approve')
        l = l.replace('موافقة', 'Approve')
        l = l.replace('رفض', 'Reject')
        l = l.replace('تنزيل كافة الصور (لكافة المستخدمين)', 'Download All Images (All Users)')
        l = l.replace('قائمة تنزيل صور المستخدمين:', 'User Image Archives:')
        l = l.replace('اختر مستخدماً لتنزيل أرشيف صوره:', 'Select a user to download their images:')

        # 6. Bot responses
        l = l.replace('تمت الموافقة بنجاح على المستخدم', 'Successfully approved user')
        l = l.replace('تم إشعاره وتفعيل استخدامه للبوت.', 'Access granted and user notified.')
        l = l.replace('تهانينا! تمت الموافقة على طلب انضمامك للبوت من قبل الأدمن.', 'Congratulations! Your access request has been approved by Admin.')
        l = l.replace('يمكنك الآن استخدام البوت وتوليد الصور بحرية عبر القائمة أدناه! 🚀', 'You can now generate images freely using the bot menu below! 🚀')
        l = l.replace('تم رفض وحذف طلب المستخدم', 'Rejected and removed request for user')
        l = l.replace('نعتذر منك، تم رفض طلب انضمامك لاستخدام هذا البوت.', 'Sorry, your access request to use this bot has been declined.')
        l = l.replace('لا توجد أي صور محفوظة لك بعد لتنزيلها.', 'No images found in your gallery to download yet.')
        l = l.replace('لا يملك أي صور بعد.', 'does not have any images yet.')
        l = l.replace('جاري تجهيز أرشيف صور المستخدم', 'Preparing image archive for')
        l = l.replace('وإرساله إليك...', '...')
        l = l.replace('جاري تجهيز أرشيف صورك وإرساله إليك...', 'Preparing your image archive...')
        l = l.replace('عذراً، تنزيل الأرشيف الكامل لجميع المستخدمين متاح فقط للأدمن.', 'Notice: Downloading archives of other users is restricted to Admin.')
        l = l.replace('يمكنك تنزيل صورك الخاصة بك فقط عبر زر [🗂 صوري].', 'You can download your own images via [🗂 My Images].')
        l = l.replace('اضغط تأكيد الاستخدام أولاً.', 'Please confirm lawful use first.')
        l = l.replace('اضغط زر «تأكيد الاستخدام» أولاً للسماح بالتوليد عن بعد.', 'Please confirm lawful use via the consent button first.')
        l = l.replace('وصلت إلى حدك اليومي المسموح', 'You have reached your daily limit')
        l = l.replace('صور يومياً). يرجى المحاولة غداً.', 'images per day). Please try again tomorrow.')
        l = l.replace('تم التأكيد. اختر إنشاء صورة ثم أرسل الوصف.', 'Confirmed. Choose Create Image and send your prompt.')
        l = l.replace('عذراً، هذا الإجراء مخصص للأدمن فقط.', 'Sorry, this action is restricted to Admin.')
        l = l.replace('لا توجد أي طلبات انضمام معلقة حالياً.', 'No pending requests at the moment.')
        l = l.replace('لديك', 'You have')
        l = l.replace('طلب انضمام معلق:', 'pending request(s):')
        l = l.replace('راجع الطلبات أدناه للموافقة أو الرفض:', 'Review requests below to approve or reject:')

        # 7. Queue and Direct generation messages
        l = l.replace('نظراً لوجود أشخاص آخرين يستخدمون البوت في نفس الوقت، الوقت المقدر لاكتمال صورتك هو حوالي:', 'Active requests are currently processing. Estimated wait time: ~')
        l = l.replace('(يزداد الوقت بالتناسب مع عدد الطلبات المتزامنة).', '')
        l = l.replace('سيتم بدء التوليد وإرسال النتيجة إلى محادثتك فور الانتهاء تلقائياً.', 'Generation will begin and your image will be delivered here automatically.')
        l = l.replace('الوقت المتوقع للإنهاء: حوالي', 'Estimated time: ~')

        # 8. Status and Dialogs
        l = l.replace('هذا الحساب لا يملك Chat ID صالح للحفظ.', 'Invalid Telegram Chat ID format.')
        l = l.replace('تعذر حفظ الموافقة:', 'Failed to save approval:')
        l = l.replace('تمت الموافقة وتفعيل المستخدم:', 'Approved and activated user:')
        l = l.replace('هل تريد بالتأكيد الموافقة على جميع طلبات الانضمام المعلقة', 'Are you sure you want to approve all pending join requests')
        l = l.replace('طلب)؟\\n\\nسيتم تفعيل وصولهم جميعاً للبوت فوراً.', 'requests?\\n\\nAll of them will be granted instant access.')
        l = l.replace('تمت الموافقة وتفعيل جميع المستخدمين', 'Approved and activated all')
        l = l.replace('مستخدم) بنجاح.', 'users successfully.')
        l = l.replace('تمت الموافقة على', 'Approved')
        l = l.replace('مستخدم بنجاح وإشعارهم في التلجرام.', 'users successfully and notified them via Telegram.')
        l = l.replace('تم رفض طلب استخدام البوت.', 'Your request to use the bot has been rejected.')
        l = l.replace('السبب:', 'Reason:')

        # 9. Style regex
        l = re.sub(r'[\u0600-\u06ff]+', 'keyword', l)

        new_lines.append(l)
    else:
        new_lines.append(line)

with open(path, 'w', encoding='utf-8', newline='\r\n') as f:
    f.writelines(new_lines)

print("SUCCESS: sweep_all_arabic completed")

