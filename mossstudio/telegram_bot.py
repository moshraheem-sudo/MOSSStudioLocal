from __future__ import annotations

import queue
import json
import re
import shutil
import threading
import time
import zipfile
from pathlib import Path

import psutil
import requests
from PySide6.QtCore import QBuffer, QIODevice, QThread, Signal
from PySide6.QtGui import QImage

def _prepare_telegram_photo(path: Path) -> tuple[str, bytes, str]:
    try:
        qimg = QImage(str(path))
        if not qimg.isNull():
            buf = QBuffer()
            buf.open(QIODevice.OpenModeFlag.WriteOnly)
            if qimg.save(buf, "JPEG", 94):
                return ("image.jpg", bytes(buf.data()), "image/jpeg")
    except Exception:
        pass
    try:
        return ("image.png", path.read_bytes(), "image/png")
    except Exception:
        return ("image.png", b"", "image/png")

BOT_PROFILE_DESCRIPTION=(
    "بوت MOSS Studio لإنشاء الصور محلياً من وصف نصي، وتعديل الصور المرفقة، ورفع الدقة. "
    "اختر النموذج والجودة، ثم استلم الصورة واحفظها أو أعد توليدها. "
    "تُنفّذ الطلبات على كمبيوتر مسؤول البوت. الاستخدام للحسابات التي وافق عليها المسؤول فقط، مع حدود يومية. "
    "المطوّر: م. محمد شهيد الاعجيبي."
)
BOT_PROFILE_SHORT="إنشاء الصور وتعديلها ورفع دقتها محلياً. المطوّر: م. محمد شهيد الاعجيبي"
BOT_PROFILE_DESCRIPTION_EN=(
    "MOSS Studio bot for creating images from text, editing uploaded images, and upscaling. "
    "Choose a model and quality, receive and save results, or regenerate. Processing runs locally on the administrator's PC. "
    "Access requires administrator approval and daily usage limits apply. Developer: م. محمد شهيد الاعجيبي (Eng. Mohammed Shaheed Al-Ajeebi)."
)
BOT_PROFILE_SHORT_EN="Create, edit, and upscale images locally. Developer: م. محمد شهيد الاعجيبي"
BOT_INFO_TEXT=(
    "ℹ️ معلومات البوت\n\n"
    "ينشئ الصور من وصف نصي، ويعدّل الصور المرفقة، ويرفع دقتها. يمكنك اختيار النموذج والجودة، "
    "استلام النتائج، وإعادة التوليد أو تنزيل الصور. تتم معالجة الصور على كمبيوتر مسؤول البوت.\n\n"
    "الوصول للحسابات التي وافق عليها المسؤول فقط، وتُطبّق حدود الاستخدام اليومية. "
    "للتسجيل أرسل /start واتبع التعليمات.\n\n"
    "الأوامر: /generate لإنشاء صورة، /edit لتعديل صورة، /upscale لرفع الدقة، /model لاختيار النموذج، /quality لاختيار الجودة.\n\n"
    "المطوّر: م. محمد شهيد الاعجيبي"
)
BOT_INFO_TEXT_EN=(
    "ℹ️ About this bot\n\n"
    "Create images from text prompts, edit uploaded images, and upscale image resolution. Choose a model and quality, "
    "receive results, regenerate images, or download your files. Processing runs locally on the bot administrator's PC.\n\n"
    "Access is limited to accounts approved by the administrator. Daily usage limits apply. "
    "Send /start to request access and /language to change your language.\n\n"
    "Commands: /generate create an image, /edit edit an image, /upscale increase resolution, /model choose a model, /quality choose quality.\n\n"
    "Developer: م. محمد شهيد الاعجيبي (Eng. Mohammed Shaheed Al-Ajeebi)"
)


def _acquire_polling_lock(path: Path):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    handle=path.open("a+b")
    if path.stat().st_size==0: handle.write(b"0"); handle.flush()
    handle.seek(0)
    try:
        if __import__("os").name=="nt":
            import msvcrt
            msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        return handle
    except (OSError,ImportError):
        handle.close(); return None


def _release_polling_lock(handle):
    if not handle: return
    try:
        handle.seek(0)
        if __import__("os").name=="nt":
            import msvcrt
            msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(),fcntl.LOCK_UN)
    except (OSError,ImportError): pass
    try: handle.close()
    except OSError: pass


class TelegramBotWorker(QThread):
    """Long-polling Telegram bridge restricted to configured private chats."""
    status = Signal(str, bool)
    command = Signal(str, str, str, str)  # chat_id, command, text, downloaded image path

    def __init__(self, token: str, allowed_chat_ids, inbox: Path, lock_path: Path | None = None, user_languages=None, config_path: Path | None = None, admin_chat_id: str = ""):
        super().__init__()
        self.token = token.strip()
        self.admin_chat_id = str(admin_chat_id).strip()
        if isinstance(allowed_chat_ids,str): allowed_chat_ids=re.split(r"[,;\s]+",allowed_chat_ids.strip())
        self.allowed_chat_ids={str(item).strip() for item in allowed_chat_ids if str(item).strip()}
        self._allowed_lock=threading.RLock()
        self.config_path=Path(config_path) if config_path else None
        self._config_mtime_ns=0
        self.inbox = Path(inbox)
        self.lock_path=Path(lock_path) if lock_path else self.inbox.parent/"telegram_bot.lock"
        self._lock_handle=None
        self.stop_event = threading.Event()
        self.outgoing: queue.Queue[tuple] = queue.Queue()
        self.progress_messages={}
        self.result_context={}
        self.offset_file = self.inbox.parent / "telegram_update_offset.txt"
        self.chat_states={}
        self.user_languages={str(k):v for k,v in (user_languages or {}).items() if v in ("ar","en")}
        try:
            self.offset = int(self.offset_file.read_text(encoding="ascii").strip())
        except (OSError, ValueError):
            self.offset = 0
        self.base = f"https://api.telegram.org/bot{self.token}"
        self.session = requests.Session()
        try:
            from requests.adapters import HTTPAdapter
            from urllib3.util.retry import Retry
            retries = Retry(total=3, backoff_factor=0.3, status_forcelist=[500, 502, 503, 504], raise_on_status=False)
            adapter = HTTPAdapter(max_retries=retries, pool_connections=8, pool_maxsize=16)
            self.session.mount("https://", adapter)
            self.session.mount("http://", adapter)
        except Exception:
            pass

    def stop(self):
        self.stop_event.set()

    def set_allowed_chat_ids(self, chat_ids):
        if isinstance(chat_ids,str): chat_ids=re.split(r"[,;\s]+",chat_ids.strip())
        with self._allowed_lock:
            self.allowed_chat_ids={str(item).strip() for item in chat_ids if str(item).strip()}

    def is_allowed_chat(self,chat_id):
        with self._allowed_lock: return str(chat_id) in self.allowed_chat_ids

    def _record_access_request(self, chat_id: str, name: str):
        """Immediately persist the access request to settings.json so it is visible to all UI windows."""
        if not self.config_path: return
        try:
            stat=self.config_path.stat()
            config=json.loads(self.config_path.read_text(encoding="utf-8"))
            requests_map=config.setdefault("telegram_access_requests",{})
            existing=requests_map.get(str(chat_id),{})
            requests_map[str(chat_id)]={
                "name": str(name or existing.get("name") or "Telegram user")[:160],
                "requested_at": existing.get("requested_at") or time.strftime("%Y-%m-%d %H:%M")
            }
            tmp=self.config_path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(config,ensure_ascii=False,indent=2),encoding="utf-8")
            tmp.replace(self.config_path)
            self._config_mtime_ns=self.config_path.stat().st_mtime_ns
        except Exception:
            pass

    def refresh_authorizations(self):
        """Apply approvals made by another running MOSS Studio window."""
        if not self.config_path: return
        try:
            stat=self.config_path.stat()
            if stat.st_mtime_ns==self._config_mtime_ns: return
            config=json.loads(self.config_path.read_text(encoding="utf-8"))
            ids=config.get("telegram_chat_ids") or config.get("telegram_chat_id","")
            if isinstance(ids,str): ids=re.split(r"[,;\s]+",ids.strip())
            new_ids={str(value).strip() for value in ids if re.fullmatch(r"\d{5,20}",str(value).strip())}
            languages=config.get("telegram_user_languages",{})
            if not isinstance(languages,dict): languages={}
            admin_id = config.get("telegram_admin_chat_id", "")
            if admin_id: self.admin_chat_id = str(admin_id).strip()
            with self._allowed_lock:
                added=new_ids-self.allowed_chat_ids
                self.allowed_chat_ids=new_ids
                self.user_languages.update({str(k):v for k,v in languages.items() if v in ("ar","en")})
            self._config_mtime_ns=stat.st_mtime_ns
            for chat_id in added:
                language=self.user_languages.get(chat_id,"ar")
                self.send_text(chat_id,"تمت الموافقة على طلبك. أرسل /start للبدء." if language=="ar" else "Your access request was approved. Send /start to begin.")
                self.send_home_menu(chat_id)
        except (OSError,ValueError,TypeError):
            # Ignore a brief read during atomic config replacement; retry next poll.
            return

    def send_text(self, chat_id: str, text: str):
        self.outgoing.put(("message", str(chat_id), str(text)))

    def send_photo(self, chat_id: str, path: str, caption: str = ""):
        self.outgoing.put(("photo", str(chat_id), str(path), str(caption)))

    def send_result_photo(self, chat_id: str, path: str, caption: str = "", prompt: str = "", model: str = "", quality: str = ""):
        context_id=self._store_result_context(chat_id,{"path":str(path),"prompt":str(prompt),"model":str(model),"quality":str(quality)})
        self.outgoing.put(("result_photo",str(chat_id),str(path),str(caption),context_id))

    def send_prompt_tools(self, chat_id: str, prompt: str):
        context_id=self._store_result_context(chat_id,{"path":"","prompt":str(prompt),"model":"","quality":""})
        self.outgoing.put(("prompt_tools",str(chat_id),context_id))

    def _store_result_context(self, chat_id: str, context: dict) -> str:
        import secrets
        context_id=secrets.token_urlsafe(8).replace("-","").replace("_","")[:10]
        self.result_context[(str(chat_id),context_id)]=context
        # Keep callback data valid for recent messages without unbounded growth.
        entries=[key for key in self.result_context if key[0]==str(chat_id)]
        for key in entries[:-40]: self.result_context.pop(key,None)
        return context_id

    def send_model_menu(self, chat_id: str):
        self.outgoing.put(("model_menu", str(chat_id)))

    def send_quality_menu(self, chat_id: str):
        self.outgoing.put(("quality_menu", str(chat_id)))

    def send_home_menu(self, chat_id: str):
        is_admin = bool(self.admin_chat_id and str(chat_id).strip() == str(self.admin_chat_id).strip())
        self.outgoing.put(("home_menu", str(chat_id), is_admin))

    def send_raw_menu(self, chat_id: str, text: str, reply_markup_json: str):
        self.outgoing.put(("raw_menu", str(chat_id), str(text), str(reply_markup_json)))

    def send_language_menu(self,chat_id):
        markup={"inline_keyboard":[
            [{"text":"العربية","callback_data":"language:ar"}],
            [{"text":"English","callback_data":"language:en"}],
        ]}
        self.outgoing.put(("language_menu",str(chat_id),json.dumps(markup,ensure_ascii=False)))

    def localized(self,chat_id,arabic,english):
        return arabic if self.user_languages.get(str(chat_id),"ar")=="ar" else english

    def send_consent_menu(self, chat_id: str):
        self.outgoing.put(("consent_menu", str(chat_id)))

    def send_followup_menu(self, chat_id: str):
        self.outgoing.put(("followup_menu", str(chat_id)))

    def send_document(self, chat_id: str, path: str, caption: str = "", delete_after: bool = False):
        self.outgoing.put(("document", str(chat_id), str(path), str(caption), bool(delete_after)))

    def start_progress_message(self, chat_id: str, task_id: str, text: str):
        self.outgoing.put(("progress_start",str(chat_id),str(task_id),str(text)))

    def update_progress_message(self, chat_id: str, task_id: str, text: str):
        self.outgoing.put(("progress_update",str(chat_id),str(task_id),str(text)))

    def finish_progress_message(self, chat_id: str, task_id: str, text: str):
        self.outgoing.put(("progress_finish",str(chat_id),str(task_id),str(text)))

    def _api(self, method, **data):
        upload_key=next((key for key,value in data.items() if hasattr(value,"read") or isinstance(value, tuple)),None)
        upload=data.pop(upload_key) if upload_key else None
        sess = getattr(self, "session", requests)
        files = None
        if upload is not None:
            if isinstance(upload, tuple):
                files = {upload_key: upload}
            elif hasattr(upload, "read"):
                # Always pass clean ASCII filename and explicit mime type to prevent Windows non-ASCII path encoding errors
                default_name = "image.png" if "photo" in upload_key else ("archive.zip" if "doc" in upload_key else "file.dat")
                default_mime = "image/png" if "photo" in upload_key else "application/octet-stream"
                files = {upload_key: (default_name, upload, default_mime)}
            response = sess.post(f"{self.base}/{method}", data=data, files=files, timeout=(15, 120))
        else:
            response = sess.post(f"{self.base}/{method}", data=data, timeout=(10, 35))
        result = response.json()
        if not result.get("ok"):
            raise RuntimeError(str(result.get("description", f"Telegram {method} failed")).replace(self.token,"[redacted]"))
        return result.get("result")

    def _flush_outgoing(self):
        while True:
            try:
                item = self.outgoing.get_nowait()
            except queue.Empty:
                return
            try:
                if item[0] == "message":
                    self._api("sendMessage", chat_id=item[1], text=item[2])
                elif item[0] == "language_menu":
                    self._api("sendMessage",chat_id=item[1],text="اختر اللغة / Choose language:",reply_markup=item[2])
                elif item[0] == "model_menu":
                    markup={"inline_keyboard":[
                        [{"text":"⚡ Qwen-Image-2.1-Turbo (8 Steps)","callback_data":"model:qwen_turbo"}],
                        [{"text":"⚡ Z-Image-Turbo (8 Steps)","callback_data":"model:z_image"}],
                        [{"text":"✨ FLUX.2 Klein 4B (4 Steps)","callback_data":"model:flux2_klein"}],
                        [{"text":"⚡ FLUX.1 Schnell (4 Steps)","callback_data":"model:flux1_schnell"}],
                        [{"text":"⚡ PrunaAI P-H3-Image (ComfyUI · 8 Steps)","callback_data":"model:p_h3_image"}],
                        [{"text":"MOSS Image Base","callback_data":"model:moss"}],
                        [{"text":"LUSTIFY SDXL","callback_data":"model:lustify_sdxl"}],
                        [{"text":"RealCore Pony","callback_data":"model:realcore_pony"}],
                        [{"text":"Pony Diffusion V6 XL","callback_data":"model:pony_v6"}],
                        [{"text":"Qwen Image Edit 2509","callback_data":"model:qwen_edit"}],
                    ]}
                    self._api("sendMessage",chat_id=item[1],text="Choose the model for your next image request:",reply_markup=json.dumps(markup))
                elif item[0] == "quality_menu":
                    markup={"inline_keyboard":[
                        [{"text":"Quick · 768 px · 20 steps","callback_data":"quality:quick"}],
                        [{"text":"Standard · 1024 px · 30 steps","callback_data":"quality:standard"}],
                        [{"text":"High · 1024 px · 40 steps","callback_data":"quality:high"}],
                        [{"text":"Ultra · 1024 px · 50 steps","callback_data":"quality:ultra"}],
                        [{"text":"Very Low · 512 px · 12 steps","callback_data":"quality:very_low"}],
                    ]}
                    self._api("sendMessage",chat_id=item[1],text="Choose image quality for your next request:",reply_markup=json.dumps(markup))
                elif item[0] == "consent_menu":
                    markup={"inline_keyboard":[[{"text":"أوافق وأتابع / Confirm","callback_data":"consent:accept"}]]}
                    self._api("sendMessage",chat_id=item[1],text="للسماح بإنشاء الصور عن بُعد، أكّد الاستخدام القانوني والشخصيات الخيالية البالغة فقط، وعدم الإكراه أو الاستغلال أو انتهاك خصوصية أشخاص حقيقيين.\n\nConfirm lawful use, fictional adults only, and respect for privacy.",reply_markup=json.dumps(markup))
                elif item[0] == "home_menu":
                    chat_id = item[1]
                    is_admin = bool(item[2]) if len(item) > 2 else False
                    buttons = [
                        [{"text":"🖼 إنشاء صورة"},{"text":"🎨 اختيار الموديل"}],
                        [{"text":"✏️ تعديل صورة"},{"text":"✨ رفع الدقة"}],
                        [{"text":"⚙️ جودة الصورة"},{"text":"🗂 صوري"}],
                        [{"text":"✅ تأكيد الاستخدام"}],
                        [{"text":"ℹ️ معلومات البوت"},{"text":"🌐 اللغة / Language"}],
                    ]
                    if is_admin:
                        buttons.insert(3, [{"text":"👥 طلبات الانضمام المعلقة (Admin)"},{"text":"✅ موافقة على جميع الطلبات (Admin)"}])
                        buttons.insert(4, [{"text":"📋 عرض كافة أعضاء البوت (Admin)"},{"text":"📦 تحميل صور المستخدمين (Admin)"}])
                    markup={"keyboard":buttons,"resize_keyboard":True,"is_persistent":True}
                    self._api("sendMessage",chat_id=chat_id,text="استخدم الأزرار التالية خطوة بخطوة.\nUse the buttons below to get started.",reply_markup=json.dumps(markup))
                elif item[0] == "followup_menu":
                    markup={"inline_keyboard":[
                        [{"text":"🖼 إنشاء صورة أخرى / Create another","callback_data":"create_another"}],
                    ]}
                    self._api("sendMessage",chat_id=item[1],text="Would you like another image?",reply_markup=json.dumps(markup))
                elif item[0] == "raw_menu":
                    self._api("sendMessage",chat_id=item[1],text=item[2],reply_markup=item[3])
                elif item[0] == "prompt_tools":
                    markup={"inline_keyboard":[[{"text":"📋 Copy prompt","callback_data":f"prompt:{item[2]}"}]]}
                    self._api("sendMessage",chat_id=item[1],text="Prompt received. Use the button to copy it again:",reply_markup=json.dumps(markup))
                elif item[0] == "result_photo":
                    path=Path(item[2])
                    if not path.is_file():
                        self._api("sendMessage",chat_id=item[1],text="The generated image is no longer available.")
                        continue
                    context_id=item[4]
                    markup={"inline_keyboard":[
                        [{"text":"🔄 Regenerate","callback_data":f"result:regen:{context_id}"},{"text":"✏️ Edit","callback_data":f"result:edit:{context_id}"}],
                        [{"text":"✨ Upscale","callback_data":f"result:upscale:{context_id}"},{"text":"📋 Copy prompt","callback_data":f"prompt:{context_id}"}],
                        [{"text":"📋 Copy / download image","callback_data":f"result:file:{context_id}"}],
                        [{"text":"🗑 Remove from this chat","callback_data":f"result:hide:{context_id}"}],
                    ]}
                    photo_sent = False
                    send_err = None
                    file_tuple = _prepare_telegram_photo(path)
                    for attempt in range(3):
                        try:
                            self._api("sendPhoto", chat_id=item[1], photo=file_tuple, caption=item[3][:1000], reply_markup=json.dumps(markup))
                            photo_sent = True
                            break
                        except Exception as exc:
                            photo_sent = False
                            send_err = str(exc)
                            time.sleep(1.0)
                    if not photo_sent:
                        for attempt in range(2):
                            try:
                                with path.open("rb") as image_file:
                                    self._api("sendDocument", chat_id=item[1], document=("image.png", image_file, "image/png"), caption=item[3][:1000], reply_markup=json.dumps(markup))
                                photo_sent = True
                                break
                            except Exception as doc_exc:
                                send_err = str(doc_exc)
                                time.sleep(1.0)
                    if not photo_sent:
                        try:
                            self._api("sendMessage", chat_id=item[1], text=f"⚠️ Failed to deliver photo to chat: {str(send_err).replace(self.token, '[redacted]')}")
                        except Exception:
                            pass
                elif item[0] == "document":
                    path=Path(item[2])
                    if not path.is_file():
                        self._api("sendMessage",chat_id=item[1],text="The archive is no longer available.")
                        continue
                    archive_name = "archive.zip" if path.suffix.lower() == ".zip" else "document.dat"
                    with path.open("rb") as archive:
                        self._api("sendDocument",chat_id=item[1],document=(archive_name, archive, "application/zip"),caption=item[3][:1000])
                    if item[4]: path.unlink(missing_ok=True)
                elif item[0] == "progress_start":
                    result=self._api("sendMessage",chat_id=item[1],text=item[3])
                    if result and result.get("message_id") is not None:
                        self.progress_messages[(item[1],item[2])]=result["message_id"]
                elif item[0] in ("progress_update","progress_finish"):
                    message_id=self.progress_messages.get((item[1],item[2]))
                    if message_id is not None:
                        try: self._api("editMessageText",chat_id=item[1],message_id=message_id,text=item[3])
                        except RuntimeError as exc:
                            if "message is not modified" not in str(exc).lower(): raise
                    if item[0]=="progress_finish": self.progress_messages.pop((item[1],item[2]),None)
                else:
                    path = Path(item[2])
                    if not path.is_file():
                        self._api("sendMessage", chat_id=item[1], text="The requested image file is no longer available.")
                        continue
                    photo_sent = False
                    with path.open("rb") as image:
                        try:
                            self._api("sendPhoto", chat_id=item[1], photo=("image.png", image, "image/png"), caption=item[3][:1000])
                            photo_sent = True
                        except Exception:
                            photo_sent = False
                    if not photo_sent:
                        try:
                            with path.open("rb") as image_file:
                                self._api("sendDocument", chat_id=item[1], document=("image.png", image_file, "image/png"), caption=item[3][:1000])
                        except Exception: pass
            except Exception as exc:
                self.status.emit(f"Telegram send failed: {str(exc).replace(self.token,'[redacted]')}", False)

    def _download_photo(self, message, chat_id):
        photos = message.get("photo") or []
        if not photos:
            return ""
        photo = max(photos, key=lambda item: int(item.get("file_size", 0)))
        if int(photo.get("file_size", 0)) > 20 * 1024 * 1024:
            raise ValueError("Telegram images must be 20 MB or smaller.")
        info = self._api("getFile", file_id=photo["file_id"])
        file_path = str(info.get("file_path", ""))
        if not file_path or ".." in Path(file_path).parts:
            raise ValueError("Telegram returned an invalid image path.")
        sess = getattr(self, "session", requests)
        response = sess.get(f"https://api.telegram.org/file/bot{self.token}/{file_path}", timeout=(10, 90), stream=True)
        response.raise_for_status()
        chat_id=str(chat_id).strip()
        if not re.fullmatch(r"-?\d+",chat_id):
            raise ValueError("Telegram returned an invalid private Chat ID for image storage.")
        chat_inbox=self.inbox/chat_id
        chat_inbox.mkdir(parents=True, exist_ok=True)
        suffix = Path(file_path).suffix.lower()
        if suffix not in (".jpg", ".jpeg", ".png", ".webp"):
            suffix = ".jpg"
        target = chat_inbox / f"telegram_{time.time_ns()}_{threading.get_ident()}{suffix}"
        total = 0
        with target.open("wb") as output:
            for chunk in response.iter_content(1024 * 256):
                if self.stop_event.is_set():
                    target.unlink(missing_ok=True)
                    return ""
                total += len(chunk)
                if total > 20 * 1024 * 1024:
                    target.unlink(missing_ok=True)
                    raise ValueError("Telegram images must be 20 MB or smaller.")
                output.write(chunk)
        return str(target)

    def _dispatch(self, update):
        message = update.get("message") or update.get("channel_post")
        if not message:
            callback = update.get("callback_query")
            if callback:
                callback_message = callback.get("message", {})
                chat = callback_message.get("chat", {})
                chat_id = str(chat.get("id", ""))
                data = str(callback.get("data", ""))
                if chat.get("type")=="private" and data.startswith("language:"):
                    lang=data.split(":",1)[1]
                    if lang in ("ar","en"):
                        self.user_languages[chat_id]=lang
                        self.command.emit(chat_id,"language",lang,"")
                        if self.is_allowed_chat(chat_id):
                            self.send_text(chat_id,self.localized(chat_id,"تم حفظ العربية لغةً مفضلة لك. يمكنك تغييرها لاحقاً بإرسال /language.","English is now your preferred language. You can change it anytime with /language."))
                            self.send_home_menu(chat_id)
                            self.send_text(chat_id,self.localized(chat_id,"أرسل /info لمعرفة الخدمات وطريقة الاستخدام.","Send /info to see features and instructions."))
                        else:
                            self.send_text(chat_id,self.localized(chat_id,"تم حفظ اللغة المفضلة بنجاح. طلب انضمامك قيد المراجعة لدى مسؤول التطبيق، وستصلك رسالة فور تفعيل حسابك.","Language preference saved. Your access request is currently pending administrator review; you will receive a message once approved."))
                    if callback.get("id"):
                        try: self._api("answerCallbackQuery",callback_query_id=callback["id"])
                        except Exception: pass
                    return
                if chat.get("type") == "private" and self.is_allowed_chat(chat_id):
                    if data.startswith("prompt:"):
                        context=self.result_context.get((chat_id,data.split(":",1)[1]))
                        if context and context.get("prompt"):
                            self.send_text(chat_id,"Prompt:\n"+context["prompt"])
                        else: self.send_text(chat_id,"That prompt is no longer available.")
                    elif data.startswith("result:"):
                        _,action,context_id=(data.split(":",2)+[""])[:3]
                        context=self.result_context.get((chat_id,context_id))
                        if not context: self.send_text(chat_id,"That image action is no longer available.")
                        elif action=="file": self.send_document(chat_id,context["path"],"Original image file")
                        elif action=="hide":
                            message_id=callback_message.get("message_id")
                            if message_id is not None:
                                try: self._api("deleteMessage",chat_id=chat_id,message_id=message_id)
                                except Exception as exc: self.send_text(chat_id,f"Could not remove the image message: {exc}")
                        elif action=="upscale": self.command.emit(chat_id,"upscale","",context["path"])
                        elif action=="regen": self.command.emit(chat_id,"result_regenerate",context_id,"")
                        elif action=="edit":
                            state=self.chat_states.setdefault(chat_id,{"awaiting_prompt":False,"awaiting_edit_photo":False,"awaiting_edit_prompt":False,"awaiting_upscale":False,"pending_edit_image":""})
                            state.update(awaiting_edit_prompt=True,awaiting_prompt=False,awaiting_edit_photo=False,awaiting_upscale=False,pending_edit_image=context["path"])
                            self.send_text(chat_id,"Send the edit instructions for this image in your next message.")
                    elif data.startswith("model:"):
                        self.command.emit(chat_id, "model", data[6:], "")
                    elif data.startswith("quality:"):
                        self.command.emit(chat_id,"quality",data[8:],"")
                    elif data=="consent:accept":
                        self.command.emit(chat_id,"consent","confirm","")
                    elif data=="download_all":
                        self.command.emit(chat_id,"download_all","","")
                    elif data.startswith("admin_dl:"):
                        target_id = data.split(":", 1)[1]
                        self.command.emit(chat_id, "admin_download_target", target_id, "")
                    elif data.startswith("admin_approve:"):
                        target_id = data.split(":", 1)[1]
                        self.command.emit(chat_id, "admin_approve", target_id, "")
                    elif data.startswith("admin_reject:"):
                        target_id = data.split(":", 1)[1]
                        self.command.emit(chat_id, "admin_reject", target_id, "")
                    elif data=="create_another":
                        state=self.chat_states.setdefault(chat_id,{"awaiting_prompt":False,"awaiting_edit_photo":False,"awaiting_edit_prompt":False,"awaiting_upscale":False,"pending_edit_image":""})
                        state.update(awaiting_prompt=True,awaiting_edit_photo=False,awaiting_edit_prompt=False,awaiting_upscale=False,pending_edit_image="")
                        self.send_text(chat_id,"أرسل وصف الصورة التالية الآن.\nSend the next image prompt now.")
                if callback.get("id"):
                    try: self._api("answerCallbackQuery", callback_query_id=callback["id"])
                    except Exception: pass
            return
        chat = message.get("chat", {})
        chat_id = str(chat.get("id", ""))
        if chat.get("type") != "private":
            return
        text = str(message.get("text") or message.get("caption") or "").strip()
        if not self.is_allowed_chat(chat_id):
            if re.fullmatch(r"/info(?:@[a-z0-9_]+)?",text,re.IGNORECASE):
                self.send_text(chat_id,BOT_INFO_TEXT if self.user_languages.get(chat_id,"ar")=="ar" else BOT_INFO_TEXT_EN); return
            if re.fullmatch(r"/(?:start|help)(?:@[a-z0-9_]+)?",text,re.IGNORECASE):
                identity=" ".join(x for x in (str(chat.get("first_name") or "").strip(),str(chat.get("last_name") or "").strip()) if x)
                username=str(chat.get("username") or "").strip()
                display=(f"{identity} (@{username})" if identity and username else (f"@{username}" if username else identity))[:160]
                self._record_access_request(chat_id,display or "Telegram user")
                self.command.emit(chat_id,"access_request",display or "Telegram user","")
                self.send_language_menu(chat_id)
                self.send_text(chat_id,self.localized(chat_id,"تم إرسال طلب انضمامك إلى مسؤول التطبيق للمراجعة. اختر لغتك من الزر أعلاه، وستصلك رسالة عند الموافقة. لا ترسل أي كلمة مرور أو رمز بوت.","Your access request was sent to the app administrator for review. Choose your language above; you will receive a message when approved. Never send passwords or bot tokens."))
            elif re.fullmatch(r"\d{5,20}",text):
                if text == chat_id:
                    identity=" ".join(x for x in (str(chat.get("first_name") or "").strip(),str(chat.get("last_name") or "").strip()) if x)
                    username=str(chat.get("username") or "").strip()
                    display=(f"{identity} (@{username})" if identity and username else (f"@{username}" if username else identity))[:160]
                    self._record_access_request(chat_id,display or "Telegram user")
                    self.command.emit(chat_id,"access_request",display or "Telegram user","")
                    self.send_text(chat_id,self.localized(chat_id,"تم إرسال طلبك إلى مسؤول التطبيق. ستصلك رسالة هنا بعد الموافقة أو الرفض.","Your request was sent to the administrator. You will receive a message here after it is approved or rejected."))
                else:
                    self.send_text(chat_id,"الرقم المرسل لا يطابق Chat ID الخاص بحسابك. افتح @userinfobot وانسخ رقم Chat ID الظاهر لك ثم أرسله هنا.")
            else:
                self.send_text(chat_id,"للبدء أو إعادة معرفة طريقة طلب الوصول، أرسل /start. أرسل رقم Chat ID فقط بعد نسخه من @userinfobot.")
            return
        state=self.chat_states.setdefault(chat_id,{"awaiting_prompt":False,"awaiting_edit_photo":False,"awaiting_edit_prompt":False,"awaiting_upscale":False,"pending_edit_image":""})
        if re.search(r"\b\d{6,}:[A-Za-z0-9_-]{20,}\b",text):
            self.send_text(chat_id,"لا ترسل رمز البوت داخل المحادثة. أدخله في التطبيق فقط، وإذا أرسلته هنا فأبطله وأنشئ رمزًا جديدًا من BotFather.\nDo not send the bot token in chat; revoke it in BotFather if exposed.")
            return
        image_path = ""
        if message.get("photo"):
            try:
                image_path = self._download_photo(message,chat_id)
            except Exception as exc:
                self.send_text(chat_id, f"Could not receive image: {exc}")
                return
        buttons={"🖼 إنشاء صورة":"create","🎨 اختيار الموديل":"model","✏️ تعديل صورة":"edit","✨ رفع الدقة":"upscale","⚙️ جودة الصورة":"quality","🗂 صوري":"gallery","👥 طلبات الانضمام المعلقة (Admin)":"admin_pending","✅ موافقة على جميع الطلبات (Admin)":"admin_approve_all","📋 عرض كافة أعضاء البوت (Admin)":"admin_list_users","📦 تحميل صور المستخدمين (Admin)":"admin_downloads","✅ تأكيد الاستخدام":"consent","ℹ️ معلومات البوت":"info","🌐 اللغة / Language":"language"}
        if text in buttons:
            action=buttons[text]
            if action=="create":
                state.update(awaiting_prompt=True,awaiting_edit_photo=False,awaiting_edit_prompt=False,awaiting_upscale=False,pending_edit_image="")
                self.send_text(chat_id,"اكتب الآن وصف الصورة في رسالة واحدة.\nNow send the image description in one message."); return
            if action=="edit":
                state.update(awaiting_edit_photo=True,awaiting_edit_prompt=False,awaiting_prompt=False,awaiting_upscale=False,pending_edit_image="")
                self.send_text(chat_id,"أرسل الصورة مع تعليمات التعديل في تعليق الصورة.\nSend the image with edit instructions as its caption."); return
            if action=="upscale":
                state.update(awaiting_upscale=True,awaiting_prompt=False,awaiting_edit_photo=False,awaiting_edit_prompt=False,pending_edit_image="")
                self.send_text(chat_id,"أرسل الصورة التي تريد رفع دقتها.\nSend the image you want to upscale."); return
            if action=="model": self.command.emit(chat_id,"model","",""); return
            if action=="quality": self.command.emit(chat_id,"quality","",""); return
            if action=="gallery": self.command.emit(chat_id,"gallery","",""); return
            if action=="admin_pending": self.command.emit(chat_id,"admin_pending","",""); return
            if action=="admin_downloads": self.command.emit(chat_id,"admin_downloads","",""); return
            if action=="info": self.send_text(chat_id,BOT_INFO_TEXT if self.user_languages.get(chat_id,"ar")=="ar" else BOT_INFO_TEXT_EN); return
            if action=="language": self.send_language_menu(chat_id); return
            self.send_consent_menu(chat_id); return
        if text.startswith("/"):
            command, _, argument = text.partition(" ")
            command = command.split("@", 1)[0].lower()
            if command in ("/start", "/help"):
                state.update(awaiting_prompt=False,awaiting_edit_photo=False,awaiting_edit_prompt=False,awaiting_upscale=False,pending_edit_image="")
                if chat_id not in self.user_languages:
                    self.send_language_menu(chat_id)
                    self.send_text(chat_id,"اختر لغتك / Choose your language")
                else:
                    self.send_home_menu(chat_id)
                    self.send_text(chat_id,self.localized(chat_id,"1) أكّد الاستخدام مرة واحدة. 2) أنشئ صورة أو عدّل صورة مرفقة. 3) اختر النموذج والجودة. أرسل /info للمعلومات أو /language لتغيير اللغة.","1) Confirm usage once. 2) Create an image or edit an uploaded image. 3) Choose a model and quality. Send /info for details or /language to change language."))
            elif command=="/info": self.send_text(chat_id,BOT_INFO_TEXT if self.user_languages.get(chat_id,"ar")=="ar" else BOT_INFO_TEXT_EN)
            elif command=="/language": self.send_language_menu(chat_id); self.send_text(chat_id,"اختر لغتك / Choose your language")
            elif command=="/consent":
                if argument.strip().lower() in ("confirm","yes"):
                    self.command.emit(chat_id,"consent","confirm","")
                else: self.send_consent_menu(chat_id)
            elif command=="/generate":
                if argument.strip():
                    self.send_prompt_tools(chat_id,argument.strip()); self.command.emit(chat_id,"generate",argument.strip(),image_path)
                else:
                    state.update(awaiting_prompt=True,awaiting_edit_photo=False,awaiting_edit_prompt=False,awaiting_upscale=False,pending_edit_image="")
                    self.send_text(chat_id,"أرسل وصف الصورة في الرسالة التالية.\nSend the prompt in your next message.")
            elif command=="/edit":
                if image_path and argument.strip():
                    self.send_prompt_tools(chat_id,argument.strip()); self.command.emit(chat_id,"edit",argument.strip(),image_path)
                elif image_path:
                    state["pending_edit_image"]=image_path; state["awaiting_edit_prompt"]=True
                    self.send_text(chat_id,"أرسل تعليمات التعديل الآن برسالة نصية.");
                else:
                    state.update(awaiting_edit_photo=True,awaiting_prompt=False,awaiting_edit_prompt=False,awaiting_upscale=False,pending_edit_image="")
                    self.send_text(chat_id,"أرسل الصورة مع تعليمات التعديل في تعليق الصورة.")
            elif command=="/upscale":
                if image_path: self.command.emit(chat_id,"upscale","",image_path)
                else:
                    state.update(awaiting_upscale=True,awaiting_prompt=False,awaiting_edit_photo=False,awaiting_edit_prompt=False,pending_edit_image="")
                    self.send_text(chat_id,"أرسل الصورة التي تريد رفع دقتها.")
            elif command=="/model": self.command.emit(chat_id,"model",argument.strip(),"")
            elif command=="/quality": self.command.emit(chat_id,"quality",argument.strip(),"")
            elif command=="/gallery": self.command.emit(chat_id,"gallery","","")
            elif command in ("/pending", "/requests"): self.command.emit(chat_id,"admin_pending","","")
            elif command in ("/approve_all", "/accept_all"): self.command.emit(chat_id,"admin_approve_all","","")
            elif command in ("/users", "/members"): self.command.emit(chat_id,"admin_list_users","","")
            elif command=="/download_all": self.command.emit(chat_id,"download_all","","")
            else:
                self.command.emit(chat_id, command[1:], argument.strip(), image_path)
            return
        if image_path and state["awaiting_upscale"]:
            state["awaiting_upscale"]=False; self.command.emit(chat_id,"upscale","",image_path); return
        if image_path and state["awaiting_edit_photo"]:
            state["awaiting_edit_photo"]=False
            if text:
                self.send_prompt_tools(chat_id,text)
                self.command.emit(chat_id,"edit",text,image_path)
            else:
                state["pending_edit_image"]=image_path; state["awaiting_edit_prompt"]=True
                self.send_text(chat_id,"وصلت الصورة. أرسل الآن تعليمات التعديل برسالة نصية.")
            return
        if text and state["awaiting_edit_prompt"] and state["pending_edit_image"]:
            source=state["pending_edit_image"]; state["pending_edit_image"]=""; state["awaiting_edit_prompt"]=False
            self.send_prompt_tools(chat_id,text)
            self.command.emit(chat_id,"edit",text,source); return
        if text and state["awaiting_prompt"]:
            state["awaiting_prompt"]=False; self.send_prompt_tools(chat_id,text); self.command.emit(chat_id,"generate",text,image_path); return
        if not text:
            self.send_home_menu(chat_id); return
        self.send_prompt_tools(chat_id,text); self.command.emit(chat_id, "generate", text, image_path)

    def run(self):
        self._lock_handle=_acquire_polling_lock(self.lock_path)
        if not self._lock_handle:
            self.status.emit("Another MOSS Studio window already owns Telegram polling. Stop the other bot instance first.",False)
            self.status.emit("Telegram bot stopped",False)
            return
        try:
            me = self._api("getMe")
            profile_updates=(
                ("setMyDescription",{"description":BOT_PROFILE_DESCRIPTION,"language_code":"ar"}),
                ("setMyShortDescription",{"short_description":BOT_PROFILE_SHORT,"language_code":"ar"}),
                ("setMyDescription",{"description":BOT_PROFILE_DESCRIPTION_EN,"language_code":"en"}),
                ("setMyShortDescription",{"short_description":BOT_PROFILE_SHORT_EN,"language_code":"en"}),
            )
            profile_errors=[]
            for method,parameters in profile_updates:
                try: self._api(method,**parameters)
                except Exception as exc: profile_errors.append(f"{method}/{parameters.get('language_code')}: {str(exc).replace(self.token,'[redacted]')}")
            self._api("setMyCommands", commands=json.dumps([
                {"command": "generate", "description": "إنشاء صورة: ثم أرسل الوصف"},
                {"command": "edit", "description": "تعديل صورة مرفقة"},
                {"command": "upscale", "description": "رفع دقة صورة مرفقة"},
                {"command": "info", "description": "Info / معلومات البوت"},
                {"command": "gallery", "description": "عرض أحدث الصور"},
                {"command": "model", "description": "اختيار الموديل بالأزرار"},
                {"command": "quality", "description": "اختيار جودة الصورة"},
                {"command": "consent", "description": "تأكيد الاستخدام"},
                {"command": "help", "description": "Help / شرح استخدام البوت"},
                {"command": "language", "description": "Language / تغيير اللغة"},
            ]))
            profile_note=(" · profile info update failed: "+"; ".join(profile_errors)) if profile_errors else " · profile info updated"
            bot_username = me.get('username', 'bot')
            self.status.emit(f"Connected as @{bot_username} · private Chat ID only{profile_note}", True)
            had_network_error = False
            while not self.stop_event.is_set():
                self.refresh_authorizations()
                self._flush_outgoing()
                try:
                    updates = self._api("getUpdates", offset=self.offset, timeout=2, allowed_updates='["message","callback_query"]')
                    if had_network_error:
                        self.status.emit(f"Connected as @{bot_username} · private Chat ID only", True)
                        had_network_error = False
                    for update in updates or []:
                        self.offset = max(self.offset, int(update.get("update_id", 0)) + 1)
                        self.offset_file.write_text(str(self.offset), encoding="ascii")
                        self._dispatch(update)
                except requests.RequestException:
                    had_network_error = True
                    self.status.emit("⚠️ جاري الاتصال بسيرفرات تلغرام تلقائياً (تأخر استجابة الشبكة)... / Reconnecting to Telegram...", False)
                    self.stop_event.wait(3)
                except Exception as exc:
                    error=str(exc).replace(self.token,"[redacted]")
                    if "conflict" in error.lower() or "other getupdates" in error.lower():
                        self.status.emit("Telegram polling conflict: another MOSS Studio copy or computer is using this bot token. Stop the other bot session and keep only one poller for this token.",False)
                        self.stop_event.set(); break
                    self.status.emit(f"Telegram bot error: {error}", False)
                    self.stop_event.wait(5)
            self._flush_outgoing()
        except Exception as exc:
            self.status.emit(f"Could not connect Telegram bot: {str(exc).replace(self.token,'[redacted]')}", False)
        finally:
            _release_polling_lock(self._lock_handle); self._lock_handle=None
            self.status.emit("Telegram bot stopped", False)


class TelegramSafetyWatchdog(QThread):
    """Stops Telegram intake when the host or app event loop becomes unhealthy."""
    triggered = Signal(str)

    def __init__(self, bot_worker, output_dir: Path, heartbeat_getter, memory_limit=95, free_space_limit_gb=3, admin_chat_id=""):
        super().__init__()
        self.bot_worker=bot_worker
        self.output_dir=Path(output_dir)
        self.heartbeat_getter=heartbeat_getter
        self.memory_limit=max(90,min(99,int(memory_limit)))
        self.free_space_limit_gb=max(1,min(100,int(free_space_limit_gb)))
        self.admin_chat_id=str(admin_chat_id).strip()
        self.stop_event=threading.Event()

    def stop(self):
        self.stop_event.set()

    def run(self):
        high_memory_samples=0
        while not self.stop_event.wait(5):
            if not self.bot_worker.isRunning(): return
            reason=""
            try:
                if time.monotonic()-float(self.heartbeat_getter())>180:
                    reason="The MOSS Studio interface stopped responding for over 3 minutes. Telegram was paused automatically to protect the host PC."
                else:
                    memory_percent=psutil.virtual_memory().percent
                    high_memory_samples=high_memory_samples+1 if memory_percent>=self.memory_limit else 0
                    if high_memory_samples>=12:
                        reason=f"System memory stayed above {self.memory_limit}% for 60 seconds. Telegram was paused automatically to protect the host PC."
                    else:
                        free_bytes=shutil.disk_usage(self.output_dir).free
                        free_gb=free_bytes/(1024**3)
                        if free_gb<self.free_space_limit_gb:
                            reason=f"The image drive has less than {self.free_space_limit_gb} GB free. Telegram was paused automatically to protect the host PC."
            except (OSError,ValueError,TypeError):
                # A transient read error should not disable the bot.
                continue
            if reason:
                if self.admin_chat_id:
                    self.bot_worker.send_text(self.admin_chat_id,reason)
                self.bot_worker.status.emit(reason,False)
                self.bot_worker.stop()
                self.triggered.emit(reason)
                return


class TelegramChatIdProbe(QThread):
    completed = Signal(bool, object, str)

    def __init__(self, token: str, lock_path: Path):
        super().__init__(); self.token=token.strip(); self.lock_path=Path(lock_path)

    def run(self):
        lock=_acquire_polling_lock(self.lock_path)
        if not lock:
            self.completed.emit(False,[],"Stop the Telegram bot in every MOSS Studio window before looking up Chat IDs.")
            return
        try:
            response=requests.get(f"https://api.telegram.org/bot{self.token}/getUpdates",params={"timeout":0,"allowed_updates":"[\"message\"]"},timeout=15)
            result=response.json()
            if not result.get("ok"):
                raise RuntimeError(str(result.get("description","Telegram lookup failed")).replace(self.token,"[redacted]"))
            chats={}
            for update in result.get("result",[]):
                message=update.get("message",{})
                chat=message.get("chat",{})
                if chat.get("type")=="private" and chat.get("id") is not None:
                    label=f"{chat.get('id')} · @{chat.get('username','no username')}"
                    chats[str(chat["id"])]=label
            self.completed.emit(True,sorted(chats.items(),key=lambda item:item[1]),"")
        except Exception as exc:
            self.completed.emit(False,[],f"Could not read Telegram updates: {str(exc).replace(self.token,'[redacted]')}. Send /start to your bot first; if it uses a webhook, switch it to polling.")
        finally:
            _release_polling_lock(lock)


class TelegramArchiveWorker(QThread):
    completed = Signal(str, object, object, str)  # chat ID, archives, skipped images, error

    def __init__(self, chat_id: str, files, export_dir: Path, max_archive_bytes: int = 42 * 1024 * 1024):
        super().__init__(); self.chat_id=str(chat_id); self.files=[Path(p) for p in files]; self.export_dir=Path(export_dir); self.max_archive_bytes=max_archive_bytes

    def run(self):
        archives=[]; skipped=[]
        try:
            self.export_dir.mkdir(parents=True,exist_ok=True)
            groups=[]; current=[]; current_size=0
            for path in self.files:
                if not path.is_file(): continue
                size=path.stat().st_size
                if size>self.max_archive_bytes:
                    skipped.append(path.name); continue
                if current and current_size+size>self.max_archive_bytes:
                    groups.append(current); current=[]; current_size=0
                current.append(path); current_size+=size
            if current: groups.append(current)
            stamp=f"{time.strftime('%Y%m%d_%H%M%S')}_{threading.get_ident()}"
            for index,group in enumerate(groups,1):
                archive=self.export_dir/f"MOSS_images_{stamp}_{index:03d}.zip"
                with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_STORED) as bundle:
                    for path in group: bundle.write(path,arcname=path.name)
                if archive.stat().st_size>self.max_archive_bytes:
                    archive.unlink(missing_ok=True); skipped.extend(path.name for path in group)
                else: archives.append(str(archive))
            self.completed.emit(self.chat_id,archives,skipped,"")
        except Exception as exc:
            for archive in archives: Path(archive).unlink(missing_ok=True)
            self.completed.emit(self.chat_id,[],skipped,str(exc))
