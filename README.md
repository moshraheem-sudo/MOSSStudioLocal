# MOSS Studio Local

## English overview

**MOSS Studio Local** is a local Windows desktop app (PySide6) for browsing, downloading and running open GGUF/Safetensors image models through `stable-diffusion.cpp` (`sd-cli.exe`). Everything runs on your machine — there is no cloud generation service and prompts/images are never sent to a generation server.

![Models and engine](screenshots/models_engine_small.png)

![Create images](screenshots/create_images_small.png)

### Features

- Model catalog (41 entries: MOSS-Image-SFT, Qwen, Z-Image-Turbo, FLUX.2 Klein, FLUX.1 Schnell, SDXL families, translators, Wan 2.2 video components) with **resumable downloads** and **SHA-256 verification** wherever the source publishes a digest (size/presence checks otherwise — the UI says which). See `docs/MODEL-MANIFEST.md` / the release `MODEL-MANIFEST.json` for URLs, pinned sizes and integrity types.
- **Ready means ready:** a model is marked Ready only after file integrity passes *and* a matching successful engine run is recorded for that model/engine/hardware. File presence alone is never "Ready".
- Hardware probe (RAM/VRAM free space, NVIDIA GPU/driver/compute capability via `nvidia-smi`) with pre-generation warnings; `--help` capability probe of the selected `sd-cli.exe` before every run.
- CPU engine bundled; **CUDA 12** engine installable on compatible NVIDIA hardware (`install_cuda.bat`). Vulkan is **not** offered by the app in v1.0 (upstream publishes a Vulkan build, but there is no in-app Vulkan path yet) — see `docs/runtime-catalog.json`.
- Local import of a model file/folder, Hugging Face token stored via Windows DPAPI (never in URLs/logs), optional Telegram bot, downloader pause/resume/cancel.
- Honest compatibility labeling: download is never blocked by hardware estimates, but unsupported combinations (e.g. P-H3 W4A8 without a ComfyUI path) are labeled unsupported before generation.

### Downloads (v1.0.0, pre-release)

| Artifact | File |
| --- | --- |
| Windows installer (Inno Setup) | [MOSSStudioLocal-v1.0-Setup.exe](https://github.com/moshraheem-sudo/MOSSStudioLocal/releases/tag/v1.0.0) |
| Portable zip | [MOSSStudioLocal-v1.0-win-x64-Portable.zip](https://github.com/moshraheem-sudo/MOSSStudioLocal/releases/tag/v1.0.0) |
| Checksums | `SHA256SUMS.txt` in the same release |
| Install guide | `docs/INSTALL.md` and `INSTALL.md` in the release |
| Runtime sources (official upstream) | `runtimes-v1` release → `runtime-catalog.json` |
| Model sources & verification | `MODEL-MANIFEST.json` in the release |

v1.0.0 stays a **pre-release** until end-to-end image/video inference is validated on suitable hardware with real weights.

### Install & requirements

- Windows 10/11 x64. The Setup/Portable builds need no Python; from-source needs Python 3.12 + `install.bat`.
- **Data lives in `D:\MOSSStudioLocal\data`** (cache in `D:\MOSSStudioLocal\cache`) — the app requires a D: drive for its data root. Program/install location is separate and changeable.
- No model weights are bundled: download one model family in the app (Q4 first; Q8 uses more RAM/VRAM).
- CUDA: NVIDIA GPU + CUDA 12-capable driver only. Full hardware guidance and troubleshooting: `docs/INSTALL.md`.

### Licensing

App source is provided under its repository terms; third-party components (stable-diffusion.cpp, Qt/PySide6, onnxruntime, etc.) remain under their upstream licenses — see `THIRD_PARTY_NOTICES.md`. Model weights keep their own upstream licenses (see each model card / the manifest).

---

واجهة مكتبية محلية لنظام Windows لإدارة النماذج وتشغيل محرك `stable-diffusion.cpp` عبر `sd-cli.exe`. لا تستخدم الواجهة خدمة توليد سحابية. يتصل التطبيق بالمضيف الذي تختاره لتنزيل الملفات؛ ولا يرسل الـprompt أو الصور إلى خادم توليد.

## الوضع الحالي

يتضمن المشروع واجهة PySide6، التنزيل مع الاستئناف وSHA-256 للملفات التي يعلن مصدرها checksum موثوقًا، سجلًا محليًا، معاينة ومعرضًا، مراقبة عتاد تشمل الذاكرة الحرة للبطاقة، وفحصًا مسبقًا لخيار `--help` قبل كل توليد.

أُدرج في مجلد `engine` إصدار Windows CPU الرسمي من stable-diffusion.cpp (commit `290148d`) للتحقق من واجهة CLI. يُستخدم هذا الإصدار كمسار CPU. تسريع CUDA يتطلب تنزيل حزمة CUDA المناسبة من صفحة إصدارات المستودع الرسمي، إلى جانب توافق برنامج تشغيل GPU؛ لا يتضمن هذا المشروع مكتبات CUDA.

يُثبّت `install.bat` إصدار Windows CPU الرسمي بعد التحقق من SHA-256 المنشور في GitHub Releases. لا تستخدم CUDA إلا عند كشف بطاقة NVIDIA وتعريف يدعم CUDA 12؛ شغّل `install_cuda.bat` ثم اختر `engine\cuda\sd-cli.exe` من الواجهة. تتغير إصدارات upstream باستمرار؛ يفحص التطبيق خيارات CLI للإصدار المحدد قبل كل توليد.

يبقى PrunaAI P-H3-Image ظاهراً في قوائم النماذج والاختيار في التطبيق وTelegram، مع تنبيه التوافق قبل بدء التوليد. ملفات W4A8 مخصصة لـComfyUI، ومحرك `stable-diffusion.cpp` الحالي لا يحمّل تنسيقها. وفق بطاقة النموذج الرسمية، يبلغ احتياج نسخة W4A8 نحو 21 GB VRAM عند 8 MP. لذلك يعرض التطبيق VRAM المكتسبة والمتاحة وينبه الجهاز دون المتطلبات؛ أما GPU الأقوى فيحقق شرط الذاكرة فقط، ولا يضيف دعم ComfyUI للمحرك. يلزم ربط التطبيق بمسار ComfyUI لتوليد P-H3 فعلياً.

Qwen Image 2.1 Turbo هو خيار الثماني خطوات المدعوم في هذا التطبيق. تُفعّل الواجهة CPU offload تلقائيًا عند اختيار Turbo على GPU أقل من 16 GB لتقليل ضغط الذاكرة؛ وقد يخفض ذلك السرعة. لا يوجد وعد بزمن توليد ثابت: الزمن يتغير بحسب GPU والذاكرة المتاحة والدقة وحمل البرامج الأخرى. تعرض صفحة العتاد مقدار VRAM المستخدمة والمتاحة للمساعدة على تشخيص فشل تحميل النموذج.

أضيفت عائلات مستقلة مفتوحة المصدر ومدعومة من المحرك: Z-Image-Turbo (Q4_K، 8 خطوات)، FLUX.2 Klein 4B (Q4_0، 4 خطوات)، وFLUX.1 Schnell (Q4_0، 4 خطوات). تستخدم الملفات تنزيلات GGUF وملفات المكونات المرافقة المبينة في صفحة النماذج؛ التنزيل يستأنف ويتحقق من الحجم، ولا يُعرض SHA-256 موثوق عند عدم توفره من المصدر. تختلف التراخيص حسب العائلة: عائلات Z-Image-Turbo وFLUX.2 Klein 4B وFLUX.1 Schnell المشار إليها مرخصة Apache 2.0؛ راجع بطاقة المصدر قبل إعادة التوزيع أو الاستخدام التجاري.

يفصل مدير النماذج التنزيل عن توافق التشغيل: لا توقف قيود GPU أو VRAM أو RAM تنزيل ملف مصرح به. تبقى تقديرات العتاد تحذيرات لتشغيل محلي، وليست إثبات توافق. يمكن تنزيل P-H3 حتى على عتاد أقل، لكن تبقى حالته «غير مدعوم» لأن محرك `stable-diffusion.cpp` لا يحمّل تنسيقه.

يدعم المدير ملفات GGUF وSafetensors، وروابط HTTPS مباشرة، ومستودعات Hugging Face متعددة الملفات بإدخال مسارات الملفات المطلوبة وإصدار المستودع. للملفات المحمية، خزّن رمز Hugging Face للقراءة من زر الوصول؛ يُحمى الرمز بـWindows DPAPI ولا يُكتب في الرابط أو السجل أو إعدادات التطبيق، ويُرسل فقط إلى `huggingface.co`. اقبل شروط المستودع على Hugging Face وأكّد ذلك عند إضافة مستودع مقيّد. استيراد ملف محلي ينسخه إلى مجلد النماذج على D: دون حذف الأصل. التنزيل يدعم الإيقاف المؤقت والاستئناف والإلغاء مع حفظ الجزء، ويعرض التقدم ويفحص المساحة قبل الكتابة ويتحقق من SHA-256 أو الحجم المتوقع عند توفره.

تُعرض حالات التنزيل والتوافق والمحرك والتنفيذ كلٌ على حدة. وجود الملف لا يعني أنه جاهز؛ لا تظهر «Ready» إلا عند توفر سلامة الملف ودليل تنفيذ ناجح مطابق لإصدار النموذج والمحرك والعتاد. أُدرجت متغيرات Ideogram 4.6 Dev BF16 وFP8 وNF4 للتخطيط فقط؛ لم تُضف قائمة ملفاتها أو محركها، ولم تُنزّل أوزانها.

لم يُعتمد أي زمن توليد ثابت أو أداء على جميع البطاقات. لا يعتمد التطبيق LoRA ناجحة إلا إذا انتهى المحرك بنجاح وظهر في سجله تقرير `504/504`.

## التثبيت والتشغيل

1. لنسخة المصدر وعمليات البناء، ثبّت Python 3.12 على Windows. نسخة EXE لا تتطلب تثبيت Python.
2. شغّل `install.bat` لتثبيت المكتبات وتنزيل إصدار المحرك الرسمي CPU عند غيابه. اختياريًا، شغّل `install_cuda.bat` على جهاز NVIDIA متوافق.
3. شغّل `run.bat`.
4. من تبويب «النماذج والمحرك»، اختر مكان النماذج ومحرك `sd-cli.exe` المناسب. ثبّت Q4 أولًا؛ نسخة Q8 تستخدم ذاكرة أكبر.
5. نزّل الملفات المطلوبة ثم أنشئ الصور.

`build.bat` يبني حزم Windows x64 باستخدام Python 3.12 وInno Setup:

- المثبّت: `dist\Installer\MOSSStudioLocal-Setup.exe`.
- النسخة المحمولة: `dist\MOSSStudioLocal-Portable.zip`؛ فك الضغط ثم شغّل `MOSSStudioLocal-Patched\MOSSStudioLocal\MOSSStudioLocal.exe`.
- ملفات التطبيق غير المضغوطة: `dist\MOSSStudioLocal-Patched\MOSSStudioLocal`.

تتضمن الحزم ملفات المحرك الموجودة في `engine`، لكنها لا تتضمن أوزان النماذج. يلزم تنزيل أوزان متوافقة على كل جهاز. تُحفظ بيانات التطبيق والإعدادات والسجل والصور في `D:\MOSSStudioLocal\data`، وملفات cache في `D:\MOSSStudioLocal\cache`، ويُثبّت التطبيق في `D:\MOSSStudioLocal\App`. تُنسخ بيانات `%LOCALAPPDATA%\MOSSStudioLocal` القديمة إلى D: دون حذف المصدر عند أول تشغيل. النسخة المحمولة لا تعني أن التطبيق أو النماذج تعمل على كل جهاز: يلزم Windows x64، وقد يتطلب توليد الصور ذاكرة GPU/ذاكرة نظام وتعريفات مناسبة. اختبارات المشروع وفحص بدء التشغيل على جهاز واحد لا تثبت التوافق على حواسيب أخرى؛ يجب اختبار التنزيل والتوليد على الجهاز المستهدف وبالأوزان والعتاد المتوفرين.

## الملفات

- المحول الأساسي MOSS-Image-SFT: Q4_K_S أو Q8_0.
- Qwen3.5-9B Q4_K_M، وFLUX.2 VAE، و`tokenizer.json` الرسمي.
- نسختا LoRA GGUF. النسخة البديلة تبدأ بقوة 0.8 والأصلية 0.7.
- Z-Image-Turbo وFLUX.2 Klein 4B وFLUX.1 Schnell: ملفات GGUF ومكونات VAE/encoder اللازمة لكل عائلة.
- يضيف التطبيق `moss_xvstyle` وبنية LoRA الصحيحة إلى الـprompt، ويمرر `--lora-apply-mode at_runtime`.
- يوقف توليد المحرك عند الضغط على إيقاف. يدعم التنزيل Range resume بحسب استجابة الخادم.

## التوافق والاختبارات

يفحص التطبيق `sd-cli.exe --help` ويوقف التشغيل إذا لم تعلن النسخة المحددة عن أي خيار مطلوب. اختبارات الوحدات تتحقق من مفاتيح النماذج وتركيب وسائط CLI، لكنها لا تحمل الأوزان ولا تنفذ توليد صورة. دعم تشغيل MOSS في هذا الملف التنفيذي لم يُثبت باختبار تحميل أوزان؛ كما أن GPU غير متاح في حزمة CPU. تشغيل `sd-cli.exe --help` بنجاح أو إنشاء حزم التوزيع لا يثبت نجاح التوليد على جهاز آخر.

لتوليد محلي سريع، يلزم تنزيل الملفات الخاصة بعائلة واحدة فقط؛ تنزيل كل العائلات لا يجعلها متوافقة مع المحرك ولا يحسن سرعة التوليد. يدوّن سجل التطبيق مخرجات المحرك في `D:\MOSSStudioLocal\data\logs`، وسجل الصور في `history.jsonl`.

## الاستخدام المسؤول

هذا البرنامج مخصص للاستخدام القانوني. عند تفعيل LoRA، استخدم شخصيات خيالية بالغة بوضوح فقط. يحظر تصوير القاصرين أو الشخصيات الملتبسة العمر جنسيًا، والإكراه أو الاستغلال أو الصور الجنسية غير الرضائية لأشخاص حقيقيين. يتحمل المستخدم مسؤولية القوانين المحلية والخصوصية والموافقة.

## المصادر

- [stable-diffusion.cpp ودليل MOSS-Image](https://github.com/leejet/stable-diffusion.cpp/blob/master/docs/moss_image.md)
- [نموذج MOSS-Image-SFT GGUF وملفات SHA-256](https://huggingface.co/axiomofmind/Moss-Image-SFT-GGUF)
- [LoRA GGUF وتعليمات تطبيقها](https://huggingface.co/axiomofmind/Moss-image-nsfw-uncensored-lora-GGUF)
- [Z-Image-Turbo official card](https://huggingface.co/Tongyi-MAI/Z-Image-Turbo) و[دليل تشغيل Z-Image في stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp/blob/master/docs/z_image.md)
- [FLUX.2 Klein 4B official card والترخيص ومتطلبات VRAM](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B) و[دليل stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp/blob/master/docs/flux2.md)
- [FLUX.1 Schnell official card](https://huggingface.co/black-forest-labs/FLUX.1-schnell) و[دليل stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp/blob/master/docs/flux.md)
