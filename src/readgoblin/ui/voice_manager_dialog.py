"""
Voice Manager Dialog and Downloader for ReadGoblin.

Provides an integrated, offline-first voice management dialog with:
- Online catalog browser with search and filters (language, provider).
- One-click asynchronous dual-file downloading (.onnx and .onnx.json) with progress.
- Atomic download staging to prevent corrupt models.
- Step-by-step custom voice installation guide.
- Direct system access to the local voices directory.
"""

from __future__ import annotations

import contextlib
from pathlib import Path
from urllib import error as urllib_error
from urllib import request as urllib_request

from PySide6.QtCore import QObject, QSize, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QBrush, QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from readgoblin.app.settings import app_settings
from readgoblin.security import (
    ALLOWED_VOICE_DOMAINS,
    MAX_JSON_BYTES,
    MAX_ONNX_BYTES,
    SecurityValidationError,
    create_safe_opener,
    validate_download_url,
    validate_downloaded_asset,
)
from readgoblin.speech.system_voices import (
    is_language_enabled,
    is_system_provider_enabled,
    languages_left_without_voice,
    languages_of,
    set_language_enabled,
    set_system_provider_enabled,
)
from readgoblin.speech.voice_catalog import (
    CatalogVoice,
    delete_provider,
    filter_catalog,
    get_all_providers,
    get_available_languages,
    get_available_providers,
    get_full_catalog,
    is_provider_enabled,
    is_voice_installed,
    restore_all_provider_defaults,
    set_provider_enabled,
    uninstall_voice,
)
from readgoblin.speech.voice_licenses import get_license_info, license_tooltip
from readgoblin.speech.voices import get_voices_dir
from readgoblin.ui.edit_provider_source_dialog import EditProviderSourceDialog
from readgoblin.ui.flags import FLAG_HEIGHT, FLAG_WIDTH, FlagRightDelegate, flag_icon, voice_country
from readgoblin.ui.sortable_table import SortKeyItem, make_sortable, resort
from readgoblin.ui.styling import set_prop


class VoiceDownloadWorker(QThread):
    """
    Background worker thread performing atomic downloads of voice model assets (.onnx and .onnx.json).

    Signals:
        progress(int percent, str downloaded_str, str total_str)
        status_message(str message)
        download_completed(str voice_id, bool success, str error_message)
    """

    progress = Signal(int, str, str)
    status_message = Signal(str)
    download_completed = Signal(str, bool, str)

    def __init__(self, voice: CatalogVoice, target_dir: Path, parent=None) -> None:
        super().__init__(parent)
        self.voice = voice
        self.target_dir = target_dir
        self._is_cancelled = False

    def cancel(self) -> None:
        """Signal the worker to abort download and clean up temporary files."""
        self._is_cancelled = True

    def run(self) -> None:
        """Execute atomic multi-asset download with security validation."""
        voice_id = self.voice.id
        tmp_json = self.target_dir / f"{voice_id}.onnx.json.tmp"
        final_json = self.target_dir / f"{voice_id}.onnx.json"
        tmp_onnx = self.target_dir / f"{voice_id}.onnx.tmp"
        final_onnx = self.target_dir / f"{voice_id}.onnx"
        try:
            self.target_dir.mkdir(parents=True, exist_ok=True)

            # 1. Download configuration JSON first (small file, ~5 KB) with security validation
            self.status_message.emit("Downloading configuration...")
            self._download_url_to_file(self.voice.json_url, tmp_json, max_bytes=MAX_JSON_BYTES)
            if self._is_cancelled:
                self._cleanup([tmp_json, tmp_onnx])
                self.download_completed.emit(voice_id, False, "Download cancelled by user.")
                return

            validate_downloaded_asset(tmp_json, expected_type="json")

            # 2. Download ONNX model weights (~30 MB to 80 MB) with security validation
            self.status_message.emit("Downloading neural model weights...")
            self._download_url_to_file(self.voice.onnx_url, tmp_onnx, emit_progress=True, max_bytes=MAX_ONNX_BYTES)
            if self._is_cancelled:
                self._cleanup([tmp_json, tmp_onnx])
                self.download_completed.emit(voice_id, False, "Download cancelled by user.")
                return

            validate_downloaded_asset(tmp_onnx, expected_type="onnx")

            # 3. Atomic commit: Rename temporary files to final production files
            self.status_message.emit("Finalizing installation...")
            if final_json.exists():
                final_json.unlink()
            tmp_json.rename(final_json)

            if final_onnx.exists():
                final_onnx.unlink()
            tmp_onnx.rename(final_onnx)

            self.status_message.emit("Installation complete!")
            self.download_completed.emit(voice_id, True, "")

        except SecurityValidationError as e:
            self._cleanup([tmp_json, tmp_onnx])
            self.download_completed.emit(self.voice.id, False, f"Security check failed: {e}")
        except urllib_error.URLError as e:
            self._cleanup([tmp_json, tmp_onnx])
            err_msg = f"Network connection error: {e.reason}"
            self.download_completed.emit(self.voice.id, False, err_msg)
        except TimeoutError:
            self._cleanup([tmp_json, tmp_onnx])
            self.download_completed.emit(self.voice.id, False, "Download timed out. Please check your internet connection.")
        except Exception as e:
            self._cleanup([tmp_json, tmp_onnx])
            self.download_completed.emit(self.voice.id, False, str(e))

    def _download_url_to_file(
        self,
        url: str,
        dest_path: Path,
        emit_progress: bool = False,
        max_bytes: int = MAX_ONNX_BYTES,
    ) -> None:
        """Download URL in chunks of 64 KB with origin validation and size quota checks."""
        validate_download_url(url, allowed_domains=ALLOWED_VOICE_DOMAINS)
        opener = create_safe_opener(allowed_domains=ALLOWED_VOICE_DOMAINS)

        req = urllib_request.Request(url, headers={"User-Agent": "ReadGoblin-VoiceManager/1.0"})
        with opener.open(req, timeout=30) as response, open(dest_path, "wb") as out_file:
            final_url = response.geturl()
            if final_url != url:
                validate_download_url(final_url)

            content_length = response.headers.get("Content-Length")
            total_bytes = int(content_length) if content_length and content_length.isdigit() else 0
            if total_bytes > max_bytes:
                raise SecurityValidationError(
                    f"Remote file size ({total_bytes} bytes) exceeds maximum limit ({max_bytes} bytes)."
                )

            downloaded_bytes = 0
            chunk_size = 65536  # 64 KB chunks

            while not self._is_cancelled:
                chunk = response.read(chunk_size)
                if not chunk:
                    break
                out_file.write(chunk)
                downloaded_bytes += len(chunk)
                if downloaded_bytes > max_bytes:
                    raise SecurityValidationError(
                        f"Download exceeded maximum permitted size ({max_bytes} bytes)."
                    )

                if emit_progress and total_bytes > 0:
                    pct = int(downloaded_bytes / total_bytes * 100)
                    mb_dl = f"{downloaded_bytes / (1024 * 1024):.1f} MB"
                    mb_tot = f"{total_bytes / (1024 * 1024):.1f} MB"
                    self.progress.emit(pct, mb_dl, mb_tot)

    def _cleanup(self, files: list[Path]) -> None:
        """Remove leftover temporary files on error or cancel."""
        for f in files:
            try:
                if f.exists():
                    f.unlink()
            except Exception:
                pass


class VoiceDownloadManager(QObject):
    """
    Application-wide manager for background voice downloads.

    Allows downloads to proceed uninterrupted when the VoiceManagerDialog is closed,
    reconnects UI progress bars when the dialog is re-opened, and notifies MainWindow
    to refresh available voices upon completion.
    """

    progress = Signal(str, int, str, str)  # voice_id, percent, downloaded_str, total_str
    download_completed = Signal(str, bool, str)  # voice_id, success, error_message
    status_message = Signal(str, str)  # voice_id, message

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._workers: dict[str, VoiceDownloadWorker] = {}
        self._progress: dict[str, tuple[int, str, str]] = {}

    def is_downloading(self, voice_id: str) -> bool:
        """Check if a voice model download is currently active."""
        return voice_id in self._workers

    def get_progress(self, voice_id: str) -> tuple[int, str, str] | None:
        """Retrieve latest recorded progress tuple (percent, downloaded, total) for a voice."""
        return self._progress.get(voice_id)

    def start_download(self, voice: CatalogVoice, target_dir: Path) -> VoiceDownloadWorker:
        """Start a background download worker if not already running."""
        if voice.id in self._workers:
            return self._workers[voice.id]

        worker = VoiceDownloadWorker(voice, target_dir, parent=self)
        self._workers[voice.id] = worker
        self._progress[voice.id] = (0, "0.0 MB", f"{voice.size_mb:.1f} MB")

        worker.progress.connect(
            lambda pct, dl, tot, vid=voice.id: self._on_worker_progress(vid, pct, dl, tot)
        )
        worker.download_completed.connect(
            lambda vid, ok, err: self._on_worker_completed(vid, ok, err)
        )
        worker.status_message.connect(
            lambda msg, vid=voice.id: self.status_message.emit(vid, msg)
        )
        worker.start()
        return worker

    def _on_worker_progress(self, voice_id: str, percent: int, downloaded: str, total: str) -> None:
        self._progress[voice_id] = (percent, downloaded, total)
        self.progress.emit(voice_id, percent, downloaded, total)

    def _on_worker_completed(self, voice_id: str, success: bool, error_message: str) -> None:
        self._workers.pop(voice_id, None)
        self._progress.pop(voice_id, None)
        self.download_completed.emit(voice_id, success, error_message)

    def cancel_download(self, voice_id: str) -> None:
        """Cancel an individual voice download."""
        worker = self._workers.get(voice_id)
        if worker is not None:
            worker.cancel()

    def cancel_all(self, timeout_ms: int = 1000) -> None:
        """Cancel all running downloads and wait for worker threads to stop."""
        workers = list(self._workers.values())
        for worker in workers:
            try:
                worker.cancel()
            except Exception:
                pass
        for worker in workers:
            try:
                worker.wait(timeout_ms)
            except Exception:
                pass
        self._workers.clear()
        self._progress.clear()


_DOWNLOAD_MANAGER: VoiceDownloadManager | None = None


def get_voice_download_manager() -> VoiceDownloadManager:
    """Return the global VoiceDownloadManager singleton instance."""
    global _DOWNLOAD_MANAGER
    if _DOWNLOAD_MANAGER is None:
        _DOWNLOAD_MANAGER = VoiceDownloadManager()
    return _DOWNLOAD_MANAGER


def _reset_voice_download_manager() -> None:
    """Reset the global download manager instance (primarily for testing)."""
    global _DOWNLOAD_MANAGER
    if _DOWNLOAD_MANAGER is not None:
        _DOWNLOAD_MANAGER.cancel_all(timeout_ms=500)
        _DOWNLOAD_MANAGER = None


class CustomVoicesGuideDialog(QDialog):
    """
    Help modal explaining how to add custom and community neural voices.
    """

    def __init__(self, parent=None, voices_dir: Path | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Custom Voices Guide — ReadGoblin")
        self.resize(580, 420)
        self.setModal(True)
        self.voices_dir = voices_dir or get_voices_dir()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        title = QLabel("💡 How to Add Custom or Community Voices")
        set_prop(title, role="title")
        layout.addWidget(title)

        desc = QLabel(
            "ReadGoblin is completely offline and open. You can download or train your own\n"
            "Piper or Sherpa ONNX neural voices and add them directly into the app."
        )
        set_prop(desc, role="body")
        layout.addWidget(desc)

        steps_card = QLabel(
            "<b>Step 1: Download the model files</b><br>"
            "Ensure you have both the <code>.onnx</code> model file and its companion <code>.onnx.json</code> config file.<br><br>"
            "<b>Step 2: Open the Voices folder</b><br>"
            "Click <a href=\"open-folder\"><b>"
            "📂 Open Voices Folder</b></a> to open the local voices directory in your file manager.<br><br>"
            "<b>Step 3: Paste the files</b><br>"
            "Place both <code>your_voice.onnx</code> and <code>your_voice.onnx.json</code> into that folder.<br><br>"
            "<b>Step 4: Done!</b><br>"
            "ReadGoblin automatically detects and registers your new voices immediately."
        )
        steps_card.setTextFormat(Qt.RichText)
        steps_card.setTextInteractionFlags(Qt.TextBrowserInteraction)
        steps_card.linkActivated.connect(self._on_link_activated)
        set_prop(steps_card, role="card")
        layout.addWidget(steps_card)

        layout.addStretch()

        # Bottom buttons (only Got it!)
        btn_bar = QHBoxLayout()
        btn_bar.addStretch()

        btn_got_it = QPushButton("Got it!")
        btn_got_it.setDefault(True)
        btn_got_it.clicked.connect(self.accept)
        btn_bar.addWidget(btn_got_it)

        layout.addLayout(btn_bar)

    def _on_link_activated(self, link: str) -> None:
        if link == "open-folder":
            self._open_folder()

    def _open_folder(self) -> None:
        self.voices_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.voices_dir)))


class VoiceManagerDialog(QDialog):
    """
    Tactile dialog for browsing, downloading, and managing local neural voices.
    """

    voices_updated = Signal()
    voice_uninstalled = Signal(str)

    def __init__(self, parent=None, voices_dir: Path | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Voice Manager — ReadGoblin")
        self.resize(1040, 540)
        self.setMinimumSize(940, 460)

        self.voices_dir = Path(voices_dir) if voices_dir is not None else get_voices_dir()
        self.catalog = get_full_catalog()
        self.download_manager = get_voice_download_manager()
        self.download_manager.progress.connect(self._on_download_progress)
        self.download_manager.download_completed.connect(self._on_download_completed)
        self._signals_connected: bool = True

        self._setup_ui()
        self._populate_catalog_table()
        self._populate_providers_table()

    @property
    def active_workers(self) -> dict[str, VoiceDownloadWorker]:
        """Dictionary of currently active download workers."""
        return self.download_manager._workers

    def _is_voice_in_use(self, voice_id: str) -> tuple[bool, str]:
        """Check if a voice model is currently in use or active in the application."""
        target = self.window()
        if target is None or target is self:
            target = self.parent()

        if target is not None:
            # 1. Check if audio export worker is running with this voice
            exp_worker = getattr(target, "export_worker", None)
            if exp_worker is None and hasattr(target, "export_ctl"):
                exp_worker = getattr(target.export_ctl, "worker", None)
            if exp_worker is not None and getattr(exp_worker, "isRunning", lambda: True)():
                e_voice = getattr(exp_worker, "voice", None)
                if e_voice is not None and getattr(e_voice, "id", None) == voice_id:
                    return True, "Audio export is currently using this voice."
                return True, "An audio export task is currently active."

            # 2. Check if speech audio playback worker is running with this voice
            play_worker = getattr(target, "worker", None)
            if play_worker is None and hasattr(target, "playback_ctl"):
                play_worker = getattr(target.playback_ctl, "worker", None)
            if play_worker is not None and getattr(play_worker, "isRunning", lambda: True)():
                w_voice = getattr(play_worker, "voice", None)
                if w_voice is not None and getattr(w_voice, "id", None) == voice_id:
                    return True, "This voice is currently being played by the audio reader."

            # 3. Check if voice is selected as the active voice in UI combo
            voice_combo = getattr(target, "voice_combo", None)
            if voice_combo is not None and hasattr(voice_combo, "currentData"):
                active_v = voice_combo.currentData()
                if active_v is not None and getattr(active_v, "id", None) == voice_id:
                    return True, "This voice is currently selected as the active reading voice."

            # 4. Backward-compatible fallback for test mocks checking coord.config.voice or active_voice_id
            coord = getattr(target, "coord", None)
            if coord and getattr(coord, "config", None) and getattr(coord.config, "voice", None) == voice_id:
                return True, "This voice is currently selected as the active reading voice."
            if getattr(target, "active_voice_id", None) == voice_id:
                return True, "This voice is currently selected as the active reading voice."

        return False, ""

    def _is_dark_theme(self) -> bool:
        """Return True if dark theme is currently active, False for light theme."""
        win = self.window()
        if win is not None and hasattr(win, "is_dark_theme"):
            return bool(win.is_dark_theme)
        parent = self.parent()
        if parent is not None and hasattr(parent, "is_dark_theme"):
            return bool(parent.is_dark_theme)
        settings = app_settings()
        val = settings.value("preferences/is_dark_theme", True)
        if isinstance(val, str):
            return val.lower() in ("true", "1")
        return bool(val)

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        self.tabs = QTabWidget()

        # Tab 1: Catalog
        self.tab_catalog = QWidget()
        self._setup_catalog_tab()
        self.tabs.addTab(self.tab_catalog, "🌐 Voice Catalog")

        # Tab 2: Providers
        self.tab_providers = QWidget()
        self._setup_providers_tab()
        self.tabs.addTab(self.tab_providers, "📦 Providers")

        layout.addWidget(self.tabs)

        # Bottom Action Bar
        bottom_bar = QHBoxLayout()
        bottom_bar.setSpacing(10)

        # Buttons visible on Catalog tab
        self.btn_open_folder = QPushButton("📂 Open Voices Folder")
        self.btn_open_folder.setToolTip("Open the local voices directory in file explorer")
        self.btn_open_folder.clicked.connect(self._open_voices_folder)
        bottom_bar.addWidget(self.btn_open_folder)

        self.btn_guide = QPushButton("💡 Custom Voices Guide")
        self.btn_guide.setToolTip("Step-by-step instructions for adding custom or local voices")
        self.btn_guide.clicked.connect(self._open_custom_voices_guide)
        bottom_bar.addWidget(self.btn_guide)

        bottom_bar.addStretch()

        self.btn_close = QPushButton("Close")
        self.btn_close.clicked.connect(self.accept)
        bottom_bar.addWidget(self.btn_close)

        layout.addLayout(bottom_bar)

        self.tabs.currentChanged.connect(self._on_tab_changed)
        self._on_tab_changed(self.tabs.currentIndex())

    def _on_tab_changed(self, index: int) -> None:
        """Toggle bottom bar buttons according to active tab."""
        is_catalog = (index == 0)
        self.btn_open_folder.setVisible(is_catalog)
        self.btn_guide.setVisible(is_catalog)

    def _open_custom_voices_guide(self) -> None:
        """Open modal dialog showing the step-by-step guide for custom voices."""
        dlg = CustomVoicesGuideDialog(self, self.voices_dir)
        dlg.exec()

    def _refresh_providers_filter(self) -> None:
        """Populate or refresh the provider dropdown with built-in and custom providers."""
        current = self.prov_filter.currentData() if hasattr(self, "prov_filter") else "all"
        self.prov_filter.blockSignals(True)
        self.prov_filter.clear()
        self.prov_filter.addItem("All Providers", "all")
        for prov in get_available_providers(self.catalog, only_enabled=True):
            self.prov_filter.addItem(prov, prov)
        idx = self.prov_filter.findData(current)
        if idx >= 0:
            self.prov_filter.setCurrentIndex(idx)
        else:
            self.prov_filter.setCurrentIndex(0)
        self.prov_filter.blockSignals(False)

    def _setup_catalog_tab(self) -> None:
        cat_layout = QVBoxLayout(self.tab_catalog)
        cat_layout.setContentsMargins(12, 12, 12, 12)
        cat_layout.setSpacing(10)

        # 1. Filter bar (Row 1)
        filter_bar = QHBoxLayout()
        filter_bar.setSpacing(10)

        lbl_search = QLabel("Search:")
        set_prop(lbl_search, role="strong")
        self.search_input = QLineEdit()
        search_font = self.search_input.font()
        if search_font.pointSize() > 0:
            search_font.setPointSize(search_font.pointSize() - 1)
        else:
            search_font.setPixelSize(11)
        self.search_input.setFont(search_font)
        self.search_input.setPlaceholderText("Name, accent, or gender...")
        self.search_input.setToolTip("Filter voices by name, accent, provider, or gender")
        self.search_input.setMinimumWidth(180)
        self.search_input.textChanged.connect(self._on_filter_changed)

        lbl_lang = QLabel("Language:")
        set_prop(lbl_lang, role="strong")
        self.lang_filter = QComboBox()
        self.lang_filter.addItem("All Languages", "all")
        for code, name in get_available_languages(self.catalog):
            self.lang_filter.addItem(f"{name} ({code.upper()})", code)
        self.lang_filter.currentIndexChanged.connect(self._on_filter_changed)

        lbl_prov = QLabel("Provider:")
        set_prop(lbl_prov, role="strong")
        self.prov_filter = QComboBox()
        self._refresh_providers_filter()
        self.prov_filter.currentIndexChanged.connect(self._on_filter_changed)

        lbl_status = QLabel("Status:")
        set_prop(lbl_status, role="strong")
        self.status_filter = QComboBox()
        self.status_filter.addItem("All Voices", "all")
        self.status_filter.addItem("✓ Installed Only", "installed")
        self.status_filter.addItem("⬇ Available", "downloadable")
        self.status_filter.currentIndexChanged.connect(self._on_filter_changed)

        filter_bar.addWidget(lbl_search)
        filter_bar.addWidget(self.search_input, 3)
        filter_bar.addWidget(lbl_lang)
        filter_bar.addWidget(self.lang_filter, 1)
        filter_bar.addWidget(lbl_prov)
        filter_bar.addWidget(self.prov_filter, 1)
        filter_bar.addWidget(lbl_status)
        filter_bar.addWidget(self.status_filter, 1)

        cat_layout.addLayout(filter_bar)
        cat_layout.addSpacing(6)

        # Table with 6 columns (Gender moved to column 2, Provider to column 3)
        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels([
            "Voice / Speaker",
            "Language / Accent",
            "Gender",
            "Provider",
            "Size",
            "Action",
        ])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Fixed)
        self.table.setColumnWidth(5, 125)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)

        header_font = self.table.horizontalHeader().font()
        header_font.setBold(True)
        self.table.horizontalHeader().setFont(header_font)
        self.table.setIconSize(QSize(FLAG_WIDTH, FLAG_HEIGHT))
        self.table.setItemDelegateForColumn(1, FlagRightDelegate(self.table))  # flag after the language name
        make_sortable(self.table)

        cat_layout.addWidget(self.table)

    def _setup_providers_tab(self) -> None:
        prov_layout = QVBoxLayout(self.tab_providers)
        prov_layout.setContentsMargins(12, 12, 12, 12)
        prov_layout.setSpacing(10)

        # Top bar with info label and Reset Providers button
        top_bar = QHBoxLayout()
        lbl_info = QLabel("Registered neural voice providers and repository sources:")
        set_prop(lbl_info, role="hint")
        top_bar.addWidget(lbl_info)
        top_bar.addStretch()

        self.btn_restore_all = QPushButton("↺ Reset Providers")
        self.btn_restore_all.setCursor(Qt.PointingHandCursor)
        self.btn_restore_all.setFixedHeight(26)
        self.btn_restore_all.setToolTip(
            "Reset provider URLs, sources and connection status, and remove custom providers. "
            "Downloaded voices are kept."
        )
        set_prop(self.btn_restore_all, variant="compact")
        self.btn_restore_all.clicked.connect(self._on_restore_all_defaults)
        top_bar.addWidget(self.btn_restore_all)
        prov_layout.addLayout(top_bar)

        # Providers Table (5 columns: Provider Name, Repository, Voices, Status, Actions)
        self.providers_table = QTableWidget()
        self.providers_table.setColumnCount(5)
        self.providers_table.setHorizontalHeaderLabels([
            "Provider Name",
            "Repository",
            "Voices in Catalog",
            "Status",
            "Actions",
        ])
        self.providers_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.providers_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.providers_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.providers_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Fixed)
        self.providers_table.setColumnWidth(3, 140)
        self.providers_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Fixed)
        self.providers_table.setColumnWidth(4, 175)
        self.providers_table.verticalHeader().setVisible(False)
        self.providers_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.providers_table.setEditTriggers(QTableWidget.NoEditTriggers)

        p_header_font = self.providers_table.horizontalHeader().font()
        p_header_font.setBold(True)
        self.providers_table.horizontalHeader().setFont(p_header_font)

        prov_layout.addWidget(self.providers_table)
        self._setup_system_voices_panel(prov_layout)

    def _setup_system_voices_panel(self, parent_layout: QVBoxLayout) -> None:
        """Build the "System voices" panel: master switch plus one switch per language.

        The operating system's voices are not downloadable or deletable, so they are managed
        here instead of in the providers table.
        """
        self.system_panel = QWidget()
        self.system_panel.setObjectName("system_voices_panel")
        panel_layout = QVBoxLayout(self.system_panel)
        panel_layout.setContentsMargins(0, 6, 0, 0)
        panel_layout.setSpacing(6)

        head = QHBoxLayout()
        self.lbl_system_title = QLabel("System voices (installed in your operating system):")
        set_prop(self.lbl_system_title, role="hint")
        head.addWidget(self.lbl_system_title)
        head.addStretch()
        self.btn_system_master = QPushButton()
        self.btn_system_master.setObjectName("system_voices_master")
        self.btn_system_master.setCursor(Qt.PointingHandCursor)
        self.btn_system_master.setFixedHeight(24)
        self.btn_system_master.clicked.connect(self._on_system_master_clicked)
        head.addWidget(self.btn_system_master)
        panel_layout.addLayout(head)

        self.system_langs_row = QHBoxLayout()
        self.system_langs_row.setSpacing(6)
        panel_layout.addLayout(self.system_langs_row)

        self.lbl_system_hint = QLabel()
        self.lbl_system_hint.setWordWrap(True)
        set_prop(self.lbl_system_hint, role="small")
        panel_layout.addWidget(self.lbl_system_hint)

        parent_layout.addWidget(self.system_panel)

    def _system_voice_inventory(self) -> list:
        """Available system voices installed on this computer, ignoring the user's switches."""
        try:
            engine = getattr(self.window(), "fallback", None) or getattr(self.parent(), "fallback", None)
            if engine is not None and hasattr(engine, "list_installed_voices"):
                voices = engine.list_installed_voices()
            else:
                from readgoblin.speech.pyttsx3_engine import Pyttsx3Engine

                voices = Pyttsx3Engine.scan_installed_voices(None)
            return [v for v in voices if v.available]
        except Exception:
            return []

    def _other_available_voices(self) -> list:
        """Available neural voices (Piper and Sherpa) that do not depend on the system switch."""
        from readgoblin.speech.voices import scan_onnx_dir, scan_piper_dir

        voices: list = []
        for scan in (scan_piper_dir, scan_onnx_dir):
            try:
                voices.extend(v for v in scan() if v.available)
            except Exception:
                pass
        return voices

    @staticmethod
    def _language_label(code: str) -> str:
        from readgoblin.text.languages import get_language

        lang = get_language(code)
        return lang.name if lang is not None else code.upper()

    def _populate_system_voices_panel(self) -> None:
        """Refresh the master switch and the per-language switches from the saved settings."""
        inventory = self._system_voice_inventory()
        enabled = is_system_provider_enabled()
        self.btn_system_master.setText("🟢 Connected" if enabled else "⚪ Disconnected")
        set_prop(self.btn_system_master, variant="pill-ok" if enabled else "pill-off")
        self.btn_system_master.setToolTip(
            "System voices are available. Click to disconnect them."
            if enabled
            else "System voices are hidden. Click to connect them."
        )

        while self.system_langs_row.count():
            item = self.system_langs_row.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)  # detach now so findChild never sees the stale pill
                widget.deleteLater()

        by_language: dict[str, int] = {}
        for v in inventory:
            by_language[v.language.lower()] = by_language.get(v.language.lower(), 0) + 1

        for code in languages_of(inventory):
            on = enabled and is_language_enabled(code)
            count = by_language.get(code, 0)
            label = f"{self._language_label(code)} ({count})"
            btn = QPushButton(f"{'🟢' if on else '⚪'} {label}")
            btn.setObjectName(f"system_voices_lang_{code}")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(24)
            btn.setEnabled(enabled)
            set_prop(btn, variant="pill-ok" if on else "pill-off")
            btn.setToolTip(
                f"{label} system voices are available. Click to disconnect them."
                if on
                else f"{label} system voices are hidden. Click to connect them."
            )
            btn.clicked.connect(lambda _checked=False, c=code: self._on_system_language_clicked(c))
            self.system_langs_row.addWidget(btn)
        self.system_langs_row.addStretch()

        if inventory:
            self.lbl_system_hint.setText(
                "Switching a language off only hides those voices in ReadGoblin; nothing is uninstalled."
            )
        else:
            self.lbl_system_hint.setText("No system voices were found on this computer.")

    def _system_change_allowed(self, affected: list[str], inventory: list) -> bool:
        """Ask before leaving a language without voices and refuse while an affected voice is in use."""
        affected_set = {c.lower() for c in affected}
        for v in inventory:
            if v.language.lower() in affected_set:
                in_use, reason = self._is_voice_in_use(v.id)
                if in_use:
                    QMessageBox.information(
                        self,
                        "System voice in use",
                        f"{reason}\n\nSelect another voice first, then switch these system voices off.",
                    )
                    return False

        orphans = languages_left_without_voice(inventory, self._other_available_voices(), affected)
        if orphans:
            names = ", ".join(self._language_label(c) for c in orphans)
            reply = QMessageBox.question(
                self,
                "No voice left",
                f"No other voice is available for: {names}.\n\n"
                "Documents in that language will not be readable aloud until you reconnect these "
                "voices or download a neural voice.\n\nDisconnect anyway?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return False
        return True

    def _on_system_master_clicked(self) -> None:
        inventory = self._system_voice_inventory()
        new_state = not is_system_provider_enabled()
        if not new_state:
            still_on = [c for c in languages_of(inventory) if is_language_enabled(c)]
            if not self._system_change_allowed(still_on, inventory):
                return
        set_system_provider_enabled(new_state)
        self._populate_system_voices_panel()
        self.voices_updated.emit()

    def _on_system_language_clicked(self, code: str) -> None:
        inventory = self._system_voice_inventory()
        new_state = not is_language_enabled(code)
        if not new_state and not self._system_change_allowed([code], inventory):
            return
        set_language_enabled(code, new_state)
        self._populate_system_voices_panel()
        self.voices_updated.emit()

    def _on_restore_all_defaults(self) -> None:
        """Reset the voice providers only (Settings > Storage restores the whole application)."""
        reply = QMessageBox.question(
            self,
            "Reset Providers",
            "Reset the voice providers to their defaults?\n\n"
            "This reconnects every provider, brings back deleted default providers, resets source and hub URLs, "
            "shows hidden system voice languages again and removes the providers you added.\n\n"
            "Downloaded voices and other settings are kept.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            restore_all_provider_defaults()
            self.catalog = get_full_catalog()
            self._populate_providers_table()
            self._refresh_providers_filter()
            self._populate_catalog_table()

    def _populate_providers_table(self) -> None:
        self._populate_system_voices_panel()
        self.providers_table.clearContents()
        providers = get_all_providers()
        self.providers_table.setRowCount(len(providers))

        for row, prov in enumerate(providers):
            # 0. Provider Name
            name_item = QTableWidgetItem(prov.name)
            name_item.setToolTip(prov.description)
            name_item.setFlags(name_item.flags() & ~Qt.ItemIsEditable)
            self.providers_table.setItem(row, 0, name_item)

            # 1. Repository URL (Clickable Hyperlink)
            repo_url = prov.github_url if prov.github_url else "Third-party Repo"
            repo_item = QTableWidgetItem(repo_url)
            repo_item.setForeground(QBrush(Qt.transparent))  # the cell widget below renders the URL
            repo_item.setToolTip(repo_url)
            repo_item.setFlags(repo_item.flags() & ~Qt.ItemIsEditable)
            self.providers_table.setItem(row, 1, repo_item)

            repo_widget = QWidget()
            repo_layout = QHBoxLayout(repo_widget)
            repo_layout.setContentsMargins(8, 2, 8, 2)
            repo_layout.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)

            repo_lbl = QLabel()
            if repo_url.startswith("http://") or repo_url.startswith("https://"):
                repo_lbl.setText(f'<a href="{repo_url}">{repo_url}</a>')
                repo_lbl.setOpenExternalLinks(True)
                repo_lbl.setCursor(Qt.PointingHandCursor)
                repo_lbl.setToolTip(f"Open {repo_url} in browser")
            else:
                repo_lbl.setText(f"<i>{repo_url}</i>")
                set_prop(repo_lbl, role="small")
                repo_lbl.setToolTip(repo_url)

            repo_layout.addWidget(repo_lbl)
            self.providers_table.setCellWidget(row, 1, repo_widget)

            # 2. Voices in Catalog count
            count = sum(1 for v in self.catalog if v.provider == prov.name)
            count_text = f"{count} voices" if count != 1 else "1 voice"
            count_item = QTableWidgetItem(count_text)
            count_item.setTextAlignment(Qt.AlignCenter)
            count_item.setFlags(count_item.flags() & ~Qt.ItemIsEditable)
            self.providers_table.setItem(row, 2, count_item)

            # 3. Status Toggle Button (🟢 Connected / ⚪ Disconnected)
            is_enabled = is_provider_enabled(prov.id)
            btn_status = QPushButton("🟢 Connected" if is_enabled else "⚪ Disconnected")
            btn_status.setCursor(Qt.PointingHandCursor)
            btn_status.setFixedHeight(24)
            if is_enabled:
                set_prop(btn_status, variant="pill-ok")
                btn_status.setToolTip("Provider active. Voices appear in catalog. Click to disconnect.")
            else:
                set_prop(btn_status, variant="pill-off")
                btn_status.setToolTip("Provider inactive. Voices hidden from catalog. Click to connect.")

            def make_status_toggle(pid=prov.id):
                def on_toggle():
                    new_state = not is_provider_enabled(pid)
                    set_provider_enabled(pid, new_state)
                    self._populate_providers_table()
                    self._refresh_providers_filter()
                    self._populate_catalog_table()
                return on_toggle

            btn_status.clicked.connect(make_status_toggle())

            status_container = QWidget()
            s_layout = QHBoxLayout(status_container)
            s_layout.setContentsMargins(4, 2, 4, 2)
            s_layout.setAlignment(Qt.AlignCenter)
            s_layout.addWidget(btn_status)
            self.providers_table.setCellWidget(row, 3, status_container)

            # 4. Actions: [ ⚙️ Source ] and [ 🗑️ Delete ]
            container = QWidget()
            btn_layout = QHBoxLayout(container)
            btn_layout.setContentsMargins(4, 2, 4, 2)
            btn_layout.setSpacing(6)
            btn_layout.setAlignment(Qt.AlignCenter)

            btn_source = QPushButton("Source")
            btn_source.setCursor(Qt.PointingHandCursor)
            btn_source.setFixedHeight(23)
            btn_source.setToolTip("Configure or edit the model download source URL / folder")
            set_prop(btn_source, variant="compact")

            def make_source_handler(p=prov):
                def on_configure_source():
                    dlg = EditProviderSourceDialog(p, self)
                    if dlg.exec() == QDialog.Accepted:
                        self.catalog = get_full_catalog()
                        self._populate_providers_table()
                        self._refresh_providers_filter()
                        self._populate_catalog_table()
                return on_configure_source

            btn_source.clicked.connect(make_source_handler())
            btn_layout.addWidget(btn_source)

            btn_delete = QPushButton("Delete")
            btn_delete.setCursor(Qt.PointingHandCursor)
            btn_delete.setFixedHeight(23)
            btn_delete.setToolTip(f"Delete provider '{prov.name}' and remove its voices from disk")
            set_prop(btn_delete, variant="tint-danger")

            def make_delete_handler(p=prov):
                def on_delete():
                    reply = QMessageBox.question(
                        self,
                        "Delete Provider",
                        f"Are you sure you want to delete the provider '{p.name}'?\n\n"
                        "This will remove the provider from the list and delete all its installed voice models from disk.\n\n"
                        "You can restore default providers at any time using 'Restore All Defaults'.",
                        QMessageBox.Yes | QMessageBox.No,
                        QMessageBox.No,
                    )
                    if reply == QMessageBox.Yes:
                        delete_provider(p.id, self.voices_dir)
                        self.catalog = get_full_catalog()
                        self._populate_providers_table()
                        self._refresh_providers_filter()
                        self._populate_catalog_table()
                return on_delete

            btn_delete.clicked.connect(make_delete_handler())
            btn_layout.addWidget(btn_delete)

            self.providers_table.setCellWidget(row, 4, container)

    def _on_filter_changed(self) -> None:
        self._populate_catalog_table()

    def _fit_catalog_columns(self) -> None:
        """Size columns 1-4 for the whole catalog, so they do not jump when a filter changes the rows.

        ``ResizeToContents`` would fit only the rows on screen and make the columns grow or shrink
        with every language, provider or status filter. The widths are recomputed only when the
        catalog itself changes (a provider was added, removed or refreshed).
        """
        key = (len(self.catalog), frozenset(v.provider for v in self.catalog))
        if key == getattr(self, "_column_fit_key", None):
            return
        self._column_fit_key = key

        self.table.ensurePolished()
        metrics = self.table.fontMetrics()
        padding = 28
        flag_room = FLAG_WIDTH + FlagRightDelegate.GAP

        language = 0
        for voice in self.catalog:
            if flag_icon(voice_country(voice.id)) is not None:
                language = max(language, metrics.horizontalAdvance(voice.language_name) + flag_room)
            else:
                language = max(language, metrics.horizontalAdvance(f"{voice.language_name} ({voice.accent})"))
        content = {
            1: language,
            2: max(metrics.horizontalAdvance(t) for t in ("Female", "Male", "Neutral")),
            3: max((metrics.horizontalAdvance(v.provider) for v in self.catalog), default=0),
            4: max((metrics.horizontalAdvance(f"{v.size_mb:.1f} MB") for v in self.catalog), default=0),
        }
        header = self.table.horizontalHeader()
        for column, width in content.items():
            self.table.setColumnWidth(column, max(width + padding, header.sectionSizeHint(column)))

    def _populate_catalog_table(self) -> None:
        self._fit_catalog_columns()
        query = self.search_input.text()
        lang = self.lang_filter.currentData()
        prov = self.prov_filter.currentData()
        status = self.status_filter.currentData() if hasattr(self, "status_filter") else "all"

        filtered = filter_catalog(
            self.catalog,
            language=lang,
            provider=prov,
            query=query,
            only_enabled=True,
            status=status,
            voices_dir=self.voices_dir,
        )
        self.table.setRowCount(len(filtered))

        for row, voice in enumerate(filtered):
            # 0. Voice Name
            restricted = get_license_info(voice).restricted
            name_item = SortKeyItem(
                f"{'⚠ ' if restricted else ''}{voice.name} ({voice.id})", (voice.name.casefold(), voice.id)
            )
            name_item.setToolTip(license_tooltip(voice))
            name_item.setData(Qt.UserRole, voice)
            self.table.setItem(row, 0, name_item)

            # 1. Language / Accent
            full_language = f"{voice.language_name} ({voice.accent})"
            flag = flag_icon(voice_country(voice.id))
            # With a flag the country is shown by the flag; without one the accent stays in the text.
            lang_item = SortKeyItem(
                voice.language_name if flag is not None else full_language,
                (voice.language_name.casefold(), voice.accent.casefold(), voice.name.casefold()),
            )
            lang_item.setTextAlignment(Qt.AlignCenter)
            if flag is not None:
                lang_item.setIcon(flag)
            self.table.setItem(row, 1, lang_item)

            # 2. Gender (English: Male / Female / Neutral)
            g_low = voice.gender.lower()
            gender_en = "Male" if g_low in ("male", "masculina") else "Female" if g_low in ("female", "femenina") else "Neutral"
            gender_item = SortKeyItem(gender_en)
            gender_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 2, gender_item)

            # 3. Provider
            prov_item = SortKeyItem(voice.provider)
            prov_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 3, prov_item)

            # 4. Size
            size_item = SortKeyItem(f"{voice.size_mb:.1f} MB", voice.size_mb)
            size_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 4, size_item)

            # 5. Action Widget (the item under it sorts the column: installed voices first)
            installed = is_voice_installed(voice.id, self.voices_dir)
            self.table.setItem(row, 5, SortKeyItem("", (0 if installed else 1, voice.name.casefold())))
            action_widget = self._create_action_widget(voice)
            self.table.setCellWidget(row, 5, action_widget)

        resort(self.table)  # keep the order the user clicked after a refill

    def _create_action_widget(self, voice: CatalogVoice) -> QWidget:
        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(6)

        is_installed = is_voice_installed(voice.id, self.voices_dir)

        if is_installed:
            layout.setAlignment(Qt.AlignCenter)
            lbl = QLabel("✓ Installed")
            set_prop(lbl, role="ok")
            lbl.setAlignment(Qt.AlignVCenter)
            layout.addWidget(lbl)

            in_use, reason = self._is_voice_in_use(voice.id)
            btn_del = QPushButton("✕")
            btn_del.setFixedSize(20, 20)
            if in_use:
                btn_del.setEnabled(False)
                btn_del.setToolTip(f"Cannot uninstall '{voice.name}': {reason}")
                set_prop(btn_del, variant="icon-off")
            else:
                btn_del.setCursor(Qt.PointingHandCursor)
                btn_del.setToolTip(f"Uninstall {voice.name} (delete local model files)")
                set_prop(btn_del, variant="icon-danger")
                btn_del.clicked.connect(lambda _, v=voice: self._confirm_uninstall_voice(v))
            layout.addWidget(btn_del)

        elif self.download_manager.is_downloading(voice.id):
            # Currently downloading in background
            pbar = QProgressBar()
            pbar.setRange(0, 100)
            prog = self.download_manager.get_progress(voice.id)
            if prog:
                pbar.setValue(prog[0])
                pbar.setToolTip(f"Downloaded: {prog[1]} of {prog[2]}")
            else:
                pbar.setValue(0)
            pbar.setObjectName(f"pbar_{voice.id}")
            layout.addWidget(pbar)
        else:
            layout.setAlignment(Qt.AlignCenter)
            btn = QPushButton("Download")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(23)
            btn.setMaximumWidth(84)
            set_prop(btn, variant="compact")
            btn.clicked.connect(lambda _, v=voice: self._start_download(v))
            layout.addWidget(btn)

        return container

    def _confirm_uninstall_voice(self, voice: CatalogVoice) -> None:
        """Confirm and remove local voice model files."""
        in_use, reason = self._is_voice_in_use(voice.id)
        if in_use:
            QMessageBox.warning(
                self,
                "Voice In Use",
                f"Cannot uninstall '{voice.name}'.\n\n{reason}\n\n"
                "Please select a different voice or wait until the current task finishes before uninstalling.",
            )
            return
        reply = QMessageBox.question(
            self,
            "Uninstall Voice",
            f"Are you sure you want to uninstall '{voice.name}'?\n\n"
            f"This will delete the local neural model files ({voice.size_mb:.1f} MB) to free disk space.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.voice_uninstalled.emit(voice.id)
            success = uninstall_voice(voice.id, self.voices_dir)
            if success:
                self._populate_catalog_table()
                self.voices_updated.emit()
            else:
                from readgoblin.app.paths import bundled_voices_dirs

                is_bundled = any(
                    (b / f"{voice.id}.onnx").is_file() or any(b.glob(f"**/{voice.id}.onnx"))
                    for b in bundled_voices_dirs()
                    if b.is_dir()
                )
                err_msg = (
                    "This voice is bundled with the application and cannot be uninstalled."
                    if is_bundled
                    else f"Could not remove local model files for '{voice.name}'."
                )
                QMessageBox.warning(
                    self,
                    "Uninstall Failed",
                    err_msg,
                )

    def _start_download(self, voice: CatalogVoice) -> None:
        """Launch background worker via manager to download model and config files."""
        if self.download_manager.is_downloading(voice.id):
            return

        # Replace cell widget with progress bar
        self._update_row_for_downloading(voice.id)
        self.download_manager.start_download(voice, self.voices_dir)

    def _update_row_for_downloading(self, voice_id: str) -> None:
        for r in range(self.table.rowCount()):
            item = self.table.item(r, 0)
            voice = item.data(Qt.UserRole) if item else None
            if (voice and voice.id == voice_id) or (item and voice_id in item.text()):
                container = QWidget()
                layout = QHBoxLayout(container)
                layout.setContentsMargins(4, 2, 4, 2)
                pbar = QProgressBar()
                pbar.setRange(0, 100)
                prog = self.download_manager.get_progress(voice_id)
                pbar.setValue(prog[0] if prog else 0)
                pbar.setObjectName(f"pbar_{voice_id}")
                layout.addWidget(pbar)
                self.table.setCellWidget(r, 5, container)
                break

    def _on_download_progress(self, voice_id: str, percent: int, downloaded: str, total: str) -> None:
        for r in range(self.table.rowCount()):
            w = self.table.cellWidget(r, 5)
            if w:
                pbar = w.findChild(QProgressBar, f"pbar_{voice_id}")
                if pbar:
                    pbar.setValue(percent)
                    pbar.setToolTip(f"Downloaded: {downloaded} of {total}")
                    break

    def _on_download_completed(self, voice_id: str, success: bool, error_message: str) -> None:
        if success:
            self._refresh_installed_status()
            self.voices_updated.emit()
        else:
            QMessageBox.warning(
                self,
                "Download Failed",
                f"Could not complete voice download for '{voice_id}':\n\n{error_message}",
            )
            self._populate_catalog_table()

    def _open_voices_folder(self) -> None:
        """Open local voices folder in operating system's native file explorer."""
        self.voices_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.voices_dir)))

    def _refresh_installed_status(self) -> None:
        """Re-scan local folder and refresh table UI."""
        self._populate_catalog_table()
        self.voices_updated.emit()

    def _cleanup_signals(self) -> None:
        if not getattr(self, "_signals_connected", False):
            return
        self._signals_connected = False
        with contextlib.suppress(Exception):
            self.download_manager.progress.disconnect(self._on_download_progress)
        with contextlib.suppress(Exception):
            self.download_manager.download_completed.disconnect(self._on_download_completed)

    def done(self, r: int) -> None:
        """Handle dialog close/reject/accept in one place, disconnecting signals cleanly."""
        self._cleanup_signals()
        super().done(r)
