from __future__ import annotations



import json

import hashlib

import hmac

import os

import re

import secrets

import sys

import subprocess

import time

import traceback

import types

import uuid

from collections import deque

from urllib.parse import unquote, urlparse, urlsplit

from pathlib import Path, PurePosixPath


from mossstudio.storage import initialize_storage

APP_DIR, CACHE_DIR = initialize_storage()



# When app.py is launched directly (for example from File Explorer or an editor),

# use the project's dependency environment instead of whichever global Python is active.

if __name__ == "__main__" and os.name == "nt" and not getattr(sys, "frozen", False):

    project_root=Path(__file__).resolve().parent

    project_python=project_root/".venv312"/"Scripts"/"python.exe"

    project_prefix=(project_root/".venv312").resolve()

    active_prefix=Path(sys.prefix).resolve()

    if project_python.is_file() and active_prefix!=project_prefix and os.environ.get("MOSS_STUDIO_VENV_LAUNCHED")!="1":

        # The Windows Python Launcher may use another global Python and its

        # execv path is unreliable for this Unicode project directory. Start

        # the project venv explicitly and keep diagnostics if startup fails.

        env=os.environ.copy(); env["MOSS_STUDIO_VENV_LAUNCHED"]="1"

        launch_log=APP_DIR/"logs"/"launch.log"

        try:

            launch_log.parent.mkdir(parents=True,exist_ok=True)

            with launch_log.open("a",encoding="utf-8") as log:

                subprocess.Popen([str(project_python),"app.py",*sys.argv[1:]],cwd=str(project_root),env=env,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)

        except Exception:

            detail=traceback.format_exc()

            try: launch_log.write_text(detail,encoding="utf-8")

            except OSError: pass

            try:

                import ctypes

                ctypes.windll.user32.MessageBoxW(None,f"Could not launch MOSS Studio from its project environment. Details: {launch_log}","MOSS Studio launch failed",0x10)

            except Exception: pass

            raise

        raise SystemExit(0)



import psutil

from PySide6.QtCore import Qt, QTimer, QUrl, QEvent, QThread, Signal, QFileSystemWatcher, QSize

from PySide6.QtNetwork import QLocalServer, QLocalSocket

from PySide6.QtGui import QDesktopServices, QIcon, QPixmap, QImage

from PySide6.QtWidgets import (

    QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout,

    QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QListView, QMainWindow,

    QMessageBox, QProgressBar, QPushButton, QScrollArea, QSlider, QSpinBox,

    QTabWidget, QTextEdit, QVBoxLayout, QWidget, QSizePolicy, QInputDialog, QProgressDialog,

    QStackedWidget, QMenu, QToolBar, QToolButton, QDialog, QDialogButtonBox, QSplitter, QSystemTrayIcon,

    QGroupBox,

)

from shiboken6 import isValid as qt_is_valid



from mossstudio.downloads import DownloadWorker, MODEL_FILES, SDXL_MODEL_KEYS, TURBO_MODEL_KEYS, MODEL_SUITES, ModelFile, VerifyWorker, format_bytes
from mossstudio.model_manager import (
    IDEOGRAM_46_VARIANTS,
    ExecutionValidation,
    ExecutionValidationRegistry,
    LocalImportCancelledError,
    ModelManagerError,
    ModelStatus,
    assess_hardware_compatibility,
    check_download_space,
    huggingface_repo_folder,
    import_local_model,
    model_statuses,
    require_d_drive,
    validate_direct_download_url,
    validate_huggingface_file_manifest,
    validate_huggingface_file_path,
    validate_huggingface_repo_id,
    validate_huggingface_revision,
    validate_model_folder,
    validate_download_authorization,
)
from mossstudio.engine_router import EngineRouter, EngineRouterError
from mossstudio.ideogram_provider import IDEOGRAM_PROVIDER_ID, IdeogramProviderError, ideogram_required_paths
from mossstudio.ideogram_runtime import IdeogramRuntimeError, IdeogramRuntimeProbeWorker
from mossstudio.job_manager import JobManager, JobManagerError, JobState
from mossstudio.model_discovery import HuggingFaceDiscoveryWorker
from mossstudio.model_catalog import (
    FILTER_ALL,
    FILTER_EDIT,
    FILTER_IMAGE,
    FILTER_LABELS,
    FILTER_VIDEO,
    TASK_IMAGE_EDIT,
    TASK_IMAGE_TO_IMAGE,
    TASK_IMAGE_TO_VIDEO,
    TASK_LORA,
    TASK_TEXT_TO_IMAGE,
    TASK_TEXT_TO_VIDEO,
    TASK_UPSCALE,
    adapter_for_component,
    definition as catalog_definition,
    model_definitions,
    models_for_filter,
)
from mossstudio.model_registry import (
    STATUS_INSTALLED,
    ComponentLocation,
    InstalledModel,
    ModelRegistry,
    ModelRegistryError,
)
from mossstudio.compat import (
    EXECUTION_MODES,
    Availability,
    EngineCapabilities,
    ExecutionMode,
    Hardware as CompatHardware,
    assess as assess_compatibility,
    engine_args_for_mode,
    engine_capabilities,
)
from mossstudio.provider_contracts import JobRequest, ProviderResult
from mossstudio.runtime_manager import RuntimeManager, RuntimeManagerError
from mossstudio.resource_manager import (
    ResourceManager,
    ResourceManagerError,
    ResourceRequest,
    append_recovery_advice,
)

from mossstudio.hardware import hardware_snapshot

from mossstudio.vault import VaultStore, VaultAlbum

from mossstudio.telegram_bot import TelegramBotWorker, TelegramChatIdProbe, TelegramArchiveWorker, TelegramSafetyWatchdog

from mossstudio.secrets import store_token, load_token, clear_token



TRANSLATION_PACKAGES_DIR = APP_DIR / "translation_runtime"

CONFIG_PATH = APP_DIR / "settings.json"

GALLERY_ACCESS_PATH = APP_DIR / "gallery_access.json"

LOG_DIR = APP_DIR / "logs"

LOG_DIR.mkdir(exist_ok=True)

CUSTOM_MODELS_PATH = APP_DIR / "custom_models.json"
VERIFIED_MODELS_PATH = APP_DIR / "verified_models.json"
HF_TOKEN_PATH = APP_DIR / "huggingface.token"
IDEOGRAM_HIVE_TEXT_TOKEN_PATH = APP_DIR / "ideogram-hive-text.token"
IDEOGRAM_HIVE_VISUAL_TOKEN_PATH = APP_DIR / "ideogram-hive-visual.token"

# Image quality presets. The key is saved in settings and sent to Telegram.
QUALITY_PRESETS = [
    ("Very Low · 512 px · 12 steps", "very_low", 512, 12),
    ("Quick · 768 px · 20 steps", "quick", 768, 20),
    ("Standard · 1024 px · 30 steps", "standard", 1024, 30),
    ("High · 1024 px · 40 steps", "high", 1024, 40),
    ("Ultra · 1024 px · 50 steps", "ultra", 1024, 50),
]

ASPECT_RATIOS = [
    ("1:1 square", 1, 1),
    ("4:3 landscape", 4, 3),
    ("3:2 landscape", 3, 2),
    ("16:9 wide", 16, 9),
    ("3:4 portrait", 3, 4),
    ("2:3 portrait", 2, 3),
    ("9:16 tall", 9, 16),
]

MODEL_ROLES = [

    ("MOSS base diffusion model (GGUF)", "base"),

    ("MOSS text encoder (Qwen)", "qwen"),

    ("MOSS VAE", "vae"),

    ("MOSS tokenizer", "tokenizer"),

    ("MOSS NSFW LoRA", "alt_lora"),

    ("Original MOSS LoRA", "original_lora"),

    ("Qwen Edit diffusion model", "edit_diffusion"),

    ("Qwen Edit text encoder", "edit_llm"),

    ("Qwen Edit vision projector (mmproj)", "edit_vision"),

    ("Qwen Edit VAE", "edit_vae"),

    ("SDXL checkpoint", "lustify_sdxl"),

    ("Real-ESRGAN upscaler", "upscaler"),

    ("Other model (catalog only; assign a supported role to use)", "other"),

]



STYLES = """

QWidget { background:#090b10; color:#edf1f7; font-family:'Segoe UI'; font-size:8pt; }
QLabel { background:transparent; }
QScrollBar:vertical { background:#0d1119; width:10px; margin:0; }
QScrollBar::handle:vertical { background:#3a465e; min-height:24px; border-radius:4px; }
QScrollBar::handle:vertical:hover { background:#55678a; }
QScrollBar:horizontal { background:#0d1119; height:10px; margin:0; }
QScrollBar::handle:horizontal { background:#3a465e; min-width:24px; border-radius:4px; }
QScrollBar::handle:horizontal:hover { background:#55678a; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical, QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { height:0; width:0; background:none; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical, QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background:none; }

QMainWindow, QDialog, QScrollArea, QScrollArea > QWidget > QWidget { background:#090b10; }

QFrame#card { background:#131722; border:1px solid #292f3d; border-radius:9px; }

QTabWidget::pane { border:1px solid #292f3d; border-radius:8px; }

QTabBar::tab { background:#131722; color:#b4bdcc; padding:5px 10px; margin:1px; border-radius:6px; }

QTabBar::tab:selected { background:#4a556c; color:white; }

QPushButton { background:#1d2432; border:1px solid #383f50; padding:3px 7px; border-radius:6px; }
QLabel#runnableBadge { background:#14532d; color:#bbf7d0; border:1px solid #22c55e; border-radius:4px; padding:2px 8px; font-weight:700; }
QLabel#limitedBadge { background:#451a03; color:#fde68a; border:1px solid #f59e0b; border-radius:4px; padding:2px 8px; font-weight:700; }

QPushButton:hover { background:#30384a; } QPushButton:disabled { color:#626977; }

QPushButton#primary { background:#d9e1ed; color:#1b2432; border:2px solid #edf2f8; font-weight:700; }

QPushButton#primary:hover { background:#edf2f8; color:#111827; }

QLineEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox, QListWidget { background:#080a0f; border:1px solid #343b49; border-radius:5px; padding:4px; }

QProgressBar { background:#080a0f; border:1px solid #343b49; border-radius:5px; text-align:center; height:14px; }

QProgressBar::chunk { background:#7f91b0; border-radius:4px; }

QSlider::groove:horizontal { height:5px; background:#2e3440; } QSlider::handle:horizontal { background:#aebaca; width:13px; margin:-4px 0; border-radius:6px; }

QCheckBox { spacing:6px; }
QStatusBar { background:#090b10; color:#c3cad6; border-top:1px solid #292f3d; }
QToolBar { background:#090b10; border:0; }

"""





class PromptTranslationWorker(QThread):

    completed = Signal(bool, str, str, str)



    def __init__(self, prompt, negative, package_file):

        super().__init__()
        self.prompt=prompt; self.negative=negative; self.package_file=Path(package_file)



    def run(self):

        try:

            os.environ["ARGOS_PACKAGES_DIR"] = str(TRANSLATION_PACKAGES_DIR)

            # Argos imports Stanza even when its lightweight MiniSBD splitter is selected.

            # Keep translation CPU-light and avoid pulling Stanza's large PyTorch stack.

            os.environ["ARGOS_CHUNK_TYPE"] = "MINISBD"

            sys.modules.setdefault("stanza", types.ModuleType("stanza"))

            import argostranslate.package as package

            import argostranslate.translate as translate

            languages=translate.get_installed_languages()

            source=next((lang for lang in languages if lang.code=="ar"),None)

            target=next((lang for lang in languages if lang.code=="en"),None)

            installed=source.get_translation(target) if source is not None and target is not None else None

            if installed is None:

                if not self.package_file.is_file(): raise FileNotFoundError("Download the Offline Arabic → English Translator from Models & Engine first.")

                package.install_from_path(str(self.package_file))

                translate.get_installed_languages.cache_clear()

                languages=translate.get_installed_languages()

                source=next((lang for lang in languages if lang.code=="ar"),None)

                target=next((lang for lang in languages if lang.code=="en"),None)

            if source is None or target is None: raise RuntimeError("The offline Arabic → English language package did not install correctly.")

            translation=source.get_translation(target)

            if translation is None: raise RuntimeError("No installed Arabic → English translator was found in the language package.")

            # Argos' default sentence splitter may fetch a MiniSBD model on first use.

            # Prompts are short; split locally so translation stays fully offline.

            translation.sentencizer = LocalPromptChunker()

            prompt_en=translation.translate(self.prompt)

            negative_en=translation.translate(self.negative) if self.negative.strip() else ""

            if not prompt_en.strip(): raise RuntimeError("The local translator returned an empty prompt.")

            self.completed.emit(True,prompt_en,negative_en,"Local translation complete")

        except Exception as exc:

            if isinstance(exc,ModuleNotFoundError) and exc.name=="argostranslate":

                message="Offline translation runtime is missing. Close the app, run install.bat once, then reopen app.py or run.bat."

            else: message=f"Offline translation failed: {exc}"

            self.completed.emit(False,"","",message)





class LocalPromptChunker:

    def split_sentences(self, text):

        chunks=[]; current=[]; count=0

        for word in text.split():

            current.append(word); count+=1

            if count>=65 or word.endswith((".","!","?",".","\n")):

                chunks.append(" ".join(current)); current=[]; count=0

        if current: chunks.append(" ".join(current))

        return chunks or [text]





class ClickableLabel(QLabel):

    """Label that sends a click signal, used as a fold header title."""

    clicked = Signal()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


def card() -> QFrame:

    w = QFrame(); w.setObjectName("card"); return w


def scroll_page(widget):
    # Wrap a page in a scroll area so no control is ever hidden when the window is small.
    area = QScrollArea(); area.setWidgetResizable(True); area.setFrameShape(QFrame.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded); area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    area.setWidget(widget)
    # Long one-line labels must not stretch the page past the viewport.
    for lbl in widget.findChildren(QLabel):
        # Word wrap keeps long text inside the page. A preferred width stops
        # short labels such as "Model" from collapsing to zero width.
        lbl.setWordWrap(True)
        policy = lbl.sizePolicy()
        policy.setHorizontalPolicy(QSizePolicy.Preferred)
        lbl.setSizePolicy(policy)
    for box in widget.findChildren(QCheckBox):
        policy = box.sizePolicy()
        policy.setHorizontalPolicy(QSizePolicy.Ignored)
        box.setSizePolicy(policy)
    return area





class WindowDragHandle(QFrame):

    """Small visible drag area for moving the app window with the mouse."""

    def __init__(self,window):

        super().__init__(window); self._window=window; self._drag_origin=None; self._window_origin=None

        self.setFixedHeight(22); self.setCursor(Qt.OpenHandCursor)

        self.setStyleSheet("background:#111a13;border-bottom:1px solid #26382b;")

        layout=QHBoxLayout(self); layout.setContentsMargins(8,0,5,0)

        title=QLabel("MOSS Studio v1.0.0  ·  ENG: Mohammed Shaheed Raheem")

        title.setStyleSheet("color:#a9d2ad;font-weight:600;background:transparent;")

        layout.addWidget(title); layout.addStretch(1)



    def mousePressEvent(self,event):

        if event.button()==Qt.LeftButton:

            handle=self._window.windowHandle()

            if handle and hasattr(handle,"startSystemMove") and handle.startSystemMove():

                event.accept(); return

            self._drag_origin=event.globalPosition().toPoint(); self._window_origin=self._window.pos()

            self.setCursor(Qt.ClosedHandCursor); event.accept(); return

        super().mousePressEvent(event)



    def mouseMoveEvent(self,event):

        if self._drag_origin is not None and event.buttons() & Qt.LeftButton:

            self._window.move(self._window_origin+event.globalPosition().toPoint()-self._drag_origin)

            event.accept(); return

        super().mouseMoveEvent(event)



    def mouseReleaseEvent(self,event):

        self._drag_origin=None; self._window_origin=None; self.setCursor(Qt.OpenHandCursor)

        super().mouseReleaseEvent(event)





def application_root() -> Path:

    candidates = []

    if getattr(sys, "frozen", False):

        candidates.append(Path(sys.executable).resolve().parent)

    candidates.append(Path(__file__).resolve().parent)

    candidates.append(Path(sys.executable).resolve().parent)

    return next((p for p in candidates if (p / "engine").is_dir()), candidates[0])





class MainWindow(QMainWindow):

    def __init__(self):

        super().__init__()
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

        self.setWindowTitle("MOSS Studio Local v1.0.0 - ENG: Mohammed Shaheed Raheem")

        self.cfg = self.load_config()

        self.telegram_user_settings={str(k):dict(v) for k,v in self.cfg.get("telegram_user_settings",{}).items() if isinstance(v,dict)}

        self.telegram_admin_chat_id=str(self.cfg.get("telegram_admin_chat_id","")).strip()

        saved_languages=self.cfg.get("telegram_user_languages",{})

        if not isinstance(saved_languages,dict): saved_languages={}

        self.telegram_user_languages={str(k):v for k,v in saved_languages.items() if re.fullmatch(r"\d{5,20}",str(k)) and v in ("ar","en")}

        try: self.telegram_default_daily_limit=max(1,min(1000,int(self.cfg.get("telegram_daily_limit",20))))

        except (TypeError,ValueError): self.telegram_default_daily_limit=20

        saved_usage=self.cfg.get("telegram_daily_usage",{})

        if not isinstance(saved_usage,dict): saved_usage={}

        self.telegram_daily_usage={str(k):dict(v) for k,v in saved_usage.items() if isinstance(v,dict) and re.fullmatch(r"\d{5,20}",str(k))}

        self.telegram_safety_enabled=bool(self.cfg.get("telegram_safety_watchdog",True))

        try: self.telegram_safety_memory_limit=max(90,min(99,int(self.cfg.get("telegram_safety_memory_limit",95))))

        except (TypeError,ValueError): self.telegram_safety_memory_limit=95

        try: self.telegram_safety_free_gb=max(1,min(100,int(self.cfg.get("telegram_safety_free_gb",3))))

        except (TypeError,ValueError): self.telegram_safety_free_gb=3

        saved_access_requests=self.cfg.get("telegram_access_requests",{})

        if not isinstance(saved_access_requests,dict): saved_access_requests={}

        self.telegram_access_requests={str(k):dict(v) for k,v in saved_access_requests.items() if re.fullmatch(r"\d{5,20}",str(k)) and isinstance(v,dict)}

        self.telegram_consented_chat_ids={str(x) for x in self.cfg.get("telegram_consented_chat_ids",[]) if str(x)}

        if self.cfg.get("legal_use_confirmed") and self.cfg.get("telegram_chat_id") and not self.cfg.get("telegram_chat_ids"):

            legacy_id=str(self.cfg.get("telegram_chat_id")).split(",",1)[0].strip()

            if legacy_id: self.telegram_consented_chat_ids.add(legacy_id)

        self.custom_models = self.load_custom_models()

        self.device_info = hardware_snapshot()

        self.hardware_fingerprint = self.make_hardware_fingerprint(self.device_info)

        self.apply_recommended_on_start = self.cfg.get("hardware_fingerprint") != self.hardware_fingerprint

        if self.apply_recommended_on_start:

            self.cfg["performance_profile"] = "auto"

            self.cfg["hardware_fingerprint"] = self.hardware_fingerprint

        self.recommended_profile = self.detect_recommended_profile(self.device_info)

        self.worker = None

        self.vault_store = VaultStore(APP_DIR/"vaults")

        self.active_album: VaultAlbum | None = None

        self.active_album_id: str | None = None

        self.current_image_bytes: bytes | None = None

        self.download_workers: dict[str, DownloadWorker] = {}
        self.ideogram_download_batches={}

        self.verification_workers: dict[str, VerifyWorker] = {}

        self.verified_models: dict[str, tuple[str,int,int]] = self._load_verified_models()
        self.ideogram_variant_controls={}

        self.model_file_index: dict[str,list[Path]] = {}

        self.execution_validation_registry=ExecutionValidationRegistry(APP_DIR/"model_validations.json")
        self.model_registry=ModelRegistry(APP_DIR/"model_registry.json")
        try:
            self.model_registry.load()
        except ModelRegistryError:
            pass
        self._engine_capabilities_cache=None
        self._model_assessments={}
        self.job_state_warning=""
        try:
            self.job_manager=JobManager(APP_DIR/"jobs.json")
            self.recovered_jobs=self.job_manager.recover_interrupted()
        except (JobManagerError,OSError) as exc:
            recovery_path=APP_DIR/f"jobs-recovered-{uuid.uuid4().hex[:8]}.json"
            self.job_state_warning=f"Job history could not be opened and was preserved. New jobs will use {recovery_path.name}. Details: {exc}"
            self.job_manager=JobManager(recovery_path)
            self.recovered_jobs=self.job_manager.recover_interrupted()
        self.runtime_manager=RuntimeManager(Path(r"D:\MOSSStudioLocal\runtimes"))
        self.engine_router=EngineRouter(self.runtime_manager)
        self._ideogram_runtime_probe=None
        self._hub_discovery_worker=None

        self.model_controls={}

        self.download_resume_queue=[]

        self.download_resume_initialized=False

        self._closing_requested=False

        self._started_from_login="--start-telegram" in sys.argv

        self.telegram_worker=None

        self.telegram_safety_watchdog=None

        self._ui_heartbeat=time.monotonic()

        self.telegram_reply_chat=None

        self._telegram_output_dir=None

        self.telegram_generation_queue=deque()

        self.telegram_active_job=None

        self.telegram_active_jobs={}

        self.telegram_workers={}

        self.telegram_concurrency_capacity=self.detect_system_concurrency_capacity(self.device_info)

        saved_concurrency=self.cfg.get("telegram_concurrency")

        if saved_concurrency is None:

            self.telegram_max_concurrent=min(2,self.telegram_concurrency_capacity["recommended"])

            self.cfg["telegram_concurrency"]=self.telegram_max_concurrent

        else:

            self.telegram_max_concurrent=max(1,min(self.telegram_concurrency_capacity["recommended"],int(saved_concurrency)))

        self.resource_manager=ResourceManager(max_concurrent_jobs=self.telegram_max_concurrent)
        self.resource_manager.start_monitor()

        self._dispatching_telegram_job=None

        self._pending_telegram_job=None

        self._dispatching_telegram_queue=False

        self.telegram_pending_by_chat=set()

        self.telegram_archive_workers=[]

        self.model_fs_watcher=QFileSystemWatcher(self)

        self.model_fs_watcher.directoryChanged.connect(self.model_folder_changed)

        self.model_refresh_pending=False

        self.index_model_folder(Path(self.cfg.get("model_dir",APP_DIR/"models")))

        self.startup_model_notice=self.choose_available_startup_model()

        tabs = QTabWidget()

        tabs.addTab(self.make_generate(), "Create Images")

        tabs.addTab(self.make_models(), "Models & Engine")

        tabs.addTab(scroll_page(self.make_hardware()), "System Monitor")

        tabs.addTab(self.make_telegram(), "Telegram Bot")

        self.tabs=tabs

        if self.apply_recommended_on_start:

            self.apply_performance_profile(initial=True)

        self.main_stack=QStackedWidget(); self.main_stack.addWidget(tabs); self.lock_page=self.make_app_lock_page(); self.main_stack.addWidget(self.lock_page)

        central=QWidget(); central_layout=QVBoxLayout(central); central_layout.setContentsMargins(0,0,0,0); central_layout.setSpacing(0)

        self.window_drag_handle=WindowDragHandle(self); central_layout.addWidget(self.window_drag_handle); central_layout.addWidget(self.main_stack,1)

        self.setCentralWidget(central)
        screen=QApplication.primaryScreen()
        if screen:
            available=screen.availableGeometry()
            width=min(800,max(560,available.width()-48))
            height=min(520,max(420,available.height()-48))
            self.setMinimumSize(560,420)
            self.resize(width,height)
            self.move(
                available.x()+max(0,(available.width()-width)//2),
                available.y()+max(0,(available.height()-height)//2),
            )

        if self.apply_recommended_on_start: self.save_config()

        toolbar=QToolBar("Privacy",self); toolbar.setMovable(False); toolbar.setIconSize(toolbar.iconSize().scaled(16,16,Qt.KeepAspectRatio)); toolbar.setFixedHeight(26); self.addToolBar(Qt.TopToolBarArea,toolbar)

        toolbar.addAction("Lock App with Passcode",self.lock_application)

        if self.cfg.get("app_lock_hash"): self.main_stack.setCurrentWidget(self.lock_page)

        self.refresh_models()

        if self.startup_model_notice: self.statusBar().showMessage(self.startup_model_notice,20000)
        if self.job_state_warning: self.statusBar().showMessage(self.job_state_warning,30000)
        elif self.recovered_jobs: self.statusBar().showMessage(f"{len(self.recovered_jobs)} interrupted job(s) marked recoverable; no prompts or automatic retries were restored.",20000)

        if self.startup_model_notice: self.save_config()

        self.timer = QTimer(self); self.timer.timeout.connect(self.refresh_hardware); self.timer.start(5000)

        self.ui_heartbeat_timer=QTimer(self); self.ui_heartbeat_timer.timeout.connect(self._refresh_ui_heartbeat); self.ui_heartbeat_timer.start(1000)

        self.elapsed_timer=QTimer(self); self.elapsed_timer.timeout.connect(self.update_elapsed_display)

        self.telegram_progress_timer=QTimer(self); self.telegram_progress_timer.setInterval(3000); self.telegram_progress_timer.timeout.connect(self.update_telegram_progress_message)

        server_name = f"MOSSStudioLocal_SingleInstance_{os.getenv('USERNAME', 'default')}"

        self.local_server = QLocalServer(self)

        self.local_server.removeServer(server_name)

        if self.local_server.listen(server_name):

            self.local_server.newConnection.connect(self._handle_single_instance_connection)

        self._last_config_mtime_ns = 0

        self.config_sync_timer = QTimer(self)

        self.config_sync_timer.setInterval(1500)

        self.config_sync_timer.timeout.connect(self.sync_settings_from_disk)

        self.config_sync_timer.start()

        self._make_tray()

        has_saved_bot=bool(self.telegram_token_file.exists())

        # A saved bot token means this app is being used as its local server.

        # Start polling on every app launch; the checkbox controls only Windows sign-in.

        if "--start-telegram" in sys.argv or has_saved_bot:

            QTimer.singleShot(1200, self.start_telegram_bot)





    def _handle_single_instance_connection(self):

        sock = self.local_server.nextPendingConnection()

        if sock:

            sock.waitForReadyRead(500)

            sock.disconnectFromServer()

        self.showNormal()

        self.raise_()

        self.activateWindow()



    def _get_telegram_user_display(self, chat_id: str) -> str:

        cid = str(chat_id).strip()

        record = self.telegram_user_settings.get(cid, {})

        name = record.get("name")

        if not name and hasattr(self, "telegram_access_requests"):

            name = self.telegram_access_requests.get(cid, {}).get("name")

        return str(name or "Telegram User").strip()



    def sync_settings_from_disk(self):

        if not CONFIG_PATH.is_file(): return

        try:

            mtime = CONFIG_PATH.stat().st_mtime_ns

            if getattr(self, "_last_config_mtime_ns", 0) == mtime: return

            self._last_config_mtime_ns = mtime

            cfg_disk = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))

            disk_requests = {str(k): dict(v) for k, v in cfg_disk.get("telegram_access_requests", {}).items() if re.fullmatch(r"\d{5,20}", str(k)) and isinstance(v, dict)}

            if disk_requests != self.telegram_access_requests:

                self.telegram_access_requests = disk_requests

                self.refresh_telegram_access_requests()

            disk_chat_ids = [str(x) for x in (cfg_disk.get("telegram_chat_ids") or []) if str(x)]

            curr_chat_ids = self.configured_telegram_chat_ids()

            if disk_chat_ids and set(disk_chat_ids) != set(curr_chat_ids):

                for cid in disk_chat_ids:

                    if cid not in curr_chat_ids:

                        it = QListWidgetItem(cid); it.setData(Qt.UserRole, cid); self.telegram_chat_ids_list.addItem(it)

                self.refresh_telegram_user_labels()

        except Exception:

            pass



    def load_config(self):

        try: config=json.loads(CONFIG_PATH.read_text(encoding="utf-8"))

        except Exception: config={}

        root=application_root()

        cuda=root/"engine"/"cuda"/"sd-cli.exe"

        cpu=root/"engine"/"sd-cli.exe"

        engine_curr=config.get("engine")

        must_use_d_engine=bool(engine_curr and Path(engine_curr).resolve().drive.upper()!="D:" and (cuda.is_file() or cpu.is_file()))

        if not engine_curr or not Path(engine_curr).is_file() or must_use_d_engine:

            config["engine"]=str(cuda if cuda.is_file() else cpu)

            try: CONFIG_PATH.write_text(json.dumps(config,ensure_ascii=False,indent=2),encoding="utf-8")

            except OSError: pass

        elif cuda.is_file() and Path(engine_curr).resolve()==cpu.resolve():

            config["engine"]=str(cuda)

            try: CONFIG_PATH.write_text(json.dumps(config,ensure_ascii=False,indent=2),encoding="utf-8")

            except OSError: pass

        return config



    @staticmethod

    def model_role_label(role):

        return next((label for label,key in MODEL_ROLES if key==role),role or "Unknown role")



    @staticmethod

    def infer_model_role(name,filename=""):

        text=(str(name)+" "+str(filename)).lower().replace("_","-")

        if "mmproj" in text or "vision" in text: return "edit_vision"

        if "upscaler" in text or "realesrgan" in text or "esrgan" in text: return "upscaler"

        if "tokenizer" in text: return "tokenizer"

        if "vae" in text: return "edit_vae" if "qwen" in text or "edit" in text else "vae"

        if "lora" in text: return "original_lora" if "original" in text else "alt_lora"

        if "qwen" in text:

            if "edit" in text:

                if "vl" in text or "instruct" in text or "text" in text: return "edit_llm"

                return "edit_diffusion"

            return "qwen"

        if "sdxl" in text or "lustify" in text or "checkpoint" in text: return "lustify_sdxl"

        if "moss" in text or "diffusion" in text or "dit" in text: return "base"

        return "other"



    def load_custom_models(self):

        try: rows=json.loads(CUSTOM_MODELS_PATH.read_text(encoding="utf-8"))

        except (OSError,ValueError): return []

        model_root=Path(self.cfg.get("model_dir",APP_DIR/"models"))

        built_in_paths={str((model_root/spec.folder/spec.filename).resolve()).casefold() for spec in MODEL_FILES}

        result=[]

        for row in rows if isinstance(rows,list) else []:

            try:

                local_path=row.get("local_path")

                if local_path and str(Path(local_path).resolve()).casefold() in built_in_paths: continue

                result.append(ModelFile(
                    key=row["key"],
                    label=row["label"],
                    repo=row.get("repo",""),
                    filename=row["filename"],
                    folder=row["folder"],
                    sha256=row.get("sha256"),
                    direct_url=row.get("url"),
                    role=row.get("role"),
                    local_path=row.get("local_path"),
                    active=bool(row.get("active",False)),
                    remote_path=row.get("remote_path"),
                    revision=row.get("revision","main"),
                    expected_size=row.get("expected_size"),
                    requires_auth=bool(row.get("requires_auth",False)),
                    requires_license=bool(row.get("requires_license",False)),
                    license_accepted=bool(row.get("license_accepted",False)),
                    model_format=row.get("model_format"),
                    repository_layout=bool(row.get("repository_layout",False)),
                    license=row.get("license"),
                    git_oid=row.get("git_oid"),
                ))

            except (KeyError,TypeError): continue

        return result



    @staticmethod

    def same_model_source(left,right):

        try:

            a=urlparse(left); b=urlparse(right)

            return (a.hostname or "").casefold()==(b.hostname or "").casefold() and a.path.rstrip("/")==b.path.rstrip("/")

        except Exception: return False



    def save_custom_models(self):
        rows=[{
            "key":s.key,
            "label":s.label,
            "filename":s.filename,
            "folder":s.folder,
            "sha256":s.sha256,
            "url":s.direct_url,
            "repo":s.repo,
            "remote_path":s.remote_path,
            "revision":s.revision,
            "role":s.role,
            "local_path":s.local_path,
            "active":s.active,
            "expected_size":s.expected_size,
            "requires_auth":s.requires_auth,
            "requires_license":s.requires_license,
            "license_accepted":s.license_accepted,
            "model_format":s.model_format,
            "repository_layout":s.repository_layout,
            "license":s.license,
            "git_oid":s.git_oid,
        } for s in self.custom_models]

        tmp=CUSTOM_MODELS_PATH.with_suffix(".json.tmp"); tmp.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8"); tmp.replace(CUSTOM_MODELS_PATH)



    def all_model_files(self):
        # Built-in catalog plus user-registered files. The Generate page still uses
        # the Ideogram selector; these files are listed here so they can be
        # downloaded, verified and resumed, and so their runnable state is visible.
        return [*MODEL_FILES, *self.custom_models]

    def _load_verified_models(self):
        try:
            rows = json.loads(VERIFIED_MODELS_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        result = {}
        if isinstance(rows, dict):
            for key, sig in rows.items():
                try:
                    path, size, mtime_ns = sig
                    result[str(key)] = (str(path), int(size), int(mtime_ns))
                except (TypeError, ValueError):
                    continue
        return result

    def _save_verified_models(self):
        tmp = VERIFIED_MODELS_PATH.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({k: list(v) for k, v in self.verified_models.items()}, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(VERIFIED_MODELS_PATH)

    def _runnable_mark(self, spec, directory):
        # returns (mark_text, kind) kind in {'ok','limited',''} ; '' means no extra mark
        suite = self._suite_for_model_key(spec.key)
        if suite and suite["id"] == "p_h3_image":
            return "Not runnable here • ComfyUI only", "limited"
        target = self._component_valid(spec, directory)
        if not target:
            return "", ""
        notice = self._hardware_compatibility_notice(spec)
        if notice:
            return "Hardware limited", "limited"
        engine = Path(self.cfg.get("engine", ""))
        if not engine.is_file():
            return "Engine missing", "limited"
        signature = (str(target.resolve()), target.stat().st_size, target.stat().st_mtime_ns)
        if spec.sha256 or spec.git_oid:
            if self.verified_models.get(spec.key) == signature:
                return "\u2713 Verified and ready", "ok"
            return "Verify the file to confirm it", "limited"
        if spec.expected_size and target.stat().st_size == spec.expected_size:
            return "\u2713 Size matches the source", "ok"
        return "", ""



    def choose_available_startup_model(self):
        selected=self.cfg.get("selected_model","ideogram_46_nf4")
        variant_ids={item.variant_id for item in IDEOGRAM_46_VARIANTS}
        fallback="ideogram_46_nf4"
        if fallback not in variant_ids:
            fallback=IDEOGRAM_46_VARIANTS[0].variant_id
        if selected in variant_ids or selected=="wan22_i2v":
            return ""
        self.cfg["selected_model"]=fallback
        return f"The saved model ‘{selected}’ is not available in this Ideogram-only build; switched to the available {fallback} model."



    def index_model_folder(self,directory):

        root=Path(directory)

        index={}

        if root.is_dir():

            for current,dirs,files in os.walk(root):

                dirs[:]=[d for d in dirs if d not in {".git","__pycache__"}]

                for filename in files:

                    if filename.endswith(".part"): continue

                    index.setdefault(filename.casefold(),[]).append(Path(current)/filename)

        self.model_file_index=index



    def model_target(self,spec,directory):

        if spec.local_path:

            local=Path(spec.local_path)

            if local.is_file(): return local

            matches=self.model_file_index.get(spec.filename.casefold(),[])

            if matches: return matches[0]

            return local

        if spec.repository_layout:
            relative_file=PurePosixPath(validate_huggingface_file_path(spec.remote_path or spec.filename))
            expected=Path(directory)/huggingface_repo_folder(spec.repo,spec.revision)/Path(*relative_file.parts)
        else:
            filename=spec.filename.replace("\\","/")
            if PurePosixPath(filename).name!=filename or filename in {".",".."}:
                raise ModelManagerError("Model filename must be a single safe path component.")
            expected=Path(directory)/validate_model_folder(spec.folder)/filename

        if expected.is_file(): return expected

        # A file that the registry already linked (for example after the model
        # folder changed) is used directly instead of being downloaded again.
        recorded=getattr(self,"model_registry",None)
        if recorded is not None:
            try:
                linked=recorded.path_for_component(spec.key)
            except Exception:
                linked=None
            if linked is not None:
                return linked

        if spec.key in SDXL_MODEL_KEYS:

            for previous in self.custom_models:

                if previous.local_path or previous.filename.casefold()!=spec.filename.casefold() or not self.same_model_source(previous.url,spec.url): continue

                legacy=Path(directory)/previous.folder/previous.filename

                legacy_part=legacy.with_name(legacy.name+".part")

                failed=legacy.parent.is_dir() and any(legacy.parent.glob(legacy.name+".part.failed-*"))

                if legacy.is_file() or legacy_part.is_file() or failed: return legacy

        matches=self.model_file_index.get(spec.filename.casefold(),[])

        return matches[0] if matches else expected



    def register_discovered_models(self,directory):

        specs=[*MODEL_FILES,*self.custom_models]

        known_names={s.filename.casefold() for s in specs}

        known_paths=set()

        for spec in specs:

            path=self.model_target(spec,directory)

            if path.exists(): known_paths.add(str(path.resolve()).casefold())

        added=[]

        for matches in self.model_file_index.values():

            for path in matches:

                suffix=path.suffix.casefold()

                if suffix not in {".gguf",".safetensors",".pth",".pt",".ckpt",".bin",".onnx"} and path.name.casefold()!="tokenizer.json": continue

                resolved=str(path.resolve()).casefold()

                if path.name.casefold() in known_names or resolved in known_paths: continue

                role=self.infer_model_role(path.stem,path.name)

                key="custom_"+uuid.uuid4().hex[:12]

                spec=ModelFile(key=key,label=f"{path.stem} — {self.model_role_label(role)}",repo="",filename=path.name,folder="discovered",role=role,local_path=str(path),active=False)

                self.custom_models.append(spec); known_paths.add(resolved); added.append(path.name)

        if added: self.save_custom_models()

        return added



    def model_folder_changed(self,_path=""):

        if self.model_refresh_pending: return

        self.model_refresh_pending=True

        QTimer.singleShot(700,self.refresh_after_model_folder_change)



    def refresh_after_model_folder_change(self):

        self.model_refresh_pending=False

        if any(worker.isRunning() for worker in self.download_workers.values()): return

        self.refresh_models()



    def register_model_dialog(self,local=False):

        dialog=QDialog(self); dialog.setWindowTitle("Add Local Model File" if local else "Add Model URL"); form=QFormLayout(dialog)

        name=QLineEdit(); form.addRow("Display name",name)

        source=QLineEdit(); source.setReadOnly(local); source_row=QHBoxLayout(); source_row.addWidget(source)

        if local:

            browse=QPushButton("Choose File...")

            def choose_file():

                path,_=QFileDialog.getOpenFileName(self,"Choose a model file",str(Path.home()),"Model files (*.gguf *.safetensors *.pth *.pt *.ckpt *.bin *.onnx *.json);;All files (*.*)")

                if path:

                    source.setText(path)

                    if not name.text().strip(): name.setText(Path(path).stem)

                    role_box.setCurrentIndex(role_box.findData(self.infer_model_role(Path(path).name,Path(path).name)))

            browse.clicked.connect(choose_file); source_row.addWidget(browse)

            form.addRow("Local model file (copied into D: storage)",source_row)

        else:

            source.setReadOnly(False); source.setPlaceholderText("https://.../model.gguf")

            form.addRow("Direct download URL",source)

        role_box=QComboBox(); role_box.addItem("Auto-detect from file name","auto")

        for label,key in MODEL_ROLES: role_box.addItem(label,key)

        form.addRow("Engine role",role_box)

        note=QLabel("Choose the role matching an input supported by the selected engine. Unknown files can be added as Other, then assigned later. Adding a file does not make an unsupported model architecture compatible with the engine."); note.setWordWrap(True); form.addRow(note)

        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel); buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); form.addRow(buttons)

        if dialog.exec()!=QDialog.Accepted: return

        location=source.text().strip()
        local_source=None

        if local:

            local_source=Path(location)

            if not local_source.is_file(): QMessageBox.warning(self,"File not found","Choose a readable local model file."); return

            filename=local_source.name; url=None

        else:

            try:
                url=validate_direct_download_url(location)
            except ModelManagerError as exc:
                QMessageBox.warning(self,"Invalid URL",str(exc)); return

            filename=Path(unquote(urlparse(url).path)).name

            if not filename:

                filename,ok=QInputDialog.getText(self,"Model filename","Enter the file name including its extension:")

                if not ok or not filename.strip(): return

                filename=Path(filename.strip()).name

            try:
                filename=PurePosixPath(validate_huggingface_file_path(filename)).name
            except ModelManagerError as exc:
                QMessageBox.warning(self,"Unsupported model file",str(exc)); return

        model_name=name.text().strip() or Path(filename).stem

        role=role_box.currentData()

        if role=="auto": role=self.infer_model_role(model_name,filename)

        key="custom_"+uuid.uuid4().hex[:12]

        for i,old in enumerate(self.custom_models):

            if old.role==role and old.active:

                self.custom_models[i]=ModelFile(**{**old.__dict__,"active":False})

        folder=f"custom/{key}"

        local_path=None
        if local_source:
            progress=QProgressDialog("Copying model into D: storage…","Cancel",0,100,self)
            progress.setWindowModality(Qt.WindowModal)
            progress.setMinimumDuration(0)

            def update_import_progress(done,total):
                percent=int(done*100/total) if total else 100
                progress.setLabelText(f"Copying model into D: storage… {format_bytes(done)} / {format_bytes(total)}")
                progress.setValue(percent)
                QApplication.processEvents()
                return progress.wasCanceled()

            try:
                local_path=import_local_model(local_source,Path(self.model_dir.text()),key,update_import_progress)
            except LocalImportCancelledError as exc:
                progress.close()
                QMessageBox.information(self,"Import cancelled",str(exc))
                return
            except (ModelManagerError,OSError) as exc:
                progress.close()
                QMessageBox.warning(self,"Model import failed",str(exc))
                return
            progress.close()

        spec=ModelFile(key=key,label=f"{model_name} — {self.model_role_label(role)}",repo="",filename=filename,folder=folder,direct_url=url,role=role,local_path=str(local_path) if local_path else None,active=True,model_format=Path(filename).suffix.lstrip(".").upper() or None)

        self.custom_models.append(spec); self.save_custom_models(); self.refresh_models(); self.refresh_hardware()



    def add_local_model(self):

        self.register_model_dialog(local=True)



    def add_remote_model(self):

        self.register_model_dialog(local=False)

    def register_huggingface_repository(
        self,
        repository=None,
        revision="main",
        display_name="",
        ideogram_variant=None,
        download_after_registration=False,
        download_callback=None,
    ):
        dialog=QDialog(self)
        dialog.setWindowTitle("Add Hugging Face Repository Files")
        form=QFormLayout(dialog)
        repo=QLineEdit()
        repo.setPlaceholderText("owner/repository")
        repo.setText(repository or "")
        repo.setReadOnly(bool(ideogram_variant))
        revision_field=QLineEdit(revision)
        revision_field.setReadOnly(bool(ideogram_variant))
        display_name_field=QLineEdit(display_name)
        files=QTextEdit()
        files.setPlaceholderText("Optional additional file paths, one per line.")
        files.setMaximumHeight(65)
        discovered_files=QListWidget()
        discovered_files.setMinimumHeight(120)
        requires_auth=QCheckBox("Repository requires an authenticated Hugging Face read token")
        requires_license=QCheckBox("Repository requires license/access terms")
        accepted_license=QCheckBox("I have accepted those terms on Hugging Face")
        status=QLabel("Discovery resolves the selected branch/tag to an immutable commit. Select only the files you intend to download.")
        status.setWordWrap(True)
        discovered_manifest=[None]
        discover=QPushButton("Discover and pin revision")

        def discovery_succeeded(manifest):
            if not qt_is_valid(dialog) or not dialog.isVisible():
                return
            discovered_manifest[0]=manifest
            revision_field.setText(manifest.resolved_revision)
            discovered_files.clear()
            for entry in manifest.files:
                size_label=f" — {format_bytes(entry.size)}" if entry.size is not None else ""
                item=QListWidgetItem(f"{entry.path}{size_label}",discovered_files)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                path=PurePosixPath(entry.path)
                runtime_asset=(
                    entry.path=="model_index.json"
                    or (
                        path.parts[0] in {"scheduler","text_encoder","tokenizer","transformer","vae","magic_prompt_lora"}
                        and path.suffix.casefold() in {".json",".safetensors",".jinja",".txt"}
                    )
                )
                item.setCheckState(
                    Qt.CheckState.Checked
                    if ideogram_variant and runtime_asset
                    else Qt.CheckState.Unchecked
                )
                item.setData(Qt.ItemDataRole.UserRole,entry)
            requires_auth.setChecked(requires_auth.isChecked() or manifest.requires_auth)
            requires_license.setChecked(requires_license.isChecked() or manifest.requires_license)
            status.setText(
                f"Resolved {manifest.requested_revision} to {manifest.resolved_revision}. "
                f"{len(manifest.files)} supported files found"
                + (f"; license: {manifest.license}" if manifest.license else "")
                + (". Repository access is gated." if manifest.requires_auth else ".")
            )
            discover.setEnabled(True)

        def discovery_failed(message):
            if not qt_is_valid(dialog) or not dialog.isVisible():
                return
            status.setText(message)
            discover.setEnabled(True)
            QMessageBox.warning(dialog,"Hugging Face discovery failed",message)

        def begin_discovery():
            try:
                repository=validate_huggingface_repo_id(repo.text())
                revision_name=validate_huggingface_revision(revision_field.text())
                token=load_token(HF_TOKEN_PATH) if HF_TOKEN_PATH.is_file() else ""
            except (ModelManagerError,OSError,UnicodeDecodeError) as exc:
                QMessageBox.warning(dialog,"Invalid Hugging Face repository",str(exc))
                return
            discover.setEnabled(False)
            status.setText("Discovering repository metadata and file list…")
            worker=HuggingFaceDiscoveryWorker(repository,revision_name,token)
            worker.completed.connect(discovery_succeeded)
            worker.failed.connect(discovery_failed)
            worker.finished.connect(lambda:setattr(self,"_hub_discovery_worker",None))
            self._hub_discovery_worker=worker
            worker.start()

        discover.clicked.connect(begin_discovery)
        discovery_row=QHBoxLayout()
        discovery_row.addWidget(discover)
        discovery_row.addWidget(status,1)
        form.addRow("Repository ID",repo)
        form.addRow("Revision (branch, tag or commit)",revision_field)
        form.addRow("",discovery_row)
        form.addRow("Optional display name",display_name_field)
        form.addRow("Select repository files",discovered_files)
        form.addRow("Additional manual file paths",files)
        form.addRow("",requires_auth)
        form.addRow("",requires_license)
        form.addRow("",accepted_license)
        note_text="Selected paths, sizes, hashes and the resolved commit are stored in the local manifest. Tokens use Windows DPAPI and are never saved in the registry."
        if ideogram_variant:
            note_text += " Ideogram runtime files are preselected. Accept the model agreement on Hugging Face, then confirm below; the download starts automatically after registration."
        note=QLabel(note_text)
        note.setWordWrap(True)
        form.addRow(note)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if ideogram_variant:
            discover.setEnabled(False)
            status.setText("Starting Ideogram repository discovery automatically…")
            QTimer.singleShot(100,begin_discovery)
        if dialog.exec()!=QDialog.Accepted:
            return

        try:
            repository=validate_huggingface_repo_id(repo.text())
            revision_name=validate_huggingface_revision(revision_field.text())
            selected_entries=[
                discovered_files.item(index).data(Qt.ItemDataRole.UserRole)
                for index in range(discovered_files.count())
                if discovered_files.item(index).checkState()==Qt.CheckState.Checked
            ]
            manual_paths=[line.strip() for line in files.toPlainText().splitlines() if line.strip()]
            paths=validate_huggingface_file_manifest(
                repository,
                revision_name,
                list(dict.fromkeys([entry.path for entry in selected_entries]+manual_paths)),
            )
            manifest=discovered_manifest[0]
            if ideogram_variant and repository!=ideogram_variant.repository:
                raise ModelManagerError("The Ideogram variant repository cannot be changed.")
            if manifest and manifest.repository!=repository:
                raise ModelManagerError("Rediscover the repository after changing its ID.")
            if manifest and manifest.resolved_revision!=revision_name:
                raise ModelManagerError("Rediscover the repository after changing its pinned revision.")
            if (requires_license.isChecked() or (manifest and manifest.requires_license)) and not accepted_license.isChecked():
                raise ModelManagerError("Confirm that you accepted the repository terms on Hugging Face.")
        except ModelManagerError as exc:
            QMessageBox.warning(self,"Invalid Hugging Face repository",str(exc))
            return

        folder=huggingface_repo_folder(repository,revision_name).as_posix()
        label_prefix=display_name_field.text().strip() or repository
        file_metadata={entry.path:entry for entry in selected_entries}
        requires_auth_value=requires_auth.isChecked() or bool(manifest and manifest.requires_auth)
        requires_license_value=requires_license.isChecked() or bool(manifest and manifest.requires_license)
        additions=[]
        for remote_path in paths:
            filename=PurePosixPath(remote_path).name
            if any(
                existing.repo==repository
                and existing.revision==revision_name
                and existing.remote_path==remote_path
                for existing in self.custom_models
            ):
                continue
            key="custom_"+uuid.uuid4().hex[:12]
            role=self.infer_model_role(label_prefix,filename)
            metadata=file_metadata.get(remote_path)
            additions.append(ModelFile(
                key=key,
                label=f"{label_prefix} — {remote_path}",
                repo=repository,
                filename=filename,
                folder=folder,
                sha256=metadata.sha256 if metadata else None,
                remote_path=remote_path,
                revision=revision_name,
                role=role,
                requires_auth=requires_auth_value,
                requires_license=requires_license_value,
                license_accepted=accepted_license.isChecked(),
                expected_size=metadata.size if metadata else None,
                git_oid=metadata.git_oid if metadata else None,
                model_format=PurePosixPath(filename).suffix.lstrip(".").upper() or None,
                repository_layout=True,
                license=manifest.license if manifest else None,
            ))
        if not additions:
            self.statusBar().showMessage("Those Hugging Face repository files are already registered.",8000)
            if download_after_registration and download_callback:
                QTimer.singleShot(300,download_callback)
            return
        self.custom_models.extend(additions)
        self.save_custom_models()
        self.refresh_models()
        if download_after_registration and ideogram_variant:
            QTimer.singleShot(300,download_callback or (lambda:None))

    def register_ideogram_variant(self, variant):
        notice=(
            f"{variant.label} is a gated Hugging Face repository ({variant.package_size}). "
            "Open its official model page and accept the Ideogram 4.6 Non-Commercial Model Agreement first. "
            "Discovery only registers files; each download remains a separate explicit action."
        )
        QMessageBox.information(self,"Ideogram access and license",notice)
        self.register_huggingface_repository(
            repository=variant.repository,
            revision=variant.revision,
            display_name=variant.label,
            ideogram_variant=variant,
        )

    def download_ideogram_variant(self, variant, bar, label, button, pause, cancel):
        existing_batch=self.ideogram_download_batches.get(variant.variant_id)
        if existing_batch and existing_batch.get("paused"):
            existing_batch["paused"]=False
            pause.setText("Pause")
            button.setText("Downloading…")
            button.setEnabled(False)
            spec=existing_batch.get("current")
            if spec:
                self.start_download(
                    spec,bar,label,button,pause,cancel,
                    progress_callback=lambda done,total,speed,b=existing_batch:self.update_ideogram_aggregate_progress(b,done,total,speed),
                )
                worker=self.download_workers.get(spec.key)
                if worker:
                    worker.completed.connect(lambda ok,msg,b=existing_batch:self.ideogram_batch_download_done(b,ok,msg))
            else:
                self.start_next_ideogram_download(variant)
            return
        specs=tuple(
            spec for spec in self.custom_models
            if spec.repo==variant.repository
            and spec.revision==variant.revision
            and spec.repository_layout
        )
        if not specs:
            if not HF_TOKEN_PATH.is_file():
                self.manage_huggingface_token()
            self.register_huggingface_repository(
                repository=variant.repository,
                revision=variant.revision,
                display_name=variant.label,
                ideogram_variant=variant,
                download_after_registration=True,
                download_callback=lambda:self.download_ideogram_variant(
                    variant,*self.ideogram_variant_controls[variant.variant_id]
                ),
            )
            self.statusBar().showMessage(
                "Ideogram discovery and registration are in progress; accepted downloads will start automatically.",
                12000,
            )
            return
        directory=Path(self.model_dir.text())
        pending=tuple(
            spec for spec in specs
            if not self.model_target(spec,directory).is_file()
        )
        if not pending:
            label.setText("All registered Ideogram files are already downloaded.")
            bar.setValue(100)
            button.setText("Downloaded")
            button.setEnabled(False)
            return
        bar.setMaximum(100)
        bar.setFormat("Starting Ideogram downloads…")
        button.setText("Downloading…")
        button.setEnabled(False)
        label.setText(f"Starting {len(pending)} registered file download(s).")
        total=sum(spec.expected_size or 0 for spec in specs)
        self.ideogram_download_batches[variant.variant_id]={
            "variant":variant,"bar":bar,"label":label,"button":button,"pause":pause,"cancel":cancel,
            "queue":list(pending),"specs":specs,"total":total,"paused":False,"cancelled":False,"current":None,
        }
        self.start_next_ideogram_download(variant)

    def update_ideogram_aggregate_progress(self,batch,done,total,speed):
        if not qt_is_valid(batch["bar"]):
            return
        directory=Path(self.model_dir.text())
        completed_size=0
        current=batch.get("current")
        for item in batch["specs"]:
            target=self.model_target(item,directory)
            if target.is_file():
                completed_size+=target.stat().st_size
            elif current and item.key==current.key:
                part=target.with_name(target.name+".part")
                if part.is_file():
                    completed_size+=done
        grand_total=batch["total"] or sum(item.expected_size or 0 for item in batch["specs"])
        percent=min(100,int(completed_size*100/grand_total)) if grand_total else 0
        batch["bar"].setValue(percent)
        batch["bar"].setFormat(f"{percent}% • {format_bytes(completed_size)} / {format_bytes(grand_total)}")

    def start_next_ideogram_download(self,variant):
        batch=self.ideogram_download_batches.get(variant.variant_id)
        if not batch or batch["paused"] or batch["cancelled"]:
            return
        if not batch["queue"]:
            batch["label"].setText("All Ideogram files downloaded.")
            batch["bar"].setValue(100)
            batch["bar"].setFormat("Complete")
            batch["button"].setText("Downloaded")
            batch["button"].setEnabled(False)
            batch["pause"].setText("Pause")
            batch["pause"].setEnabled(False)
            batch["cancel"].setEnabled(False)
            self.refresh_models()
            return
        spec=batch["queue"].pop(0)
        batch["current"]=spec
        batch["label"].setText(f"Downloading {spec.filename} • {len(batch['queue'])} file(s) remaining")
        batch["pause"].setText("Pause")
        batch["pause"].setEnabled(True)
        batch["cancel"].setEnabled(True)
        self.start_download(
            spec,batch["bar"],batch["label"],batch["button"],batch["pause"],batch["cancel"],
            progress_callback=lambda done,total,speed,b=batch:self.update_ideogram_aggregate_progress(b,done,total,speed),
        )
        worker=self.download_workers.get(spec.key)
        if worker:
            worker.completed.connect(lambda ok,msg,b=batch:self.ideogram_batch_download_done(b,ok,msg))

    def ideogram_batch_download_done(self,batch,ok,msg):
        if batch["cancelled"]:
            return
        if "paused" in msg.lower():
            batch["paused"]=True
            batch["label"].setText("Paused • partial download saved")
            batch["pause"].setText("Resume")
            batch["pause"].setEnabled(True)
            batch["button"].setText("Resume")
            batch["button"].setEnabled(True)
            batch["cancel"].setEnabled(True)
            return
        if not ok:
            batch["label"].setText(msg)
            batch["button"].setText("Resume")
            batch["button"].setEnabled(True)
            batch["pause"].setText("Resume")
            batch["pause"].setEnabled(True)
            batch["cancel"].setEnabled(False)
            return
        batch["current"]=None
        QTimer.singleShot(100,lambda:self.start_next_ideogram_download(batch["variant"]))

    def pause_ideogram_download(self, variant, pause_button):
        batch=self.ideogram_download_batches.get(variant.variant_id)
        specs={batch["current"].key} if batch and batch.get("current") else set()
        paused=False
        for key in specs:
            worker=self.download_workers.get(key)
            if worker and worker.isRunning():
                worker.pause()
                paused=True
        if paused:
            if batch:
                batch["paused"]=True
            pause_button.setText("Resume")
            pause_button.setEnabled(True)

    def cancel_ideogram_download(self, variant):
        batch=self.ideogram_download_batches.get(variant.variant_id)
        if batch:
            batch["cancelled"]=True
        specs={
            spec.key for spec in self.custom_models
            if spec.repo==variant.repository
            and spec.revision==variant.revision
            and spec.repository_layout
        }
        for key in specs:
            worker=self.download_workers.get(key)
            if worker and worker.isRunning():
                worker.cancel()

    def manage_huggingface_token(self):
        dialog=QDialog(self)
        dialog.setWindowTitle("Hugging Face Access Token")
        form=QFormLayout(dialog)
        token=QLineEdit()
        token.setEchoMode(QLineEdit.EchoMode.Password)
        token.setPlaceholderText("Fine-grained read token")
        saved=HF_TOKEN_PATH.is_file()
        note=QLabel("Token is protected with Windows DPAPI for this Windows account. It is sent only to huggingface.co and is not written to settings or logs.")
        note.setWordWrap(True)
        form.addRow("Read token",token)
        form.addRow(note)
        buttons=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
        forget=QPushButton("Forget Saved Token")
        forget.setEnabled(saved)
        buttons.addButton(forget,QDialogButtonBox.ButtonRole.ResetRole)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)

        def forget_token():
            try:
                clear_token(HF_TOKEN_PATH)
            except OSError as exc:
                QMessageBox.warning(dialog,"Could not remove token",str(exc))
                return
            token.clear()
            forget.setEnabled(False)
            self.statusBar().showMessage("Saved Hugging Face token removed.",8000)

        forget.clicked.connect(forget_token)
        if dialog.exec()==QDialog.Accepted:
            value=token.text().strip()
            if not value:
                QMessageBox.warning(self,"Token required","Enter a Hugging Face read token before saving.")
                return
            try:
                store_token(HF_TOKEN_PATH,value)
            except OSError as exc:
                QMessageBox.warning(self,"Could not save token",str(exc))
                return
            token.clear()
            self.statusBar().showMessage("Hugging Face token saved with Windows DPAPI.",8000)

    def _ideogram_dimensions_widget(self):
        widget=QWidget()
        row=QHBoxLayout(widget)
        row.setContentsMargins(0,0,0,0)
        row.addWidget(self.ideogram_width)
        row.addWidget(QLabel("×"))
        row.addWidget(self.ideogram_height)
        return widget

    def refresh_ideogram_settings(self,*_args):
        variant_ids={item.variant_id for item in IDEOGRAM_46_VARIANTS}
        selected=self.model_selector.currentData()
        enabled=selected in variant_ids
        self.ideogram_settings.setVisible(enabled)
        self.ideogram_settings.setEnabled(enabled)
        self.ideogram_width.setEnabled(enabled)
        self.ideogram_height.setEnabled(enabled)
        for widget in (getattr(self,"steps",None),getattr(self,"cfg_scale",None),getattr(self,"sampler",None),getattr(self,"scheduler",None),getattr(self,"negative",None),getattr(self,"photorealistic_mode",None),getattr(self,"lora_enabled",None),getattr(self,"lora_variant",None),getattr(self,"lora_strength",None),getattr(self,"base_quality",None),getattr(self,"flow_shift",None)):
            if widget is not None:
                widget.setEnabled(not enabled)
        self._update_model_status_hint()
        # Shared hardware/runtime controls remain available; family-specific
        # sampling, LoRA and output-size controls are disabled for Ideogram.
        self.ideogram_reference_size.setEnabled(bool(self.ideogram_reference_paths))
        probe=self._ideogram_runtime_probe
        if probe and probe.available:
            self.ideogram_runtime_status.setText(
                f"Runtime import probe passed • {probe.version} • backends: {', '.join(probe.backends)}. "
                "No model was loaded or executed."
            )
        elif self.engine_router.ideogram_runtime_manager.state_path.is_file():
            self.ideogram_runtime_status.setText("Runtime registered • probe required; model execution is untested")
        else:
            self.ideogram_runtime_status.setText("Runtime Required • model execution is not locally validated")

    def choose_ideogram_references(self):
        paths,_=QFileDialog.getOpenFileNames(
            self,
            "Choose Ideogram reference images",
            str(APP_DIR),
            "Images (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)",
        )
        if not paths:
            return
        self.ideogram_reference_paths=[Path(path).resolve() for path in paths]
        self.ideogram_reference_label.setText(
            f"{len(paths)} local reference image(s): " + ", ".join(Path(path).name for path in paths)
        )
        self.ideogram_reference_size.setEnabled(True)

    def manage_ideogram_safety_keys(self):
        dialog=QDialog(self)
        dialog.setWindowTitle("Ideogram Hive safety-screening credentials")
        form=QFormLayout(dialog)
        text_key=QLineEdit()
        visual_key=QLineEdit()
        text_key.setEchoMode(QLineEdit.EchoMode.Password)
        visual_key.setEchoMode(QLineEdit.EchoMode.Password)
        text_key.setPlaceholderText("Leave blank to keep saved value")
        visual_key.setPlaceholderText("Leave blank to keep saved value")
        note=QLabel(
            "Keys are stored with Windows DPAPI and never written to settings or logs. "
            "Enabling screening sends prompts, selected references and generated images to Hive. "
            "Generation remains blocked until both keys are present and you explicitly opt in."
        )
        note.setWordWrap(True)
        form.addRow("Text moderation key",text_key)
        form.addRow("Visual moderation key",visual_key)
        form.addRow(note)
        buttons=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
        clear=QPushButton("Forget both keys")
        clear.setEnabled(IDEOGRAM_HIVE_TEXT_TOKEN_PATH.is_file() or IDEOGRAM_HIVE_VISUAL_TOKEN_PATH.is_file())
        buttons.addButton(clear,QDialogButtonBox.ButtonRole.ResetRole)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)

        def forget_keys():
            try:
                clear_token(IDEOGRAM_HIVE_TEXT_TOKEN_PATH)
                clear_token(IDEOGRAM_HIVE_VISUAL_TOKEN_PATH)
            except OSError as exc:
                QMessageBox.warning(dialog,"Could not remove Hive keys",str(exc))
                return
            text_key.clear()
            visual_key.clear()
            clear.setEnabled(False)
            self.ideogram_safety_opt_in.setChecked(False)

        clear.clicked.connect(forget_keys)
        if dialog.exec()!=QDialog.Accepted:
            return
        try:
            if text_key.text().strip():
                store_token(IDEOGRAM_HIVE_TEXT_TOKEN_PATH,text_key.text())
            if visual_key.text().strip():
                store_token(IDEOGRAM_HIVE_VISUAL_TOKEN_PATH,visual_key.text())
            if not (IDEOGRAM_HIVE_TEXT_TOKEN_PATH.is_file() and IDEOGRAM_HIVE_VISUAL_TOKEN_PATH.is_file()):
                raise OSError("Both Hive moderation keys must be saved before enabling screening.")
        except OSError as exc:
            QMessageBox.warning(self,"Could not save Hive keys",str(exc))
            return
        text_key.clear()
        visual_key.clear()
        self.statusBar().showMessage("Hive keys saved with Windows DPAPI.",8000)

    def manage_ideogram_runtime(self):
        runtime_manager=self.engine_router.ideogram_runtime_manager
        python,_=QFileDialog.getOpenFileName(
            self,"Choose isolated Ideogram python.exe",str(runtime_manager.runtime_root),"python.exe (python.exe)"
        )
        if not python:
            return
        source=QFileDialog.getExistingDirectory(
            self,"Choose clean official Ideogram source checkout",str(runtime_manager.runtime_root)
        )
        if not source:
            return
        try:
            runtime_manager.register("ideogram46-user",Path(python),Path(source))
            runtime_manager.activate("ideogram46-user")
        except (IdeogramRuntimeError,OSError) as exc:
            QMessageBox.warning(self,"Ideogram runtime registration failed",str(exc))
            return
        self.ideogram_runtime_status.setText("Runtime registered • checking imports and backend capabilities…")
        worker=IdeogramRuntimeProbeWorker(runtime_manager)
        worker.completed.connect(self._ideogram_runtime_probe_done)
        worker.finished.connect(lambda:setattr(self,"_ideogram_runtime_probe_worker",None))
        self._ideogram_runtime_probe_worker=worker
        worker.start()

    def _ideogram_runtime_probe_done(self,probe):
        self._ideogram_runtime_probe=probe
        if probe.available:
            self.ideogram_runtime_status.setText(
                f"Runtime import probe passed • {probe.version} • backends: {', '.join(probe.backends)}. "
                "No model was loaded or executed."
            )
        else:
            self.ideogram_runtime_status.setText(f"Runtime probe failed: {probe.details}")
        self.refresh_models()


    def activate_custom_model(self,spec):

        if not spec.key.startswith("custom_"): return

        self.custom_models=[ModelFile(**{**item.__dict__,"active":item.key==spec.key}) if item.role==spec.role else item for item in self.custom_models]

        self.save_custom_models(); self.refresh_models(); self.statusBar().showMessage(f"{spec.label} is now active for {self.model_role_label(spec.role)}",7000)



    def remove_custom_model(self,spec):

        if not spec.key.startswith("custom_"): return

        if QMessageBox.question(self,"Remove model entry",f"Remove '{spec.label}' from this app? The model file itself will not be deleted.")!=QMessageBox.Yes: return

        self.custom_models=[item for item in self.custom_models if item.key!=spec.key]

        remaining=[i for i,item in enumerate(self.custom_models) if item.role==spec.role]

        if remaining and not any(self.custom_models[i].active for i in remaining):

            i=remaining[-1]; old=self.custom_models[i]; self.custom_models[i]=ModelFile(**{**old.__dict__,"active":True})

        self.save_custom_models(); self.refresh_models(); self.refresh_hardware()



    def relink_custom_model(self,spec):

        if not spec.key.startswith("custom_"): return

        path,_=QFileDialog.getOpenFileName(self,"Relink local model",str(Path.home()),"Model files (*.gguf *.safetensors *.pth *.pt *.ckpt *.bin *.onnx *.json);;All files (*.*)")

        if not path: return

        self.custom_models=[ModelFile(**{**item.__dict__,"local_path":path,"filename":Path(path).name,"label":f"{Path(path).stem} — {self.model_role_label(item.role)}"}) if item.key==spec.key else item for item in self.custom_models]

        self.save_custom_models(); self.refresh_models()



    @staticmethod

    def make_hardware_fingerprint(info):

        return "|".join((str(info.get("CPU","")),str(info.get("CPU cores","")),str(info.get("RAM total","")),str(info.get("GPU","")),str(info.get("VRAM",""))))



    @staticmethod

    def detect_system_concurrency_capacity(info):

        try: vram = float(str(info.get("VRAM", "0")).split()[0])

        except (ValueError, IndexError): vram = 0.0

        try: ram = float(str(info.get("RAM total", "0")).split()[0])

        except (ValueError, IndexError): ram = 0.0

        try: physical_cores = int(str(info.get("CPU cores", "4")).split()[0])

        except (ValueError, IndexError): physical_cores = 4



        has_gpu = bool(vram > 0 and "nvidia" in str(info.get("GPU", "")).lower())



        if vram >= 48 and ram >= 64:

            recommended = 3

            tier = "High-memory GPU (48GB+ VRAM)"

        elif vram >= 24:

            recommended = 2

            tier = "High-memory GPU (24GB+ VRAM)"

        elif vram > 0:

            recommended = 1

            tier = f"Single image task recommended ({vram:.0f}GB VRAM)"

        else:
            if ram >= 32 and physical_cores >= 8:
                recommended = 2
                tier = "CPU-only system (single task preferred)"
            elif ram >= 16 and physical_cores >= 4:
                recommended = 1
                tier = "CPU-only system (single task recommended)"
            else:
                recommended = 1
                tier = "Low-Spec PC / Basic CPU"



        return {

            "recommended": recommended,

            "tier": tier,

            "vram": vram,

            "ram": ram,

            "cores": physical_cores,

            "has_gpu": has_gpu,

        }



    @staticmethod

    def detect_recommended_profile(info):

        try: vram=float(str(info.get("VRAM","0")).split()[0])

        except (ValueError,IndexError): vram=0.0

        try: ram=float(str(info.get("RAM total","0")).split()[0])

        except (ValueError,IndexError): ram=0.0

        has_nvidia = bool(vram > 0 and "nvidia" in str(info.get("GPU", "")).lower())

        if has_nvidia and vram>=10: return "gpu_fast"

        if has_nvidia and vram>=6: return "balanced"

        if has_nvidia and vram>0: return "low_vram"

        return "cpu_only" if ram>=16 else "low_ram"



    @staticmethod

    def _parse_chat_ids(value):

        entries=[item for item in re.split(r"[,;\s]+",str(value or "").strip()) if item]

        if any(not (item.isdigit() or (item.startswith("-") and item[1:].isdigit())) for item in entries):

            raise ValueError("Chat IDs must be numbers separated by commas.")

        return list(dict.fromkeys(entries))



    def configured_telegram_chat_ids(self):

        if hasattr(self,"telegram_chat_ids_list"):

            return [self.telegram_chat_ids_list.item(i).data(Qt.UserRole) for i in range(self.telegram_chat_ids_list.count())]

        return self._parse_chat_ids(self.cfg.get("telegram_chat_ids") or self.cfg.get("telegram_chat_id",""))



    def add_telegram_chat_id(self, value=None, save=True):

        # QPushButton.clicked emits a checked bool; it is not the optional ID argument.

        if isinstance(value,bool): value=None

        raw=(value if value is not None else self.telegram_chat_id_entry.text()).strip()

        try: new_ids=self._parse_chat_ids(raw)

        except ValueError as exc:

            self.telegram_status.setText(str(exc)); return False

        if len(new_ids)!=1:

            self.telegram_status.setText("Add one numeric private Chat ID at a time."); return False

        chat_id=new_ids[0]

        if chat_id not in self.configured_telegram_chat_ids():

            item=QListWidgetItem(chat_id); item.setData(Qt.UserRole,chat_id); self.telegram_chat_ids_list.addItem(item)

        if value is None: self.telegram_chat_id_entry.clear()

        if save: self.save_telegram_settings()

        self.refresh_telegram_user_labels()

        return True



    def open_selected_telegram_user_folder(self):

        item = self.telegram_chat_ids_list.currentItem()

        if not item:
            QMessageBox.information(self, "Select User", "Please select a user from the access requests list first.")
            return

        chat_id = str(item.data(Qt.UserRole) or "").strip()

        if not chat_id: return

        try:

            folder = self.telegram_chat_image_dir(chat_id, None)

            folder.mkdir(parents=True, exist_ok=True)

            if os.name == "nt":

                os.startfile(str(folder))

            else:

                subprocess.run(["xdg-open", str(folder)])

        except Exception as exc:

            QMessageBox.warning(self, "Folder Error", f"Folder not found:\n{exc}")



    def remove_telegram_chat_id(self):

        row=self.telegram_chat_ids_list.currentRow()

        if row>=0:

            item=self.telegram_chat_ids_list.item(row); chat_id=str(item.data(Qt.UserRole) or "")

            if chat_id==self.telegram_admin_chat_id:

                self.telegram_status.setText("Clear or change the main administrator Chat ID before removing that account."); return

            item=self.telegram_chat_ids_list.takeItem(row); del item

            self.telegram_user_settings.pop(str(chat_id),None); self.telegram_consented_chat_ids.discard(str(chat_id)); self.save_telegram_settings()



    def _telegram_daily_limit_for(self,chat_id):

        if str(chat_id)==self.telegram_admin_chat_id: return None

        try: limit=int(self.telegram_user_settings.get(str(chat_id),{}).get("daily_limit",0))

        except (TypeError,ValueError): limit=0

        return limit if limit>0 else self.telegram_default_daily_limit



    def _telegram_used_today(self,chat_id):

        usage=self.telegram_daily_usage.get(str(chat_id),{})

        if usage.get("date")!=time.strftime("%Y-%m-%d",time.localtime()): return 0

        try: return max(0,int(usage.get("count",0)))

        except (TypeError,ValueError): return 0



    def refresh_telegram_user_labels(self):

        if not hasattr(self,"telegram_chat_ids_list"): return

        for index in range(self.telegram_chat_ids_list.count()):

            item=self.telegram_chat_ids_list.item(index); chat_id=str(item.data(Qt.UserRole) or "")

            name=str(self.telegram_user_settings.get(chat_id,{}).get("name","")).strip()

            limit=self._telegram_daily_limit_for(chat_id)

            label=(f"{name} · " if name else "")+chat_id+(" · Administrator · unlimited" if limit is None else f" · {self._telegram_used_today(chat_id)}/{limit} today")

            item.setText(label)



    def load_selected_telegram_user_limit(self,current=None,_previous=None):

        if not hasattr(self,"telegram_user_daily_limit"): return

        if current is None: self.telegram_user_daily_limit.setValue(0); return

        chat_id=str(current.data(Qt.UserRole) or "")

        try: override=int(self.telegram_user_settings.get(chat_id,{}).get("daily_limit",0))

        except (TypeError,ValueError): override=0

        self.telegram_user_daily_limit.setValue(max(0,min(1000,override)))



    def set_selected_telegram_user_limit(self):

        item=self.telegram_chat_ids_list.currentItem()

        if not item: self.telegram_status.setText("Select an authorized account first."); return

        chat_id=str(item.data(Qt.UserRole) or "")

        if chat_id==self.telegram_admin_chat_id:

            self.telegram_status.setText("The main administrator has no daily request limit."); return

        limit=self.telegram_user_daily_limit.value()

        settings=self.telegram_user_settings.setdefault(chat_id,{})

        if limit: settings["daily_limit"]=limit

        else: settings.pop("daily_limit",None)

        self.refresh_telegram_user_labels(); self.save_telegram_settings()



    def _open_telegram_people(self):
        toggle=getattr(self, "telegram_people_toggle", None)
        if toggle is not None and not toggle.isChecked():
            toggle.setChecked(True)

    def refresh_telegram_access_requests(self):

        if not hasattr(self,"telegram_access_requests_list"): return

        if self.telegram_access_requests:
            self._open_telegram_people()

        selected=self.telegram_access_requests_list.currentItem()

        selected_id=selected.data(Qt.UserRole) if selected else None

        self.telegram_access_requests_list.clear()

        for chat_id,record in sorted(self.telegram_access_requests.items(),key=lambda item:str(item[1].get("requested_at",""))):

            name=str(record.get("name") or "Telegram user").strip()

            stamp=str(record.get("requested_at") or "")

            label=f"{name} · {chat_id}"+(f" · {stamp}" if stamp else "")

            item=QListWidgetItem(label); item.setData(Qt.UserRole,chat_id); self.telegram_access_requests_list.addItem(item)

            if chat_id==selected_id: self.telegram_access_requests_list.setCurrentItem(item)



    def approve_telegram_access_request(self):

        item=self.telegram_access_requests_list.currentItem()

        if not item: self.telegram_status.setText("Select a pending request to approve or reject.")

        chat_id=str(item.data(Qt.UserRole) or "")

        if not re.fullmatch(r"\d{5,20}",chat_id): self.telegram_status.setText("keyword keyword keyword keyword Chat ID keyword."); return

        if chat_id not in self.configured_telegram_chat_ids():

            entry=QListWidgetItem(chat_id); entry.setData(Qt.UserRole,chat_id); self.telegram_chat_ids_list.addItem(entry)

        request=self.telegram_access_requests.get(chat_id,{})

        user_name=str(request.get("name") or "Telegram user")[:160]

        if request.get("name"): self.telegram_user_settings.setdefault(chat_id,{})["name"]=user_name

        self.telegram_access_requests.pop(chat_id,None)

        self.refresh_telegram_access_requests()

        try:

            self.refresh_telegram_user_labels()

            self.save_config()

        except Exception as exc:

            self.telegram_access_requests[chat_id]=request

            self.refresh_telegram_access_requests()

            self.telegram_status.setText(f"Failed to save approval: {exc}")

            self.telegram_status.setStyleSheet("font-weight:600;color:#e6a19b")

            return

        if self.telegram_worker and self.telegram_worker.isRunning():

            self.telegram_worker.set_allowed_chat_ids(self.configured_telegram_chat_ids())

            language=self.telegram_user_languages.get(chat_id,"ar")

            msg = "Your access request has been approved! You can now use the bot to generate images."

            self.telegram_worker.send_text(chat_id, msg)

            self.telegram_worker.send_home_menu(chat_id)

        self.telegram_status.setText(f"✅ keyword keywordApprove keyword keyword: {user_name} ({chat_id})")

        self.telegram_status.setStyleSheet("font-weight:700;color:#5fd38d")



    def approve_all_telegram_access_requests(self):

        if not self.telegram_access_requests:

            QMessageBox.information(self, "Join Requests", "No pending join requests to approve.")

            return

        total = len(self.telegram_access_requests)

        reply = QMessageBox.question(

            self,

            "Confirm Approve All",

            f"Are you sure you want to approve all {total} pending requests?\n\nAll of them will be granted instant access.",

            QMessageBox.Yes | QMessageBox.No,

            QMessageBox.Yes

        )

        if reply != QMessageBox.Yes: return

        pending = list(self.telegram_access_requests.items())

        self.telegram_access_requests.clear()

        for chat_id, record in pending:

            chat_id = str(chat_id).strip()

            if not re.fullmatch(r"\d{5,20}", chat_id): continue

            user_name = str(record.get("name") or "Telegram user")[:160]

            if chat_id not in self.configured_telegram_chat_ids():

                entry = QListWidgetItem(chat_id)

                entry.setData(Qt.UserRole, chat_id)

                self.telegram_chat_ids_list.addItem(entry)

            self.telegram_user_settings.setdefault(chat_id, {})["name"] = user_name

            self.telegram_consented_chat_ids.add(chat_id)

            if self.telegram_worker and self.telegram_worker.isRunning():
                language = self.telegram_user_languages.get(chat_id, "ar")
                msg = "Your access request has been approved! You can now use the bot to generate images."
                self.telegram_worker.send_home_menu(chat_id)

                self.telegram_worker.send_text(chat_id, msg)

        self.refresh_telegram_access_requests()

        self.refresh_telegram_user_labels()

        self.save_telegram_settings()

        if self.telegram_worker and self.telegram_worker.isRunning():

            self.telegram_worker.set_allowed_chat_ids(self.configured_telegram_chat_ids())

        self.telegram_status.setText(f"✅ Approved and activated all {total} users successfully.")

        self.telegram_status.setStyleSheet("font-weight:700;color:#5fd38d")

        QMessageBox.information(self, "Approved All", f"Approved {total} users successfully and notified them via Telegram.")



    def reject_telegram_access_request(self):

        item=self.telegram_access_requests_list.currentItem()

        if not item: self.telegram_status.setText("Select a pending access request first."); return

        chat_id=str(item.data(Qt.UserRole) or "")

        reason,ok=QInputDialog.getText(self,"Reject Telegram access request","Optional message to send to the requester:")

        if not ok: return

        self.telegram_access_requests.pop(chat_id,None)

        self.refresh_telegram_access_requests()

        self.save_telegram_settings()

        if self.telegram_worker and self.telegram_worker.isRunning():

            message="keyword Reject keyword keyword keyword keyword keyword keyword."

            if reason.strip(): message+="\nReason: "+reason.strip()[:1000]

            self.telegram_worker.send_text(chat_id,message)

        self.telegram_status.setText(f"Access request rejected for Chat ID {chat_id}.")



    def save_config(self):

        self.cfg.update({"engine": self.engine_path.text(), "model_dir": self.model_dir.text(),

                         "output_dir": self.output_dir.text(), "lora_enabled": self.lora_enabled.isChecked(),

                         "lora_variant": self.lora_variant.currentData(), "lora_strength": self.lora_strength.value(),

                         "base_quality": self.base_quality.currentData() if hasattr(self,"base_quality") else "base",

                         "width": self.width.value(), "height": self.height.value(), "steps": self.steps.value(),

                         "cfg": self.cfg_scale.value(), "flow_shift": self.flow_shift.value(), "seed": self.seed.text(),

                         "negative": self.negative.text(), "offload": self.offload.isChecked(),

                         "offline_translation_enabled": self.offline_translation.isChecked() if hasattr(self,"offline_translation") else bool(self.cfg.get("offline_translation_enabled",True)),

                         "selected_model": self.model_selector.currentData() if hasattr(self,"model_selector") else self.cfg.get("selected_model","moss"),

                         "quality_profile": self.quality_profile.currentData() if hasattr(self,"quality_profile") else self.cfg.get("quality_profile","standard"),

                         "aspect_ratio": self.aspect_selector.currentData() if hasattr(self,"aspect_selector") else self.cfg.get("aspect_ratio","1:1"),

                         "photorealistic_mode": self.photorealistic_mode.isChecked() if hasattr(self,"photorealistic_mode") else bool(self.cfg.get("photorealistic_mode",True)),

                         "performance_profile": self.profile_selector.currentData() if hasattr(self,"profile_selector") else self.cfg.get("performance_profile","auto"),

                         "hardware_fingerprint": self.hardware_fingerprint,

                         "cpu_threads": self.cpu_threads.value() if hasattr(self,"cpu_threads") else int(self.cfg.get("cpu_threads",0)),

                         "params_backend": self.params_backend.currentData() if hasattr(self,"params_backend") else self.cfg.get("params_backend","auto"),

                         "mmap_models": self.mmap_models.isChecked() if hasattr(self,"mmap_models") else bool(self.cfg.get("mmap_models",False)),

                         "compute_backend": self.compute_backend.currentData() if hasattr(self,"compute_backend") else self.cfg.get("compute_backend","auto"),

                         "execution_mode": self.execution_mode.currentData() if hasattr(self,"execution_mode") else self.cfg.get("execution_mode",self.cfg.get("compute_backend","auto")),

                         "model_task_filter": self.task_filter.currentData() if hasattr(self,"task_filter") else self.cfg.get("model_task_filter","image"),

                         "telegram_chat_id": ", ".join(self.configured_telegram_chat_ids()) if hasattr(self,"telegram_chat_ids_list") else self.cfg.get("telegram_chat_id",""),

                         "telegram_chat_ids": self.configured_telegram_chat_ids() if hasattr(self,"telegram_chat_ids_list") else self.cfg.get("telegram_chat_ids",[]),

                         "telegram_output_dir": self.telegram_output_dir.text().strip() if hasattr(self,"telegram_output_dir") else self.cfg.get("telegram_output_dir",str(APP_DIR/"telegram_images")),

                         "telegram_inbox_dir": self.telegram_inbox_dir.text().strip() if hasattr(self,"telegram_inbox_dir") else self.cfg.get("telegram_inbox_dir",str(APP_DIR/"telegram_inbox")),

                         "telegram_model": self.telegram_model.currentData() if hasattr(self,"telegram_model") else self.cfg.get("telegram_model","moss"),

                         "telegram_quality": self.telegram_quality.currentData() if hasattr(self,"telegram_quality") else self.cfg.get("telegram_quality","standard"),

                         "telegram_user_settings": self.telegram_user_settings,

                         "telegram_admin_chat_id": self.telegram_admin_entry.text().strip() if hasattr(self,"telegram_admin_entry") else self.telegram_admin_chat_id,

                         "telegram_user_languages": self.telegram_user_languages,

                         "telegram_daily_limit": self.telegram_daily_limit.value() if hasattr(self,"telegram_daily_limit") else self.telegram_default_daily_limit,

                         "telegram_daily_usage": self.telegram_daily_usage,

                         "telegram_access_requests": self.telegram_access_requests,

                         "telegram_consented_chat_ids": sorted(self.telegram_consented_chat_ids),

                         "telegram_keep_awake": self.telegram_keep_awake.isChecked() if hasattr(self,"telegram_keep_awake") else bool(self.cfg.get("telegram_keep_awake",False)),

                         "telegram_safety_watchdog": self.telegram_safety_checkbox.isChecked() if hasattr(self,"telegram_safety_checkbox") else self.telegram_safety_enabled,

                         "telegram_safety_memory_limit": self.telegram_safety_memory.value() if hasattr(self,"telegram_safety_memory") else self.telegram_safety_memory_limit,

                         "telegram_safety_free_gb": self.telegram_safety_disk.value() if hasattr(self,"telegram_safety_disk") else self.telegram_safety_free_gb,

                         "telegram_autostart": self.telegram_autostart.isChecked() if hasattr(self,"telegram_autostart") else bool(self.cfg.get("telegram_autostart",False)),

                         "legal_use_confirmed": self.legal_ack.isChecked() if hasattr(self,"legal_ack") else bool(self.cfg.get("legal_use_confirmed",False)),

                         "ideogram_safety_opt_in": self.ideogram_safety_opt_in.isChecked() if hasattr(self,"ideogram_safety_opt_in") else bool(self.cfg.get("ideogram_safety_opt_in",False)),

                         "performance_settings_version": 3})

        tmp=CONFIG_PATH.with_suffix(".json.tmp")

        tmp.write_text(json.dumps(self.cfg, ensure_ascii=False, indent=2), encoding="utf-8")

        tmp.replace(CONFIG_PATH)



    def open_library_folder(self):

        target = Path(self.output_dir.text()).resolve()

        target.mkdir(parents=True, exist_ok=True)

        if os.name == "nt":

            os.startfile(str(target))

        else:

            QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))



    def make_generate(self):

        # One scrollable column. The preview sits at the bottom, so small
        # windows scroll instead of clipping the controls.
        root = QWidget(); outer = QVBoxLayout(root); outer.setContentsMargins(5,5,5,5); outer.setSpacing(6)

        left_content=QWidget(); left=QVBoxLayout(left_content); left.setContentsMargins(0,0,0,0)

        left_scroll=QScrollArea(); left_scroll.setWidgetResizable(True); left_scroll.setFrameShape(QFrame.NoFrame); left_scroll.setWidget(left_content)

        outer.addWidget(left_scroll,1)

        prompt_card = card(); pl = QVBoxLayout(prompt_card); pl.setContentsMargins(8,7,8,7); pl.setSpacing(4)

        pl.addWidget(QLabel("1. Describe your image or edit"))

        self.prompt = QTextEdit(); self.prompt.setPlaceholderText("Describe the image you want, or explain how to edit the attached image..."); self.prompt.setMinimumHeight(68); self.prompt.setMaximumHeight(110); self.prompt.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred); pl.addWidget(self.prompt)

        prompt_tools=QGridLayout(); paste_prompt=QPushButton("Paste from Clipboard"); paste_prompt.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed); paste_prompt.clicked.connect(self.paste_prompt); copy_prompt=QPushButton("Copy Prompt"); copy_prompt.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed); copy_prompt.clicked.connect(lambda:QApplication.clipboard().setText(self.prompt.toPlainText())); clear_prompt=QPushButton("Clear Prompt ×"); clear_prompt.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed); clear_prompt.setToolTip("Clear all text in the prompt field"); clear_prompt.clicked.connect(self.prompt.clear); prompt_tools.addWidget(paste_prompt,0,0); prompt_tools.addWidget(copy_prompt,0,1); prompt_tools.addWidget(clear_prompt,0,2); pl.addLayout(prompt_tools)

        pl.addWidget(QLabel("2. Add a source image to edit (optional)"))

        attachment_row=QGridLayout(); self.edit_source_btn=QPushButton("Add Image / Choose from Library"); self.edit_source_btn.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed); self.edit_source_btn.clicked.connect(self.choose_edit_source); self.clear_edit_source_btn=QPushButton("Remove Image"); self.clear_edit_source_btn.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed); self.clear_edit_source_btn.clicked.connect(self.clear_edit_source); self.edit_source_label=QLabel("No source image attached — text-to-image mode"); self.edit_source_label.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred); attachment_row.addWidget(self.edit_source_btn,0,0); attachment_row.addWidget(self.clear_edit_source_btn,0,1); pl.addLayout(attachment_row); pl.addWidget(self.edit_source_label)

        edit_model_hint=QLabel("With Ideogram selected, an attached image becomes a reference for editing."); edit_model_hint.setWordWrap(True); edit_model_hint.setStyleSheet("color:#adb8c8"); pl.addWidget(edit_model_hint)

        self.offline_translation=QCheckBox("Translate Arabic prompts locally (offline)"); self.offline_translation.setChecked(bool(self.cfg.get("offline_translation_enabled",True))); self.offline_translation.setToolTip("Arabic prompts are translated on this computer; the English translation stays hidden."); pl.addWidget(self.offline_translation)

        pl.addWidget(QLabel("Negative prompt (optional)")); self.negative = QLineEdit(self.cfg.get("negative", "")); self.negative.setPlaceholderText("Elements to exclude"); pl.addWidget(self.negative)

        self.photorealistic_mode=QCheckBox("Photorealistic output guidance"); self.photorealistic_mode.setChecked(bool(self.cfg.get("photorealistic_mode",True))); self.photorealistic_mode.setToolTip("Adds hidden English photography guidance and common artifact exclusions without increasing generation steps."); pl.addWidget(self.photorealistic_mode)

        task_row=QHBoxLayout(); task_row.addWidget(QLabel("Model list")); self.task_filter=QComboBox()
        for _label,_key in FILTER_LABELS: self.task_filter.addItem(_label,_key)
        self.task_filter.setCurrentIndex(max(0,self.task_filter.findData(self.cfg.get("model_task_filter",FILTER_IMAGE))))
        task_row.addWidget(self.task_filter,1); pl.addLayout(task_row)
        self.task_filter.currentIndexChanged.connect(self._on_task_filter)

        selector_row=QHBoxLayout(); selector_row.addWidget(QLabel("Model")); self.model_selector=QComboBox()
        selector_row.addWidget(self.model_selector,1); pl.addLayout(selector_row)
        self.model_selector.currentIndexChanged.connect(self.apply_model_defaults)
        self.model_selector.currentIndexChanged.connect(lambda *_a:self._update_model_status_hint())
        self._populate_model_selector(initial=True)

        self.selected_model_hint=QLabel()
        self.selected_model_hint.setWordWrap(True)
        self.selected_model_hint.setStyleSheet("color:#aebbd0;font-size:9pt;padding:2px 4px")
        pl.addWidget(self.selected_model_hint)

        quality_row=QHBoxLayout(); quality_row.addWidget(QLabel("Image quality")); self.quality_profile=QComboBox()
        for _label,_key,_size,_steps in QUALITY_PRESETS: self.quality_profile.addItem(_label,_key)
        self.quality_profile.setCurrentIndex(max(0,self.quality_profile.findData(self.cfg.get("quality_profile","standard"))))
        quality_row.addWidget(self.quality_profile,1); pl.addLayout(quality_row)
        self.quality_profile.currentIndexChanged.connect(self.apply_quality_preset)

        aspect_row=QHBoxLayout(); aspect_row.addWidget(QLabel("Aspect ratio")); self.aspect_selector=QComboBox()
        for _label,_aw,_ah in ASPECT_RATIOS: self.aspect_selector.addItem(_label,f"{_aw}:{_ah}")
        self.aspect_selector.setCurrentIndex(max(0,self.aspect_selector.findData(str(self.cfg.get("aspect_ratio","1:1")))))
        aspect_row.addWidget(self.aspect_selector,1); pl.addLayout(aspect_row)
        self.aspect_selector.currentIndexChanged.connect(self.apply_aspect_ratio)

        settings_row=QHBoxLayout(); settings_row.addWidget(QLabel("Resolution")); self.width=self._spin(1024,256,8192,16); self.height=self._spin(1024,256,8192,16); settings_row.addWidget(self.width); settings_row.addWidget(QLabel("×")); settings_row.addWidget(self.height); pl.addLayout(settings_row)

        params_row=QHBoxLayout(); params_row.addWidget(QLabel("Steps")); self.steps=self._spin(30,1,200,1); params_row.addWidget(self.steps); params_row.addWidget(QLabel("CFG scale")); self.cfg_scale=self._spin(7.0,0.0,30.0,0.1); params_row.addWidget(self.cfg_scale); pl.addLayout(params_row)

        sampler_row=QHBoxLayout(); sampler_row.addWidget(QLabel("Sampler")); self.sampler=QComboBox(); self.sampler.addItems(["euler","euler_a","heun","dpm++2s_a","dpm++2m","dpm++2m_sde","ddim"]); sampler_row.addWidget(self.sampler,1); pl.addLayout(sampler_row)
        scheduler_row=QHBoxLayout(); scheduler_row.addWidget(QLabel("Scheduler")); self.scheduler=QComboBox(); self.scheduler.addItems(["simple","sgm_uniform","karras","exponential","beta","linear"]); scheduler_row.addWidget(self.scheduler,1); pl.addLayout(scheduler_row)

        seed_row=QHBoxLayout(); seed_row.addWidget(QLabel("Seed")); self.seed=QLineEdit(str(self.cfg.get("seed","-1"))); seed_row.addWidget(self.seed,1); pl.addLayout(seed_row)

        profile_row=QHBoxLayout(); profile_row.addWidget(QLabel("Performance profile")); self.profile_selector=QComboBox()
        for _lbl,_key in [("Auto (recommended)","auto"),("Best quality","best"),("Balanced","balanced"),("Fastest","fast"),("Lowest memory","low_memory")]: self.profile_selector.addItem(_lbl,_key)
        self.profile_selector.setCurrentIndex(max(0,self.profile_selector.findData(self.cfg.get("performance_profile","auto"))))
        profile_row.addWidget(self.profile_selector,1); pl.addLayout(profile_row)

        exec_row=QHBoxLayout(); exec_row.addWidget(QLabel("Execution mode")); self.execution_mode=QComboBox()
        for _label,_key in EXECUTION_MODES: self.execution_mode.addItem(_label,_key)
        _saved_mode=str(self.cfg.get("execution_mode",self.cfg.get("compute_backend","auto")))
        if self.execution_mode.findData(_saved_mode)<0: _saved_mode="auto"
        self.execution_mode.setCurrentIndex(max(0,self.execution_mode.findData(_saved_mode)))
        self.compute_backend=self.execution_mode
        exec_row.addWidget(self.execution_mode,1); pl.addLayout(exec_row)
        self.execution_mode.currentIndexChanged.connect(lambda *_a:self._update_model_status_hint())

        advanced_row=QHBoxLayout(); self.advanced_button=QPushButton("Advanced settings ▸"); self.advanced_button.setCheckable(True); advanced_row.addWidget(self.advanced_button); pl.addLayout(advanced_row)

        advanced_content=QWidget(); adv=QVBoxLayout(advanced_content); adv.setContentsMargins(0,2,0,2); adv.setSpacing(4); advanced_content.setVisible(False); self.advanced_content=advanced_content

        self.lora_enabled=QCheckBox("Enable MOSS LoRA"); self.lora_enabled.setChecked(bool(self.cfg.get("lora_enabled",True))); adv.addWidget(self.lora_enabled)
        lora_row=QHBoxLayout(); lora_row.addWidget(QLabel("LoRA")); self.lora_variant=QComboBox(); self.lora_variant.addItem("Alternative 1750 LoRA","alt"); self.lora_variant.addItem("Original LoRA","original"); self.lora_variant.setCurrentIndex(0 if self.cfg.get("lora_variant","alt")=="alt" else 1); lora_row.addWidget(self.lora_variant,1); adv.addLayout(lora_row)
        strength_row=QHBoxLayout(); strength_row.addWidget(QLabel("LoRA strength")); self.lora_strength=self._spin(0.8,0.0,2.0,0.05); strength_row.addWidget(self.lora_strength); adv.addLayout(strength_row)

        video_row=QHBoxLayout(); video_row.addWidget(QLabel("Video frames")); self.video_frames=self._spin(int(self.cfg.get("video_frames",33)),5,121,4); video_row.addWidget(self.video_frames); video_row.addWidget(QLabel("Video FPS")); self.video_fps=self._spin(int(self.cfg.get("video_fps",16)),4,30,1); video_row.addWidget(self.video_fps); adv.addLayout(video_row)

        self.base_quality=QComboBox(); self.base_quality.addItem("MOSS Q4_K_S (smaller, faster)","base"); self.base_quality.addItem("MOSS Q8_0 (better quality)","base_q8"); self.base_quality.setCurrentIndex(1 if self.cfg.get("base_quality","base")=="base_q8" else 0); adv.addWidget(QLabel("MOSS base quality")); adv.addWidget(self.base_quality)

        flow_row=QHBoxLayout(); flow_row.addWidget(QLabel("Flow shift")); self.flow_shift=self._spin(3.0,0.0,10.0,0.1); flow_row.addWidget(self.flow_shift); adv.addLayout(flow_row)

        self.offload=QCheckBox("CPU offload (use system RAM for large models)"); self.offload.setChecked(bool(self.cfg.get("offload",True))); adv.addWidget(self.offload)

        threads_row=QHBoxLayout(); threads_row.addWidget(QLabel("CPU threads")); self.cpu_threads=self._spin(int(self.cfg.get("cpu_threads",0)),0,64,1); threads_row.addWidget(self.cpu_threads); adv.addLayout(threads_row)

        backend_row=QHBoxLayout(); backend_row.addWidget(QLabel("Weights")); self.params_backend=QComboBox()
        for _value in ("auto","f16","f32","q8_0"): self.params_backend.addItem(_value,_value)
        self.params_backend.setCurrentIndex(max(0,self.params_backend.findText(str(self.cfg.get("params_backend","auto"))))); backend_row.addWidget(self.params_backend,1); adv.addLayout(backend_row)

        self.mmap_models=QCheckBox("Memory-map model files"); self.mmap_models.setChecked(bool(self.cfg.get("mmap_models",False))); adv.addWidget(self.mmap_models)

        pl.addWidget(advanced_content)

        self.advanced_button.toggled.connect(lambda on,btn=self.advanced_button,panel=advanced_content:(panel.setVisible(on),btn.setText("Advanced settings ▾" if on else "Advanced settings ▸")))

        self._wire_generate_controls()

        self.ideogram_settings=QGroupBox("Ideogram 4.6 options ▸")
        self.ideogram_settings.setCheckable(True)
        self.ideogram_settings.setChecked(False)
        self.ideogram_settings.setStyleSheet("QGroupBox::indicator { width:0; height:0; }")
        ideogram_layout=QFormLayout(self.ideogram_settings)
        ideogram_layout.setContentsMargins(14,10,14,10)
        self.ideogram_width=self.spin(1024,256,8192,16)
        self.ideogram_height=self.spin(1024,256,8192,16)
        self.ideogram_reference_size=QCheckBox("Match reference-image size")
        self.ideogram_magic_prompt=QCheckBox("Local Magic Prompt expansion")
        self.ideogram_magic_prompt.setChecked(True)
        self.ideogram_snapback=QCheckBox("Enable snapback")
        self.ideogram_snapback.setChecked(True)
        self.ideogram_reference_paths=[]
        self.ideogram_reference_label=QLabel("No local reference images selected")
        self.ideogram_reference_label.setWordWrap(True)
        choose_references=QPushButton("Choose multiple reference images...")
        choose_references.clicked.connect(self.choose_ideogram_references)
        reference_row=QHBoxLayout()
        reference_row.addWidget(choose_references)
        reference_row.addWidget(self.ideogram_reference_label,1)
        reference_widget=QWidget()
        reference_widget.setLayout(reference_row)
        self.ideogram_safety_opt_in=QCheckBox("Allow external Hive screening (sends prompt, references and output)")
        self.ideogram_safety_opt_in.setChecked(bool(self.cfg.get("ideogram_safety_opt_in",False)))
        self.ideogram_safety_opt_in.toggled.connect(self.save_config)
        safety_row=QHBoxLayout()
        safety_row.addWidget(self.ideogram_safety_opt_in)
        manage_hive=QPushButton("Manage DPAPI-protected Hive keys...")
        manage_hive.clicked.connect(self.manage_ideogram_safety_keys)
        safety_row.addWidget(manage_hive)
        safety_widget=QWidget()
        safety_widget.setLayout(safety_row)
        self.ideogram_runtime_status=QLabel("Engine: bundled sd-cli supports Ideogram 4.6 editing (multi-reference). License: free for businesses under US$1M/year; no hosting/API resale without a separate Ideogram agreement.")
        self.ideogram_license_note=QLabel("Commercial note: you may sell the app below US$1M/year revenue. You may not offer Ideogram as a hosted API/service. Gated weights need the user's own Hugging Face agreement.")
        self.ideogram_license_note.setWordWrap(True)
        self.ideogram_license_note.setStyleSheet("color:#ffbf69;font-size:11px;")
        self.ideogram_runtime_status.setWordWrap(True)
        manage_runtime=QPushButton("Register / probe existing D: runtime...")
        manage_runtime.clicked.connect(self.manage_ideogram_runtime)
        ideogram_layout.addRow("Output width / height",self._ideogram_dimensions_widget())
        ideogram_layout.addRow("References",reference_widget)
        ideogram_layout.addRow("",self.ideogram_reference_size)
        ideogram_layout.addRow("",self.ideogram_magic_prompt)
        ideogram_layout.addRow("",self.ideogram_snapback)
        ideogram_layout.addRow("Safety and privacy",safety_widget)
        ideogram_layout.addRow("Runtime",self.ideogram_runtime_status)
        ideogram_layout.addRow("",manage_runtime)
        ideogram_layout.addRow("License",self.ideogram_license_note)
        self.ideogram_settings.setVisible(False)
        self.ideogram_settings.toggled.connect(lambda opened,box=self.ideogram_settings:box.setTitle("Ideogram 4.6 options ▾" if opened else "Ideogram 4.6 options ▸"))
        pl.addWidget(self.ideogram_settings)
        self.model_selector.currentIndexChanged.connect(self.refresh_ideogram_settings)
        self.refresh_ideogram_settings()

        left.addWidget(prompt_card)

        progress_row=QVBoxLayout(); progress_row.setSpacing(3)

        self.progress_bar=QProgressBar(); self.progress_bar.setRange(0,100); self.progress_bar.setValue(0); self.progress_bar.setTextVisible(True); self.progress_bar.setMaximumHeight(18); self.progress_bar.setFormat("Idle")

        self.progress_bar.setStyleSheet("QProgressBar{background:#0d1119;border:1px solid #343b49;border-radius:5px;color:#dfe7f2;font-size:10px;font-weight:700;text-align:center;} QProgressBar::chunk{background:#7f91b0;border-radius:4px;}")

        progress_row.addWidget(self.progress_bar)

        self.progress_label=QLabel("Idle"); self.progress_label.setStyleSheet("color:#aebbd0;font-size:11px;"); self.progress_label.setTextInteractionFlags(Qt.TextSelectableByMouse); progress_row.addWidget(self.progress_label)

        actions=QHBoxLayout(); self.generate_btn=QPushButton("Generate Image"); self.generate_btn.setObjectName("primary"); self.generate_btn.clicked.connect(lambda _checked=False:self.generate())

        self.cancel_btn=QPushButton("Cancel"); self.cancel_btn.setEnabled(False); self.cancel_btn.clicked.connect(self.cancel_generation)

        actions.addWidget(self.generate_btn); actions.addWidget(self.cancel_btn); left.addLayout(actions)

        left.addLayout(progress_row)

        self.status=QLabel("Ready"); self.status.setFixedHeight(28); self.status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed); self.status.setTextInteractionFlags(Qt.TextSelectableByMouse); left.addWidget(self.status)

        self.elapsed_label=QLabel("Elapsed: 00:00:00"); self.elapsed_label.setStyleSheet("color:#a9d2ad;font-weight:600"); left.addWidget(self.elapsed_label)

        utility=QHBoxLayout(); self.rerun_btn=QPushButton("Regenerate with Same Seed"); self.rerun_btn.clicked.connect(self.regenerate_same_seed); utility.addWidget(self.rerun_btn)
        left.addLayout(utility)

        preview=card(); pv=QVBoxLayout(preview); pv.addWidget(QLabel("Preview")); self.preview=QLabel("Your image will appear here"); self.preview.setAlignment(Qt.AlignCenter); self.preview.setScaledContents(False); self.preview.setMinimumSize(200,180); self.preview.setMaximumHeight(300); self.preview.setStyleSheet("background:#0d1119;border-radius:8px;color:#7f8ba1;"); self.preview.mouseDoubleClickEvent=lambda e:self.open_current()

        pv.addWidget(self.preview,1); self.output_label=QLabel("Generated images are archived locally and can be requested through Telegram"); pv.addWidget(self.output_label)

        output_row=QHBoxLayout()

        self.output_dir=QLineEdit(str(APP_DIR/"library"))

        self.output_dir.setReadOnly(True)

        output_pick=QPushButton("Choose..."); output_pick.clicked.connect(self.pick_output); output_row.addWidget(self.output_dir,1); output_row.addWidget(output_pick); pv.addLayout(output_row)

        legal_row=QHBoxLayout(); self.legal_ack=QCheckBox("I confirm lawful use of generated content on this computer"); self.legal_ack.setChecked(bool(self.cfg.get("legal_use_confirmed",False))); legal_row.addWidget(self.legal_ack); pv.addLayout(legal_row)
        self.legal_ack.toggled.connect(self.save_config)

        left.addWidget(preview)

        left.addStretch(1)

        return root



    # ---- restored model-page helpers (lost in a bad edit) ----
    def spin(self, value, lo, hi, step):
        # Integer or decimal spin box. Step below 1 means decimal.
        if isinstance(step, float) and step < 1:
            box = QDoubleSpinBox(); box.setDecimals(2)
        else:
            box = QSpinBox()
        box.setRange(lo, hi); box.setValue(value); box.setSingleStep(step)
        box.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        return box

    def _spin(self, value, lo, hi, step):
        return self.spin(value, lo, hi, step)

    def _wire_generate_controls(self):
        # Every change in the generate page writes one config save. Guarded
        # with hasattr so building the window never crashes on a missing box.
        def _save(*_a):
            try:
                self.save_config()
            except Exception:
                pass
        for _w, _sig in (
            (getattr(self, "width", None), "valueChanged"),
            (getattr(self, "height", None), "valueChanged"),
            (getattr(self, "steps", None), "valueChanged"),
            (getattr(self, "cfg_scale", None), "valueChanged"),
            (getattr(self, "flow_shift", None), "valueChanged"),
            (getattr(self, "lora_strength", None), "valueChanged"),
            (getattr(self, "cpu_threads", None), "valueChanged"),
        ):
            if _w is not None:
                getattr(_w, _sig).connect(_save)
        for _w in (getattr(self, "sampler", None), getattr(self, "scheduler", None),
                   getattr(self, "lora_variant", None), getattr(self, "base_quality", None),
                   getattr(self, "profile_selector", None), getattr(self, "params_backend", None),
                   getattr(self, "compute_backend", None)):
            if _w is not None:
                _w.currentIndexChanged.connect(_save)
        for _w in (getattr(self, "lora_enabled", None), getattr(self, "offload", None),
                   getattr(self, "mmap_models", None), getattr(self, "speed_mode", None),
                   getattr(self, "photorealistic_mode", None), getattr(self, "offline_translation", None)):
            if _w is not None:
                _w.toggled.connect(_save)
        if getattr(self, "seed", None) is not None:
            self.seed.editingFinished.connect(_save)
        if getattr(self, "negative", None) is not None:
            self.negative.editingFinished.connect(_save)
        if getattr(self, "quality_profile", None) is not None:
            self.quality_profile.currentIndexChanged.connect(_save)
        if getattr(self, "aspect_selector", None) is not None:
            self.aspect_selector.currentIndexChanged.connect(_save)
        if getattr(self, "lora_variant", None) is not None:
            self.lora_variant.currentIndexChanged.connect(lambda *_a: self.lora_defaults())

    def apply_performance_profile(self, initial=False):
        # Set generation defaults from the detected hardware. Values stay
        # user-editable afterwards; this only runs on first start per machine.
        try:
            info = hardware_snapshot()
        except Exception:
            return
        try:
            vram = float(str(info.get("VRAM", "0")).split()[0])
        except (ValueError, IndexError):
            vram = 0.0
        try:
            ram = float(str(info.get("RAM total", "0")).split()[0])
        except (ValueError, IndexError):
            ram = 0.0
        try:
            cores_text = str(info.get("CPU cores", "4"))
            physical = int(cores_text.split()[0])
        except (ValueError, IndexError):
            physical = 4
        profile = getattr(self, "recommended_profile", "") or "cpu_only"
        gpu_engine = ("cuda" in str(self.cfg.get("engine", "")).lower())

        def _set(widget, value):
            try:
                if widget is not None:
                    widget.setValue(value)
            except Exception:
                pass

        def _set_text(widget, value):
            try:
                if widget is not None:
                    idx = widget.findText(str(value))
                    if idx >= 0:
                        widget.setCurrentIndex(idx)
            except Exception:
                pass

        if profile == "gpu_fast":
            _set(getattr(self, "steps", None), 30)
            _set(getattr(self, "cfg_scale", None), 7.0)
            if hasattr(self, "offload"):
                self.offload.setChecked(False)
            _set(getattr(self, "cpu_threads", None), max(0, physical))
            _set_text(getattr(self, "params_backend", None), "auto")
            _set_text(getattr(self, "compute_backend", None), "auto")
        elif profile == "balanced":
            _set(getattr(self, "steps", None), 24)
            _set(getattr(self, "cfg_scale", None), 7.0)
            if hasattr(self, "offload"):
                self.offload.setChecked(vram < 8)
            _set(getattr(self, "cpu_threads", None), max(0, physical))
            _set_text(getattr(self, "params_backend", None), "auto")
            _set_text(getattr(self, "compute_backend", None), "auto")
        elif profile == "low_vram":
            _set(getattr(self, "steps", None), 20)
            _set(getattr(self, "cfg_scale", None), 6.0)
            if hasattr(self, "offload"):
                self.offload.setChecked(True)
            _set(getattr(self, "cpu_threads", None), max(0, physical))
            _set_text(getattr(self, "params_backend", None), "auto")
            _set_text(getattr(self, "compute_backend", None), "auto")
        elif profile == "cpu_only":
            _set(getattr(self, "steps", None), 16)
            _set(getattr(self, "cfg_scale", None), 6.0)
            if hasattr(self, "offload"):
                self.offload.setChecked(True)
            _set(getattr(self, "cpu_threads", None), max(0, physical))
            _set_text(getattr(self, "params_backend", None), "auto")
            _set_text(getattr(self, "compute_backend", None), "cpu" if not gpu_engine else "auto")
        else:  # low_ram
            _set(getattr(self, "steps", None), 12)
            _set(getattr(self, "cfg_scale", None), 6.0)
            if hasattr(self, "offload"):
                self.offload.setChecked(True)
            _set(getattr(self, "cpu_threads", None), max(0, max(1, physical // 2)))
            _set_text(getattr(self, "params_backend", None), "auto")
            _set_text(getattr(self, "compute_backend", None), "cpu" if not gpu_engine else "auto")
        if not initial:
            try:
                self.save_config()
            except Exception:
                pass


    def _quality_preset(self):
        key = self.quality_profile.currentData() if hasattr(self, "quality_profile") else "standard"
        return next((p for p in QUALITY_PRESETS if p[1] == key), QUALITY_PRESETS[2])

    def _aspect_ratio(self):
        data = self.aspect_selector.currentData() if hasattr(self, "aspect_selector") else "1:1"
        for _label, w, h in ASPECT_RATIOS:
            if f"{w}:{h}" == data:
                return w, h
        return 1, 1

    def apply_aspect_ratio(self, *_a):
        # Keep the chosen steps, only recompute width and height.
        self.apply_quality_preset(keep_steps=True)

    def apply_quality_preset(self, *_a, keep_steps=False):
        # Quality sets a base size and a step count. Fast models keep their own
        # step count and the Wan video family keeps its own frame size.
        _label, _key, base, preset_steps = self._quality_preset()
        sel = self.model_selector.currentData() if hasattr(self, "model_selector") else None
        suite = next((s for s in MODEL_SUITES if s.get("id") == sel or s.get("family") == sel), None)
        if hasattr(self, "width") and hasattr(self, "height") and sel != "wan22_i2v":
            aw, ah = self._aspect_ratio()
            span = max(aw, ah)
            try:
                self.width.setValue(max(256, int(round(base * aw / span / 16)) * 16))
                self.height.setValue(max(256, int(round(base * ah / span / 16)) * 16))
            except Exception:
                pass
        if not keep_steps and hasattr(self, "steps"):
            steps = int(suite["steps"]) if suite and suite.get("steps") else int(preset_steps)
            try:
                self.steps.setValue(steps)
            except Exception:
                pass
        try:
            self.save_config()
        except Exception:
            pass

    def apply_model_defaults(self, initial=False):
        # Per-family defaults when the user switches model on the generate page.
        sel = self.model_selector.currentData() if hasattr(self, "model_selector") else None
        if sel is None:
            return
        suite = next((s for s in MODEL_SUITES if s.get("id") == sel or s.get("family") == sel), None)
        def _set_spin(widget, value):
            try:
                if widget is not None:
                    widget.setValue(value)
            except Exception:
                pass
        if suite is not None:
            if suite.get("width") and suite.get("height"):
                _set_spin(getattr(self, "width", None), int(suite["width"]))
                _set_spin(getattr(self, "height", None), int(suite["height"]))
            if suite.get("frames"):
                _set_spin(getattr(self, "video_frames", None), int(suite["frames"]))
            if suite.get("fps"):
                _set_spin(getattr(self, "video_fps", None), int(suite["fps"]))
            if suite.get("steps"):
                _set_spin(getattr(self, "steps", None), int(suite["steps"]))
            if suite.get("cfg") is not None:
                _set_spin(getattr(self, "cfg_scale", None), float(suite["cfg"]))
        elif sel == "qwen_edit":
            _set_spin(getattr(self, "cfg_scale", None), 2.5)
        elif sel in SDXL_MODEL_KEYS:
            _set_spin(getattr(self, "cfg_scale", None), 5.0)
            try:
                if hasattr(self, "sampler"):
                    idx = self.sampler.findText("dpm++2m_sde")
                    if idx >= 0:
                        self.sampler.setCurrentIndex(idx)
            except Exception:
                pass
        if not initial:
            try:
                self.save_config()
            except Exception:
                pass
        if hasattr(self, "quality_profile"):
            self.apply_quality_preset()

    # ---- model page helpers (rebuilt) ----
    def _model_vram_gb(self):
        try:
            value = hardware_snapshot().get("VRAM", "")
            if not value or value == "Unavailable":
                return 0.0
            return float(str(value).split()[0])
        except (ValueError, IndexError):
            return 0.0

    def _model_ram_gb(self):
        try:
            value = hardware_snapshot().get("RAM total", "")
            if not value or value == "Unavailable":
                return 0.0
            return float(str(value).split()[0])
        except (ValueError, IndexError):
            return 0.0

    # ---- capability, registry and compatibility helpers ----
    def _compat_hardware(self, force=False):
        cached=getattr(self,"_compat_hardware_cache",None)
        if cached is not None and not force:
            return cached
        snapshot=hardware_snapshot()
        def _num(name):
            try:
                return float(str(snapshot.get(name,"0")).split()[0])
            except (ValueError,IndexError):
                return 0.0
        try:
            cores=int(str(snapshot.get("CPU cores","0")).split()[0])
        except (ValueError,IndexError):
            cores=0
        gpu=str(snapshot.get("GPU","") or "")
        if gpu.lower() in ("not detected","unavailable"):
            gpu=""
        result=CompatHardware(ram_gb=_num("RAM total"),vram_gb=_num("VRAM"),cores=cores,gpu_name=gpu)
        self._compat_hardware_cache=result
        return result

    def _engine_caps(self, force=False):
        engine=str(self.cfg.get("engine","") or "")
        cached=getattr(self,"_engine_capabilities_cache",None)
        if not force and cached is not None and cached.path==engine:
            return cached
        caps=engine_capabilities(engine) if engine else EngineCapabilities("",False,issue="No engine executable is selected.")
        self._engine_capabilities_cache=caps
        return caps

    def _component_specs(self):
        return {spec.key:spec for spec in self.all_model_files()}

    def _presence_for_definition(self, definition, directory=None):
        """Build the installed-file record for one catalog model from disk."""
        directory=Path(directory or (self.model_dir.text() if hasattr(self,"model_dir") else self.cfg.get("model_dir",APP_DIR/"models")))
        specs=self._component_specs()
        components={}
        missing=[]
        partial=[]
        for group in definition.required_groups:
            found=None
            for key in group:
                spec=specs.get(key)
                if spec is None: continue
                path=self._component_valid(spec,directory)
                if path is not None:
                    found=(key,path); break
            if found is None:
                for key in group:
                    spec=specs.get(key)
                    if spec is None: continue
                    try:
                        candidate=self.model_target(spec,directory)
                    except Exception:
                        continue
                    part=candidate.with_name(candidate.name+".part")
                    if part.is_file():
                        partial.append(spec.filename); break
                    if candidate.is_file():
                        # The file is there but its size cannot be a real weight file.
                        partial.append(spec.filename); break
                missing.append(" or ".join(specs[key].filename for key in group if key in specs) or "/".join(group))
                continue
            key,path=found
            try:
                stat=path.stat()
            except OSError:
                missing.append(key); continue
            components[key]=ComponentLocation(key,str(path),stat.st_size,stat.st_mtime_ns)
        if not components:
            status="not_installed"
        elif missing:
            status="partial"
        else:
            status="installed"
        try:
            indexed=bool(components) and all(Path(item.path).resolve().is_relative_to(directory.resolve()) for item in components.values())
        except (OSError,ValueError):
            indexed=False
        return InstalledModel(
            model_id=definition.model_id,
            status=status,
            components=components,
            missing=tuple(missing),
            partial=tuple(partial),
            indexed=indexed,
        )

    def _assess_definition(self, definition, directory=None, presence=None):
        presence=presence or self._presence_for_definition(definition,directory)
        base_installed=None
        if definition.base_model:
            base=catalog_definition(definition.base_model)
            if base is not None:
                base_installed=self._presence_for_definition(base,directory).installed
        runtime_ready=None
        if definition.engine=="ideogram":
            try:
                runtime_ready=bool(self.engine_router.ideogram_runtime_manager.state_path.is_file())
            except Exception:
                runtime_ready=False
        mode=self.execution_mode.currentData() if hasattr(self,"execution_mode") else "auto"
        return assess_compatibility(
            definition,
            presence,
            self._engine_caps(),
            self._compat_hardware(),
            mode,
            base_installed=base_installed,
            runtime_ready=runtime_ready,
        )

    def _reconcile_registry(self, directory):
        """Match the persistent registry against disk before any UI status."""
        specs=self.all_model_files()
        filenames={spec.key:spec.filename for spec in specs}
        groups={item.model_id:item.required_groups for item in model_definitions()}
        expected={spec.key:spec.expected_size for spec in specs if spec.expected_size}
        try:
            self.model_registry.reconcile(groups,filenames,directory,expected_sizes=expected)
        except (ModelRegistryError,OSError) as exc:
            self.statusBar().showMessage(f"Model registry could not be updated: {exc}",15000)
            return
        if self.model_registry.last_relinked:
            names=", ".join(sorted(set(self.model_registry.last_relinked)))
            self.statusBar().showMessage(f"Registry re-linked moved files for: {names}",12000)

    def _component_valid(self, spec, directory):
        """Return the file path only when it can plausibly load."""
        try:
            path=self.model_target(spec,directory)
        except Exception:
            return None
        if path is None or not path.is_file():
            return None
        try:
            size=path.stat().st_size
        except OSError:
            return None
        if size<=0:
            return None
        if path.suffix.casefold() in {".gguf",".safetensors",".pth",".pt",".ckpt",".bin",".onnx"} and size<4096:
            return None
        if spec.expected_size and size!=spec.expected_size:
            return None
        return path

    def _find_existing_model_copy(self, spec):
        directory=Path(self.model_dir.text()) if hasattr(self,"model_dir") else Path(self.cfg.get("model_dir",APP_DIR/"models"))
        try:
            found=self.model_registry.find_existing(spec.filename,spec.expected_size,exclude_roots=[directory])
            if found is None and spec.expected_size is None:
                found=self.model_registry.find_existing(spec.filename,None,exclude_roots=[directory])
        except (ModelRegistryError,OSError):
            return None
        return found

    def _model_id_for_component(self, key):
        for item in model_definitions():
            if key in item.component_keys:
                return item.model_id
            if key in item.optional_components:
                return item.model_id
        return None

    def _model_icon(self, definition):
        if TASK_IMAGE_TO_VIDEO in definition.tasks or TASK_TEXT_TO_VIDEO in definition.tasks:
            return "🎬"
        if definition.engine=="comfyui":
            return "⚠️"
        if TASK_UPSCALE in definition.tasks:
            return "🛠️"
        if TASK_IMAGE_EDIT in definition.tasks and TASK_TEXT_TO_IMAGE not in definition.tasks:
            return "✏️"
        return "🎨"

    def _populate_model_selector(self, initial=False, apply_defaults=True):
        if not hasattr(self,"model_selector"):
            return
        current=self.model_selector.currentData()
        filter_key=self.task_filter.currentData() if hasattr(self,"task_filter") else FILTER_ALL
        definitions=list(models_for_filter(filter_key))
        self.model_selector.blockSignals(True)
        self.model_selector.clear()
        for item in definitions:
            presence=self._presence_for_definition(item)
            if presence.status=="installed":
                state="" if presence.indexed else " • outside model folder"
            elif presence.status=="partial":
                state=" • incomplete"
            else:
                state=" • not installed"
            if item.engine=="comfyui": state=" • ComfyUI only"
            label=f"{self._model_icon(item)} {item.label}{state}"
            self.model_selector.addItem(label,item.model_id)
            self.model_selector.setItemData(self.model_selector.count()-1,f"{item.task_text}\n{item.note}",Qt.ToolTipRole)
        fallback="wan22_i2v" if filter_key==FILTER_VIDEO else "moss"
        preferred=(current,self.cfg.get("selected_model"),fallback)
        index=-1
        for candidate in preferred:
            if candidate is None: continue
            found=self.model_selector.findData(candidate)
            if found>=0:
                index=found; break
        if index<0:
            index=0
        self.model_selector.setCurrentIndex(max(0,index))
        self.model_selector.blockSignals(False)
        if not initial and apply_defaults:
            try:
                self.apply_model_defaults()
            except Exception:
                pass
        self._update_model_status_hint()

    def _on_task_filter(self,*_a):
        self._populate_model_selector()
        try:
            self.save_config()
        except Exception:
            pass

    def _update_model_status_hint(self):
        if not hasattr(self,"selected_model_hint") or not hasattr(self,"model_selector"):
            return
        model_id=self.model_selector.currentData()
        definition=catalog_definition(model_id) if model_id else None
        if definition is None:
            self.selected_model_hint.setText("")
            return
        verdict=self._assess_definition(definition)
        self._model_assessments[definition.model_id]=verdict
        hint=[f"Tasks: {definition.task_text}",verdict.message]
        if verdict.detail: hint.append(verdict.detail)
        if definition.needs_source_image: hint.append("Attach a source image before you generate.")
        text=" • ".join(item for item in hint if item)
        self.selected_model_hint.setText(text)
        color="#ffbf69" if verdict.slow else ("#a9d2ad" if verdict.runnable else "#ff9a9a")
        self.selected_model_hint.setStyleSheet(f"color:{color};font-size:9pt;padding:2px 4px")

    def _suite_for_model_key(self, key):
        return next((s for s in MODEL_SUITES if key in s.get("keys", [])), None)

    def _suite_task_text(self, suite):
        labels=[]
        for item in model_definitions():
            if item.engine!="sd-cli": continue
            if not set(item.component_keys).intersection(suite.get("keys",[])): continue
            for label in item.task_text.split(", "):
                if label and label not in labels: labels.append(label)
        if suite.get("id")=="utilities": labels=["Utility"]
        return ", ".join(labels)

    def _suite_badge(self, suite):
        tasks=self._suite_task_text(suite)
        badge=suite.get("badge","")
        if badge:
            first=badge.split(" • ",1)[0]
            if first and first.casefold() in tasks.casefold():
                badge=badge.split(" • ",1)[1] if " • " in badge else ""
        return " • ".join(item for item in (tasks,badge) if item)

    def _hardware_compatibility_notice(self, spec):
        suite = self._suite_for_model_key(spec.key)
        if suite is None:
            return ""
        limited, warnings = assess_hardware_compatibility(
            minimum_vram_gb=suite.get("min_vram_gb"),
            minimum_ram_gb=suite.get("min_ram_gb"),
            detected_vram_gb=self._model_vram_gb() or None,
            detected_ram_gb=self._model_ram_gb() or None,
        )
        return " ".join(warnings) if limited else ""

    def _is_suite_downloaded(self, suite_id, directory):
        specs = {s.key: s for s in self.all_model_files()}
        def has(key):
            sp = specs.get(key)
            return bool(sp and self._component_valid(sp, directory))
        if suite_id == "qwen_turbo":
            return has("qwen_turbo_encoder") and has("qwen_turbo_vae") and (has("qwen_turbo_diffusion") or has("qwen_turbo_diffusion_q8"))
        if suite_id == "p_h3_image":
            return False
        if suite_id in ("z_image", "flux2_klein", "flux1_schnell"):
            suite = next(s for s in MODEL_SUITES if s["id"] == suite_id)
            return all(has(k) for k in suite["keys"])
        if suite_id == "moss":
            return (has("base") or has("base_q8")) and has("qwen") and has("vae") and has("tokenizer")
        if suite_id == "sdxl":
            return any(has(k) for k in SDXL_MODEL_KEYS)
        if suite_id == "qwen_edit":
            return has("edit_diffusion") and has("edit_llm") and has("edit_vision") and has("edit_vae")
        if suite_id == "utilities":
            return has("translator_ar_en") or has("upscaler")
        suite = next((s for s in MODEL_SUITES if s["id"] == suite_id), None)
        return all(has(k) for k in suite["keys"]) if suite else False

    def _suite_asset_fingerprint(self, suite, directory):
        specs = {spec.key: spec for spec in self.all_model_files()}
        assets = []
        for key in suite["keys"]:
            spec = specs.get(key)
            if not spec:
                continue
            path = self.model_target(spec, directory)
            if path.is_file():
                stat = path.stat()
                assets.append((key, spec.sha256 or "", stat.st_size, stat.st_mtime_ns))
        payload = repr((suite["id"], tuple(assets))).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def _ideogram_asset_fingerprint(self, variant, directory):
        specs = [s for s in self.custom_models if s.repo == variant.repository and s.revision == variant.revision and s.repository_layout]
        assets = []
        for spec in specs:
            path = self.model_target(spec, directory)
            if path.is_file():
                stat = path.stat()
                assets.append((spec.key, spec.sha256 or "", stat.st_size, stat.st_mtime_ns))
        payload = repr((variant.variant_id, tuple(assets))).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def _suite_integrity_verified(self, suite, directory):
        specs = {s.key: s for s in self.all_model_files()}
        for key in suite["keys"]:
            spec = specs.get(key)
            if not spec:
                continue
            path = self.model_target(spec, directory)
            if not path.is_file():
                continue
            if spec.sha256 or spec.git_oid:
                signature = (str(path.resolve()), path.stat().st_size, path.stat().st_mtime_ns)
                if self.verified_models.get(spec.key) == signature:
                    continue
                # One unverified hashed file means the suite is not verified.
                return False
            if spec.expected_size and path.stat().st_size == spec.expected_size:
                continue
            return False
        return self._is_suite_downloaded(suite["id"], directory)

    def _execution_verified(self, variant_id, fingerprint):
        try:
            records = getattr(self, "_model_execution_records", ()) or ()
        except Exception:
            return False
        provider_id = getattr(self, "_model_provider_id", "") or ""
        for rec in records:
            try:
                if rec.verifies(
                    variant_id=variant_id,
                    asset_fingerprint=fingerprint,
                    provider_id=provider_id,
                    runtime_fingerprint=getattr(self, "_model_runtime_fingerprint", ""),
                    hardware_fingerprint=self.hardware_fingerprint,
                ):
                    return True
            except Exception:
                continue
        return False

    def _suite_model_statuses(self, suite, directory):
        downloaded = self._is_suite_downloaded(suite["id"], directory)
        integrity = self._suite_integrity_verified(suite, directory) if downloaded else False
        unsupported = suite["id"] == "p_h3_image"
        engine_ok = Path(self.cfg.get("engine", "")).is_file()
        hardware_limited, _w = assess_hardware_compatibility(
            minimum_vram_gb=suite.get("min_vram_gb"),
            minimum_ram_gb=suite.get("min_ram_gb"),
            detected_vram_gb=self._model_vram_gb() or None,
            detected_ram_gb=self._model_ram_gb() or None,
        )
        execution = self._execution_verified(suite["id"], self._suite_asset_fingerprint(suite, directory)) if downloaded else False
        return model_statuses(
            downloaded=downloaded,
            runtime_available=engine_ok,
            hardware_limited=hardware_limited,
            unsupported=unsupported,
            integrity_verified=integrity,
            execution_verified=execution,
        )

    def _ideogram_model_statuses(self, variant, directory):
        specs = [s for s in self.custom_models if s.repo == variant.repository and s.revision == variant.revision and s.repository_layout]
        present = sum(1 for s in specs if self.model_target(s, directory).is_file())
        registered = len(specs)
        downloaded = bool(registered and present == registered)
        integrity = False
        if downloaded:
            integrity = all(
                (self.verified_models.get(s.key) == (str(self.model_target(s, directory).resolve()), self.model_target(s, directory).stat().st_size, self.model_target(s, directory).stat().st_mtime_ns))
                if (s.sha256 or s.git_oid) else (bool(s.expected_size) and self.model_target(s, directory).stat().st_size == s.expected_size)
                for s in specs
            )
        runtime = False
        try:
            runtime = bool(self.engine_router.ideogram_runtime_manager.state_path.is_file())
        except Exception:
            runtime = False
        hardware_limited = False
        if variant.weight_format in {"FP8", "NF4"}:
            hardware_limited = self._model_vram_gb() < 24
        elif variant.weight_format == "BF16":
            hardware_limited = self._model_vram_gb() < 38 and self._model_ram_gb() < 38
        execution = self._execution_verified(variant.variant_id, self._ideogram_asset_fingerprint(variant, directory)) if downloaded else False
        statuses = model_statuses(
            downloaded=downloaded,
            runtime_available=runtime,
            hardware_limited=hardware_limited,
            unsupported=False,
            integrity_verified=integrity,
            execution_verified=execution,
        )
        return statuses, present, registered

    def _compatibility_profile(self, suite, directory):
        # One honest score for every machine: 100 = fast, 0 = cannot run here.
        if suite is None:
            return (0, "", "Install a model file first.", "")
        sid = suite.get("id", "")
        if sid == "p_h3_image":
            return (0, "ComfyUI only", "This app engine cannot run P-H3 files.", "never")
        if sid == "utilities":
            return (100, "Works on any PC", "Small helper file. No GPU needed.", "instant")
        engine = Path(self.cfg.get("engine", ""))
        gpu_engine = engine.is_file() and ("cuda" in str(engine).lower())
        vram = self._model_vram_gb()
        ram = self._model_ram_gb()
        try:
            cores = int(str(hardware_snapshot().get("CPU cores", "4")).split()[0])
        except (ValueError, IndexError):
            cores = 4
        min_vram = float(suite.get("min_vram_gb") or 0)
        rec_vram = float(suite.get("recommended_vram_gb") or 0)
        min_ram = float(suite.get("min_ram_gb") or 0)
        if gpu_engine:
            if rec_vram and vram >= rec_vram:
                score = 100
            elif min_vram and vram >= min_vram:
                score = 78
            elif min_vram and vram > 0:
                score = 45
            else:
                score = 20
            if min_ram and ram < min_ram:
                score = min(score, 55)
            label = "Fast on this PC" if score >= 78 else ("Usable, may stutter" if score >= 55 else ("Works but very limited" if score >= 40 else "Too weak for this PC"))
            return (score, label, "GPU engine build is installed.", "fast" if score >= 78 else "medium")
        # CPU engine: every file runs, slowly. Score by size, cores and RAM.
        total_gb = 0.0
        try:
            specs = {s.key: s for s in self.all_model_files()}
            for k in suite.get("keys", []):
                sp = specs.get(k)
                if sp is None:
                    continue
                target = self.model_target(sp, directory)
                if target.is_file():
                    total_gb += target.stat().st_size / (1024**3)
                elif sp.expected_size:
                    total_gb += sp.expected_size / (1024**3)
        except Exception:
            total_gb = 0.0
        score = 72
        if total_gb >= 20: score -= 28
        elif total_gb >= 12: score -= 18
        elif total_gb >= 8: score -= 10
        elif total_gb >= 5: score -= 5
        if cores >= 8: score += 8
        elif cores <= 2: score -= 10
        if min_ram and ram < min_ram: score -= 18
        if min_vram and vram < min_vram: score -= 12
        score = max(8, min(78, score))
        if sid == "sdxl":
            score = min(78, score + 8)
        if score >= 62:
            label, speed = "Works, slow on CPU", "medium"
        elif score >= 42:
            label, speed = "Works, very slow on CPU", "slow"
        else:
            label, speed = "Works, extremely slow on CPU", "very_slow"
        return (score, label, "CPU engine build. Install CUDA engine for speed (install_cuda.bat).", speed)

    def _create_model_spec_row(self, spec, directory):
        # Component files sit inside a family card. They use a flat row so the
        # family keeps the only border, as on the Create Images page.
        row = QFrame(); row.setObjectName("modelFileRow")
        row.setStyleSheet("QFrame#modelFileRow{background:transparent;border:none;}")
        row.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        layout = QVBoxLayout(row); layout.setContentsMargins(2, 4, 2, 4); layout.setSpacing(3)

        target = self.model_target(spec, directory); part = target.with_name(target.name + ".part")
        valid_target = self._component_valid(spec, directory)
        failed_candidates = sorted(target.parent.glob(target.name + ".part.failed-*"), key=lambda p: p.stat().st_mtime, reverse=True) if target.parent.is_dir() else []
        failed_candidate = failed_candidates[0] if failed_candidates else None
        signature = (str(valid_target.resolve()), valid_target.stat().st_size, valid_target.stat().st_mtime_ns) if valid_target else None
        verified = bool(signature and self.verified_models.get(spec.key) == signature)
        integrity_name = "SHA-256" if spec.sha256 else ("Git blob SHA-1" if spec.git_oid else None)

        if valid_target:
            state = (f"✓ {integrity_name} verified" if verified else (f"Present • {integrity_name} not checked" if integrity_name else "Present • no trusted source hash"))
        elif target.is_file():
            state = f"Damaged or incomplete file ({format_bytes(target.stat().st_size)})"
        elif part.is_file():
            state = "Paused • partial download saved"
        elif failed_candidate:
            state = "⚠ Previous download failed integrity verification • preserved"
        else:
            state = "Missing"
        if spec.key.startswith("custom_") and spec.active: state += " • Active for role"
        mark_text, mark_kind = self._runnable_mark(spec, directory)
        if mark_text: state += " • " + mark_text
        adapter=adapter_for_component(spec.key)
        if adapter is not None:
            base_definition=catalog_definition(adapter.base_model)
            base_label=base_definition.label if base_definition else adapter.base_model
            state += f" • LoRA for {base_label}"
            if base_definition is not None:
                base_presence=self._presence_for_definition(base_definition,directory)
                if not base_presence.installed:
                    state += " • base model incomplete" if base_presence.present else " • missing required base model"
                    mark_kind="limited"

        heading = QHBoxLayout(); heading.setSpacing(8)
        name = QLabel(spec.label)
        name.setWordWrap(True)
        name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        name.setStyleSheet("font-size:9pt;font-weight:600;color:#dfe7f2;")
        name.setToolTip(spec.label)
        heading.addWidget(name, 3)

        label = QLabel(state)
        label.setAlignment(Qt.AlignRight | Qt.AlignTop)
        label.setWordWrap(True)
        label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        heading.addWidget(label, 2)
        layout.addLayout(heading)
        if verified or mark_kind == "ok":
            label.setStyleSheet("color:#a9d2ad;font-weight:600;font-size:11px;")
        elif mark_kind == "limited" or failed_candidate:
            label.setStyleSheet("color:#ffbf69;font-weight:600;font-size:11px;")
        else:
            label.setStyleSheet("color:#8d99ad;font-size:11px;")

        bar = QProgressBar(); bar.setValue(100 if valid_target else 0); bar.setMaximumHeight(18)
        if valid_target:
            bar.setFormat(format_bytes(valid_target.stat().st_size) + (f" • {integrity_name} verified" if verified else " • present; verify file"))
        elif target.is_file():
            bar.setFormat(format_bytes(target.stat().st_size) + " • cannot load; download again")
        elif part.is_file():
            bar.setFormat(format_bytes(part.stat().st_size) + " saved • Resume available")
        elif failed_candidate:
            bar.setFormat(format_bytes(failed_candidate.stat().st_size) + " • integrity failed; preserved")
        else:
            bar.setFormat("Ready to download")
        layout.addWidget(bar)

        btn = QPushButton("Relink Local File" if spec.local_path else ((f"Verify {integrity_name}" if integrity_name else "Check File") if valid_target else ("Resume" if part.is_file() else ("Download verified replacement" if failed_candidate else "Download"))))
        compatibility_notice = self._hardware_compatibility_notice(spec)
        if compatibility_notice:
            suite = self._suite_for_model_key(spec.key)
            advisory_state = "Unsupported" if suite and suite["id"] == "p_h3_image" else "Hardware Limited"
            label.setText(f"{state} • {advisory_state}")
            btn.setToolTip(f"{compatibility_notice} This is advisory and does not block downloads.")
        pause = QPushButton("Pause"); pause.setEnabled(False)
        cancel = QPushButton("Cancel"); cancel.setEnabled(False)
        if spec.local_path: btn.clicked.connect(lambda checked=False, s=spec: self.relink_custom_model(s))
        elif valid_target and spec.sha256: btn.clicked.connect(lambda checked=False, s=spec, b=bar, st=label, bt=btn, pb=pause: self.verify_model(s, b, st, bt, pb))
        elif valid_target: btn.clicked.connect(lambda checked=False, s=spec: self.report_unverifiable_model(s))
        else: btn.clicked.connect(lambda checked=False, s=spec, b=bar, st=label, bt=btn, pb=pause: self.start_download(s, b, st, bt, pb))
        pause.clicked.connect(lambda checked=False, s=spec, pb=pause: self.pause_download(s.key, pb))
        cancel.clicked.connect(lambda checked=False, s=spec: self.cancel_download(s.key))
        actions = QHBoxLayout(); actions.setSpacing(6)
        actions.addWidget(btn); actions.addWidget(pause); actions.addWidget(cancel)
        self.model_controls[spec.key] = (bar, label, btn, pause, cancel)
        if spec.key.startswith("custom_"):
            remove = QPushButton("Remove Entry"); remove.clicked.connect(lambda checked=False, s=spec: self.remove_custom_model(s))
            if spec.role == "other":
                role_picker = QComboBox()
                for role_label, role_key in MODEL_ROLES:
                    if role_key != "other": role_picker.addItem(role_label, role_key)
                assign = QPushButton("Assign role")
                assign.clicked.connect(lambda checked=False, s=spec, c=role_picker: self.assign_custom_role(s, c.currentData()))
                actions.addWidget(role_picker, 2); actions.addWidget(assign)
            else:
                use = QPushButton("Active" if spec.active else "Use for role"); use.setEnabled(not spec.active); use.clicked.connect(lambda checked=False, s=spec: self.activate_custom_model(s)); actions.addWidget(use)
            actions.addWidget(remove)
        actions.addStretch(1); layout.addLayout(actions)
        return row

    def _model_family_section(self, parent_layout, title, run_text, pct, speed_label, badge, desc, status_text, expanded=False, accent=""):
        """One family = one folded card. The header carries the only title and score."""
        section=card()
        section.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        layout=QVBoxLayout(section); layout.setContentsMargins(10, 7, 10, 7); layout.setSpacing(4)

        head=QHBoxLayout(); head.setSpacing(6)
        toggle=QToolButton(); toggle.setCheckable(True); toggle.setChecked(bool(expanded))
        toggle.setFixedWidth(18)
        toggle.setStyleSheet("QToolButton{background:transparent;border:none;font-size:12px;font-weight:700;color:#c9d4e6;padding:0;} QToolButton:hover{color:#edf1f7;} QToolButton:checked{background:transparent;border:none;}")
        head.addWidget(toggle)
        title_lbl=ClickableLabel(title)
        title_lbl.setWordWrap(True); title_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        title_lbl.setStyleSheet("font-size:13px;font-weight:700;color:#edf1f7;")
        title_lbl.setCursor(Qt.PointingHandCursor)
        title_lbl.clicked.connect(toggle.toggle)
        head.addWidget(title_lbl, 3)
        run_lbl=QLabel(run_text)
        run_lbl.setWordWrap(True); run_lbl.setAlignment(Qt.AlignRight | Qt.AlignTop)
        run_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        color = accent or ("#a9d2ad" if run_text.startswith("✓") else ("#ffbf69" if ("slow" in run_text.lower() or "not runnable" in run_text.lower() or "runtime" in run_text.lower()) else "#8d99ad"))
        run_lbl.setStyleSheet(f"font-size:11px;font-weight:600;color:{color};")
        head.addWidget(run_lbl, 2)
        layout.addLayout(head)

        meta_parts=[]
        if badge: meta_parts.append(badge)
        if status_text and status_text not in run_text: meta_parts.append(status_text)
        if meta_parts:
            meta_lbl=QLabel(" • ".join(meta_parts))
            meta_lbl.setWordWrap(True); meta_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            meta_lbl.setStyleSheet("font-size:11px;color:#8d99ad;")
            layout.addWidget(meta_lbl)

        if pct:
            bar=QProgressBar(); bar.setRange(0, 100); bar.setValue(int(pct)); bar.setMaximumHeight(14)
            bar.setFormat(f"{int(pct)}% • {speed_label}" if speed_label else f"{int(pct)}%")
            layout.addWidget(bar)

        body=QWidget(); body.setObjectName("modelFamilyBody"); body.setStyleSheet("QWidget#modelFamilyBody{background:transparent;}"); body_layout=QVBoxLayout(body); body_layout.setContentsMargins(0, 4, 0, 0); body_layout.setSpacing(5)
        if desc:
            desc_lbl=QLabel(desc)
            desc_lbl.setWordWrap(True); desc_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            desc_lbl.setStyleSheet("color:#8d99ad;font-size:11px;")
            body_layout.addWidget(desc_lbl)
        layout.addWidget(body)
        toggle.setProperty("body_widget", body)

        def _sync(opened, panel=body, button=toggle):
            panel.setVisible(bool(opened))
            button.setText("▾" if opened else "▸")

        toggle.setText("▾" if expanded else "▸")
        body.setVisible(bool(expanded))
        toggle.toggled.connect(_sync)
        parent_layout.addWidget(section)
        return toggle

    def make_models(self):
        root=QWidget(); layout=QVBoxLayout(root); layout.setContentsMargins(8,7,8,7); layout.setSpacing(5)

        path=card(); form=QFormLayout(path); form.setContentsMargins(10,6,10,6); form.setSpacing(4)

        curr_md = self.cfg.get("model_dir", "")
        missing_configured_folder = bool(curr_md) and not Path(curr_md).is_dir()

        if not curr_md or not Path(curr_md).is_dir():
            curr_md = str(APP_DIR / "models")
            Path(curr_md).mkdir(parents=True, exist_ok=True)
            self.cfg["model_dir"] = curr_md

        self.model_dir=QLineEdit(curr_md); self.model_dir.setReadOnly(True)

        self.model_dir_btn=QPushButton("Change Folder"); self.model_dir_btn.clicked.connect(self.pick_model_dir)

        engine_row=QHBoxLayout(); self.engine_path=QLineEdit(str(self.cfg.get("engine",""))); self.engine_path.setReadOnly(True); engine_pick=QPushButton("Choose Engine"); engine_pick.clicked.connect(self.pick_engine); engine_row.addWidget(self.engine_path,1); engine_row.addWidget(engine_pick)

        row=QHBoxLayout(); row.addWidget(self.model_dir,1); row.addWidget(self.model_dir_btn); form.addRow("Model folder",row)
        form.addRow("Engine (sd-cli.exe)",engine_row)

        layout.addWidget(path)

        if missing_configured_folder:
            folder_warning=QLabel(
                f"The configured model folder was not found: {self.cfg.get('model_dir','')}. "
                "The registry still searches remembered folders. Choose the new location with Change Folder, "
                "or move the model files back. Then press Rescan & Repair."
            )
            folder_warning.setWordWrap(True)
            folder_warning.setStyleSheet("color:#ffbf69;padding:4px;border:1px solid #5a4a2a;border-radius:5px;")
            layout.addWidget(folder_warning)

        model_actions=QHBoxLayout()
        hf_token=QPushButton("Hugging Face Token")
        hf_token.clicked.connect(self.manage_huggingface_token)
        rescan=QPushButton("Rescan & Repair")
        rescan.clicked.connect(self.refresh_models)
        open_folder=QPushButton("Open Folder")
        open_folder.clicked.connect(self.open_model_folder)
        model_actions.addWidget(hf_token)
        model_actions.addWidget(rescan)
        model_actions.addWidget(open_folder)
        model_actions.addStretch(1)
        layout.addLayout(model_actions)

        scroll=QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.NoFrame)
        content=QWidget(); self.model_content=content; self.model_rows=QVBoxLayout(content); self.model_rows.setContentsMargins(2,2,2,2); self.model_rows.setSpacing(6)
        scroll.setWidget(content); layout.addWidget(scroll,1)

        self._model_family_open={}
        return root

    def refresh_models(self):
        if not hasattr(self,"model_rows"): return

        self._model_hardware_snapshot=hardware_snapshot()
        try:
            self._model_execution_records=self.execution_validation_registry.records()
            self._model_validation_error=""
        except ModelManagerError as exc:
            self._model_execution_records=()
            self._model_validation_error=str(exc)

        self.model_controls={}

        while self.model_rows.count():
            item=self.model_rows.takeAt(0); w=item.widget()
            if w: w.deleteLater()

        directory=Path(self.model_dir.text()) if hasattr(self,"model_dir") else Path(self.cfg.get("model_dir",APP_DIR/"models"))

        self.index_model_folder(directory)
        self.register_discovered_models(directory)
        self._reconcile_registry(directory)

        watched=[str(directory)]
        watched.extend(str(Path(current)) for current,dirs,_files in os.walk(directory) if Path(current)!=directory)
        old_paths=self.model_fs_watcher.directories()
        if old_paths: self.model_fs_watcher.removePaths(old_paths)
        existing=[p for p in watched if Path(p).is_dir()]
        if existing: self.model_fs_watcher.addPaths(existing)

        all_specs=self.all_model_files()
        specs_by_key={s.key:s for s in all_specs}
        handled_keys=set()

        for suite_idx, suite in enumerate(MODEL_SUITES):
            suite_specs=[specs_by_key[k] for k in suite["keys"] if k in specs_by_key]
            if not suite_specs: continue

            states=self._suite_model_statuses(suite,directory)
            suite_downloaded=self._is_suite_downloaded(suite["id"],directory)
            suite_runnable = suite_downloaded and self._suite_integrity_verified(suite,directory) and ModelStatus.HARDWARE_LIMITED not in states and ModelStatus.UNSUPPORTED not in states and ModelStatus.RUNTIME_REQUIRED not in states
            status_text=" • ".join(state.value for state in states)
            try:
                _spct, _slabel, _snote, _skind = self._compatibility_profile(suite, directory)
            except Exception:
                _spct, _slabel, _snote, _skind = 0, "", "", ""
            files_present=sum(1 for sp in suite_specs if self._component_valid(sp, directory))
            parts_present=sum(1 for sp in suite_specs if self.model_target(sp, directory).with_name(self.model_target(sp, directory).name + ".part").is_file())
            if suite_runnable:
                run_txt="✓ Runnable on this PC"
            elif suite["id"] == "p_h3_image":
                run_txt="Not runnable in this app (ComfyUI only)"
            elif not suite_downloaded:
                if files_present:
                    run_txt=f"{files_present}/{len(suite_specs)} usable files • incomplete"
                elif parts_present:
                    run_txt="Resume available"
                else:
                    run_txt="Not downloaded"
            elif ModelStatus.HARDWARE_LIMITED in states:
                run_txt=f"Works slowly • {_spct}%"
            elif ModelStatus.RUNTIME_REQUIRED in states:
                run_txt="Runtime required"
            else:
                run_txt="Not runnable on this PC"

            open_by_default = (suite_idx == 0) or bool(parts_present) or self._model_family_open.get(suite["id"], False)
            toggle=self._model_family_section(
                self.model_rows,
                f"{suite_idx + 1}. {suite['title']}",
                run_txt,
                (_spct if suite_downloaded else 0),
                (_slabel if suite_downloaded else ""),
                self._suite_badge(suite),
                suite.get("desc", ""),
                status_text,
                expanded=open_by_default,
            )
            body=toggle.property("body_widget")
            body_layout=body.layout()
            for spec in suite_specs:
                handled_keys.add(spec.key)
                body_layout.addWidget(self._create_model_spec_row(spec, directory))
            def _remember_fold(opened, sid=suite["id"]):
                self._model_family_open[sid]=bool(opened)
            toggle.toggled.connect(_remember_fold)

        custom_specs=[s for s in all_specs if s.key not in handled_keys]

        if custom_specs:
            custom_toggle=self._model_family_section(
                self.model_rows,
                f"{len(MODEL_SUITES) + 1}. Custom Models & Installed Files",
                f"{len(custom_specs)} entr{'y' if len(custom_specs)==1 else 'ies'}",
                0, "", "", "Files you added yourself, or files found in the model folder.", "",
                expanded=self._model_family_open.get("custom", False),
            )
            custom_body=custom_toggle.property("body_widget")
            custom_body_layout=custom_body.layout()
            def _remember_custom(opened):
                self._model_family_open["custom"]=bool(opened)
            custom_toggle.toggled.connect(_remember_custom)
            for spec in custom_specs:
                custom_body_layout.addWidget(self._create_model_spec_row(spec, directory))

        self.ideogram_variant_controls={}

        for variant in IDEOGRAM_46_VARIANTS:
            statuses,present_count,registered_count=self._ideogram_model_statuses(variant,directory)
            ideogram_runnable = (ModelStatus.READY in statuses) or (present_count and present_count==registered_count and ModelStatus.HARDWARE_LIMITED not in statuses and ModelStatus.UNSUPPORTED not in statuses and ModelStatus.RUNTIME_REQUIRED not in statuses)
            ideogram_vram=self._model_vram_gb()
            ideogram_limited = (variant.weight_format in {"FP8","NF4"} and ideogram_vram<24) or (variant.weight_format=="BF16" and ideogram_vram<38 and self._model_ram_gb()<38)
            status_text=" • ".join(item.value for item in statuses)
            if registered_count:
                status_text+=f" • {present_count}/{registered_count} registered files present"
            if ideogram_runnable and not ideogram_limited:
                run_txt="✓ Runnable on this PC"; run_color="#a9d2ad"
            elif ideogram_limited:
                run_txt="Not runnable on this PC (needs more VRAM)"; run_color="#ffbf69"
            else:
                run_txt=status_text; run_color="#ffbf69"
            detail_txt=(
                f"Hugging Face: {variant.repository} • pinned revision {variant.revision} • "
                f"{variant.weight_format} • {variant.package_size}. Gated access and agreement acceptance are required."
            )
            ideo_toggle=self._model_family_section(
                self.model_rows,
                f"Ideogram 4.6 — {variant.weight_format}",
                run_txt,
                0, "", variant.label, detail_txt,
                status_text if run_txt != status_text else "",
                expanded=self._model_family_open.get(f"ideogram_{variant.variant_id}", False),
                accent=run_color,
            )
            def _remember_ideo(opened, vid=variant.variant_id):
                self._model_family_open[f"ideogram_{vid}"]=bool(opened)
            ideo_toggle.toggled.connect(_remember_ideo)
            body=ideo_toggle.property("body_widget")
            body_layout=body.layout()

            progress=QProgressBar()
            progress.setMaximum(100)
            progress.setValue(100 if present_count and present_count==registered_count and registered_count else 0)
            progress.setFormat("Ready to discover and register files" if not registered_count else f"{present_count}/{registered_count} files present")
            body_layout.addWidget(progress)
            download_label=QLabel("No active download")
            download_label.setStyleSheet("color:#8d99ad;font-size:10px;")
            body_layout.addWidget(download_label)
            actions=QHBoxLayout()
            discover=QPushButton("1. Discover & Register")
            discover.clicked.connect(lambda checked=False,v=variant:self.register_ideogram_variant(v))
            download=QPushButton("2. Download Ideogram Model")
            pause=QPushButton("Pause")
            cancel=QPushButton("Cancel")
            pause.setEnabled(False)
            cancel.setEnabled(False)
            open_folder_btn=QPushButton("Open Folder")
            open_folder_btn.clicked.connect(self.open_model_folder)
            download.clicked.connect(
                lambda checked=False,v=variant,b=progress,st=download_label,bt=download,pb=pause,cb=cancel:
                    self.download_ideogram_variant(v,b,st,bt,pb,cb)
            )
            pause.clicked.connect(lambda checked=False,v=variant,pb=pause:self.pause_ideogram_download(v,pb))
            cancel.clicked.connect(lambda checked=False,v=variant:self.cancel_ideogram_download(v))
            actions.addWidget(discover)
            actions.addWidget(download)
            actions.addWidget(pause)
            actions.addWidget(cancel)
            actions.addWidget(open_folder_btn)
            body_layout.addLayout(actions)
            source_links=QHBoxLayout()
            model_page=QPushButton("Official Hugging Face model page")
            model_page.clicked.connect(
                lambda checked=False,v=variant:
                    QDesktopServices.openUrl(QUrl(f"https://huggingface.co/{v.repository}"))
            )
            license_page=QPushButton("Ideogram weight-license terms")
            license_page.clicked.connect(
                lambda checked=False,v=variant:QDesktopServices.openUrl(QUrl(v.license_url))
            )
            source_links.addWidget(model_page)
            source_links.addWidget(license_page)
            body_layout.addLayout(source_links)
            self.ideogram_variant_controls[variant.variant_id]=(progress,download_label,download,pause,cancel)

        self.model_rows.addStretch(0)
        if hasattr(self,"model_selector"):
            self._populate_model_selector(apply_defaults=False)
        # Scope the wide-label policy to the model list. Applying it to the whole
        # window collapsed short labels on the Create Images page to zero width.
        scope=self.model_content if hasattr(self,"model_content") else self
        for lbl in scope.findChildren(QLabel):
            lbl.setWordWrap(True)
            pol=lbl.sizePolicy(); pol.setHorizontalPolicy(QSizePolicy.Ignored); lbl.setSizePolicy(pol)
        for box in scope.findChildren(QCheckBox):
            pol=box.sizePolicy(); pol.setHorizontalPolicy(QSizePolicy.Ignored); box.setSizePolicy(pol)
        if self._model_validation_error:
            self.statusBar().showMessage(f"Execution validation registry error: {self._model_validation_error}",20000)

        if not self.download_resume_initialized:
            self.download_resume_initialized=True
            self.download_resume_queue=[s.key for s in self.all_model_files() if not s.local_path and self.model_target(s,directory).with_name(self.model_target(s,directory).name+".part").is_file()]
            if self.download_resume_queue: QTimer.singleShot(900,self.resume_next_download)



    def resume_next_download(self):

        if self._closing_requested: return

        while self.download_resume_queue:

            key=self.download_resume_queue.pop(0)

            spec=next((s for s in self.all_model_files() if s.key==key),None)

            controls=self.model_controls.get(key)

            if spec and controls and not spec.local_path:

                self.start_download(spec,*controls)

                return



    def assign_custom_role(self,spec,role):

        updated=[]

        for item in self.custom_models:

            if item.key==spec.key:

                updated.append(ModelFile(**{**item.__dict__,"role":role,"label":f"{Path(item.filename).stem} — {self.model_role_label(role)}","active":True}))

            elif item.role==role and item.active:

                updated.append(ModelFile(**{**item.__dict__,"active":False}))

            else: updated.append(item)

        self.custom_models=updated; self.save_custom_models(); self.refresh_models(); self.refresh_hardware()



    def start_download(self,spec,bar,label,button,pause_button,cancel_button=None,progress_callback=None):

        existing=self.download_workers.get(spec.key)

        if existing and existing.isRunning():

            self.statusBar().showMessage(f"{spec.label} is already downloading. Pause or cancel the current transfer first.",8000)

            return

        controls=self.model_controls.get(spec.key)
        if cancel_button is None and controls:
            cancel_button=controls[4]

        try:
            source_url=validate_direct_download_url(spec.url)
            hf_source=urlsplit(source_url).hostname=="huggingface.co"
            if spec.requires_auth and not hf_source:
                raise ModelManagerError("Hugging Face authorization is only sent to huggingface.co model URLs.")
            token=load_token(HF_TOKEN_PATH) if HF_TOKEN_PATH.is_file() else ""
            validate_download_authorization(
                requires_auth=spec.requires_auth,
                has_token=bool(token),
                requires_license=spec.requires_license,
                license_accepted=spec.license_accepted,
            )
            target=self.model_target(spec,Path(self.model_dir.text()))
            require_d_drive(target)
            part=target.with_name(target.name+".part")
            check_download_space(target,spec.expected_size,part.stat().st_size if part.is_file() else 0)
        except (ModelManagerError,OSError,UnicodeDecodeError) as exc:
            self.statusBar().showMessage(str(exc),15000)
            return

        # Do not download again when the same file already exists in a
        # remembered folder. Link it into the registry instead.
        if not target.is_file():
            existing_copy=self._find_existing_model_copy(spec)
            if existing_copy is not None:
                model_id=self._model_id_for_component(spec.key)
                if model_id:
                    try:
                        self.model_registry.link_existing(model_id,spec.key,existing_copy)
                    except (ModelRegistryError,OSError):
                        pass
                self.statusBar().showMessage(f"{spec.label} already exists at {existing_copy}. Linked it; no download started.",15000)
                self.refresh_models()
                return

        failed_candidates=sorted(target.parent.glob(target.name+".part.failed-*"),key=lambda p:p.stat().st_mtime,reverse=True) if target.parent.is_dir() else []

        if not target.exists() and not target.with_name(target.name+".part").exists() and failed_candidates:

            self.statusBar().showMessage(f"A previous full-size {spec.label} file failed SHA-256 and was preserved as {failed_candidates[0].name}. It cannot safely resume: restarting from byte 0.",15000)

        if target.exists() and (spec.sha256 or spec.git_oid):
            self.statusBar().showMessage("Verifying registered source hash...")

        worker=DownloadWorker(spec,target,access_token=token)

        self.download_workers[spec.key]=worker

        pause_button.setEnabled(True)
        if cancel_button:
            cancel_button.setEnabled(True)

        if progress_callback:
            worker.progress.connect(progress_callback)
        else:
            worker.progress.connect(lambda done,total,speed,b=bar:self.update_download_if_live(b,done,total,speed))

        worker.status.connect(lambda message:self.statusBar().showMessage(message,10000))
        worker.completed.connect(lambda ok,msg,s=spec:self.download_done(ok,msg,label,button,spec.key,pause_button,cancel_button,s))

        button.setText("Downloading…"); button.setEnabled(False); pause_button.setEnabled(True); worker.start()



    def report_unverifiable_model(self,spec):

        QMessageBox.information(self,"No trusted checksum",f"{spec.label} is present, but its source does not provide a checksum in this app. The app can confirm the file exists and its size, but cannot honestly mark it cryptographically verified.")



    def verify_model(self,spec,bar,label,button,pause_button):

        target=self.model_target(spec,Path(self.model_dir.text()))

        if not target.is_file():

            QMessageBox.warning(self,"Model file missing","The file disappeared from the model folder. Rescan the folder or relink the file."); self.refresh_models(); return

        button.setEnabled(False); button.setText("Verifying..."); pause_button.setEnabled(False)

        label.setText("Computing the registered source hash across the complete file…")

        bar.setMaximum(100); bar.setValue(0); bar.setFormat("Verifying file contents…")

        worker=VerifyWorker(target,spec.sha256,spec.git_oid)

        self.verification_workers[spec.key]=worker

        worker.finished.connect(lambda key=spec.key:self.verification_workers.pop(key,None))

        worker.progress.connect(lambda done,total,b=bar:self.update_verification_progress_if_live(b,done,total))

        worker.completed.connect(lambda ok,msg,s=spec,p=target,b=bar,st=label,bt=button,pb=pause_button:self.verification_done(s,p,b,st,bt,pb,ok,msg))

        worker.start()



    def update_verification_progress(self,bar,done,total):

        if total:

            bar.setValue(int(done*100/total)); bar.setFormat(f"Verifying source integrity • {format_bytes(done)} / {format_bytes(total)}")



    def update_verification_progress_if_live(self,bar,done,total):

        if qt_is_valid(bar): self.update_verification_progress(bar,done,total)



    def verification_done(self,spec,target,bar,label,button,pause_button,ok,message):

        if not all(qt_is_valid(widget) for widget in (bar,label,button,pause_button)):

            return

        signature=(str(target.resolve()),target.stat().st_size,target.stat().st_mtime_ns) if target.is_file() else None

        if ok and signature:

            self.verified_models[spec.key]=signature
            try: self._save_verified_models()
            except OSError: pass

            label.setText(f"✓ {message} — file matches pinned source")

            bar.setValue(100); bar.setFormat(f"{format_bytes(target.stat().st_size)} • source integrity verified")

            button.setText("Verified")
            button.setEnabled(False)

        else:

            self.verified_models.pop(spec.key,None)
            try: self._save_verified_models()
            except OSError: pass

            label.setText("✗ Source hash mismatch — do not use this file" if "mismatch" in message.lower() else message)

            bar.setValue(0); bar.setFormat("Verification failed")

            button.setText("Download verified replacement")

            try: button.clicked.disconnect()

            except TypeError: pass

            button.clicked.connect(lambda checked=False,s=spec,b=bar,st=label,bt=button,pb=pause_button:self.start_download(s,b,st,bt,pb))

        button.setEnabled(True); pause_button.setEnabled(False)

        self.statusBar().showMessage(message,15000)



    def update_download(self,bar,done,total,speed):

        if total: bar.setMaximum(100); bar.setValue(int(done*100/total)); bar.setFormat(f"{done*100/total:.1f}% • {format_bytes(done)}/{format_bytes(total)} • {format_bytes(speed)}/s")

        else: bar.setMaximum(0); bar.setFormat(f"{format_bytes(done)} • {format_bytes(speed)}/s")



    def update_download_if_live(self,bar,done,total,speed):

        if qt_is_valid(bar): self.update_download(bar,done,total,speed)



    def pause_download(self,key,pause_button):

        worker=self.download_workers.get(key)

        if worker: worker.pause(); pause_button.setEnabled(False)

    def cancel_download(self,key):
        worker=self.download_workers.get(key)
        if worker:
            worker.cancel()
            self.statusBar().showMessage("Cancelling transfer; the partial file will be kept for resume.",8000)

    def download_done(self,ok,msg,label,button,key,pause_button,cancel_button,spec):

        if all(qt_is_valid(widget) for widget in (label,button,pause_button,cancel_button)):

            if ok and (spec.sha256 or spec.git_oid):
                target=self.model_target(spec,Path(self.model_dir.text()))
                if target.is_file():
                    self.verified_models[spec.key]=(str(target.resolve()),target.stat().st_size,target.stat().st_mtime_ns)
                    try: self._save_verified_models()
                    except OSError: pass
                label.setText(f"Downloaded • {'SHA-256' if spec.sha256 else 'pinned Git blob SHA-1'} verified")
            elif ok and spec.expected_size:
                label.setText("Downloaded • exact size verified; SHA-256 unavailable")
            elif ok:
                label.setText("Downloaded • integrity unverified")
            elif "paused" in msg.lower():
                label.setText("Paused • partial download saved")
            elif "cancelled" in msg.lower():
                label.setText("Cancelled • partial download saved")
            else:
                label.setText("Download error • partial data preserved")

            button.setText(f"Verify {'SHA-256' if spec.sha256 else 'Git hash'}" if ok and (spec.sha256 or spec.git_oid) else ("Check File" if ok else "Resume"))

            button.setEnabled(True)

            pause_button.setEnabled(False)
            cancel_button.setEnabled(False)

        self.statusBar().showMessage(msg,10000)

        if not any(worker.isRunning() for worker_key,worker in self.download_workers.items() if worker_key!=key):

            self.refresh_models()

        if self.download_resume_queue and not self._closing_requested: QTimer.singleShot(300,self.resume_next_download)



    def make_hardware(self):

        root=QWidget(); layout=QVBoxLayout(root); layout.setContentsMargins(10,10,10,10); layout.setSpacing(6)

        self.hardware_grid=QGridLayout(); self.hardware_grid.setSpacing(6); layout.addLayout(self.hardware_grid); layout.addStretch(1)

        self.hardware_values={}

        info=self.hardware_info()

        for i,(key,value) in enumerate(info.items()):

            c=card(); l=QVBoxLayout(c); l.setContentsMargins(8,6,8,6); l.addWidget(QLabel(key)); v=QLabel(str(value)); v.setStyleSheet("font-size:12pt;font-weight:600;color:#a9d2ad"); v.setWordWrap(True); v.setMinimumHeight(22); l.addWidget(v); self.hardware_grid.addWidget(c,i//2,i%2); self.hardware_values[key]=v

        self.refresh_hardware(); return root



    def hardware_info(self):

        inventory=self.resource_manager.snapshot().hardware
        info=hardware_snapshot(inventory=inventory)
        self.device_info=info
        scheduler=self.resource_manager.status()
        info["Resource schedule"]=(
            f"{scheduler.active_jobs}/{scheduler.maximum_concurrent_jobs} generation jobs active"
        )
        info["Resource pressure"]="; ".join(scheduler.warnings) or "No pressure detected"
        info["Resource monitor"]=scheduler.monitor_error or "Sampling every 5 seconds"

        info["Recommended performance profile"]=self.recommended_profile.replace("_"," ").title()
        info["P-H3 compatibility"]="About 21 GB VRAM at 8 MP + ComfyUI; this app engine does not load its W4A8 format"

        engine=Path(self.engine_path.text()) if hasattr(self,"engine_path") else None

        info["Engine status"]="Running" if self.worker and self.worker.isRunning() else ("Ready" if engine and engine.exists() else "Not selected")

        info["Engine"]=str(engine) if engine and engine.exists() else "Choose sd-cli.exe on the Models page"

        if hasattr(self,"model_dir"):

            model_paths=[self.model_target(s,Path(self.model_dir.text())) for s in self.all_model_files()]

            found=sum(p.is_file() for p in model_paths)

            info["Model files"]=f"{found}/{len(model_paths)} present; model weights load for each run"

        return info



    def refresh_hardware(self):

        self._compat_hardware_cache=None

        if not hasattr(self,"hardware_values"): return

        for key,value in self.hardware_info().items():

            if key in self.hardware_values: self.hardware_values[key].setText(str(value))



    def paste_prompt(self):

        text=QApplication.clipboard().text()

        if text:

            self.prompt.insertPlainText(text)

            self.prompt.setFocus()

        else:

            self.status.setText("Clipboard is empty. Copy some text, then try again.")



    def pick_output(self):

        path=QFileDialog.getExistingDirectory(self,"Choose output folder",self.output_dir.text())

        if path: self.output_dir.setText(path); self.save_config()



    def open_model_folder(self):
        folder=Path(self.model_dir.text())
        try:
            require_d_drive(folder)
            folder.mkdir(parents=True,exist_ok=True)
        except (ModelManagerError,OSError) as exc:
            QMessageBox.warning(self,"Model folder unavailable",str(exc))
            return
        if os.name=="nt":
            os.startfile(str(folder))
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def pick_model_dir(self):

        path=QFileDialog.getExistingDirectory(self,"Choose model storage folder",self.model_dir.text())

        if path:
            try:
                path=str(require_d_drive(Path(path)))
            except ModelManagerError as exc:
                QMessageBox.warning(self,"D: storage required",str(exc))
                return
            self.model_dir.setText(path); self.cfg["model_dir"]=path; self.save_config(); self.refresh_models()



    def pick_engine(self):

        path,_=QFileDialog.getOpenFileName(self,"Choose stable-diffusion.cpp sd-cli.exe",str(application_root()),"sd-cli.exe (sd-cli.exe);;Programs (*.exe)")

        if path: self.engine_path.setText(path); self.cfg["engine"]=path; self.save_config()



    def lora_defaults(self):

        if hasattr(self,"lora_strength"):

            self.lora_strength.setValue(0.8 if self.lora_variant.currentData()=="alt" else 0.7)



    def model_paths(self):

        base=Path(self.model_dir.text()); specs=self.all_model_files(); paths={s.key:self.model_target(s,base) for s in specs}

        if not any(s.role=="base" for s in self.custom_models):

            paths["base"]=paths[self.base_quality.currentData()] if hasattr(self,"base_quality") else paths["base"]

        for spec in self.custom_models:

            if spec.role and spec.active: paths[spec.role]=self.model_target(spec,base)

        return paths

    def edit_result_again(self):
        # Multi-step edit chain: feed the last output back as the next input.
        src = getattr(self, "current_image", None)
        if src is None or not Path(str(src)).is_file():
            self._generation_notice("No result to edit", "Generate an image first, then use Edit Result Again to refine it step by step.")
            return
        self.edit_source_path = str(src)
        self.ideogram_reference_paths = [str(src)]
        try:
            self.ideogram_reference_label.setText(f"Editing: {Path(str(src)).name} (will be replaced by the next result)")
            self.ideogram_reference_size.setChecked(True)
        except Exception:
            pass
        try:
            self.prompt.setFocus()
            self.status.setText("Ready to edit again: describe one change, then press Generate Image.")
        except Exception:
            pass

    def _start_ideogram_generation(self,prompt):
        variant=next(
            (item for item in IDEOGRAM_46_VARIANTS if item.variant_id==self.model_selector.currentData()),
            None,
        )
        if variant is None:
            return
        detected_vram=self._model_vram_gb()
        detected_ram=self._model_ram_gb()
        low_memory=(
            variant.weight_format=="FP8" and detected_vram<24
            or variant.weight_format=="BF16" and detected_vram<38 and detected_ram<38
        )
        if low_memory:
            answer=QMessageBox.question(
                self,
                "Ideogram hardware is unvalidated",
                f"The official {variant.weight_format} package is {variant.package_size}. "
                f"This computer reports {detected_vram:g} GB VRAM and {detected_ram:g} GB RAM; "
                "the selected variant is not validated for this hardware and may fail or exhaust memory. "
                "Downloads are unaffected. Continue with a generation attempt?",
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer!=QMessageBox.StandardButton.Yes:
                return
        if not self.ideogram_safety_opt_in.isChecked():
            self._generation_notice(
                "External safety screening required",
                "Ideogram generation requires explicit opt-in to Hive moderation. Enable it only if you accept that prompts, references and outputs are sent to Hive.",
            )
            return
        if not (IDEOGRAM_HIVE_TEXT_TOKEN_PATH.is_file() and IDEOGRAM_HIVE_VISUAL_TOKEN_PATH.is_file()):
            self._generation_notice("Hive keys required","Save both Hive moderation keys with DPAPI before enabling screening.")
            return
        specs=tuple(
            item for item in self.custom_models
            if item.repo==variant.repository
            and item.revision==variant.revision
            and item.repository_layout
        )
        index_spec=next((item for item in specs if item.remote_path=="model_index.json"),None)
        if index_spec is None:
            self._generation_notice(
                "Ideogram model not registered",
                "Use the Ideogram card in Models & Engine to discover and register the pinned official repository files.",
            )
            return
        model_root=self.model_target(index_spec,Path(self.model_dir.text())).parent
        references=tuple(self.ideogram_reference_paths)
        if any(not path.is_file() for path in references):
            self._generation_notice("Reference image missing","One or more selected reference images no longer exist.")
            return
        use_reference_size=self.ideogram_reference_size.isChecked() and bool(references)
        width=None if use_reference_size else self.ideogram_width.value()
        height=None if use_reference_size else self.ideogram_height.value()
        seed_text=self.seed.text().strip().casefold()
        if seed_text in ("","-1","random"):
            seed=secrets.randbelow(2**31-1)
        else:
            try:
                seed=int(seed_text)
                if seed<0:
                    raise ValueError
            except ValueError:
                self._generation_notice("Invalid seed","Ideogram needs a non-negative integer seed or -1 for a random seed.")
                return
        output_dir=Path(self._telegram_output_dir) if self.telegram_reply_chat and self._telegram_output_dir else APP_DIR/"library"
        try:
            output_dir=require_d_drive(output_dir)
            output_dir.mkdir(parents=True,exist_ok=True)
            output_path=output_dir/f"ideogram_{variant.weight_format.lower()}_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}.png"
            check_download_space(output_path,expected_size=64*1024*1024)
        except (ModelManagerError,OSError) as exc:
            self._generation_notice("D: output storage required",str(exc))
            return
        options={
            "width":width,
            "height":height,
            "seed":seed,
            "magic_prompt":self.ideogram_magic_prompt.isChecked(),
            "snapback":self.ideogram_snapback.isChecked(),
            "model_family":variant.variant_id,
        }
        self.last_opts=dict(options)
        prepared={
            "variant":variant,
            "specs":specs,
            "model_root":model_root,
            "references":references,
            "options":options,
            "output_path":output_path,
            "operation":f"{variant.label} generation" if not references else f"{variant.label} image editing",
            "telegram_job":self._dispatching_telegram_job,
        }
        self.active_request_prompt=prompt
        self.save_config()
        self._save_prompt_text(output_path,prompt,"",prepared["telegram_job"].get("chat_id") if prepared["telegram_job"] else None)
        if self.offline_translation.isChecked() and any("\u0600"<=char<="\u06ff" for char in prompt):
            translator=next((item for item in self.all_model_files() if item.key=="translator_ar_en"),None)
            package_file=self.model_target(translator,Path(self.model_dir.text())) if translator else None
            if not package_file or not package_file.is_file():
                self._generation_notice(
                    "Translator not downloaded",
                    "Download the offline Arabic → English translator from Models & Engine. The Arabic prompt will not be sent to a translation service.",
                )
                return
            self._pending_ideogram_generation=prepared
            self.generate_btn.setEnabled(False)
            self.cancel_btn.setEnabled(False)
            self.status.setText("Translating Ideogram prompt locally…")
            self.translation_worker=PromptTranslationWorker(prompt,"",package_file)
            self.translation_worker.completed.connect(self._ideogram_translation_done)
            self.translation_worker.finished.connect(self._translation_thread_finished)
            self.translation_worker.start()
            return
        self._submit_ideogram_generation(prepared,prompt)

    def _ideogram_translation_done(self,ok,prompt_en,_negative_en,message):
        prepared=getattr(self,"_pending_ideogram_generation",None)
        self._pending_ideogram_generation=None
        if not ok or not prepared:
            self.generate_btn.setEnabled(True)
            self.cancel_btn.setEnabled(False)
            self.status.setText(message)
            self._generation_notice("Offline translation failed",message)
            return
        self._submit_ideogram_generation(prepared,prompt_en)

    def _submit_ideogram_generation(self,prepared,prompt):
        variant=prepared["variant"]
        request=JobRequest(
            job_id=uuid.uuid4().hex,
            provider_id=IDEOGRAM_PROVIDER_ID,
            model_id=variant.variant_id,
            model_revision=variant.revision,
            task="image-edit" if prepared["references"] else "text-to-image",
            modality="image",
            input_asset_ids=tuple(str(path) for path in prepared["references"]),
            parameters=dict(prepared["options"]),
            output_dir=prepared["output_path"].parent,
            safety_approved=bool(self.legal_ack.isChecked()),
            network_policy="external_safety_screening",
        )
        resource_lease=None
        try:
            hive_text_key=load_token(IDEOGRAM_HIVE_TEXT_TOKEN_PATH)
            hive_visual_key=load_token(IDEOGRAM_HIVE_VISUAL_TOKEN_PATH)
            self.job_manager.create(request)
            self.job_manager.transition(request.job_id,JobState.PREFLIGHT,"Validating gated model files, runtime, safety and resources.")
            required_paths=ideogram_required_paths(
                prepared["model_root"],
                magic_prompt=bool(prepared["options"].get("magic_prompt",True)),
            )
            weight_files=tuple(
                require_d_drive(prepared["model_root"]/relative_path)
                for relative_path in required_paths
            )
            resource_lease=self.resource_manager.reserve(
                ResourceRequest(
                    request.job_id,
                    request.provider_id,
                    request.model_id,
                    weight_files,
                )
            )
            if resource_lease.warnings:
                self.statusBar().showMessage(
                    "Resource warning: "+" ".join(resource_lease.warnings),
                    15000,
                )
            worker=self.engine_router.submit_ideogram_generation(
                request,
                prompt=prompt,
                output_path=prepared["output_path"],
                model_root=prepared["model_root"],
                model_files=prepared["specs"],
                verified_models=self.verified_models,
                references=prepared["references"],
                options=prepared["options"],
                hive_text_key=hive_text_key,
                hive_visual_key=hive_visual_key,
            )
            worker.finished.connect(resource_lease.release)
            ideogram_provider=self.engine_router.registry.get(IDEOGRAM_PROVIDER_ID)
            self._ideogram_runtime_probe=ideogram_provider.last_probe
            self.job_manager.transition(request.job_id,JobState.STARTING,"Starting the isolated Ideogram provider.")
            self.job_manager.transition(request.job_id,JobState.RUNNING,"Ideogram provider worker started.")
            self.job_manager.bind_cancel(request.job_id,lambda:ideogram_provider.cancel(request.job_id))
            worker.progress.connect(
                lambda done,total,stage,_eta,job_id=request.job_id:
                    self._record_job_progress(job_id,done,total,stage)
            )
            worker.progress.connect(
                lambda _done,_total,stage,eta:
                    self.status.setText(stage+(f" • {eta}" if eta else ""))
            )
            worker.completed.connect(
                lambda ok,message,data,jid=request.job_id,mid=variant.variant_id,req=request:
                    self._complete_routed_job(jid,mid,Path(),req,ok,message,data)
            )
            worker.setProperty("mossJobId",request.job_id)
        except (EngineRouterError,JobManagerError,ModelManagerError,RuntimeManagerError,ResourceManagerError,IdeogramRuntimeError,OSError,UnicodeDecodeError,ValueError) as exc:
            if resource_lease:
                resource_lease.release()
            provider=self.engine_router.registry.get(IDEOGRAM_PROVIDER_ID)
            self._ideogram_runtime_probe=provider.last_probe
            self.refresh_models()
            try:
                record=self.job_manager.get(request.job_id)
                if record.state not in {
                    JobState.COMPLETED.value,JobState.FAILED.value,JobState.CANCELLED.value,JobState.RECOVERABLE.value,
                }:
                    self.job_manager.transition(request.job_id,JobState.FAILED,str(exc))
            except JobManagerError as persist_exc:
                self.statusBar().showMessage(
                    f"Could not persist Ideogram preflight failure to job history: {persist_exc}",
                    15000,
                )
            self.generate_btn.setEnabled(True)
            self.cancel_btn.setEnabled(False)
            self._generation_notice("Ideogram preflight failed",str(exc))
            return
        self.ideogram_runtime_status.setText("Runtime and model preflight passed; execution not yet validated.")
        self.refresh_models()
        job=prepared["telegram_job"]
        if job:
            job["started_at"]=time.monotonic()
            job["output_path"]=str(prepared["output_path"])
            job["operation"]=prepared["operation"]
            job["stage"]="Loading Ideogram runtime and model"
            job["progress"]=-1
            job["eta"]=""
            self.telegram_workers[worker]=job
            worker.output.connect(self.append_log)
            worker.progress.connect(self._telegram_worker_progress)
            worker.completed.connect(self._telegram_worker_completed)
            worker.finished.connect(self._telegram_worker_finished)
            job["worker_started"]=True
            self.update_telegram_progress_message(force=True)
            try:
                worker.start()
            except RuntimeError as exc:
                if resource_lease:
                    resource_lease.release()
                self.telegram_workers.pop(worker,None)
                job["worker_started"]=False
                self.job_manager.finish(request.job_id,ProviderResult(False,message=str(exc)))
                self._release_telegram_job(job)
                self.telegram_worker.send_text(job["chat_id"],f"Ideogram generation could not start: {exc}")
        else:
            self.operation_name=prepared["operation"]
            self.generation_started=time.monotonic()
            self.elapsed_label.setText("Elapsed: 00:00:00")
            self.elapsed_timer.start(1000)
            self.worker=worker
            self.worker.output.connect(self.append_log)
            self.worker.completed.connect(self.generation_done)
            self._generation_result_received=False
            self.worker.finished.connect(lambda worker=self.worker:self._generation_thread_finished(worker))
            self.generate_btn.setEnabled(False)
            self.cancel_btn.setEnabled(True)
            self.status.setText(f"{prepared['operation']}: starting isolated runtime…")
            try:
                self.worker.start()
            except RuntimeError as exc:
                if resource_lease:
                    resource_lease.release()
                self.job_manager.finish(request.job_id,ProviderResult(False,message=str(exc)))
                self.elapsed_timer.stop()
                self.generation_started=None
                self.generate_btn.setEnabled(True)
                self.cancel_btn.setEnabled(False)
                QMessageBox.warning(self,"Ideogram generation could not start",str(exc))

    def generate(self, prompt_override=None):

        if not self._dispatching_telegram_job and len(self.telegram_active_jobs)>=self.telegram_max_concurrent:

            QMessageBox.information(self,"Image queue is full","Two image tasks are already running. Wait for one to finish before starting another."); return

        if not self.legal_ack.isChecked(): self._generation_notice("Usage confirmation","Confirm lawful use before generating."); return

        prompt=(self.prompt.toPlainText() if prompt_override is None else str(prompt_override)).strip()

        if not prompt: self._generation_notice("Prompt required","Enter an image prompt first."); return

        paths=self.model_paths(); engine=Path(self.engine_path.text())

        selected_model=self.model_selector.currentData()

        self._model_hardware_snapshot=hardware_snapshot()

        if selected_model in {item.variant_id for item in IDEOGRAM_46_VARIANTS}:
            self._start_ideogram_generation(prompt)
            return

        is_edit=selected_model=="qwen_edit"

        is_sdxl=selected_model in SDXL_MODEL_KEYS

        is_qwen_turbo=selected_model=="qwen_turbo"

        is_p_h3=selected_model=="p_h3_image"

        is_wan_video=selected_model=="wan22_i2v"

        if is_wan_video and not self.edit_source_path:

            self._generation_notice("Source image required","Wan2.2 image-to-video needs a source image. Add an image with ‘Add Image / Choose from Library’ first."); return

        suite_profile=next((s for s in MODEL_SUITES if s.get("family")==selected_model),None)

        is_new_family=bool(suite_profile)

        required_profile=suite_profile or next((s for s in MODEL_SUITES if s["id"]==selected_model),None)

        if is_p_h3:
            has_qwen = all(paths.get(k) and paths[k].is_file() for k in ("qwen_turbo_diffusion","qwen_turbo_encoder","qwen_turbo_vae"))
            if has_qwen:
                reply = QMessageBox.question(
                    self,
                    "P-H3-Image Requires ComfyUI (21 GB VRAM)",
                    "PrunaAI P-H3-Image W4A8 uses custom ComfyUI tensors and requires ~21 GB VRAM.\n\n"
                    "⚡ Qwen-Image-2.1-Turbo (8-Step Fast) is fully downloaded and verified on your PC.\n\n"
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
            return

        # One real compatibility check for the selected model and backend.
        check_definition=catalog_definition(selected_model)
        if check_definition is not None:
            verdict=self._assess_definition(check_definition)
            if not verdict.runnable:
                message=verdict.message+(". "+verdict.detail if verdict.detail else ".")
                self._generation_notice(str(verdict.status),message)
                return
            if verdict.slow:
                self.statusBar().showMessage(f"{check_definition.label}: {verdict.message}. {verdict.detail}",12000)

        if is_edit and not self.edit_source_path:

            self._generation_notice("Image required","Qwen Image Edit needs an attached source image. Choose a different model for text-to-image generation."); return

        if is_sdxl:

            needed=[selected_model]

            paths["sdxl_checkpoint"]=paths[selected_model]

        elif is_edit:

            needed=["edit_diffusion","edit_llm","edit_vision","edit_vae"]

            paths.update({"base":paths["edit_diffusion"],"qwen":paths["edit_llm"],"llm_vision":paths["edit_vision"],"vae":paths["edit_vae"]})

        elif is_qwen_turbo:

            needed=["qwen_turbo_diffusion","qwen_turbo_encoder","qwen_turbo_vae"]

        elif is_new_family:

            needed=list(suite_profile["keys"])

        elif is_p_h3:

            needed=["p_h3_diffusion","p_h3_text_encoder","p_h3_vae"]

        else:

            needed=["base","qwen","vae","tokenizer"] + (["alt_lora" if self.lora_variant.currentData()=="alt" else "original_lora"] if self.lora_enabled.isChecked() else [])

        missing=[k for k in needed if not paths[k].is_file()]

        if missing:

            self._generation_notice("Missing model files","Download the required files from Models & Engine first: "+", ".join(missing))

            return

        if not engine.is_file(): self._generation_notice("Engine Not selected","Choose an sd-cli.exe build that supports MOSS Image."); return

        out=Path(self._telegram_output_dir) if self.telegram_reply_chat and self._telegram_output_dir else APP_DIR/"library"

        out.mkdir(parents=True,exist_ok=True); outfile=out/f"{selected_model}_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}{'.mp4' if is_wan_video else '.png'}"

        alignment=32 if is_edit else 16

        if self.width.value()%alignment or self.height.value()%alignment: self._generation_notice("Invalid dimensions",f"Width and height must be multiples of {alignment} for this model."); return

        width,height,steps=self.width.value(),self.height.value(),self.steps.value()

        chosen_seed=self.seed.text().strip() or "-1"

        if chosen_seed in ("-1","random"): chosen_seed=str(secrets.randbelow(2**31-1))

        chosen_steps = (suite_profile.get("steps",8) if is_new_family else (8 if (is_qwen_turbo or is_p_h3) and steps > 12 else steps))
        # Auto speed caps: keep weak PCs fast without touching strong PCs.
        try:
            if getattr(self, "speed_mode", None) is not None and self.speed_mode.isChecked():
                _snap = hardware_snapshot()
                _vram = float(str(_snap.get("VRAM", "0")).split()[0])
                _ram = float(str(_snap.get("RAM total", "0")).split()[0])
                _cores = int(str(_snap.get("CPU cores", "4")).split()[0])
                _eng = str(self.cfg.get("engine", "")).lower()
                _gpu_engine = "cuda" in _eng
                if not _gpu_engine:
                    if _cores <= 4 or _ram < 16:
                        chosen_steps = min(chosen_steps, 12)
                    if _vram < 6 and _ram < 16:
                        width = min(width, 768); height = min(height, 768)
                    elif _vram < 8:
                        width = min(width, 1024); height = min(height, 1024)
                elif _vram < 6:
                    chosen_steps = min(chosen_steps, 16)
        except Exception:
            pass

        chosen_cfg = (suite_profile.get("cfg",1.0) if is_new_family else (1.0 if (is_qwen_turbo or is_p_h3) and self.cfg_scale.value() > 2.0 else (2.5 if is_edit else self.cfg_scale.value())))

        model_family = selected_model if is_new_family else ("qwen_turbo" if is_qwen_turbo else ("p_h3_image" if is_p_h3 else ("sdxl" if is_sdxl else "moss")))

        ref_image = self.edit_source_path if (is_edit or is_qwen_turbo or is_p_h3 or selected_model=="flux2_klein") else None

        detected_vram=0.0
        try: detected_vram=float(hardware_snapshot().get("VRAM","0").split()[0])
        except (ValueError,IndexError): pass
        qwen_auto_offload=(is_qwen_turbo or is_new_family) and 0 < detected_vram < (suite_profile.get("recommended_vram_gb",16) if is_new_family else 16)
        execution_mode=self.execution_mode.currentData() if hasattr(self,"execution_mode") else "auto"
        backend_opts=engine_args_for_mode(execution_mode,self._engine_caps(),offload=self.offload.isChecked())
        opts={"width":width,"height":height,"steps":chosen_steps,"cfg":chosen_cfg,"flow_shift":3 if is_edit else self.flow_shift.value(),"sampler":self.sampler.currentText(),"scheduler":self.scheduler.currentText(),"seed":chosen_seed,"quality":(self.quality_profile.currentData() if hasattr(self,"quality_profile") else "standard"),"aspect_ratio":(self.aspect_selector.currentData() if hasattr(self,"aspect_selector") else "1:1"),"negative":self.negative.text().strip(),"lora_enabled":(self.lora_enabled.isChecked() and selected_model=="moss"),"lora_path":str(paths[needed[-1]]) if selected_model=="moss" and self.lora_enabled.isChecked() else None,"lora_strength":self.lora_strength.value(),"offload":(bool(backend_opts.get("offload")) or qwen_auto_offload or (is_edit and backend_opts.get("compute_backend")!="cpu")),"model_family":model_family,"performance_mode":False,"reference_image":ref_image,"init_image":self.edit_source_path if (is_sdxl or is_wan_video) and self.edit_source_path else None,"strength":0.65,"cpu_threads":self.cpu_threads.value(),"params_backend":self.params_backend.currentData(),"compute_backend":backend_opts.get("compute_backend","auto"),"mmap_models":self.mmap_models.isChecked(),"photorealistic":self.photorealistic_mode.isChecked() and not is_edit,"required_model_keys":tuple(needed)}

        if is_wan_video:
            opts.update({"video_frames":int(self.video_frames.value()),"fps":int(self.video_fps.value()),"lora_enabled":self.lora_enabled.isChecked(),"flow_shift":5.0,"steps":max(2,int(chosen_steps))})

        self.last_opts=opts; self.active_request_prompt=prompt; self.active_request_negative=opts["negative"]; self.save_config(); operation=("Qwen image edit" if is_edit else ("Wan2.2 video generation" if is_wan_video else f"{self.model_selector.currentText()} generation"))

        if self.offline_translation.isChecked() and any("\u0600" <= char <= "\u06ff" for char in (prompt+opts["negative"])):

            translator=next((s for s in self.all_model_files() if s.key=="translator_ar_en"),None)

            package_file=self.model_target(translator,Path(self.model_dir.text())) if translator else None

            if not package_file or not package_file.is_file():

                self._generation_notice("Translator not downloaded","Download ‘Offline Arabic → English Translator’ from Models & Engine. The translation runs locally and your Arabic prompt is not sent to an online service."); return

            self.pending_generation=(engine,paths,opts,prompt,outfile,operation)

            self._pending_telegram_job=self._dispatching_telegram_job

            self.generate_btn.setEnabled(False); self.cancel_btn.setEnabled(False); self.status.setText("Translating prompt locally…")

            if self.telegram_active_job is not None: self.telegram_active_job["stage"]="Translating Arabic prompt offline"; self.update_telegram_progress_message(force=True)

            self.translation_worker=PromptTranslationWorker(prompt,opts["negative"],package_file)

            self.translation_worker.completed.connect(self.translation_done); self.translation_worker.finished.connect(self._translation_thread_finished); self.translation_worker.start(); return

        self.start_worker(engine,paths,opts,prompt,outfile,operation)



    def _generation_notice(self,title,message):

        if self.telegram_reply_chat and self.telegram_worker and self.telegram_worker.isRunning():

            chat=self.telegram_reply_chat

            if title=="Usage confirmation":

                message="keyword keyword «keyword keyword» keyword keyword keyword keyword keyword.\nTap the confirmation button, then send your image description again."

            self.telegram_worker.send_text(chat,f"{title}: {message}")

            if title=="Usage confirmation": self.telegram_worker.send_consent_menu(chat)

            self.telegram_reply_chat=None; self._telegram_output_dir=None

        else:

            QMessageBox.warning(self,title,message)



    def translation_done(self,ok,prompt_en,negative_en,message):

        telegram_job=self._pending_telegram_job

        self._pending_telegram_job=None

        if not ok:

            self.pending_generation=None; self.generate_btn.setEnabled(True); self.cancel_btn.setEnabled(False); self.status.setText(message)

            if telegram_job:

                self._finish_telegram_progress("⚠️ Prompt translation failed.",telegram_job)

                self.telegram_worker.send_text(telegram_job["chat_id"],f"Offline translation failed: {message}")

                self._release_telegram_job(telegram_job)

            else: self._generation_notice("Offline translation failed",message)

            self.pending_generation=None; QTimer.singleShot(0,self._start_next_telegram_job); return

        engine,paths,opts,_original_prompt,outfile,operation=self.pending_generation

        self.pending_generation=None; opts["negative"]=negative_en; opts["translated_prompt_hidden"]=True

        self._dispatching_telegram_job=telegram_job

        try: self.start_worker(engine,paths,opts,prompt_en,outfile,operation)

        finally: self._dispatching_telegram_job=None


    def _create_routed_generation_worker(self,engine,paths,opts,prompt,outfile):
        model_id=str(opts.get("model_family") or self.model_selector.currentData() or "unknown")
        is_video_job=opts.get("model_family")=="wan22_i2v"
        if opts.get("upscale_model"):
            task="upscale"
        elif is_video_job:
            task="image-to-video"
        elif opts.get("reference_image") or opts.get("init_image"):
            task="image-edit"
        else:
            task="text-to-image"
        request=JobRequest(
            job_id=uuid.uuid4().hex,
            provider_id="stable-diffusion.cpp",
            model_id=model_id,
            model_revision=str(opts.get("model_revision","")),
            task=task,
            modality="video" if is_video_job else "image",
            input_asset_ids=(str(opts.get("reference_image") or opts.get("init_image")),) if opts.get("reference_image") or opts.get("init_image") else (),
            parameters={
                key:opts[key]
                for key in ("width","height","steps","cfg","required_model_keys")
                if key in opts
            },
            output_dir=Path(outfile).parent,
            safety_approved=bool(getattr(self,"legal_ack",None) and self.legal_ack.isChecked()),
            network_policy="local_only",
        )
        self.job_manager.create(request)
        resource_lease=None
        try:
            self.job_manager.transition(request.job_id,JobState.PREFLIGHT,"Checking provider, runtime, paths and local resources.")
            weight_files=tuple(
                require_d_drive(Path(paths[key]))
                for key in request.parameters.get("required_model_keys",())
                if paths.get(key)
            )
            resource_lease=self.resource_manager.reserve(
                ResourceRequest(request.job_id,request.provider_id,request.model_id,weight_files)
            )
            if resource_lease.warnings:
                self.statusBar().showMessage(
                    "Resource warning: "+" ".join(resource_lease.warnings),
                    15000,
                )
            provider=self.engine_router.route(request)
            probe=provider.probe(Path(engine))
            if not probe.available:
                raise EngineRouterError(probe.details or "The stable-diffusion.cpp runtime is unavailable.")
            runtime=self.runtime_manager.register(
                f"sd-cpp-{self.runtime_manager.fingerprint(Path(engine))[:12]}",
                request.provider_id,
                Path(engine),
                probe.version or "version-unreported",
            )
            self.runtime_manager.activate(runtime.runtime_id)
            self.job_manager.transition(request.job_id,JobState.STARTING,"Starting the stable-diffusion.cpp provider.")
            worker=self.engine_router.submit_generation(
                request,
                executable=Path(engine),
                model_paths=paths,
                options=opts,
                prompt=prompt,
                output_path=Path(outfile),
                log_dir=LOG_DIR,
            )
            worker.finished.connect(resource_lease.release)
            self.job_manager.transition(request.job_id,JobState.RUNNING,"Provider worker started.")
            self.job_manager.bind_cancel(request.job_id,lambda:provider.cancel(request.job_id))
            worker.progress.connect(
                lambda done,total,stage,_eta,job_id=request.job_id:
                    self._record_job_progress(job_id,done,total,stage)
            )
            worker.completed.connect(
                lambda ok,message,data,jid=request.job_id,mid=model_id,exe=Path(engine),req=request:
                    self._complete_routed_job(jid,mid,exe,req,ok,message,data)
            )
            worker.setProperty("mossJobId",request.job_id)
            return worker
        except Exception as exc:
            if resource_lease:
                resource_lease.release()
            record=self.job_manager.get(request.job_id)
            if record.state not in {
                JobState.COMPLETED.value,
                JobState.FAILED.value,
                JobState.CANCELLED.value,
                JobState.RECOVERABLE.value,
            }:
                self.job_manager.transition(request.job_id,JobState.FAILED,str(exc))
            raise


    def _record_job_progress(self,job_id,completed,total,stage):
        try:
            self.job_manager.record_progress(job_id,completed,total,stage)
        except (JobManagerError,OSError) as exc:
            self.statusBar().showMessage(f"Job progress could not be persisted: {exc}",15000)


    def _complete_routed_job(self,job_id,model_id,engine,request,ok,message,data):
        if not ok:
            plan=self.resource_manager.recovery_plan(request.provider_id,message)
            if plan.memory_pressure:
                data["resource_recovery"]=plan.actions
                self.statusBar().showMessage(
                    "Memory pressure detected. "+" ".join(plan.actions),
                    30000,
                )
        try:
            if ok:
                provider=self.engine_router.registry.get(request.provider_id)
                result=provider.collect(job_id,Path(data.get("output","")),message)
            else:
                result=ProviderResult(False,message=message)
            record=self.job_manager.finish(
                job_id,
                result,
                cancelled=not ok and "cancel" in message.casefold(),
            )
        except (EngineRouterError,JobManagerError,ModelManagerError,RuntimeManagerError,IdeogramRuntimeError,IdeogramProviderError,OSError,ValueError) as exc:
            data["moss_job_validation_error"]=str(exc)
            self.statusBar().showMessage(f"Job evidence could not be verified: {exc}",15000)
            return

        if record.state!=JobState.COMPLETED.value or not record.outputs:
            if ok:
                data["moss_job_validation_error"]=record.message or "The provider output failed verification."
            return

        if request.provider_id==IDEOGRAM_PROVIDER_ID:
            variant=next(
                (item for item in IDEOGRAM_46_VARIANTS if item.variant_id==model_id),
                None,
            )
            if variant is None:
                return
            specs=tuple(
                spec for spec in self.custom_models
                if spec.repo==variant.repository
                and spec.revision==variant.revision
                and spec.repository_layout
            )
            index_spec=next((spec for spec in specs if spec.remote_path=="model_index.json"),None)
            if index_spec is None:
                return
            model_root=self.model_target(index_spec,Path(self.model_dir.text())).parent
            try:
                required_paths=ideogram_required_paths(
                    model_root,
                    magic_prompt=bool(request.parameters.get("magic_prompt",True)),
                )
                asset_fingerprint=self._ideogram_asset_fingerprint(specs,required_paths)
                runtime=self.engine_router.ideogram_runtime_manager.active()
                if not asset_fingerprint or runtime is None:
                    return
                evidence=ExecutionValidation(
                    variant_id=variant.variant_id,
                    asset_fingerprint=asset_fingerprint,
                    provider_id=IDEOGRAM_PROVIDER_ID,
                    runtime_fingerprint=runtime.fingerprint,
                    hardware_fingerprint=self.hardware_fingerprint,
                    test_kind="smoke_edit" if request.task=="image-edit" else "smoke_generation",
                    passed=True,
                    output_sha256=record.outputs[0]["sha256"],
                )
                self.execution_validation_registry.record(evidence)
            except (ModelManagerError,IdeogramProviderError,IdeogramRuntimeError,OSError) as exc:
                self.statusBar().showMessage(f"Ideogram generation succeeded, but validation evidence was not saved: {exc}",15000)
                return
            self.refresh_models()
            return

        suite=next((item for item in MODEL_SUITES if item["id"]==model_id),None)
        if suite is None:
            suite=self._suite_for_model_key(model_id)
        if not suite or not self._suite_integrity_verified(suite,Path(self.model_dir.text())):
            return
        try:
            runtime_stat=engine.stat()
            runtime_fingerprint=hashlib.sha256(
                f"{engine.resolve()}:{runtime_stat.st_size}:{runtime_stat.st_mtime_ns}".encode("utf-8")
            ).hexdigest()
            evidence=ExecutionValidation(
                variant_id=suite["id"],
                asset_fingerprint=self._suite_asset_fingerprint(suite,Path(self.model_dir.text())),
                provider_id=request.provider_id,
                runtime_fingerprint=runtime_fingerprint,
                hardware_fingerprint=self.hardware_fingerprint,
                test_kind="smoke_edit" if request.task=="image-edit" else "smoke_generation",
                passed=True,
                output_sha256=record.outputs[0]["sha256"],
            )
            self.execution_validation_registry.record(evidence)
        except (ModelManagerError,OSError) as exc:
            self.statusBar().showMessage(f"Generation succeeded, but model validation evidence was not saved: {exc}",15000)
            return
        self.refresh_models()


    def start_worker(self,engine,paths,opts,prompt,outfile,operation):

        if operation not in ("Real-ESRGAN upscale",):

            job=self._dispatching_telegram_job

            chat_id=job.get("chat_id") if job else self.telegram_reply_chat

            original_prompt=job.get("text",getattr(self,"active_request_prompt",prompt)) if job else getattr(self,"active_request_prompt",prompt)

            original_negative=job.get("negative",getattr(self,"active_request_negative",opts.get("negative",""))) if job else getattr(self,"active_request_negative",opts.get("negative",""))

            self._save_prompt_text(outfile,original_prompt,original_negative,chat_id)

        job=self._dispatching_telegram_job

        source_prompt=job.get("text",prompt) if job else getattr(self,"active_request_prompt",prompt)

        if not opts.get("reference_image"):

            prompt=self._apply_iraqi_style_prompt(prompt,source_prompt)

        if opts.get("reference_image"):

            prompt=("Edit the supplied source image in place. Preserve the exact identity, facial features, age, hairstyle, clothing, pose, body proportions, camera angle, framing, lighting, background, and every unmentioned detail. Do not recreate, replace, restyle, or redesign the subject or scene. Make only the specific change requested in these instructions, and keep all other pixels and visual details as close to the source image as possible. Instructions: ")+prompt

        if opts.get("photorealistic"):

            prompt=("photorealistic natural photography, true-to-life colors and lighting, realistic textures, "

                    "accurate subject anatomy and proportions, coherent scene, natural depth of field, "

                    "clear focal subject, high detail. Prompt: ")+prompt

            realism_negative = ("blurry, out of focus, low resolution, distorted anatomy, malformed body, extra or missing limbs, "
                                "duplicate subject, warped face, asymmetrical eyes, unnatural texture, noisy artifacts, oversharpening, text, watermark")


            opts["negative"]=(opts.get("negative","")+", "+realism_negative).strip(", ")

        try:
            worker=self._create_routed_generation_worker(engine,paths,opts,prompt,outfile)
        except (EngineRouterError,JobManagerError,RuntimeManagerError,ResourceManagerError,OSError,ValueError) as exc:
            self.generate_btn.setEnabled(True); self.cancel_btn.setEnabled(False)
            self._generation_notice("Generation preflight failed",str(exc))
            return

        if job:

            job["started_at"]=time.monotonic(); job["output_path"]=str(outfile); job["operation"]=operation; job["stage"]="Loading models and starting engine"; job["progress"]=-1; job["eta"]=""

            self.telegram_workers[worker]=job

            worker.output.connect(self.append_log); worker.progress.connect(self._telegram_worker_progress); worker.completed.connect(self._telegram_worker_completed); worker.finished.connect(self._telegram_worker_finished)

            job["worker_started"]=True

            self.update_telegram_progress_message(force=True)

            try: worker.start()

            except RuntimeError as exc:

                self.telegram_workers.pop(worker,None); job["worker_started"]=False
                self.job_manager.finish(str(worker.property("mossJobId")),ProviderResult(False,message=str(exc)))
                self.resource_manager.release(str(worker.property("mossJobId")))
                raise

        else:

            self.operation_name=operation; self.generation_started=time.monotonic(); self.elapsed_label.setText("Elapsed: 00:00:00")

            self.elapsed_timer.start(1000)

            self.worker=worker; self.worker.output.connect(self.append_log); self.worker.completed.connect(self.generation_done); self.worker.progress.connect(self._ui_worker_progress)

            self._generation_result_received=False

            self._ui_progress_reset("Starting: checking engine options")

            self.worker.finished.connect(lambda worker=self.worker:self._generation_thread_finished(worker))

            self.generate_btn.setEnabled(False); self.cancel_btn.setEnabled(True); self.status.setText(f"{operation}: Checking engine options and starting...")
            try: self.worker.start()
            except RuntimeError as exc:
                self.job_manager.finish(str(worker.property("mossJobId")),ProviderResult(False,message=str(exc)))
                self.resource_manager.release(str(worker.property("mossJobId")))
                self.generate_btn.setEnabled(True); self.cancel_btn.setEnabled(False)
                QMessageBox.warning(self,"Generation could not start",str(exc))



    @staticmethod

    def _apply_iraqi_style_prompt(prompt,original_prompt=""):

        import re

        trigger=re.compile(r"(?:iraqi_style|keyword\s*keyword|keyword\s*keyword|keyword\s*keyword|keyword(?:keyword|keyword)?|keyword|keyword|keyword|keyword|keyword|keyword|keyword|keyword|keyword|keyword|keyword|iraqi|iraq|rural|countryside|village)",re.I)

        combined=f"{original_prompt or ''}\n{prompt or ''}"

        if not trigger.search(combined): return prompt

        if re.search(r"iraqi courtyard visual style",prompt,re.I): return prompt

        profile_path=Path(__file__).resolve().parent/"image"/"iraqi_style.txt"

        try: profile=profile_path.read_text(encoding="utf-8").strip()

        except OSError: profile="Photorealistic Iraqi home courtyard, pale limestone and plaster walls, tiled patio, leafy vines and potted plants, patterned traditional majlis cushions, warm natural daylight, relaxed candid smartphone framing, authentic local residential details, realistic colors and textures. Use this as an environment and photography style only; do not copy a reference person's face, body, clothing, or pose."

        if re.search(r"keyword|keyword|keyword|keyword|keyword|rural|countryside|village",combined,re.I):

            profile += " Rural variation: a modest Iraqi village courtyard, date palms and orchard greenery, locally built brick or plaster walls, a simple shaded sitting area, natural ground, and warm late-afternoon light."

        return f"{profile} Requested scene: {str(prompt).strip()}"



    def _save_prompt_text(self,outfile,prompt,negative,telegram_chat=None):

        """Save prompts as UTF-8 text, separate from UI preview/history."""

        outfile=Path(outfile)

        folder=(APP_DIR/"telegram_prompts"/str(telegram_chat)) if telegram_chat else (APP_DIR/"prompts")

        try:

            folder.mkdir(parents=True,exist_ok=True)

            lines=["Prompt:",str(prompt or "").strip()]

            if str(negative or "").strip(): lines.extend(["","Negative prompt:",str(negative).strip()])

            (folder/f"{outfile.stem}.txt").write_text("\n".join(lines)+"\n",encoding="utf-8")

        except OSError as exc:

            self.status.setText(f"Could not save prompt text: {exc}")



    def _generation_thread_finished(self,worker):

        if worker.isRunning() or not getattr(self,"_generation_result_received",False):

            QTimer.singleShot(25,lambda worker=worker:self._generation_thread_finished(worker)); return

        if self.worker is worker: self.worker=None

        self.update_telegram_queue_status()

        QTimer.singleShot(0,self._start_next_telegram_job)



    def _translation_thread_finished(self):

        QTimer.singleShot(0,self._start_next_telegram_job)



    def _start_next_telegram_job(self):

        if not self.telegram_worker or not self.telegram_worker.isRunning(): return

        while self.telegram_generation_queue:
            scheduler=self.resource_manager.status()
            if scheduler.active_jobs>=scheduler.effective_capacity:
                break

            # Translation uses one shared offline translator instance; schedule

            # another job after that short preparation step completes.

            if getattr(self,"translation_worker",None) and self.translation_worker.isRunning(): break

            job=self.telegram_generation_queue.popleft()

            job.update(task_id=uuid.uuid4().hex[:10],started_at=time.monotonic(),stage="Preparing your request",progress=-1,eta="",last_progress_sent="")

            self.telegram_active_jobs[job["task_id"]]=job; self.telegram_active_job=job

            self.telegram_worker.start_progress_message(job["chat_id"],job["task_id"],self.telegram_progress_text(job))

            self.telegram_progress_timer.start()

            self.update_telegram_queue_status()

            self._dispatching_telegram_job=job; self._dispatching_telegram_queue=True

            try: self.handle_telegram_command(job["chat_id"],job["command"],job["text"],job["image_path"],job=job)

            except Exception as exc:

                job["worker_started"]=False

                self.telegram_worker.send_text(job["chat_id"],f"Could not start this request: {exc}")

            finally:

                self._dispatching_telegram_queue=False; self._dispatching_telegram_job=None

                self.telegram_reply_chat=None; self._telegram_output_dir=None

            if not job.get("worker_started") and self._pending_telegram_job is not job:

                self._finish_telegram_progress("⚠️ This request could not start. See the message above.",job)

                self._release_telegram_job(job,dispatch=False)

            if getattr(self,"translation_worker",None) and self.translation_worker.isRunning(): break

        self.update_telegram_queue_status()



    @staticmethod

    def telegram_progress_text(job):

        elapsed=max(0,int(time.monotonic()-job.get("started_at",time.monotonic())))

        minutes,seconds=divmod(elapsed,60)

        percent=int(job.get("progress",-1)); width=14

        if percent>=0:

            filled=round(width*min(100,percent)/100); bar="█"*filled+"░"*(width-filled)

            progress=f"{bar} {min(100,percent)}%"

        else:

            offset=(elapsed//3)%(width-3); bar="░"*offset+"█"*3+"░"*(width-offset-3)

            progress=f"{bar}  ···"

        eta=job.get("eta","")

        remaining=f"Estimated remaining: {eta}" if eta else "Estimated remaining: calculating…"

        return f"🖼 Creating your image..."



    def update_telegram_progress_message(self,force=False):

        if not self.telegram_worker or not self.telegram_worker.isRunning(): return

        for job in tuple(self.telegram_active_jobs.values()):

            message=self.telegram_progress_text(job)

            if force or message!=job.get("last_progress_sent"):

                self.telegram_worker.update_progress_message(job["chat_id"],job["task_id"],message)

                job["last_progress_sent"]=message



    def _finish_telegram_progress(self,text):

        job=self.telegram_active_job

        self._finish_telegram_progress(text,job)



    def _finish_telegram_progress(self,text,job):

        if job and self.telegram_worker and self.telegram_worker.isRunning():

            self.telegram_worker.finish_progress_message(job["chat_id"],job["task_id"],text)



    def update_telegram_queue_status(self):

        if not hasattr(self,"telegram_queue_status"): return

        active=len(self.telegram_active_jobs)+(1 if self.worker and self.worker.isRunning() else 0)

        capacity=self.resource_manager.status().effective_capacity
        self.telegram_queue_status.setText(f"Image queue · {len(self.telegram_generation_queue)} waiting · {active} active (up to {capacity} at once)")



    def set_telegram_concurrency(self,value):

        self.telegram_max_concurrent=max(1,min(self.telegram_concurrency_capacity["recommended"],int(value)))
        self.resource_manager.set_max_concurrent_jobs(self.telegram_max_concurrent)

        self.cfg["telegram_concurrency"]=self.telegram_max_concurrent

        self.update_telegram_queue_status()

        self._update_concurrency_hint()

        self.save_config()

        QTimer.singleShot(0,self._start_next_telegram_job)



    def auto_detect_and_set_concurrency(self):

        self.device_info=hardware_snapshot()

        info=self.detect_system_concurrency_capacity(self.device_info)

        recommended=max(1,info["recommended"])

        if hasattr(self,"telegram_concurrency"):

            self.telegram_concurrency.setValue(recommended)

        self.set_telegram_concurrency(recommended)

        self._update_concurrency_hint()

        QMessageBox.information(

            self,

            "keyword keyword keyword keyword keyword",

            f"Detected Specifications:\n"

            f"• CPU: {self.device_info.get('CPU cores', '')}\n"

            f"• RAM: {self.device_info.get('RAM total', '')}\n"

            f"• GPU: {self.device_info.get('GPU', '')} ({self.device_info.get('VRAM', '')})\n"

            f"• System Tier: {info['tier']}\n\n"

            f"keyword keyword keyword keyword keyword keyword: {recommended} keyword keyword keyword keyword."

        )



    def _update_concurrency_hint(self):

        if not hasattr(self,"concurrency_hint_label"): return

        info=self.detect_system_concurrency_capacity(self.device_info)

        rec=info["recommended"]

        curr=self.telegram_max_concurrent

        tier=info["tier"]

        self.concurrency_hint_label.setText(

            f"💡 Hardware Specs Detected: {tier} | keyword keyword keyword keyword: {rec} keyword keyword keyword (keyword keyword: {curr}). "

            f"keyword keyword 50 keyword keyword keyword keyword keyword."

        )



    def _telegram_worker_progress(self,completed,total,stage,eta=""):

        worker=self.sender(); job=self.telegram_workers.get(worker)

        if not job or total<=0: return

        job["progress"]=max(0,min(100,round(100*completed/total))); job["stage"]=stage; job["eta"]=eta

        self.update_telegram_progress_message(force=True)



    def _telegram_worker_completed(self,ok,message,data):

        worker=self.sender(); job=self.telegram_workers.get(worker)

        if not job: return

        elapsed=max(0,time.monotonic()-job.get("started_at",time.monotonic()))

        if ok and Path(data.get("output","")).is_file():

            self._finish_telegram_progress("✅ Image complete. Sending it to you now…",job)

            prompt=str(job.get("text","")).strip()

            description=("Description / prompt: "+prompt[:720]+("…" if len(prompt)>720 else "")) if prompt else "Image enhancement complete."

            caption=f"{description}\n{elapsed/60:.2f} min · {Path(data['output']).name}"

            self.telegram_worker.send_result_photo(job["chat_id"],data["output"],caption,prompt,job.get("model_key",""),job.get("quality",""))

            self.telegram_worker.send_followup_menu(job["chat_id"])



            # Forward copy of the generated image to the main bot administrator with exact requester details

            admin_id = str(self.telegram_admin_chat_id).strip()

            user_id = str(job["chat_id"]).strip()

            if admin_id and self.telegram_worker and self.telegram_worker.isRunning() and admin_id != user_id:

                user_record = self.telegram_user_settings.get(user_id, {})

                user_name = user_record.get("name") or self.telegram_access_requests.get(user_id, {}).get("name") or "Telegram User"

                admin_caption = (

                    f"🔔 keyword keyword keyword keyword keyword User:\n"

                    f"👤 User: {user_name}\n"

                    f"🆔 Chat ID: {user_id}\n"

                    f"⏱ Elapsed time: {elapsed/60:.2f} minutes\n"

                    f"📝 Prompt:\n{prompt[:600] if prompt else 'keyword/keyword keyword'}\n"

                    f"📁 Filename: {Path(data['output']).name}"

                )

                self.telegram_worker.send_photo(admin_id, data["output"], admin_caption)

        else:

            self._finish_telegram_progress("⚠️ Image generation failed. Details will follow.",job)
            message=append_recovery_advice(message,data.get("resource_recovery",()))
            self.telegram_worker.send_text(job["chat_id"],f"Image task failed: {message}")



    def _telegram_worker_finished(self):

        worker=self.sender(); job=self.telegram_workers.pop(worker,None)

        if job: self._release_telegram_job(job)

        worker.deleteLater()



    def _release_telegram_job(self,job,dispatch=True):

        self.telegram_active_jobs.pop(job.get("task_id"),None)

        self.telegram_pending_by_chat.discard(job.get("chat_id",""))

        if self.telegram_active_job is job: self.telegram_active_job=next(iter(self.telegram_active_jobs.values()),None)

        if self.telegram_reply_chat==job.get("chat_id"):

            self.telegram_reply_chat=None; self._telegram_output_dir=None

        if not self.telegram_active_jobs: self.telegram_progress_timer.stop()

        self.update_telegram_queue_status()

        if dispatch: QTimer.singleShot(0,self._start_next_telegram_job)



    def telegram_chat_image_dir(self, chat_id, model_key="images"):

        """Folder for one chat's results, nested under the configured bot archive."""

        chat_id=str(chat_id).strip()

        if not re.fullmatch(r"-?\d+",chat_id):

            raise ValueError("Invalid Telegram Chat ID for image storage.")

        root=Path(self.telegram_output_dir.text()).expanduser()

        if model_key is None:

            return root / chat_id

        model_key=re.sub(r"[^A-Za-z0-9_-]+","_",str(model_key)).strip("_") or "images"

        return root / chat_id / model_key



    def _ui_progress_reset(self, text="Idle", value=0):

        bar=getattr(self,"progress_bar",None)

        if bar is not None:

            bar.setRange(0,100); bar.setValue(max(0,min(100,int(value)))); bar.setFormat(f"{int(value)}%" if value else "Ready")

        label=getattr(self,"progress_label",None)

        if label is not None: label.setText(text)



    def _ui_worker_progress(self, completed, total, stage, eta=""):

        # Runs in the UI thread through a queued signal. It only updates labels

        # and a bar, so the window stays responsive during long generation.

        bar=getattr(self,"progress_bar",None)

        try:

            completed=int(completed); total=int(total)

        except (TypeError, ValueError):

            return

        percent=int(completed*100/max(total,1)) if total>0 else 0

        if stage.casefold().startswith("loading"):

            percent=max(2,min(percent,5))

        elif stage.casefold().startswith(("decoding","saving","finishing")):

            percent=max(percent,95)

        if bar is not None:

            bar.setRange(0,100); bar.setValue(max(0,min(100,percent))); bar.setFormat(f"{percent}%")

        detail=f"{stage} — {completed}/{total}" if total>0 else stage

        if eta: detail+=f" • {eta}"

        if getattr(self,"generation_started",None):

            elapsed=max(0,int(time.monotonic()-self.generation_started)); detail+=f" • elapsed {elapsed//60:02d}:{elapsed%60:02d}"

        label=getattr(self,"progress_label",None)

        if label is not None: label.setText(detail)



    def update_elapsed_display(self):

        if self.generation_started is None: return

        elapsed=max(0,int(time.monotonic()-self.generation_started)); hours,rem=divmod(elapsed,3600); minutes,seconds=divmod(rem,60)

        self.elapsed_label.setText(f"Elapsed since engine start: {hours:02d}:{minutes:02d}:{seconds:02d}")



    def append_log(self,text):

        # Engine progress bars print many lines per second. Limit label updates

        # to a steady rate so the UI thread is not flooded.

        clean=text.replace("\x1b[K", "").replace("\r", " ").strip()

        if not clean: return

        now=time.monotonic()

        self._log_pending_text=clean

        if now-getattr(self,"_log_last_paint",0.0)<0.15:

            if getattr(self,"_log_paint_timer",None) is None:

                t=QTimer(self); t.setSingleShot(True); t.timeout.connect(self._paint_pending_log); self._log_paint_timer=t

            if not self._log_paint_timer.isActive(): self._log_paint_timer.start(160)

            return

        self._log_last_paint=now

        self.status.setText(clean[-180:])



    def _paint_pending_log(self):

        text=getattr(self,"_log_pending_text","")

        if text:

            self.status.setText(text[-180:])

            self._log_last_paint=time.monotonic()



    def generation_done(self,ok,message,data):

        if data.get("moss_job_validation_error"):
            ok=False
            message=str(data["moss_job_validation_error"])
        message=append_recovery_advice(message,data.get("resource_recovery",()))
        self._generation_result_received=True

        telegram_chat = self.telegram_reply_chat

        self.elapsed_timer.stop(); elapsed=max(0,time.monotonic()-self.generation_started) if self.generation_started else 0; self.generation_started=None

        self.generate_btn.setEnabled(True); self.cancel_btn.setEnabled(False); self.status.setText(message)

        timings=data.get("timings") or {}

        if ok: self._ui_progress_reset("Finished",100)

        elif "cancel" in message.casefold(): self._ui_progress_reset("Cancelled",0)

        else: self._ui_progress_reset("Failed",0)

        if timings and getattr(self,"progress_label",None) is not None:

            self.progress_label.setText("Profile: "+self._format_timings(timings))

        hours,rem=divmod(int(elapsed),3600); minutes,seconds=divmod(rem,60)

        self.elapsed_label.setText(f"Total elapsed: {hours:02d}:{minutes:02d}:{seconds:02d} ({elapsed/60:.2f} minutes)")

        if ok and Path(data["output"]).exists():

            output=Path(data["output"]); is_video_output=output.suffix.casefold() in {".mp4",".webm",".avi"}; image_bytes=None if is_video_output else output.read_bytes()

            data.pop("effective_prompt",None)

            # Keep Telegram-created images private to the bot recipient; they

            # are sent through Telegram and must not replace the desktop preview.

            if not telegram_chat:

                self.current_image=str(output); self.current_image_bytes=None; self.preview_hidden=False; self.update_preview_actions()

                if is_video_output:

                    self.preview.clear(); self.preview.setText(f"🎬 Video saved: {output.name}\nDouble-click to play")

                else: self.show_image(self.current_image)

            ideogram_job=(self.last_opts or {}).get("model_family") in {item.variant_id for item in IDEOGRAM_46_VARIANTS}
            record={
                **data,
                "lora":"not applicable" if ideogram_job else (self.lora_variant.currentText() if self.lora_enabled.isChecked() else "off"),
                "lora_file":None if ideogram_job else (self.last_opts or {}).get("lora_path"),
                "lora_strength":None if ideogram_job else (self.last_opts or {}).get("lora_strength"),
                "settings":{
                    key:(self.last_opts or {}).get(key)
                    for key in ("width","height","steps","cfg","flow_shift","sampler","scheduler","seed","quality","aspect_ratio","magic_prompt","snapback")
                    if key in (self.last_opts or {})
                },
                "created":time.time(),
            }

            with self.recent_path.open("a",encoding="utf-8") as f: f.write(json.dumps(record,ensure_ascii=False)+"\n")

            if self.telegram_reply_chat and self.telegram_worker and self.telegram_worker.isRunning():

                chat=self.telegram_reply_chat

                if is_video_output: self.telegram_worker.send_text(chat,f"Video saved locally: {output.name} · {elapsed/60:.2f} min")

                else: self.telegram_worker.send_photo(chat,str(output),f"{message} · {elapsed/60:.2f} min · {output.name}")

                self.telegram_worker.send_followup_menu(chat)

                self.telegram_reply_chat=None; self._telegram_output_dir=None

        elif not ok:

            if self.telegram_reply_chat and self.telegram_worker and self.telegram_worker.isRunning():

                self.telegram_worker.send_text(self.telegram_reply_chat,f"Image task failed: {message}")

                self.telegram_reply_chat=None; self._telegram_output_dir=None

            else: QMessageBox.warning(self,"Generation failed",message)



    @staticmethod

    def _format_timings(timings):

        order=(('help_s','options'),('process_start_s','startup'),('model_load_s','model load'),('sampling_s','sampling'),('decode_s','decode'),('worker_total_s','total'))

        parts=[f"{label} {float(timings[key]):.1f}s" for key,label in order if timings.get(key) is not None]

        if timings.get("output_mb") is not None: parts.append(f"file {float(timings['output_mb']):.2f} MB")

        return " · ".join(parts)



    def cancel_generation(self):

        if self.worker and self.worker.isRunning():

            job_id=self.worker.property("mossJobId")

            if job_id: self.job_manager.cancel(str(job_id))

            else: self.worker.cancel()

            self.cancel_btn.setEnabled(False)

            self.status.setText("Stopping engine...")

            if getattr(self,"progress_label",None) is not None: self.progress_label.setText("Cancelling — waiting for the engine to stop")

        else:

            self.generate_btn.setEnabled(True); self.cancel_btn.setEnabled(False)



    def regenerate_same_seed(self):

        if not self.current_image: return

        if getattr(self,"last_opts",None): self.seed.setText(str(self.last_opts.get("seed","-1")))

        self.generate()



    def update_preview_actions(self):

        has_image=bool(self.current_image_bytes is not None or (self.current_image and Path(self.current_image).is_file()))

        self.copy_image_btn.setEnabled(has_image and not self.preview_hidden)

        self.download_btn.setEnabled(has_image)

        self.hide_preview_btn.setEnabled(has_image)

        is_managed=bool(self.current_image and any(self._is_within(Path(self.current_image).resolve(),(APP_DIR/part).resolve()) for part in ("library","outputs")))

        self.delete_current_btn.setEnabled(is_managed)

        self.hide_preview_btn.setText("Show Preview" if self.preview_hidden else "Hide Preview")



    def toggle_preview_visibility(self):

        if not (self.current_image_bytes is not None or (self.current_image and Path(self.current_image).is_file())): return

        self.preview_hidden=not self.preview_hidden

        self.update_preview_actions()

        if self.preview_hidden:

            self.preview.clear(); self.preview.setText("Preview hidden")

        elif self.current_image_bytes is not None: self.show_image_bytes(self.current_image_bytes)

        elif self.current_image: self.show_image(self.current_image)



    def delete_current_image(self):

        if not self.current_image or not Path(self.current_image).is_file(): return

        path=Path(self.current_image); resolved=path.resolve()

        if not any(self._is_within(resolved,(APP_DIR/part).resolve()) for part in ("library","outputs")):

            QMessageBox.warning(self,"Unsupported path","Only app-managed images can be deleted."); return

        if QMessageBox.question(self,"Confirm deletion",f"Permanently delete this image and its history entry?\n{path.name}")!=QMessageBox.Yes: return

        try:

            path.unlink(missing_ok=True); self._remove_history_for(resolved)

            self.current_image=None; self.current_image_bytes=None; self.preview_hidden=False

            self.preview.clear(); self.preview.setText("Your image will appear here")

            self.update_preview_actions(); self.load_gallery(); self.status.setText("Image deleted from the library.")

        except OSError as exc: QMessageBox.warning(self,"Could not delete image",str(exc))



    def show_image(self,path):

        pix=QPixmap(path)

        if not pix.isNull(): self.preview.setPixmap(pix.scaled(self.preview.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))



    def show_image_bytes(self,data: bytes):

        pix=QPixmap()

        if pix.loadFromData(data): self.preview.setPixmap(pix.scaled(self.preview.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))



    def copy_current_image(self):

        if self.preview_hidden: return

        image=QImage.fromData(self.current_image_bytes) if self.current_image_bytes is not None else QImage(self.current_image or "")

        if image.isNull():

            QMessageBox.warning(self,"Copy failed","The current image could not be decoded."); return

        QApplication.clipboard().setImage(image)

        self.status.setText("Full-resolution image copied to clipboard.")



    def resizeEvent(self,event):

        if getattr(self,"preview_hidden",False):

            self.preview.clear(); self.preview.setText("Preview hidden")

        elif getattr(self,"current_image_bytes",None): self.show_image_bytes(self.current_image_bytes)

        elif getattr(self,"current_image",None): self.show_image(self.current_image)

        if getattr(self,"active_album",None) and getattr(self,"vault_images",None) and self.vault_images.currentItem():

            try:

                data=self.active_album.read_image(self.vault_images.currentItem().data(Qt.UserRole)); pix=QPixmap()

                if pix.loadFromData(data): self.vault_preview.setPixmap(pix.scaled(self.vault_preview.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))

            except Exception: pass

        super().resizeEvent(event)



    def open_current(self):

        if self.current_image: QDesktopServices.openUrl(QUrl.fromLocalFile(self.current_image))



    def save_image_as(self):

        if self.current_image_bytes is not None: source=self.current_image_bytes; suggested="MOSS-image.png"

        elif self.current_image and Path(self.current_image).exists(): source=Path(self.current_image).read_bytes(); suggested=Path(self.current_image).name

        else: return

        downloads=Path.home()/"Downloads"; downloads.mkdir(parents=True,exist_ok=True)

        path,_=QFileDialog.getSaveFileName(self,"Download image",str(downloads/suggested),"PNG (*.png);;JPEG (*.jpg)")

        if not path: return

        pix=QPixmap()

        if not pix.loadFromData(source): QMessageBox.warning(self,"Download failed","The selected image could not be decoded."); return

        image_format="JPG" if Path(path).suffix.lower() in (".jpg",".jpeg") else "PNG"

        if not Path(path).suffix: path += "."+image_format.lower()

        if not pix.save(path,image_format,95): QMessageBox.warning(self,"Download failed","Could not write the image to that location.")



    def make_vault(self):

        root=QWidget(); root_layout=QVBoxLayout(root); scroll=QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.NoFrame); content=QWidget(); layout=QVBoxLayout(content); layout.setContentsMargins(22,20,22,20); layout.setSpacing(12); scroll.setWidget(content); root_layout.addWidget(scroll)

        title=QLabel("Image Library"); title.setStyleSheet("font-size:20px;font-weight:700"); layout.addWidget(title)

        intro=QLabel("Browse generated images, organize private folders, and preview your collection.")

        intro.setWordWrap(True); intro.setStyleSheet("color:#a9d2ad"); layout.addWidget(intro)

        actions_card=card(); actions_layout=QGridLayout(actions_card); actions_layout.setContentsMargins(12,10,12,10); actions_layout.setHorizontalSpacing(10); actions_layout.setVerticalSpacing(8)

        create=QPushButton("＋  New Protected Folder"); create.clicked.connect(self.create_vault_album)

        unlock=QPushButton("Unlock Selected Folder"); unlock.clicked.connect(self.unlock_vault_album)

        lock=QPushButton("Lock Folder"); lock.clicked.connect(self.lock_vault_album)

        import_btn=QPushButton("Import Image to Folder"); import_btn.clicked.connect(self.import_vault_image)

        rename=QPushButton("Rename Selected Folder"); rename.clicked.connect(self.rename_vault_album)

        delete=QPushButton("Delete Selected Folder"); delete.clicked.connect(self.delete_vault_album)

        for i,button in enumerate((create,unlock,rename,delete,lock,import_btn)):

            button.setMinimumHeight(40); actions_layout.addWidget(button,i//3,i%3)

        layout.addWidget(actions_card)

        secure=card(); secure_layout=QVBoxLayout(secure); secure_layout.setContentsMargins(16,14,16,14); secure_layout.setSpacing(10); secure_layout.addWidget(QLabel("Protected Folders & Images"))

        note=QLabel("Each folder is encrypted and opened with its own passcode. Unlock a folder to save new images directly into it.")

        note.setWordWrap(True); note.setStyleSheet("color:#a9d2ad"); secure_layout.addWidget(note)

        self.vault_state=QLabel("No folder is open"); secure_layout.addWidget(self.vault_state)

        content_splitter=QSplitter(Qt.Horizontal); content_splitter.setChildrenCollapsible(False); content_splitter.setMinimumHeight(360)

        folders=QWidget(); folders_layout=QVBoxLayout(folders); folders_layout.setContentsMargins(0,0,4,0); folders_layout.addWidget(QLabel("Folders")); self.vault_albums=QListWidget(); self.vault_albums.setMinimumWidth(220); self.vault_albums.setMinimumHeight(250); folders_layout.addWidget(self.vault_albums,1)

        images=QWidget(); images_layout=QVBoxLayout(images); images_layout.setContentsMargins(4,0,0,0); images_layout.addWidget(QLabel("Images in selected folder")); self.vault_images=QListWidget(); self.vault_images.setViewMode(QListView.IconMode); self.vault_images.setFlow(QListView.LeftToRight); self.vault_images.setWrapping(True); self.vault_images.setResizeMode(QListView.Adjust); self.vault_images.setMovement(QListView.Static); self.vault_images.setIconSize(QSize(150,105)); self.vault_images.setGridSize(QSize(205,155)); self.vault_images.setSpacing(8); self.vault_images.setMinimumHeight(250); self.vault_images.itemDoubleClicked.connect(self.show_vault_image); images_layout.addWidget(self.vault_images,1); delete_vault=QPushButton("Delete Selected Image"); delete_vault.clicked.connect(self.delete_vault_image); images_layout.addWidget(delete_vault)

        content_splitter.addWidget(folders); content_splitter.addWidget(images); content_splitter.setStretchFactor(0,1); content_splitter.setStretchFactor(1,3); content_splitter.setSizes([420,1260]); secure_layout.addWidget(content_splitter,2)

        secure_layout.addWidget(QLabel("Private image preview")); self.vault_preview=QLabel("Preview locked"); self.vault_preview.setAlignment(Qt.AlignCenter); self.vault_preview.setMinimumHeight(210); self.vault_preview.setMaximumHeight(330); self.vault_preview.setStyleSheet("background:#0b0f0c;border-radius:8px;color:#728075"); secure_layout.addWidget(self.vault_preview,1)

        layout.addWidget(secure,1)

        warning=QLabel("Passcodes are not stored and cannot be recovered. Locking hides a folder in the app; encryption protects its files on disk.")

        warning.setWordWrap(True); warning.setStyleSheet("color:#d1b478"); layout.addWidget(warning)

        self.refresh_vault_albums(); return root



    def refresh_vault_albums(self):

        if not hasattr(self,"vault_albums"): return

        self.vault_albums.clear()

        from PySide6.QtWidgets import QListWidgetItem

        for album_id in self.vault_store.album_ids():

            if album_id==self.active_album_id and self.active_album:

                label=f"🔓 {self.active_album.name} • Open"

            else: label=f"🔒 Protected folder • {album_id[:8]}"

            item=QListWidgetItem(label); item.setData(Qt.UserRole,album_id); self.vault_albums.addItem(item)



    def _selected_album_id(self):

        item=self.vault_albums.currentItem()

        return item.data(Qt.UserRole) if item else None



    def create_vault_album(self):

        name,ok=QInputDialog.getText(self,"New protected folder","Folder name:")

        if not ok: return

        password,ok=QInputDialog.getText(self,"Folder passcode","Choose a passcode (at least 8 characters):",QLineEdit.Password)

        if not ok: return

        confirm,ok=QInputDialog.getText(self,"Confirm passcode","Enter the passcode again:",QLineEdit.Password)

        if not ok: return

        if password!=confirm:

            QMessageBox.warning(self,"Passcodes do not match","Create the folder again and enter the same passcode."); return

        try:

            self.active_album=self.vault_store.create_album(name,password); self.active_album_id=self.active_album.album_id

            self._vault_activated(); QMessageBox.information(self,"Folder created","The encrypted folder is ready. Its passcode cannot be recovered if forgotten.")

        except Exception as exc: QMessageBox.warning(self,"Could not create folder",str(exc))



    def unlock_vault_album(self):

        album_id=self._selected_album_id()

        if not album_id:

            QMessageBox.information(self,"Select a folder","Select a folder from the list first."); return

        password,ok=QInputDialog.getText(self,"Unlock folder","Enter the passcode:",QLineEdit.Password)

        if not ok: return

        try:

            self.active_album=self.vault_store.unlock(album_id,password); self.active_album_id=album_id; self._vault_activated()

        except Exception as exc: QMessageBox.warning(self,"Could not unlock folder",str(exc))



    def rename_vault_album(self):

        album_id=self._selected_album_id()

        if not album_id:

            QMessageBox.information(self,"Select a folder","Select a protected folder first."); return

        album=self.active_album if self.active_album_id==album_id else None

        if album is None:

            password,ok=QInputDialog.getText(self,"Unlock folder to rename","Enter this folder's passcode:",QLineEdit.Password)

            if not ok: return

            try: album=self.vault_store.unlock(album_id,password)

            except Exception as exc: QMessageBox.warning(self,"Could not unlock folder",str(exc)); return

        name,ok=QInputDialog.getText(self,"Rename protected folder","New folder name:",text=album.name)

        if not ok: return

        try:

            album.rename(name)

            if self.active_album_id==album_id:

                self.active_album=album; self.vault_state.setText(f"Open: {album.name}"); self.vault_target_label.setText(f"Private folder: {album.name}")

            self.refresh_vault_albums(); self.status.setText("Protected folder renamed.")

        except Exception as exc: QMessageBox.warning(self,"Could not rename folder",str(exc))



    def delete_vault_album(self):

        album_id=self._selected_album_id()

        if not album_id:

            QMessageBox.information(self,"Select a folder","Select a protected folder first."); return

        answer=QMessageBox.question(self,"Delete protected folder",f"Permanently delete the selected encrypted folder ({album_id[:8]}) and all images stored inside it? This cannot be undone.")

        if answer!=QMessageBox.Yes: return

        password,ok=QInputDialog.getText(self,"Confirm folder deletion","Enter the folder passcode to confirm deletion:",QLineEdit.Password)

        if not ok: return

        try:

            self.vault_store.delete_album(album_id,password)

            if self.active_album_id==album_id: self.lock_vault_album()

            self.refresh_vault_albums(); self.status.setText("Protected folder and its encrypted images were deleted.")

        except Exception as exc: QMessageBox.warning(self,"Could not delete folder",str(exc))



    def _vault_activated(self):

        self.vault_state.setText(f"Open: {self.active_album.name}")

        self.vault_target_label.setText(f"Private folder: {self.active_album.name}")

        self.vault_output.setEnabled(True); self.refresh_vault_albums(); self.refresh_vault_images()



    def lock_vault_album(self):

        self.active_album=None; self.active_album_id=None

        if hasattr(self,"vault_state"): self.vault_state.setText("No folder is open")

        if hasattr(self,"vault_target_label"): self.vault_target_label.setText("Private folder: locked")

        if hasattr(self,"vault_output"): self.vault_output.setChecked(False); self.vault_output.setEnabled(False)

        if hasattr(self,"vault_images"): self.vault_images.clear()

        if hasattr(self,"vault_preview"): self.vault_preview.clear(); self.vault_preview.setText("Preview locked")

        self.current_image_bytes=None

        if hasattr(self,"download_btn"): self.update_preview_actions()

        if self.current_image is None and hasattr(self,"preview"):

            self.preview.clear(); self.preview.setText("Private preview locked")

        self.refresh_vault_albums()



    def refresh_vault_images(self):

        if not hasattr(self,"vault_images"): return

        self.vault_images.clear()

        if not self.active_album: return

        from PySide6.QtWidgets import QListWidgetItem

        for image in self.active_album.images():

            item=QListWidgetItem(f"{image.get('name','Image')} • {time.strftime('%Y-%m-%d %H:%M',time.localtime(image.get('created',0)))}")

            try:

                pix=QPixmap()

                if pix.loadFromData(self.active_album.read_image(image["id"])):

                    item.setIcon(QIcon(pix.scaled(150,105,Qt.KeepAspectRatio,Qt.SmoothTransformation)))

            except Exception: pass

            item.setData(Qt.UserRole,image["id"]); self.vault_images.addItem(item)



    def import_vault_image(self):

        if not self.active_album:

            QMessageBox.information(self,"Open a folder","Unlock a protected folder first."); return

        path,_=QFileDialog.getOpenFileName(self,"Choose an image to encrypt",str(Path(self.output_dir.text())),"Images (*.png *.jpg *.jpeg *.webp)")

        if not path: return

        try:

            data=Path(path).read_bytes(); self.active_album.add_image(data,Path(path).name,{"created":time.time()})

            self.refresh_vault_images(); self.vault_state.setText(f"Encrypted a copy in “{self.active_album.name}”; original file unchanged.")

        except Exception as exc: QMessageBox.warning(self,"Could not import image",str(exc))



    def show_vault_image(self,item):

        if not self.active_album: return

        try:

            data=self.active_album.read_image(item.data(Qt.UserRole)); pix=QPixmap()

            if not pix.loadFromData(data): raise ValueError("Could not read the decrypted image.")

            self.current_image=None; self.current_image_bytes=data; self.preview_hidden=False; self.update_preview_actions()

            self.vault_preview.setPixmap(pix.scaled(self.vault_preview.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))

            self.show_image_bytes(data)

        except Exception as exc: QMessageBox.warning(self,"Could not open image",str(exc))



    def delete_vault_image(self):

        if not self.active_album or not self.vault_images.currentItem(): return

        item=self.vault_images.currentItem()

        if QMessageBox.question(self,"Confirm deletion",f"Delete “{item.text()}” permanently from the encrypted folder?")!=QMessageBox.Yes: return

        try:

            self.active_album.delete_image(item.data(Qt.UserRole)); self.current_image_bytes=None

            self.vault_preview.clear(); self.vault_preview.setText("Choose an image to preview"); self.preview.clear(); self.preview.setText("Your image will appear here")

            self.refresh_vault_images(); self.status.setText("Encrypted image permanently deleted")

        except Exception as exc: QMessageBox.warning(self,"Could not delete image",str(exc))



    def load_gallery(self):

        if not hasattr(self,"gallery"): return

        self.gallery.clear()

        if self.recent_path.exists():

            for line in self.recent_path.read_text(encoding="utf-8").splitlines()[-100:]:

                try:

                    item=json.loads(line); p=Path(item["output"])

                    if p.exists():

                        from PySide6.QtWidgets import QListWidgetItem

                        it=QListWidgetItem(f"{p.name} • seed {item.get('seed','?')} • {item.get('created','')}"); it.setData(Qt.UserRole,str(p))

                        thumb=QPixmap(str(p))

                        if not thumb.isNull(): it.setIcon(QIcon(thumb.scaled(138,96,Qt.KeepAspectRatio,Qt.SmoothTransformation)))

                        self.gallery.addItem(it)

                except Exception: continue

        # Also recover images in the local library if a history record was removed or interrupted.

        known={Path(self.gallery.item(i).data(Qt.UserRole)).resolve() for i in range(self.gallery.count())}

        library=APP_DIR/"library"

        if library.exists():

            from PySide6.QtWidgets import QListWidgetItem

            for p in sorted(library.glob("*"),key=lambda x:x.stat().st_mtime,reverse=True):

                if p.suffix.lower() not in (".png",".jpg",".jpeg",".webp") or p.resolve() in known: continue

                it=QListWidgetItem(f"{p.name} • Library"); it.setData(Qt.UserRole,str(p)); thumb=QPixmap(str(p))

                if not thumb.isNull(): it.setIcon(QIcon(thumb.scaled(138,96,Qt.KeepAspectRatio,Qt.SmoothTransformation)))

                self.gallery.addItem(it)



    def show_gallery_item(self,path):

        self.current_image=path; self.current_image_bytes=None; self.preview_hidden=False; self.update_preview_actions(); self.show_image(path)



    def gallery_menu(self,pos):

        if not self.gallery.itemAt(pos): return

        menu=QMenu(self); delete=menu.addAction("Permanently delete image from library and history"); delete.triggered.connect(self.delete_gallery_item); menu.exec(self.gallery.mapToGlobal(pos))



    def unlock_gallery(self):

        access={}

        try: access=json.loads(GALLERY_ACCESS_PATH.read_text(encoding="utf-8"))

        except (OSError,ValueError):

            if self.cfg.get("gallery_lock_hash") and self.cfg.get("gallery_lock_salt"):

                access={"hash":self.cfg["gallery_lock_hash"],"salt":self.cfg["gallery_lock_salt"]}

        expected=access.get("hash")

        if expected:

            code,ok=QInputDialog.getText(self,"Unlock gallery and history","Enter the gallery passcode:",QLineEdit.Password)

            if not ok: return

            actual=self._app_lock_hash(code,access.get("salt",""))

            if not hmac.compare_digest(actual,expected): QMessageBox.warning(self,"Incorrect passcode","Could not unlock gallery and history."); return

            if not GALLERY_ACCESS_PATH.exists():

                tmp=GALLERY_ACCESS_PATH.with_suffix(".json.tmp"); tmp.write_text(json.dumps(access),encoding="utf-8"); tmp.replace(GALLERY_ACCESS_PATH)

                self.cfg.pop("gallery_lock_hash",None); self.cfg.pop("gallery_lock_salt",None)

        else:

            code,ok=QInputDialog.getText(self,"Create gallery and history passcode","Create a passcode with at least 8 characters:",QLineEdit.Password)

            if not ok: return

            confirm,ok=QInputDialog.getText(self,"Confirm passcode","Enter the passcode again:",QLineEdit.Password)

            if not ok: return

            if len(code)<8 or code!=confirm: QMessageBox.warning(self,"Invalid passcode","Passcodes must match and contain at least 8 characters."); return

            salt=secrets.token_bytes(16).hex(); payload={"salt":salt,"hash":self._app_lock_hash(code,salt)}; tmp=GALLERY_ACCESS_PATH.with_suffix(".json.tmp"); tmp.write_text(json.dumps(payload),encoding="utf-8"); tmp.replace(GALLERY_ACCESS_PATH); self.cfg.pop("gallery_lock_hash",None); self.cfg.pop("gallery_lock_salt",None)

        self.gallery_stack.setMaximumHeight(16777215); self.gallery_stack.setCurrentWidget(self.gallery_content); self.load_gallery()



    def lock_gallery(self):

        if hasattr(self,"gallery_stack"):

            self.gallery_stack.setCurrentWidget(self.gallery_lock_panel); self.gallery_stack.setMaximumHeight(180)



    def move_gallery_to_vault(self):

        if not self.active_album:

            QMessageBox.information(self,"Private folder locked","Open a password-protected folder in the Image Library tab first."); return

        item=self.gallery.currentItem()

        if not item: QMessageBox.information(self,"Select an image","Select an image from the gallery first."); return

        path=Path(item.data(Qt.UserRole)); resolved=path.resolve()

        if not any(self._is_within(resolved,(APP_DIR/part).resolve()) for part in ("library","outputs")):

            QMessageBox.warning(self,"Unsupported source","Only images managed by this app can be moved."); return

        try:

            payload=path.read_bytes()

            self.active_album.add_image(payload,path.name,{"created":time.time()})

            path.unlink(); self._remove_history_for(resolved)

            self.current_image=None; self.current_image_bytes=None; self.preview.clear(); self.preview.setText("No image selected")

            self.refresh_vault_images(); self.load_gallery(); self.status.setText(f"Moved and encrypted in {self.active_album.name}")

        except Exception as exc: QMessageBox.warning(self,"Move failed",str(exc))



    @staticmethod

    def _is_within(path,root):

        try: path.relative_to(root); return True

        except ValueError: return False



    def _remove_history_for(self,resolved):

        if not self.recent_path.exists(): return

        rows=[]

        for line in self.recent_path.read_text(encoding="utf-8").splitlines():

            try:

                rec=json.loads(line)

                if Path(rec.get("output","")).resolve()!=resolved: rows.append(rec)

            except Exception: continue

        tmp=self.recent_path.with_suffix(".jsonl.tmp"); tmp.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf-8"); tmp.replace(self.recent_path)



    def delete_gallery_item(self):

        item=self.gallery.currentItem()

        if not item: QMessageBox.information(self,"Select image","Select an image from the library first."); return

        path=Path(item.data(Qt.UserRole))

        try:

            resolved=path.resolve(); allowed=False

            for root in ((APP_DIR/"library").resolve(),(APP_DIR/"outputs").resolve()):

                try: resolved.relative_to(root); allowed=True; break

                except ValueError: pass

            if not allowed: raise ValueError("outside app image folders")

        except (OSError,ValueError): QMessageBox.warning(self,"Unsupported path","Only images managed by this app can be deleted."); return

        if QMessageBox.question(self,"Confirm deletion",f"Permanently delete this image from the library and history?\n{path.name}")!=QMessageBox.Yes: return

        try:

            path.unlink(missing_ok=True); records=[]

            if self.recent_path.exists():

                for line in self.recent_path.read_text(encoding="utf-8").splitlines():

                    try:

                        record=json.loads(line)

                        if Path(record.get("output","")).resolve()!=resolved: records.append(record)

                    except Exception: continue

                self.recent_path.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in records),encoding="utf-8")

            if self.current_image and Path(self.current_image).resolve()==resolved: self.current_image=None; self.preview.clear(); self.preview.setText("Your image will appear here")

            self.load_gallery(); self.status.setText("Image deleted from library and history")

        except OSError as exc: QMessageBox.warning(self,"Could not delete image",str(exc))



    def choose_edit_source(self):

        path,_=QFileDialog.getOpenFileName(self,"Choose a source image for instruction-based editing",str(APP_DIR/"library"), "Images (*.png *.jpg *.jpeg *.webp)")

        if path: self.edit_source_path=path; self.edit_source_label.setText(Path(path).name)



    def clear_edit_source(self):

        self.edit_source_path=None; self.edit_source_label.setText("No source image attached — text-to-image mode")



    def upscale_current(self):

        source=self.current_image if self.current_image and Path(self.current_image).is_file() else self.edit_source_path

        if not source or not Path(source).is_file():

            QMessageBox.information(self,"Select image","Select an image from the library or attach one first."); return

        paths=self.model_paths(); engine=Path(self.engine_path.text())

        if not paths["upscaler"].is_file():

            QMessageBox.information(self,"Upscaler model missing","Download Real-ESRGAN x4plus from Models & Engine before upscaling."); return

        if not engine.is_file(): QMessageBox.warning(self,"Engine Not selected","Choose sd-cli.exe on Models & Engine."); return

        out=APP_DIR/"library"; out.mkdir(parents=True,exist_ok=True); outfile=out/f"upscaled_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}.png"

        opts={"upscale_model":str(paths["upscaler"]),"upscale_image":str(source),"required_model_keys":("upscaler",)}

        self.last_opts=opts; self.start_worker(engine,paths,opts,"Real-ESRGAN ×4 upscale",outfile,"Real-ESRGAN upscale")



    def make_app_lock_page(self):

        page=QWidget(); layout=QVBoxLayout(page); layout.setContentsMargins(100,100,100,100); layout.addStretch(1)

        title=QLabel("MOSS Studio Local Locked"); title.setAlignment(Qt.AlignCenter); title.setStyleSheet("font-size:24pt;font-weight:700"); layout.addWidget(title)

        hint=QLabel("Enter the app passcode to unlock your images and library."); hint.setAlignment(Qt.AlignCenter); layout.addWidget(hint)

        self.app_lock_input=QLineEdit(); self.app_lock_input.setEchoMode(QLineEdit.Password); self.app_lock_input.setPlaceholderText("App passcode"); self.app_lock_input.setMaximumWidth(420); layout.addWidget(self.app_lock_input,0,Qt.AlignHCenter)

        unlock=QPushButton("Unlock app"); unlock.setMaximumWidth(420); unlock.clicked.connect(self.unlock_application); self.app_lock_input.returnPressed.connect(self.unlock_application); layout.addWidget(unlock,0,Qt.AlignHCenter); layout.addStretch(1)

        return page



    def make_telegram(self):

        page=QWidget(); page_layout=QVBoxLayout(page); page_layout.setContentsMargins(0,0,0,0)

        scroll=QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.NoFrame)

        content=QWidget(); outer=QVBoxLayout(content); outer.setContentsMargins(10,8,10,8); outer.setSpacing(8)

        scroll.setWidget(content); page_layout.addWidget(scroll)

        if "telegram_autostart" not in self.cfg:

            has_credentials=bool((APP_DIR/"telegram_token.dpapi").exists())

            self.cfg["telegram_autostart"]=has_credentials

        title=QLabel("Telegram Bot Service"); title.setStyleSheet("font-size:21px;font-weight:700"); outer.addWidget(title)

        intro=QLabel("Run the bot from this PC and review access requests here. New users send /start and their access request appears below automatically. Approve or reject requests here; only approved accounts can use image features.")

        intro.setWordWrap(True); intro.setStyleSheet("color:#a9d2ad"); outer.addWidget(intro)

        credentials=card(); form=QFormLayout(credentials); form.setContentsMargins(10,8,10,8); form.setSpacing(6)

        self.telegram_token=QLineEdit(); self.telegram_token.setEchoMode(QLineEdit.Password); self.telegram_token.setPlaceholderText("Paste token from @BotFather; saved encrypted for this Windows account")

        saved_ids=self.cfg.get("telegram_chat_ids") or self._parse_chat_ids(self.cfg.get("telegram_chat_id",""))

        if not self.telegram_admin_chat_id and saved_ids: self.telegram_admin_chat_id=str(saved_ids[0])

        self.telegram_admin_entry=QLineEdit(self.telegram_admin_chat_id); self.telegram_admin_entry.setPlaceholderText("Optional: main administrator's private Chat ID")

        self.telegram_admin_entry.setMaxLength(20)

        self.telegram_chat_id_entry=QLineEdit(); self.telegram_chat_id_entry.setPlaceholderText("Optional: manually add a numeric Chat ID")

        chat_row=QHBoxLayout(); chat_row.addWidget(self.telegram_chat_id_entry)

        add_chat_btn=QPushButton("Add Chat ID"); add_chat_btn.clicked.connect(lambda _checked=False:self.add_telegram_chat_id()); chat_row.addWidget(add_chat_btn)

        self.telegram_find_chat_btn=QPushButton("Find Chat ID"); self.telegram_find_chat_btn.clicked.connect(self.find_telegram_chat_id); chat_row.addWidget(self.telegram_find_chat_btn)

        self.telegram_chat_ids_list=QListWidget()

        self.telegram_chat_ids_list.setMaximumHeight(132)

        for chat_id in saved_ids:

            item=QListWidgetItem(str(chat_id)); item.setData(Qt.UserRole,str(chat_id)); self.telegram_chat_ids_list.addItem(item)

        user_actions_row=QHBoxLayout()

        open_user_folder_btn=QPushButton("📂 Open User's Folder (keyword keyword keyword keyword)")

        open_user_folder_btn.setToolTip("keyword keyword keyword keyword keyword keyword keyword keyword keyword")

        open_user_folder_btn.clicked.connect(self.open_selected_telegram_user_folder)

        user_actions_row.addWidget(open_user_folder_btn)

        remove_chat_btn=QPushButton("Remove Selected Chat ID")

        remove_chat_btn.clicked.connect(self.remove_telegram_chat_id)

        user_actions_row.addWidget(remove_chat_btn)

        self.telegram_chat_ids_list.itemDoubleClicked.connect(lambda _item: self.open_selected_telegram_user_folder())

        form.addRow("Main administrator Chat ID",self.telegram_admin_entry); form.addRow("Official bot API token",self.telegram_token); form.addRow("Add an authorized person",chat_row)

        form.addRow("Authorized Chat IDs",self.telegram_chat_ids_list); form.addRow("",user_actions_row)
        # The access-request list and daily-limit controls move into their own
        # folded section below (see people_section), so this card stays short.

        token_actions=QHBoxLayout(); save_token_btn=QPushButton("Save Token Securely"); save_token_btn.clicked.connect(self.save_telegram_settings); clear_token_btn=QPushButton("Forget Saved Token"); clear_token_btn.clicked.connect(self.forget_telegram_token); token_actions.addWidget(save_token_btn); token_actions.addWidget(clear_token_btn); form.addRow("",token_actions)

        outer.addWidget(credentials)

        # People & access requests: folded by default so the page opens short.
        # Code that refreshes requests auto-opens this section when needed.
        people=card(); people_form=QFormLayout(people); people_form.setContentsMargins(10,8,10,8); people_form.setSpacing(6)

        self.telegram_access_requests_list=QListWidget(); self.telegram_access_requests_list.setMaximumHeight(150)

        self.refresh_telegram_access_requests()

        request_actions=QHBoxLayout()

        approve_all_request_btn=QPushButton("✅ Approve All")

        approve_all_request_btn.setStyleSheet("font-weight:700;color:#5fd38d;")

        approve_all_request_btn.setToolTip("Approve every pending request at once")

        approve_all_request_btn.clicked.connect(self.approve_all_telegram_access_requests)

        request_actions.addWidget(approve_all_request_btn)

        approve_request_btn=QPushButton("Approve Selected")

        approve_request_btn.clicked.connect(self.approve_telegram_access_request)

        request_actions.addWidget(approve_request_btn)

        reject_request_btn=QPushButton("Reject Selected")

        reject_request_btn.clicked.connect(self.reject_telegram_access_request)

        request_actions.addWidget(reject_request_btn)

        people_form.addRow("Pending access requests",self.telegram_access_requests_list); people_form.addRow("",request_actions)

        user_limit_row=QHBoxLayout(); self.telegram_user_daily_limit=QSpinBox(); self.telegram_user_daily_limit.setRange(0,1000); self.telegram_user_daily_limit.setSpecialValueText("Default"); self.telegram_user_daily_limit.setToolTip("0 uses the default daily limit")

        self.telegram_chat_ids_list.currentItemChanged.connect(self.load_selected_telegram_user_limit)

        set_user_limit_btn=QPushButton("Set Selected User Limit"); set_user_limit_btn.clicked.connect(self.set_selected_telegram_user_limit)

        user_limit_row.addWidget(self.telegram_user_daily_limit); user_limit_row.addWidget(set_user_limit_btn)

        people_form.addRow("Selected user's daily limit",user_limit_row)

        self.refresh_telegram_user_labels()

        chat_hint=QLabel("A private /start message creates a request automatically from Telegram's verified Chat ID. Manual ID verification remains available by sending the user's own ID. Approval activates the account and the active bot worker sends the result."); chat_hint.setWordWrap(True); chat_hint.setStyleSheet("color:#a9d2ad"); people_form.addRow("",chat_hint)

        self.telegram_people_toggle=self.add_collapsible_telegram_section(outer,"👥 People & access requests ▸",people,expanded=False)
        self.telegram_people_section=people

        settings=card(); settings_form=QFormLayout(settings); settings_form.setContentsMargins(18,16,18,16); settings_form.setSpacing(10)

        dev_label=QLabel("ENG: Mohammed Shaheed Raheem"); dev_label.setStyleSheet("color:#a9d2ad;font-weight:700;")

        ver_label=QLabel("v1.0.0 (First Release)"); ver_label.setStyleSheet("color:#d8c489;font-weight:600;")

        settings_form.addRow("Developer",dev_label)

        settings_form.addRow("Version",ver_label)

        model_row=QHBoxLayout(); self.telegram_model=QComboBox()

        model_choices=[(variant.label,variant.variant_id) for variant in IDEOGRAM_46_VARIANTS]
        model_choices += [
            ("⚡ Z-Image-Turbo (8 steps)", "z_image"),
            ("✨ FLUX.2 Klein 4B — generate & edit (4 steps)", "flux2_klein"),
            ("⚡ FLUX.1 Schnell (4 steps)", "flux1_schnell"),
            ("⚡ Qwen-Image Turbo — generate & edit (8 steps)", "qwen_turbo"),
            ("⚠️ P-H3-Image (ComfyUI only — not runnable here)", "p_h3_image"),
            ("🎨 MOSS Image Base Suite (with NSFW LoRA)", "moss"),
            ("💎 SDXL — Lustify", "lustify_sdxl"),
            ("💎 SDXL — RealCore Pony", "realcore_pony"),
            ("💎 SDXL — Pony V6", "pony_v6"),
            ("✏️ Qwen Image Edit (needs a source image)", "qwen_edit"),
        ]

        for label,key in model_choices: self.telegram_model.addItem(label,key)

        self.telegram_model.setCurrentIndex(max(0,self.telegram_model.findData(self.cfg.get("telegram_model","ideogram_46_nf4"))))

        model_row.addWidget(self.telegram_model); settings_form.addRow("Default model",model_row)

        self.telegram_quality=QComboBox()

        for label,key in [("Very Low · 512² · 12 steps","very_low"),("Quick · 768² · 20 steps","quick"),("Standard · 1024² · 30 steps","standard"),("High · 1024² · 40 steps","high"),("Ultra · 1024² · 50 steps","ultra")]: self.telegram_quality.addItem(label,key)

        self.telegram_quality.setCurrentIndex(max(0,self.telegram_quality.findData(self.cfg.get("telegram_quality","standard"))))

        settings_form.addRow("Default image quality",self.telegram_quality)

        concurrency_row=QHBoxLayout()

        self.telegram_concurrency=QSpinBox()

        self.telegram_concurrency.setRange(1,self.telegram_concurrency_capacity["recommended"])

        self.telegram_concurrency.setValue(self.telegram_max_concurrent)

        self.telegram_concurrency.setSuffix(" concurrent tasks")

        self.telegram_concurrency.valueChanged.connect(self.set_telegram_concurrency)

        concurrency_row.addWidget(self.telegram_concurrency,1)

        self.auto_detect_concurrency_btn=QPushButton("⚡ keyword keyword keyword / Auto-Detect")

        self.auto_detect_concurrency_btn.setToolTip("keyword keyword keyword keyword keyword keyword keyword keyword keyword keyword keyword")

        self.auto_detect_concurrency_btn.clicked.connect(self.auto_detect_and_set_concurrency)

        concurrency_row.addWidget(self.auto_detect_concurrency_btn)

        settings_form.addRow("Concurrent image tasks ",concurrency_row)

        self.concurrency_hint_label=QLabel()

        self.concurrency_hint_label.setWordWrap(True)

        self.concurrency_hint_label.setStyleSheet("color:#a9d2ad; font-size:12px; margin-bottom:6px;")

        self._update_concurrency_hint()

        settings_form.addRow("",self.concurrency_hint_label)

        self.telegram_daily_limit=QSpinBox(); self.telegram_daily_limit.setRange(1,1000); self.telegram_daily_limit.setValue(self.telegram_default_daily_limit); self.telegram_daily_limit.setSuffix(" requests / person / day"); self.telegram_daily_limit.valueChanged.connect(self.save_telegram_settings)

        settings_form.addRow("Default daily image request limit",self.telegram_daily_limit)

        self.telegram_safety_checkbox=QCheckBox("Automatically pause Telegram when this PC is under serious system strain")

        self.telegram_safety_checkbox.setChecked(self.telegram_safety_enabled); self.telegram_safety_checkbox.toggled.connect(self.save_telegram_settings)

        settings_form.addRow("Host protection",self.telegram_safety_checkbox)

        safety_row=QHBoxLayout(); self.telegram_safety_memory=QSpinBox(); self.telegram_safety_memory.setRange(90,99); self.telegram_safety_memory.setValue(self.telegram_safety_memory_limit); self.telegram_safety_memory.setSuffix("% RAM"); self.telegram_safety_memory.valueChanged.connect(self.save_telegram_settings)

        self.telegram_safety_disk=QSpinBox(); self.telegram_safety_disk.setRange(1,100); self.telegram_safety_disk.setValue(self.telegram_safety_free_gb); self.telegram_safety_disk.setSuffix(" GB free"); self.telegram_safety_disk.valueChanged.connect(self.save_telegram_settings)

        safety_row.addWidget(self.telegram_safety_memory); safety_row.addWidget(self.telegram_safety_disk); settings_form.addRow("Pause thresholds",safety_row)

        safety_hint=QLabel("The bot pauses after RAM stays above its limit for 15 seconds, free space falls below the selected amount, or the app stops responding for 45 seconds. The administrator is notified when an ID is set.")

        safety_hint.setWordWrap(True); safety_hint.setStyleSheet("color:#a9d2ad"); settings_form.addRow("Automatic stop details",safety_hint)

        self.telegram_output_dir=QLineEdit(str(self.cfg.get("telegram_output_dir",APP_DIR/"telegram_images"))); output_row=QHBoxLayout(); output_row.addWidget(self.telegram_output_dir); output_pick=QPushButton("Choose…"); output_pick.clicked.connect(lambda:self._pick_telegram_folder(self.telegram_output_dir)); output_row.addWidget(output_pick); settings_form.addRow("Generated image folder",output_row)

        self.telegram_inbox_dir=QLineEdit(str(self.cfg.get("telegram_inbox_dir",APP_DIR/"telegram_inbox"))); inbox_row=QHBoxLayout(); inbox_row.addWidget(self.telegram_inbox_dir); inbox_pick=QPushButton("Choose…"); inbox_pick.clicked.connect(lambda:self._pick_telegram_folder(self.telegram_inbox_dir)); inbox_row.addWidget(inbox_pick); settings_form.addRow("Received image folder",inbox_row)

        self.telegram_autostart=QCheckBox("Also start the Telegram bot automatically when I sign in to Windows"); self.telegram_autostart.setChecked(bool(self.cfg.get("telegram_autostart",False))); settings_form.addRow("Windows sign-in",self.telegram_autostart)

        self.telegram_keep_awake=QCheckBox("Prevent Windows from sleeping while the bot is running"); self.telegram_keep_awake.setChecked(bool(self.cfg.get("telegram_keep_awake",False))); settings_form.addRow("Power",self.telegram_keep_awake)

        self.telegram_autostart.toggled.connect(self.save_telegram_settings); self.telegram_keep_awake.toggled.connect(self.save_telegram_settings); self.telegram_model.currentIndexChanged.connect(self.save_telegram_settings); self.telegram_quality.currentIndexChanged.connect(self.save_telegram_settings)

        self.telegram_service_toggle=self.add_collapsible_telegram_section(outer,"⚙️ Service settings ▸",settings,expanded=False)
        self.telegram_service_section=settings

        # Status card stays open (queue + Start). The long help text folds away.
        commands=card(); command_layout=QVBoxLayout(commands); command_layout.setContentsMargins(18,16,18,16)

        self.telegram_queue_status=QLabel(f"Image queue · 0 waiting · 0 active (up to {self.telegram_max_concurrent} at once)"); self.telegram_queue_status.setStyleSheet("font-weight:600;color:#a9d2ad"); command_layout.addWidget(self.telegram_queue_status)

        self.telegram_status=QLabel("Not connected"); self.telegram_status.setWordWrap(True); self.telegram_status.setStyleSheet("font-weight:600;color:#d8c489"); command_layout.addWidget(self.telegram_status)

        buttons=QHBoxLayout(); self.telegram_start_btn=QPushButton("Start Telegram Bot"); self.telegram_start_btn.clicked.connect(self.toggle_telegram_bot); self.telegram_save_btn=QPushButton("Save Bot Settings"); self.telegram_save_btn.clicked.connect(self.save_telegram_settings); buttons.addWidget(self.telegram_start_btn); buttons.addWidget(self.telegram_save_btn); command_layout.addLayout(buttons)

        outer.addWidget(commands)

        help_card=card(); help_layout=QVBoxLayout(help_card); help_layout.setContentsMargins(18,16,18,16)

        for _txt in (
            "Telegram buttons: Create Image · Choose Model · Image Quality · Edit · Upscale · My Images · Download All Images. After each completed image, the bot offers Create Another and Download All.",
            "Arabic prompts use the app’s offline translator when enabled. Each person can access only images created by their own Chat ID. Each person must confirm once before generating, editing, or upscaling.",
            "Up to two image tasks can run at once. Two large models may exceed available GPU memory; if generation runs out of memory, set Concurrent image tasks to 1.",
        ):
            _lbl=QLabel(_txt); _lbl.setWordWrap(True); help_layout.addWidget(_lbl)

        self.telegram_help_toggle=self.add_collapsible_telegram_section(outer,"💡 How the bot works ▸",help_card,expanded=False)
        self.telegram_help_section=help_card
        outer.addStretch(1)

        self.telegram_token_file=APP_DIR/"telegram_token.dpapi"

        if self.telegram_token_file.exists(): self.telegram_token.setPlaceholderText("Token saved and encrypted. Paste a new token here only to replace it.")

        return page



    @staticmethod

    @staticmethod

    def add_collapsible_telegram_section(parent_layout,title,content,expanded=False):
        # Folded by default. The toggle stays visible; details open on demand.
        toggle=QToolButton(); toggle.setCheckable(True); toggle.setChecked(bool(expanded))
        toggle.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        toggle.setStyleSheet("QToolButton { background:#17221a; border:1px solid #304538; border-radius:7px; padding:10px; text-align:left; font-weight:700; }")
        base_title=title.replace("▾", "▸")

        def _sync(checked, panel=content, button=toggle, base=base_title):
            panel.setVisible(bool(checked))
            button.setText(base.replace("▸", "▾") if checked else base)

        toggle.setText(base_title.replace("▸", "▾") if expanded else base_title)
        content.setVisible(bool(expanded))
        toggle.toggled.connect(_sync)
        parent_layout.addWidget(toggle); parent_layout.addWidget(content)
        return toggle



    def _pick_telegram_folder(self, field):

        path=QFileDialog.getExistingDirectory(self,"Choose folder",field.text() or str(APP_DIR))

        if path: field.setText(path); self.save_telegram_settings()



    def save_telegram_settings(self,*_args):

        if not hasattr(self,"telegram_chat_ids_list"): return

        token=self.telegram_token.text().strip()

        try:

            admin_id=self.telegram_admin_entry.text().strip()

            if admin_id and not re.fullmatch(r"\d{5,20}",admin_id): raise ValueError("The main administrator Chat ID must contain digits only.")

            if admin_id and admin_id not in self.configured_telegram_chat_ids():

                if not self.add_telegram_chat_id(admin_id,save=False): return

            self.telegram_admin_chat_id=admin_id

            if token:

                store_token(self.telegram_token_file,token); self.telegram_token.clear()

                self.telegram_token.setPlaceholderText("Token saved and encrypted. Paste a new token here only to replace it.")

            if self.telegram_chat_id_entry.text().strip():

                if not self.add_telegram_chat_id(save=False): return

            chat_ids=self.configured_telegram_chat_ids()

            self.cfg["telegram_chat_id"]=", ".join(chat_ids)

            self.cfg["telegram_chat_ids"]=chat_ids

            self.telegram_user_settings={key:value for key,value in self.telegram_user_settings.items() if key in chat_ids}

            self.telegram_daily_usage={key:value for key,value in self.telegram_daily_usage.items() if key in chat_ids}

            self.telegram_consented_chat_ids.intersection_update(chat_ids)

            self.telegram_default_daily_limit=self.telegram_daily_limit.value()

            self.telegram_safety_enabled=self.telegram_safety_checkbox.isChecked()

            self.telegram_safety_memory_limit=self.telegram_safety_memory.value()

            self.telegram_safety_free_gb=self.telegram_safety_disk.value()

            self.refresh_telegram_user_labels()

            if self.telegram_worker and self.telegram_worker.isRunning(): self.telegram_worker.set_allowed_chat_ids(chat_ids)

            output=Path(self.telegram_output_dir.text()).expanduser(); inbox=Path(self.telegram_inbox_dir.text()).expanduser()

            output.mkdir(parents=True,exist_ok=True); inbox.mkdir(parents=True,exist_ok=True)

            self.telegram_output_dir.setText(str(output)); self.telegram_inbox_dir.setText(str(inbox))

            if self.telegram_autostart.isChecked() and not self.telegram_token_file.exists():

                self.telegram_autostart.blockSignals(True); self.telegram_autostart.setChecked(False); self.telegram_autostart.blockSignals(False)

                raise ValueError("Save a bot token before enabling automatic start.")

            try:

                self._set_startup_entry(self.telegram_autostart.isChecked())

            except Exception:

                self.telegram_autostart.blockSignals(True); self.telegram_autostart.setChecked(False); self.telegram_autostart.blockSignals(False)

                self.cfg["telegram_autostart"]=False; self.save_config(); raise

            self.save_config()

            if self.telegram_worker and self.telegram_worker.isRunning(): self.configure_telegram_safety_watchdog()

            if not self.telegram_worker or not self.telegram_worker.isRunning():

                self.telegram_status.setText("Settings saved. The bot token is encrypted with Windows DPAPI for this account.")

                self.telegram_status.setStyleSheet("font-weight:600;color:#a9d2ad")

        except Exception as exc:

            self.telegram_status.setText(f"Could not save settings: {exc}"); self.telegram_status.setStyleSheet("font-weight:600;color:#e6a19b")



    def forget_telegram_token(self):

        if self.telegram_worker and self.telegram_worker.isRunning(): self.stop_telegram_bot()

        try:

            clear_token(self.telegram_token_file); self.telegram_token.setPlaceholderText("Paste token from @BotFather; saved encrypted for this Windows account"); self.telegram_status.setText("Saved bot token removed.")

        except OSError as exc: self.telegram_status.setText(f"Could not remove token: {exc}")



    def find_telegram_chat_id(self):

        if self.telegram_worker and self.telegram_worker.isRunning():

            self.telegram_status.setText("Stop the bot before looking up a Chat ID."); return

        try:

            token=self.telegram_token.text().strip()

            if token:

                store_token(self.telegram_token_file,token); self.telegram_token.clear()

            else: token=load_token(self.telegram_token_file)

        except Exception as exc:

            self.telegram_status.setText(f"Save a valid BotFather token first: {exc}"); return

        self.telegram_find_chat_btn.setEnabled(False); self.telegram_status.setText("Checking recent private messages to your bot… send /start first if this list is empty.")

        self.chat_probe=TelegramChatIdProbe(token,APP_DIR/"telegram_bot.lock"); self.chat_probe.completed.connect(self.telegram_chat_lookup_done); self.chat_probe.finished.connect(lambda:self.telegram_find_chat_btn.setEnabled(True)); self.chat_probe.start()



    def telegram_chat_lookup_done(self,ok,chats,message):

        if not ok:

            self.telegram_status.setText(message); self.telegram_status.setStyleSheet("font-weight:600;color:#e6a19b"); return

        if not chats:

            self.telegram_status.setText("No private chat found yet. Open your bot in Telegram, send /start, then try again."); return

        labels=[label for _,label in chats]

        selection,accepted=QInputDialog.getItem(self,"Choose your private Telegram chat","Select the private account you want to authorize:",labels,0,False)

        if accepted:

            selected=dict(chats)[labels.index(selection)]

            self.add_telegram_chat_id(selected,save=True)



    def _set_startup_entry(self, enabled):

        if os.name!="nt": return

        startup=Path(os.environ.get("APPDATA",str(Path.home())))/"Microsoft"/"Windows"/"Start Menu"/"Programs"/"Startup"

        entry=startup/"MOSS Studio Telegram Bot.lnk"

        is_frozen=getattr(sys,"frozen",False)

        try:

            import winreg

            run_key=r"Software\Microsoft\Windows\CurrentVersion\Run"

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,run_key,0,winreg.KEY_SET_VALUE) as reg:

                if enabled:

                    if is_frozen:

                        cmd=f'"{Path(sys.executable).resolve()}" --start-telegram'

                    else:

                        python=Path(sys.executable); pythonw=python.with_name("pythonw.exe")

                        py_bin=pythonw if pythonw.is_file() else python

                        cmd=f'"{py_bin.resolve()}" "{Path(__file__).resolve()}" --start-telegram'

                    winreg.SetValueEx(reg,"MOSSStudioLocal",0,winreg.REG_SZ,cmd)

                else:

                    try: winreg.DeleteValue(reg,"MOSSStudioLocal")

                    except FileNotFoundError: pass

        except Exception:

            pass



        if not enabled:

            entry.unlink(missing_ok=True); return

        startup.mkdir(parents=True,exist_ok=True)

        def ps_quote(value): return "'"+str(value).replace("'","''")+"'"

        if is_frozen:

            exe_target=Path(sys.executable).resolve()

            script=("$ErrorActionPreference='Stop'; $w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut("+ps_quote(entry)+"); "+

                    "$s.TargetPath="+ps_quote(exe_target)+"; $s.Arguments='--start-telegram'; "+

                    "$s.WorkingDirectory="+ps_quote(exe_target.parent)+"; $s.WindowStyle=7; "+

                    "$s.Description='MOSS Studio Local Telegram bot'; $s.Save()")

        else:

            python=Path(sys.executable); pythonw=python.with_name("pythonw.exe")

            target_py=pythonw if pythonw.is_file() else python

            script=("$ErrorActionPreference='Stop'; $w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut("+ps_quote(entry)+"); "+

                    "$s.TargetPath="+ps_quote(target_py)+"; "+

                    "$s.Arguments="+ps_quote(f'"{Path(__file__).resolve()}" --start-telegram')+"; "+

                    "$s.WorkingDirectory="+ps_quote(Path(__file__).resolve().parent)+"; $s.WindowStyle=7; "+

                    "$s.Description='MOSS Studio Local Telegram bot'; $s.Save()")

        subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",script],check=True,capture_output=True,text=True,encoding="utf-8",timeout=20,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))



    def _make_tray(self):

        self._allow_exit=False

        self.tray=QSystemTrayIcon(self)

        asset_root=Path(getattr(sys,"_MEIPASS",Path(__file__).parent))

        icon_path=asset_root/"assets"/"moss.png"

        icon=QIcon(str(icon_path)) if icon_path.exists() else QApplication.windowIcon()

        if icon.isNull(): icon=QApplication.style().standardIcon(QApplication.style().StandardPixmap.SP_ComputerIcon)

        self.tray.setIcon(icon)

        self.tray.setToolTip("MOSS Studio Local — keyword keyword keyword keyword keyword")

        menu=QMenu()

        open_action=menu.addAction("📂 Open MOSS Studio / Open App")

        open_action.triggered.connect(self._show_from_tray)

        self.tray_stop_action=menu.addAction("🤖 keyword/keyword keyword / Toggle Bot")

        self.tray_stop_action.triggered.connect(self.toggle_telegram_bot)

        menu.addSeparator()

        exit_action=menu.addAction("❌ Exit Application / Exit Application")

        exit_action.triggered.connect(self.exit_application)

        self.tray.setContextMenu(menu)

        self.tray.activated.connect(self._on_tray_activated)

        self.tray.show()



    def _on_tray_activated(self, reason):

        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):

            self._show_from_tray()



    def _show_from_tray(self):

        self.showNormal(); self.raise_(); self.activateWindow()



    def toggle_telegram_bot(self):

        if self.telegram_worker and self.telegram_worker.isRunning(): self.stop_telegram_bot()

        else: self.start_telegram_bot()



    def start_telegram_bot(self):

        if self.telegram_worker and self.telegram_worker.isRunning(): return

        admin_id=self.telegram_admin_entry.text().strip()

        if admin_id and not re.fullmatch(r"\d{5,20}",admin_id):

            self.telegram_status.setText("The main administrator Chat ID must contain digits only."); return

        self.save_telegram_settings()

        try: token=load_token(self.telegram_token_file)

        except Exception as exc:

            self.telegram_status.setText(f"Save a valid BotFather token first. {exc}"); return

        try: allowed_chat_ids=self.configured_telegram_chat_ids()

        except ValueError as exc: self.telegram_status.setText(str(exc)); return

        try:

            output=Path(self.telegram_output_dir.text()).expanduser(); inbox=Path(self.telegram_inbox_dir.text()).expanduser()

            output.mkdir(parents=True,exist_ok=True); inbox.mkdir(parents=True,exist_ok=True)

        except OSError as exc:

            self.telegram_status.setText(f"Could not access the configured image folders: {exc}"); return

        self.cfg["telegram_chat_id"]=", ".join(allowed_chat_ids); self.cfg["telegram_chat_ids"]=allowed_chat_ids; self.cfg["telegram_output_dir"]=str(output); self.cfg["telegram_inbox_dir"]=str(inbox); self.save_config()

        self._telegram_connected=False; self._last_telegram_error=""

        self.telegram_worker=TelegramBotWorker(token,allowed_chat_ids,inbox,APP_DIR/"telegram_bot.lock",self.telegram_user_languages,CONFIG_PATH,admin_chat_id=self.telegram_admin_chat_id)

        self.telegram_worker.status.connect(self.telegram_status_changed); self.telegram_worker.command.connect(self.handle_telegram_command)

        self.telegram_worker.finished.connect(self.telegram_stopped)

        self.telegram_status.setText("Connecting to Telegram and starting message polling…")

        self.telegram_status.setStyleSheet("font-weight:600;color:#d8c489")

        self.telegram_worker.start(); self.telegram_start_btn.setText("Stop Telegram Bot"); self.tray_stop_action.setEnabled(True); self.tray.show()

        self.configure_telegram_safety_watchdog()

        self.tray.setToolTip("MOSS Studio Local · Telegram bot starting")

        if self.telegram_keep_awake.isChecked(): self._keep_computer_awake(True)

        if self._started_from_login: QTimer.singleShot(2500,self._hide_startup_window_if_connected)



    def _hide_startup_window_if_connected(self):

        if self._telegram_connected and self.telegram_worker and self.telegram_worker.isRunning(): self.hide(); self.tray.show()



    def stop_telegram_bot(self):

        if self.telegram_worker and self.telegram_worker.isRunning():

            if self.telegram_safety_watchdog: self.telegram_safety_watchdog.stop()

            self.telegram_status.setText("Stopping Telegram polling safely…"); self.telegram_worker.stop()

            self.telegram_start_btn.setText("Stopping…"); self.telegram_start_btn.setEnabled(False)

        else: self.telegram_stopped()



    def telegram_stopped(self):

        if self.telegram_safety_watchdog:

            self.telegram_safety_watchdog.stop()

            if self.telegram_safety_watchdog.isRunning(): self.telegram_safety_watchdog.wait(1000)

            self.telegram_safety_watchdog=None

        self.telegram_start_btn.setEnabled(True); self.telegram_start_btn.setText("Start Telegram Bot"); self.tray_stop_action.setEnabled(False)

        self._keep_computer_awake(False)

        if getattr(self,"_last_telegram_error","") and not self._allow_exit:

            self.tray.show()

            if self._started_from_login: self._show_from_tray()

            self.telegram_status.setText(self._last_telegram_error)

        elif not self._allow_exit:

            self.tray.show()

            self.tray.setToolTip("MOSS Studio Local — Ready in background keyword keyword")

        self.telegram_worker=None

        if self._allow_exit: QTimer.singleShot(0,self.close)



    def telegram_status_changed(self,message,connected):

        self._telegram_connected=connected

        if not connected and any(word in message.lower() for word in ("failed","error","could not","conflict","another","paused automatically")): self._last_telegram_error=message

        self.telegram_status.setText(message); self.telegram_status.setStyleSheet("font-weight:600;color:#a9d2ad" if connected else "font-weight:600;color:#d8c489")

        self.tray.setToolTip("MOSS Studio Local · "+message[:120])

        if connected and self._started_from_login: QTimer.singleShot(1800,self._hide_startup_window_if_connected)



    def _refresh_ui_heartbeat(self):

        self._ui_heartbeat=time.monotonic()



    def configure_telegram_safety_watchdog(self):

        if self.telegram_safety_watchdog:

            self.telegram_safety_watchdog.stop()

            if self.telegram_safety_watchdog.isRunning(): self.telegram_safety_watchdog.wait(1000)

            self.telegram_safety_watchdog=None

        if not self.telegram_safety_enabled or not self.telegram_worker or not self.telegram_worker.isRunning(): return

        self.telegram_safety_watchdog=TelegramSafetyWatchdog(

            self.telegram_worker,Path(self.telegram_output_dir.text()).expanduser(),

            lambda:self._ui_heartbeat,self.telegram_safety_memory_limit,

            self.telegram_safety_free_gb,self.telegram_admin_chat_id)

        self.telegram_safety_watchdog.triggered.connect(self.telegram_safety_triggered)

        self.telegram_safety_watchdog.start()



    def telegram_safety_triggered(self,reason):

        self._last_telegram_error=reason

        queued=list(self.telegram_generation_queue); self.telegram_generation_queue.clear(); self.telegram_pending_by_chat.clear()

        if self.worker and self.worker.isRunning(): self.worker.cancel()

        if self.telegram_worker:

            for job in queued:

                self.telegram_worker.send_text(job["chat_id"],"Your request was cancelled because the host PC triggered an automatic safety pause.")

        self.telegram_status.setText(reason+" Restart the bot manually after checking the PC.")

        self.telegram_status.setStyleSheet("font-weight:700;color:#e6a19b")

        self.update_telegram_queue_status()



    @staticmethod

    def _keep_computer_awake(enabled):

        if os.name!="nt": return

        try:

            import ctypes

            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 if enabled else 0))

        except Exception: pass



    def handle_telegram_command(self,chat_id,command,text,image_path,job=None):

        if not self.telegram_worker or not self.telegram_worker.isRunning(): return

        if command=="access_request":

            chat_id=str(chat_id).strip()

            if not re.fullmatch(r"\d{5,20}",chat_id) or chat_id in self.configured_telegram_chat_ids(): return

            existing=self.telegram_access_requests.get(chat_id,{})

            req_data = {

                "name": str(text or existing.get("name") or "Telegram user")[:160],

                "requested_at": existing.get("requested_at") or time.strftime("%Y-%m-%d %H:%M")

            }

            self.telegram_access_requests[chat_id] = req_data

            self.refresh_telegram_access_requests()

            self.save_config()

            display_name = req_data["name"]

            self.tray.showMessage("MOSS Studio - New Join Request", f"New user request from {display_name} ({chat_id})", QSystemTrayIcon.MessageIcon.Information, 5000)

            self.telegram_status.setStyleSheet("font-weight:700;color:#5fd38d")

            if hasattr(self, "tray") and self.tray.isVisible():

                self.tray.showMessage("MOSS Studio - New Join Request", f"New Join Request keyword {display_name} ({chat_id})", QSystemTrayIcon.Information, 6000)

            if self.telegram_admin_chat_id and str(self.telegram_admin_chat_id).strip() != str(chat_id).strip():

                req_text = (
                    f"🔔 <b>New Join Request:</b>\n\n"
                    f"👤 Name: <b>{display_name}</b>\n"
                    f"🆔 Chat ID: <code>{chat_id}</code>\n"
                    f"📅 Date: {req_data['requested_at']}\n\n"
                    f"👇 You can approve or reject using the buttons below:"
                )
                markup = {

                    "inline_keyboard": [

                        [

                            {"text": f"✅ Approve {display_name[:14]}", "callback_data": f"admin_approve:{chat_id}"},

                            {"text": "❌ Reject", "callback_data": f"admin_reject:{chat_id}"}

                        ],

                        [

                    {"text": "✅ Approve All Pending Requests", "callback_data": "admin_approve_all"}

                        ]

                    ]

                }

                self.telegram_worker.send_raw_menu(self.telegram_admin_chat_id, req_text, json.dumps(markup, ensure_ascii=False))

            return

        if command=="language":

            chat_id=str(chat_id).strip(); language=str(text).strip().lower()

            if re.fullmatch(r"\d{5,20}",chat_id) and language in ("ar","en"):

                self.telegram_user_languages[chat_id]=language

                self.save_config()

            return

        try: allowed=set(self.configured_telegram_chat_ids())

        except ValueError: return

        if chat_id not in allowed: return

        command=command.lower().lstrip("/"); text=text.strip()

        model_override=quality_override=""

        if command=="result_regenerate":

            context=self.telegram_worker.result_context.get((chat_id,text))

            if not context or not context.get("prompt"):

                self.telegram_worker.send_text(chat_id,"The original prompt is no longer available for regeneration."); return

            model_override=context.get("model",""); quality_override=context.get("quality","")

            text=context["prompt"]; command="generate"

        if command=="consent":

            if text.lower()!="confirm":

                self.telegram_worker.send_consent_menu(chat_id); return

            self.telegram_consented_chat_ids.add(chat_id); self.legal_ack.setChecked(True); self.save_config()

            self.telegram_worker.send_text(chat_id,"Confirmed. Choose Create Image and send your prompt.\nConfirmed. Choose Create Image, then send the prompt."); return

        if command=="model":

            keys={
                "ideogram":"ideogram_46_nf4",
                "ideogram nf4":"ideogram_46_nf4",
                "ideogram fp8":"ideogram_46_fp8",
                "ideogram bf16":"ideogram_46_bf16",
                "bf16":"ideogram_46_bf16",
                "fp8":"ideogram_46_fp8",
                "nf4":"ideogram_46_nf4",
            }

            if not text:

                self.telegram_worker.send_model_menu(chat_id); return

            key=keys.get(text.lower())

            if not key: self.telegram_worker.send_text(chat_id,"Unknown model key. Use /model to see available options."); return

            index=self.model_selector.findData(key)

            if index<0: self.telegram_worker.send_text(chat_id,"That model is not available in this app build."); return

            self.telegram_user_settings.setdefault(chat_id,{})["model"]=key

            model_name=self.model_selector.itemText(index)

            self.save_config()

            if key=="p_h3_image":
                hw=hardware_snapshot()
                self.telegram_worker.send_text(chat_id,f"P-H3-Image remains selectable for this chat. Detected hardware: {hw.get('GPU','GPU not detected')} · {hw.get('VRAM','VRAM unavailable')} total · {hw.get('VRAM free','VRAM free unavailable')} free. Its official W4A8 workflow needs about 21 GB VRAM at 8 MP and ComfyUI. This app currently uses stable-diffusion.cpp, which cannot load these ComfyUI-native tensors; selecting a stronger GPU alone will not fix that runtime limitation. The app will show this compatibility notice before generation.")
                return

            self.telegram_worker.send_text(chat_id,f"Model selected for your chat: {model_name}. Its model files must exist on this PC."); return

        if command=="quality":

            quality_keys={"very_low":"very_low","quick":"quick","standard":"standard","high":"high","ultra":"ultra"}

            if not text:

                self.telegram_worker.send_quality_menu(chat_id); return

            key=quality_keys.get(text.lower())

            if not key: self.telegram_worker.send_text(chat_id,"Choose one of the quality buttons: Very Low, Quick, Standard, High, or Ultra."); return

            index=self.quality_profile.findData(key)

            if index<0: self.telegram_worker.send_text(chat_id,"That quality preset is unavailable."); return

            self.telegram_user_settings.setdefault(chat_id,{})["quality"]=key

            quality_name=self.quality_profile.itemText(index)

            self.save_config()

            self.telegram_worker.send_text(chat_id,f"Image quality set to {quality_name} for your chat."); return

        if command=="gallery":

            folders=[self.telegram_chat_image_dir(chat_id,None)]

            images=[]; seen=set()

            for folder in folders:

                if folder.is_dir():

                    for path in folder.rglob("*"):

                        if path.is_file() and path.suffix.lower() in (".png",".jpg",".jpeg",".webp") and path.resolve() not in seen:

                            seen.add(path.resolve()); images.append(path)

            images.sort(key=lambda path:path.stat().st_mtime,reverse=True)

            if not images: self.telegram_worker.send_text(chat_id,"You have no saved Telegram images yet."); return

            for path in images[:5]: self.telegram_worker.send_photo(chat_id,str(path),path.name)

            return

        if command=="admin_pending":

            if str(chat_id).strip() != str(self.telegram_admin_chat_id).strip():

                self.telegram_worker.send_text(chat_id, "keyword keyword keyword keyword keyword keyword keyword.")

                return

            if not self.telegram_access_requests:

                self.telegram_worker.send_text(chat_id, "✅ No pending requests at the moment. keyword keyword keyword keyword.")

                return

            self.telegram_worker.send_text(chat_id, f"📋 You have {len(self.telegram_access_requests)} keyword(keyword) keyword keyword keyword:")

            for uid, rdata in list(self.telegram_access_requests.items())[:15]:

                uname = str(rdata.get("name") or "Telegram user")

                utime = str(rdata.get("requested_at") or "")

                text_req = f"👤 User: {uname}\n🆔 Chat ID: <code>{uid}</code>\n📅 Date: {utime}"

                markup = {

                    "inline_keyboard": [

                        [

                            {"text": f"✅ Approve ({uname[:12]})", "callback_data": f"admin_approve:{uid}"},

                            {"text": "❌ Reject", "callback_data": f"admin_reject:{uid}"}

                        ]

                    ]

                }

                self.telegram_worker.send_raw_menu(chat_id, text_req, json.dumps(markup, ensure_ascii=False))

            return

        if command=="admin_approve":

            if str(chat_id).strip() != str(self.telegram_admin_chat_id).strip():

                self.telegram_worker.send_text(chat_id, "keyword keyword keyword keyword keyword keyword keyword.")

                return

            target_user = str(text).strip()

            req = self.telegram_access_requests.pop(target_user, None)

            uname = (req.get("name") if req else None) or self._get_telegram_user_display(target_user)

            if target_user not in self.configured_telegram_chat_ids():

                self.add_telegram_chat_id(target_user, save=False)

            self.telegram_user_settings.setdefault(target_user, {})["name"] = uname

            self.telegram_consented_chat_ids.add(target_user)

            self.refresh_telegram_user_labels()

            self.refresh_telegram_access_requests()

            self.save_telegram_settings()

            self.telegram_worker.send_text(

                chat_id,

                f"✅ keyword keywordApprove keyword keyword User:\n👤 Name: {uname}\n🆔 Chat ID: <code>{target_user}</code>\nkeyword keyword keyword keyword keyword keyword keyword keyword keyword."

            )

            user_lang = self.telegram_user_languages.get(target_user, "ar")

            welcome_msg = (
                "🎉 Congratulations! Your access request has been approved by the administrator.\n"
                "You can now create and edit images! Use the buttons below to get started."
            )
            self.telegram_worker.send_home_menu(target_user)

            self.telegram_worker.send_text(target_user, welcome_msg)

            return

        if command=="admin_reject":

            if str(chat_id).strip() != str(self.telegram_admin_chat_id).strip():

                self.telegram_worker.send_text(chat_id, "keyword keyword keyword keyword keyword keyword keyword.")

                return

            target_user = str(text).strip()

            req = self.telegram_access_requests.pop(target_user, None)

            uname = (req.get("name") if req else None) or target_user

            self.refresh_telegram_access_requests()

            self.save_config()

            self.telegram_worker.send_text(

                chat_id,

                f"❌ keyword Reject keyword keyword User:\n👤 Name: {uname}\n🆔 Chat ID: <code>{target_user}</code>"

            )

            user_lang = self.telegram_user_languages.get(target_user, "ar")

            reject_msg = (

                self.telegram_worker.send_text(target_user, "❌ Sorry, your access request to use this bot has been declined.")

                if user_lang == "ar" else

                "❌ Your access request was declined by the administrator."

            )

            self.telegram_worker.send_text(target_user, reject_msg)

            return

        if command=="admin_downloads":

            if str(chat_id).strip() != str(self.telegram_admin_chat_id).strip():

                self.telegram_worker.send_text(chat_id, "keyword keyword keyword keyword keyword keyword keyword keyword keyword keyword.")

                return

            inline_keyboard = []

            for uid in self.configured_telegram_chat_ids():

                if uid == self.telegram_admin_chat_id: continue

                uname = self._get_telegram_user_display(uid)

                inline_keyboard.append([{"text": f"👤 {uname} · {uid}", "callback_data": f"admin_dl:{uid}"}])

            inline_keyboard.append([{"text": "📦 keyword keyword keyword keyword keyword", "callback_data": "admin_dl:all"}])

            markup = {"inline_keyboard": inline_keyboard}

            self.telegram_worker.send_raw_menu(chat_id, "📁 User Archives Download Menu:\nSelect a user to download their generated images:", json.dumps({"inline_keyboard": inline_keyboard}))

            return

        if command=="admin_download_target":

            if str(chat_id).strip() != str(self.telegram_admin_chat_id).strip():

                self.telegram_worker.send_text(chat_id, "keyword keyword keyword keyword keyword keyword keyword keyword keyword keyword.")

                return

            target_user = str(text).strip()

            if target_user == "all":

                base_dir = Path(self.telegram_output_dir.text()).expanduser()

                images = [p for p in base_dir.rglob("*") if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")]

                if not images:

                    self.telegram_worker.send_text(chat_id, "keyword keyword keyword keyword keyword keyword keyword keyword.")

                    return

                self.telegram_worker.send_text(chat_id, f"keyword keyword keyword keyword keyword keyword ({len(images)} keyword)...")

                archive = TelegramArchiveWorker(chat_id, images, APP_DIR / "telegram_exports")

                self.telegram_archive_workers.append(archive)

                archive.completed.connect(self.telegram_archive_ready)

                archive.finished.connect(lambda worker=archive: self._forget_telegram_archive_worker(worker))

                archive.start()

            else:

                uname = self._get_telegram_user_display(target_user)

                target_folder = self.telegram_chat_image_dir(target_user, None)

                images = [p for p in target_folder.rglob("*") if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")] if target_folder.is_dir() else []

                if not images:

                    self.telegram_worker.send_text(chat_id, f"keyword {uname} ({target_user}) keyword keyword keyword keyword keyword keyword.")

                    return

                self.telegram_worker.send_text(chat_id, f"Preparing image archive for {uname} ({len(images)} keyword)...")

                archive = TelegramArchiveWorker(chat_id, images, APP_DIR / "telegram_exports")

                self.telegram_archive_workers.append(archive)

                archive.completed.connect(self.telegram_archive_ready)

                archive.finished.connect(lambda worker=archive: self._forget_telegram_archive_worker(worker))

                archive.start()

            return

        if command=="download_all":

            if str(chat_id).strip() != str(self.telegram_admin_chat_id).strip():

                lang = self.telegram_user_languages.get(chat_id, "ar")

                msg = ("keyword keyword keyword keyword keyword keyword keyword keyword keyword keyword keyword. keyword keyword keyword keyword keyword keyword keyword keyword."

                       if lang == "ar" else

                       "Bulk archive download is restricted to the administrator for privacy. You can download your individual generated images directly from the chat.")

                self.telegram_worker.send_text(chat_id, msg)

                return

            folders=[self.telegram_chat_image_dir(chat_id,None)]

            images=[]; seen=set()

            for folder in folders:

                if folder.is_dir():

                    for path in folder.rglob("*"):

                        if path.is_file() and path.suffix.lower() in (".png",".jpg",".jpeg",".webp"):

                            try: key=path.resolve()

                            except OSError: key=path

                            if key not in seen: seen.add(key); images.append(path)

            if not images:

                self.telegram_worker.send_text(chat_id,"You have no saved Telegram images to download yet."); return

            self.telegram_worker.send_text(chat_id,f"Preparing an archive of {len(images)} images. This may take a little while.")

            archive=TelegramArchiveWorker(chat_id,images,APP_DIR/"telegram_exports")

            self.telegram_archive_workers.append(archive)

            archive.completed.connect(self.telegram_archive_ready)

            archive.finished.connect(lambda worker=archive:self._forget_telegram_archive_worker(worker))

            archive.start(); return

        if command in ("generate","edit","upscale") and chat_id not in self.telegram_consented_chat_ids:

            self.telegram_worker.send_text(chat_id,"keyword keyword keyword keyword keyword keyword keyword keyword.")

            self.telegram_worker.send_consent_menu(chat_id); return

        if command in ("generate","edit","upscale") and not self._dispatching_telegram_queue:

            if chat_id in self.telegram_pending_by_chat:

                self.telegram_worker.send_text(chat_id,"Your previous image request is still waiting or generating. Please wait; I will send the result here before accepting another request."); return

            queued_count=len(self.telegram_generation_queue)+len(self.telegram_active_jobs)

            if queued_count>=100:

                self.telegram_worker.send_text(chat_id,"The local queue is full (100 pending requests). Please wait for a result, then try again."); return

            if chat_id!=self.telegram_admin_chat_id:

                day=time.strftime("%Y-%m-%d",time.localtime())

                usage=self.telegram_daily_usage.get(chat_id,{})

                try: used=int(usage.get("count",0)) if usage.get("date")==day else 0

                except (TypeError,ValueError): used=0

                limit=self._telegram_daily_limit_for(chat_id) or self.telegram_default_daily_limit

                if used>=limit:

                    self.telegram_worker.send_text(chat_id,f"keyword keyword keyword keyword ({limit} keyword keyword). keyword keyword keyword keyword keyword keyword keyword keyword.\nDaily image request limit reached ({limit} per day). Please try again tomorrow."); return

                self.telegram_daily_usage[chat_id]={"date":day,"count":used+1}

                self.save_config()

                self.refresh_telegram_user_labels()

            self.telegram_pending_by_chat.add(chat_id)

            self.telegram_generation_queue.append({"chat_id":chat_id,"command":command,"text":text,"image_path":image_path,"negative":self.negative.text().strip(),"model_override":model_override,"quality_override":quality_override})

            # Calculate dynamic estimate based on queue position and active jobs

            queued_count = len(self.telegram_generation_queue) + len(self.telegram_active_jobs) + (1 if self.worker and self.worker.isRunning() else 0)

            position = queued_count + 1

            is_cpu_mode = (hasattr(self, "compute_backend") and self.compute_backend.currentData() == "cpu") or "cpu" in str(getattr(self, "engine_path", None) and self.engine_path.text() or "").lower()

            base_est_minutes = 2.5 if is_cpu_mode else 1.0

            concurrency = max(1, self.telegram_max_concurrent)

            batch = ((position - 1) // concurrency) + 1

            active_load = max(1, len(self.telegram_active_jobs))

            load_multiplier = 1.0 + (0.15 * min(4, active_load - 1))

            total_est_minutes = max(1.0, round(base_est_minutes * batch * load_multiplier, 1))



            lang = self.telegram_user_languages.get(chat_id, "ar")

            if position > 1:
                queue_msg = (
                    f"⏳ Request received and queued (Position: #{position}).\n"
                    f"👥 Active requests are currently processing. Estimated wait time: ~{total_est_minutes:.1f} min.\n"
                    f"⚡ Generation will begin and your image will be delivered here automatically upon completion."
                )
            else:
                queue_msg = (
                    f"🚀 Request received. Starting image generation now...\n"
                    f"⏱ Estimated processing time: ~{base_est_minutes:.1f} min."
                )
            self.telegram_worker.send_text(chat_id, queue_msg)

            self.update_telegram_queue_status()

            QTimer.singleShot(0,self._start_next_telegram_job)

            return

        if not self._dispatching_telegram_queue and ((self.worker and self.worker.isRunning()) or (getattr(self,"translation_worker",None) and self.translation_worker.isRunning())):

            self.telegram_worker.send_text(chat_id,"A local image task is already running. Your request will be queued shortly; please resend it."); return

        if command=="upscale":

            if not image_path: self.telegram_worker.send_text(chat_id,"Attach one image and send /upscale as its caption."); return

            paths=self.model_paths(); engine=Path(self.engine_path.text())

            if not paths["upscaler"].is_file(): self.telegram_worker.send_text(chat_id,"Real-ESRGAN is missing. Download the upscaler in Models & Engine first."); return

            if not engine.is_file(): self.telegram_worker.send_text(chat_id,"Choose sd-cli.exe in Models & Engine first."); return

            out=self.telegram_chat_image_dir(chat_id,"upscaler"); out.mkdir(parents=True,exist_ok=True); outfile=out/f"upscaled_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}.png"

            self.telegram_reply_chat=chat_id; self._telegram_output_dir=str(out); self.last_opts={"upscale_model":str(paths["upscaler"]),"upscale_image":image_path,"required_model_keys":("upscaler",)}

            self.telegram_worker.send_text(chat_id,"Upscaling started on the connected PC.")

            self.start_worker(engine,paths,self.last_opts,"Telegram image upscale",outfile,"Real-ESRGAN upscale"); return

        if command not in ("generate","edit"):

            self.telegram_worker.send_text(chat_id,"Unknown command. Use /help for available actions."); return

        if not text: self.telegram_worker.send_text(chat_id,"Add a text prompt after /generate or /edit."); return

        if command=="edit" and not image_path: self.telegram_worker.send_text(chat_id,"Attach a source image and send /edit followed by the edit instructions."); return

        if image_path:

            from PySide6.QtGui import QImageReader

            reader=QImageReader(image_path)

            if not reader.canRead(): self.telegram_worker.send_text(chat_id,"The attached file is not a readable image."); return

        preferences=self.telegram_user_settings.get(chat_id,{})

        key=(job or {}).get("model_override") or preferences.get("model") or self.telegram_model.currentData() or self.cfg.get("telegram_model","moss")

        quality=(job or {}).get("quality_override") or preferences.get("quality") or self.telegram_quality.currentData() or self.cfg.get("telegram_quality","standard")

        if command=="edit": key="qwen_edit"

        if image_path and key=="moss": key="qwen_edit"

        index=self.model_selector.findData(key)

        if index<0: self.telegram_worker.send_text(chat_id,"The selected model is unavailable."); return

        self.model_selector.setCurrentIndex(index)

        quality_index=self.quality_profile.findData(quality)

        if quality_index>=0: self.quality_profile.setCurrentIndex(quality_index)

        self.edit_source_path=image_path or None

        self.edit_source_label.setText(Path(image_path).name if image_path else "No source image attached — text-to-image mode")

        self.telegram_reply_chat=chat_id; self._telegram_output_dir=str(self.telegram_chat_image_dir(chat_id,key))

        if job: job.update(negative=self.negative.text().strip(),model_key=key,quality=quality)

        self.generate(prompt_override=text)

        if job and (job.get("worker_started") or self._pending_telegram_job is job):

            self.telegram_worker.send_text(chat_id,"Request received. The image will be sent here when local processing finishes.")



    def exit_application(self):

        self._allow_exit=True

        if hasattr(self, "tray"): self.tray.hide()

        if self.telegram_worker and self.telegram_worker.isRunning(): self.stop_telegram_bot()

        else: self.close()



    def telegram_archive_ready(self,chat_id,archives,skipped,error):

        if not self.telegram_worker or not self.telegram_worker.isRunning(): return

        if error:

            self.telegram_worker.send_text(chat_id,f"Could not prepare the image archive: {error}"); return

        if not archives:

            suffix=f" Some files exceed Telegram's archive size limit: {', '.join(skipped[:5])}" if skipped else ""

            self.telegram_worker.send_text(chat_id,"No downloadable archive could be prepared."+suffix); return

        for index,path in enumerate(archives,1):

            self.telegram_worker.send_document(chat_id,path,f"MOSS image archive {index}/{len(archives)}",delete_after=True)

        note=f"Sent {len(archives)} archive(s)."

        if skipped: note+=f" Skipped {len(skipped)} image(s) larger than Telegram's upload limit."

        self.telegram_worker.send_text(chat_id,note)



    def _forget_telegram_archive_worker(self,worker):

        if worker in self.telegram_archive_workers: self.telegram_archive_workers.remove(worker)



    @staticmethod

    def _app_lock_hash(code,salt):

        return hashlib.scrypt(code.encode("utf-8"),salt=bytes.fromhex(salt),n=2**15,r=8,p=1,dklen=32).hex()



    def lock_application(self):

        if self.worker and self.worker.isRunning(): QMessageBox.information(self,"Generation in progress","Stop generation or wait for it to finish before locking the app."); return

        if not self.cfg.get("app_lock_hash"):

            code,ok=QInputDialog.getText(self,"Create app passcode","Choose a passcode with at least 8 characters:",QLineEdit.Password)

            if not ok: return

            confirm,ok=QInputDialog.getText(self,"Confirm passcode","Enter the passcode again:",QLineEdit.Password)

            if not ok: return

            if len(code)<8 or code!=confirm: QMessageBox.warning(self,"Invalid passcode","Passcodes must match and contain at least 8 characters."); return

            salt=secrets.token_bytes(16).hex(); self.cfg["app_lock_salt"]=salt; self.cfg["app_lock_hash"]=self._app_lock_hash(code,salt); self.save_config()

        self.lock_vault_album(); self.app_lock_input.clear(); self.main_stack.setCurrentWidget(self.lock_page)



    def unlock_application(self):

        salt=self.cfg.get("app_lock_salt"); expected=self.cfg.get("app_lock_hash")

        if not salt or not expected or hmac.compare_digest(self._app_lock_hash(self.app_lock_input.text(),salt),expected):

            self.main_stack.setCurrentWidget(self.tabs); self.app_lock_input.clear(); return

        self.app_lock_input.clear(); QMessageBox.warning(self,"Incorrect passcode","Could not unlock the app. Check the passcode.")



    def closeEvent(self, event):
        if not self._allow_exit:
            event.ignore()
            self.hide()
            self.tray.show()
            bot_state = "Active" if (self.telegram_worker and self.telegram_worker.isRunning()) else "Ready"
            self.tray.setToolTip(f"MOSS Studio Local — Running in system tray (Bot: {bot_state})")
            if not getattr(self, "_tray_tip_shown", False):
                self._tray_tip_shown = True
                self.tray.showMessage(
                    "MOSS Studio Local",
                    "MOSS Studio Local is still running in the system tray.\nClick the icon to restore the window, or right-click to exit.",
                    QSystemTrayIcon.MessageIcon.Information, 4000
                )
            return
        self.resource_manager.close()
        event.accept()

if __name__ == "__main__":
    qapp = QApplication.instance() or QApplication(sys.argv)
    qapp.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
    qapp.setStyleSheet(STYLES)
    window = MainWindow()
    window.show()
    sys.exit(qapp.exec())
