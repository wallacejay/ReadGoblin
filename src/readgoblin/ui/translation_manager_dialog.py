"""
Translation Model Manager Dialog for ReadGoblin.

Provides an offline-first management dialog for Argos Translate models:
- Displays available and installed English <-> Spanish translation models.
- Download and install translation models in the background with progress.
- Safe package uninstallation and local .argosmodel file ingestion.
- Direct system access to the local Argos models directory.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QCloseEvent, QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from readgoblin.app.settings import app_settings
from readgoblin.text.languages import TRANSLATION_PAIRS
from readgoblin.translation.argos_translator import get_argos_packages_dir, reset_translation_cache
from readgoblin.ui.sortable_table import SortKeyItem, make_sortable, resort, size_sort_key, version_sort_key
from readgoblin.ui.styling import set_prop
from readgoblin.ui.translation_download import CANCELLED, get_translation_download_manager
from readgoblin.ui.workers import DownloadTranslateModelWorker

logger = logging.getLogger(__name__)

from readgoblin.ui.worker_manager import get_worker_manager

# Module-level alias backed by centralized WorkerLifecycleManager
_RETIRED_DOWNLOAD_WORKERS: list[QThread] = get_worker_manager()._retired


def _safe_cleanup_retired_worker(worker: QThread) -> None:
    """Safely unregister retired download worker once finished via WorkerLifecycleManager."""
    get_worker_manager()._on_worker_finished(worker)

SUPPORTED_TRANSLATION_PAIRS = [pair.as_catalog_entry() for pair in TRANSLATION_PAIRS]


class TranslationManagerDialog(QDialog):
    """
    Dialog for managing offline neural translation models in ReadGoblin.
    """

    models_updated = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Translation Model Manager — ReadGoblin")
        self.resize(800, 480)
        self.setMinimumSize(700, 400)

        self._download_buttons: dict[tuple[str, str], QPushButton] = {}
        self._uninstall_buttons: list[QPushButton] = []
        # Downloads belong to the application-wide manager: closing this window does not stop them.
        self._manager = get_translation_download_manager()

        self._setup_ui()
        self._refresh_models_table()
        self._manager.progress.connect(self._on_download_progress)
        self._manager.status.connect(self._on_download_status)
        self._manager.installing.connect(self._on_download_installing)
        self._manager.finished.connect(self._on_download_finished)
        if self._manager.is_active():
            self._show_running_download()

    @property
    def _active_worker(self) -> DownloadTranslateModelWorker | None:
        """The download thread shown by this window (held by the download manager)."""
        return self._manager.worker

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
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        # Header Section
        header_layout = QVBoxLayout()
        header_layout.setSpacing(4)

        lbl_title = QLabel("🌐 Translation Models (Argos Translate)")
        lbl_title.setObjectName("lbl_trans_title")
        header_layout.addWidget(lbl_title)

        lbl_subtitle = QLabel(
            "Manage local neural translation models between English and the other supported languages.\n"
            "All installed models operate 100% offline with zero cloud telemetry or internet requests."
        )
        lbl_subtitle.setObjectName("lbl_trans_subtitle")
        header_layout.addWidget(lbl_subtitle)

        layout.addLayout(header_layout)

        # How the translation direction is chosen (the target is picked when translating).
        self.lbl_mode_info = QLabel(
            "⚡ English documents translate into the language you pick when you press Translate "
            "(asked when several models are installed). Documents in another language translate to English."
        )
        self.lbl_mode_info.setObjectName("lbl_trans_mode_info")
        self.lbl_mode_info.setWordWrap(True)
        layout.addWidget(self.lbl_mode_info)

        # Models Table
        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels([
            "Direction",
            "Package",
            "Version",
            "Est. Size",
            "Action",
        ])
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.Fixed)
        self.table.setColumnWidth(4, 130)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)

        header_font = header.font()
        header_font.setBold(True)
        header.setFont(header_font)
        make_sortable(self.table)

        layout.addWidget(self.table)

        # Progress / Status Banner (hidden by default)
        self.progress_container = QWidget()
        prog_layout = QVBoxLayout(self.progress_container)
        prog_layout.setContentsMargins(0, 4, 0, 4)
        prog_layout.setSpacing(4)

        self.lbl_progress_status = QLabel("Downloading translation model...")
        set_prop(self.lbl_progress_status, role="progress")
        prog_layout.addWidget(self.lbl_progress_status)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)  # Indeterminate by default
        self.progress_bar.setFixedHeight(14)
        prog_layout.addWidget(self.progress_bar)

        self.progress_container.setVisible(False)
        layout.addWidget(self.progress_container)

        # Bottom Action Bar
        bottom_bar = QHBoxLayout()
        bottom_bar.setSpacing(10)

        self.btn_open_folder = QPushButton("📁 Open Models Folder")
        self.btn_open_folder.setCursor(Qt.PointingHandCursor)
        self.btn_open_folder.setToolTip("Open the local Argos Translate directory in your file manager")
        self.btn_open_folder.clicked.connect(self._open_models_folder)
        bottom_bar.addWidget(self.btn_open_folder)

        bottom_bar.addStretch()

        self.btn_close = QPushButton("Close")
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.setDefault(True)
        self.btn_close.clicked.connect(self.accept)
        bottom_bar.addWidget(self.btn_close)

        layout.addLayout(bottom_bar)

    def _get_installed_packages_map(self) -> dict[tuple[str, str], any]:
        """Query installed Argos packages mapping (from_code, to_code) -> Package."""
        try:
            import argostranslate.package as pkg

            packages = pkg.get_installed_packages()
            return {(p.from_code, p.to_code): p for p in packages}
        except Exception as e:
            logger.warning("Could not query installed Argos packages: %s", e)
            return {}

    def _refresh_models_table(self) -> None:
        """Populate the table with supported English <-> Spanish translation models."""
        installed_map = self._get_installed_packages_map()

        self.table.setRowCount(len(SUPPORTED_TRANSLATION_PAIRS))
        self._download_buttons.clear()
        self._uninstall_buttons.clear()

        for row, pair in enumerate(SUPPORTED_TRANSLATION_PAIRS):
            from_c = pair["from_code"]
            to_c = pair["to_code"]
            installed_pkg = installed_map.get((from_c, to_c))
            is_installed = installed_pkg is not None

            # 0. Direction
            item_dir = SortKeyItem(pair["title"])
            item_dir.setToolTip(pair["description"])
            self.table.setItem(row, 0, item_dir)

            # 1. Package
            item_pkg = SortKeyItem(pair["package_name"])
            self.table.setItem(row, 1, item_pkg)

            # 2. Version
            ver_text = installed_pkg.package_version if is_installed else pair["default_version"]
            item_ver = SortKeyItem(ver_text, version_sort_key(ver_text))
            item_ver.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 2, item_ver)

            # 3. Size
            item_sz = SortKeyItem(pair["size"], size_sort_key(pair["size"]))
            item_sz.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 3, item_sz)

            # 4. Action Widget (the item under it sorts the column: installed models first)
            self.table.setItem(row, 4, SortKeyItem("", (0 if is_installed else 1, pair["title"].casefold())))
            action_widget = self._create_action_widget(pair, installed_pkg)
            self.table.setCellWidget(row, 4, action_widget)

        resort(self.table)  # keep the order the user clicked after a refill
        # A rebuilt table must keep showing a download that is still running (the buttons are new).
        key = self._manager.key()
        if key is not None:
            self._enter_downloading_state(key)
            if self._manager.is_installing():
                self._lock_cancel_button(key)

    def _create_action_widget(self, pair: dict, installed_pkg: any) -> QWidget:
        """Create action widget matching VoiceManagerDialog: [✓ Installed ✕] or [Download]."""
        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(6)
        layout.setAlignment(Qt.AlignCenter)

        from_c = pair["from_code"]
        to_c = pair["to_code"]
        title = pair["title"]

        if installed_pkg is not None:
            lbl = QLabel("✓ Installed")
            set_prop(lbl, role="ok")
            lbl.setAlignment(Qt.AlignVCenter)
            layout.addWidget(lbl)

            btn_del = QPushButton("✕")
            btn_del.setFixedSize(20, 20)
            btn_del.setCursor(Qt.PointingHandCursor)
            btn_del.setToolTip(f"Uninstall {title} (delete local model package)")
            set_prop(btn_del, variant="icon-danger")
            btn_del.clicked.connect(lambda _, p=installed_pkg, t=title: self._uninstall_model(p, t))
            layout.addWidget(btn_del)
            self._uninstall_buttons.append(btn_del)
        else:
            btn = QPushButton("Download")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(23)
            btn.setMaximumWidth(84)
            set_prop(btn, variant="compact")
            btn.clicked.connect(lambda _, fc=from_c, tc=to_c, t=title: self._download_model(fc, tc, t))
            layout.addWidget(btn)
            self._download_buttons[(from_c, to_c)] = btn

        return container

    def _open_models_folder(self) -> None:
        """Open the Argos packages storage directory in the OS file explorer."""
        folder = get_argos_packages_dir()
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _uninstall_model(self, package: any, title: str) -> None:
        """Prompt user confirmation and uninstall an Argos translation package."""
        reply = QMessageBox.question(
            self,
            "Uninstall Translation Model",
            f"Are you sure you want to uninstall the {title} model?\n\n"
            "You will need an internet connection to reinstall it.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        try:
            import argostranslate.package as pkg

            reset_translation_cache()
            pkg.uninstall(package)
            reset_translation_cache()
            self.models_updated.emit()
            self._refresh_models_table()
        except Exception as e:
            QMessageBox.critical(
                self,
                "Uninstall Error",
                f"Could not uninstall translation package:\n{e}",
            )

    def _download_model(self, from_code: str, to_code: str, title: str) -> None:
        """Download and install a translation model in the background (it continues if the window closes)."""
        if self._manager.is_active():
            QMessageBox.warning(self, "Busy", "A model download is already in progress.")
            return
        self._manager.start(from_code, to_code, title)
        self._show_running_download()

    def _show_running_download(self) -> None:
        """Show the manager's running download: progress banner, Cancel on its row, other rows locked."""
        key = self._manager.key()
        if key is None:
            return
        title = self._manager.title()
        self.progress_container.setVisible(True)
        self.btn_open_folder.setEnabled(False)
        self._enter_downloading_state(key)
        if self._manager.is_installing():
            self._on_download_installing()
            return
        last = self._manager.last_progress()
        if last is None:
            self.progress_bar.setRange(0, 0)
            self.lbl_progress_status.setText(f"Starting download for {title}...")
        else:
            self._on_download_progress(*last)

    def _on_download_progress(self, pct: int, downloaded: str, total: str) -> None:
        if self._manager.is_installing():
            return
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(pct)
        self.lbl_progress_status.setText(f"Downloading {self._manager.title()}: {downloaded} of {total} ({pct}%)")

    def _on_download_status(self, msg: str) -> None:
        if not msg.startswith(("Downloading", "Installing")):
            self.lbl_progress_status.setText(msg)

    def _on_download_installing(self) -> None:
        """Unpacking cannot be interrupted: animated bar, explanation, Cancel disabled."""
        self.progress_bar.setRange(0, 0)
        self.lbl_progress_status.setText(f"Installing {self._manager.title()}… this can take a few seconds.")
        key = self._manager.key()
        if key is not None:
            self._lock_cancel_button(key)

    def _on_download_finished(self, from_code: str, to_code: str, success: bool, error: str) -> None:
        self._cleanup_download()
        self._refresh_models_table()
        if success:
            self.models_updated.emit()
        elif error != CANCELLED and self.isVisible():
            QMessageBox.warning(
                self,
                "Download Failed",
                f"Could not download and install the {from_code.upper()} → {to_code.upper()} model:\n{error}\n\n"
                "Please verify your internet connection.",
            )

    def _enter_downloading_state(self, key: tuple[str, str]) -> None:
        """Turn the active row's Download button into Cancel and lock every other action."""
        for other_key, other in self._download_buttons.items():
            if other_key != key:
                other.setEnabled(False)
        for btn in self._uninstall_buttons:
            btn.setEnabled(False)
        active = self._download_buttons.get(key)
        if active is None:
            return
        try:
            active.clicked.disconnect()
        except Exception:
            pass
        active.setText("Cancel")
        active.setToolTip("Cancel this download")
        set_prop(active, variant="danger")
        active.setEnabled(True)
        active.clicked.connect(self._cancel_download)

    _INSTALLING_BUTTON_WIDTH = 112

    def _lock_cancel_button(self, key: tuple[str, str]) -> None:
        """The install step cannot be interrupted safely, so Cancel is disabled while it runs."""
        btn = self._download_buttons.get(key)
        if btn is not None:
            btn.setText("Installing…")
            # "Download" fits the 84 px the button normally gets; this longer label needs more room
            # (the Action column is 130 px wide, minus the cell margins).
            btn.setMaximumWidth(self._INSTALLING_BUTTON_WIDTH)
            set_prop(btn, installing="true")  # drops the vertical padding so the descender of "g" is not cut
            btn.setToolTip("The installation cannot be interrupted; it finishes in a few seconds.")
            btn.setEnabled(False)

    def _cancel_download(self) -> None:
        """Cancel the running download; the manager's ``finished`` signal restores the window."""
        if not self._manager.is_active() or self._manager.is_installing():
            return
        self.lbl_progress_status.setText("Cancelling download...")
        for btn in self._download_buttons.values():
            btn.setEnabled(False)
        self._manager.cancel()

    def _cleanup_download(self) -> None:
        """Reset UI elements after download completion or failure."""
        self.progress_container.setVisible(False)
        self.progress_bar.setRange(0, 0)
        self.btn_open_folder.setEnabled(True)
        self.table.setEnabled(True)

    def _detach_from_manager(self) -> None:
        """Stop following the manager; the download itself keeps running."""
        for signal, slot in (
            (self._manager.progress, self._on_download_progress),
            (self._manager.status, self._on_download_status),
            (self._manager.installing, self._on_download_installing),
            (self._manager.finished, self._on_download_finished),
        ):
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):
                pass

    def closeEvent(self, event: QCloseEvent) -> None:
        """Closing the window leaves a running download to finish in the background."""
        self._detach_from_manager()
        event.accept()

    def done(self, r: int) -> None:
        self._detach_from_manager()
        super().done(r)
