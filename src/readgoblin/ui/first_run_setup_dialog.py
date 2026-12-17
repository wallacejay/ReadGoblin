"""
First-Run Setup Wizard Dialog for ReadGoblin.

Provides a clean, friendly onboarding dialog in English that offers to download
the recommended starter bundle (the English voice, plus the voice and offline Argos translation
models of the optional secondary language) when no local neural voices are detected. Every row
comes from the language registry, so all languages follow the same path.
"""

from __future__ import annotations

import logging
import re

from PySide6.QtCore import Qt, QThread
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from readgoblin.app.language_prefs import get_secondary_language, set_secondary_language
from readgoblin.app.settings import app_settings
from readgoblin.speech.voice_catalog import get_full_catalog
from readgoblin.speech.voice_licenses import license_tooltip
from readgoblin.speech.voices import get_voices_dir
from readgoblin.text.languages import LANGUAGES, get_translation_pair, secondary_language_choices
from readgoblin.ui.styling import set_prop
from readgoblin.ui.voice_manager_dialog import VoiceDownloadWorker
from readgoblin.ui.workers import DownloadTranslateModelWorker

logger = logging.getLogger(__name__)

from readgoblin.ui.worker_manager import get_worker_manager

# Module-level alias backed by centralized WorkerLifecycleManager
_RETIRED_ONBOARDING_WORKERS: list[QThread] = get_worker_manager()._retired


def _safe_cleanup_retired_worker(worker: QThread | None) -> None:
    """Safely unregister and wait for retired onboarding worker via WorkerLifecycleManager."""
    if worker is None:
        return
    get_worker_manager().retire_worker(worker, timeout_ms=2000)


class FirstRunSetupDialog(QDialog):
    """
    Onboarding modal dialog prompting the user to download the recommended starter bundle.

    Features:
    - Grouped sections: Neural Voices and Translation Models.
    - Checkboxes with blocked/gray styling and checkmark when already installed.
    - Action status: Red '✕ Not Installed' when missing, 0-100% QProgressBar during download, and green '✓ Installed'.
    - Asynchronous downloads with clean worker cancellation on close/cancel.
    - Suppressible via 'Do not show this setup wizard on startup again'.
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("ReadGoblin — Recommended Initial Setup")
        self.setMinimumWidth(580)
        self.setModal(True)

        self._active_worker: QThread | None = None
        self._download_queue: list[dict] = []
        self._is_downloading = False
        self._total_queue_items = 0
        self._completed_queue_items = 0
        self._failed_items: list[tuple[str, str]] = []
        self._secondary_changed = False
        # Every checklist row comes from the language registry: English (always shown) and one group
        # per secondary language (shown only while that language is selected).
        self._language_rows: dict[str, list[QWidget]] = {}
        self._language_items: dict[str, list[dict]] = {}

        self._init_ui()

    def _is_dark_theme(self) -> bool:
        """Check whether dark mode is currently active."""
        parent = self.parent()
        if parent is not None and hasattr(parent, "is_dark_theme"):
            return bool(parent.is_dark_theme)
        settings = app_settings()
        val = settings.value("preferences/is_dark_theme", True)
        if isinstance(val, str):
            return val.lower() in ("true", "1")
        return bool(val)

    def _create_item_row(
        self,
        checkbox: QCheckBox,
        lbl_not_installed: QLabel,
        lbl_installed: QLabel,
        pbar: QProgressBar,
    ) -> QWidget:
        """Create a single checklist row with left-aligned checkbox and right-aligned Action widget."""
        row_widget = QWidget()
        row_layout = QHBoxLayout(row_widget)
        row_layout.setContentsMargins(4, 2, 4, 2)
        row_layout.setSpacing(10)

        set_prop(checkbox, role="body")
        row_layout.addWidget(checkbox)
        row_layout.addStretch()

        # Action container (fixed width to keep alignment uniform)
        action_container = QWidget()
        action_container.setFixedWidth(115)
        action_layout = QHBoxLayout(action_container)
        action_layout.setContentsMargins(0, 0, 0, 0)
        action_layout.setAlignment(Qt.AlignCenter)

        lbl_not_installed.setText("✕ Not Installed")
        set_prop(lbl_not_installed, role="error")
        lbl_not_installed.setAlignment(Qt.AlignCenter)

        lbl_installed.setText("✓ Installed")
        set_prop(lbl_installed, role="ok")
        lbl_installed.setAlignment(Qt.AlignCenter)
        lbl_installed.hide()

        pbar.setRange(0, 100)
        pbar.setValue(0)
        pbar.setTextVisible(True)
        pbar.setFixedHeight(16)
        pbar.setFixedWidth(110)
        pbar.hide()

        action_layout.addWidget(lbl_not_installed)
        action_layout.addWidget(lbl_installed)
        action_layout.addWidget(pbar)
        row_layout.addWidget(action_container)

        return row_widget

    def _make_item(self, text: str) -> dict:
        """Build one checklist row (checkbox, status labels, progress bar) and return its widgets."""
        chk = QCheckBox(text)
        chk.setChecked(True)
        lbl_not = QLabel("✕ Not Installed")
        lbl_inst = QLabel("✓ Installed")
        pbar = QProgressBar()
        row = self._create_item_row(chk, lbl_not, lbl_inst, pbar)
        return {"chk": chk, "lbl_not": lbl_not, "lbl_inst": lbl_inst, "pbar": pbar, "row": row}

    def _register_item(self, layout: QVBoxLayout, code: str, item: dict, chk_attr: str, base: str) -> None:
        """Remember a registry-built row for language ``code``, expose its widgets and add it to ``layout``.

        The checkbox becomes ``self.<chk_attr>``; its status labels and progress bar become
        ``self.lbl_<base>_installed``, ``self.lbl_<base>_not_installed`` and ``self.pbar_<base>``.
        """
        setattr(self, chk_attr, item["chk"])
        setattr(self, f"lbl_{base}_installed", item["lbl_inst"])
        setattr(self, f"lbl_{base}_not_installed", item["lbl_not"])
        setattr(self, f"pbar_{base}", item["pbar"])
        item["chk"].setObjectName(chk_attr)
        self._language_items.setdefault(code, []).append(item)
        self._language_rows.setdefault(code, []).append(item["row"])
        layout.addWidget(item["row"])

    def _add_voice_rows(self, layout: QVBoxLayout) -> None:
        """Add the starter-voice row of English and of every registered secondary language."""
        by_id = {v.id: v for v in get_full_catalog()}
        for lang in [LANGUAGES["en"], *secondary_language_choices("en")]:
            voice = by_id.get(lang.starter_voice_id)
            if voice is None:
                continue  # no catalog voice to offer for this language
            tag = lang.code.upper()
            item = self._make_item(f"Voice {tag}: {lang.starter_voice_label} — Piper (~{voice.size_mb:.0f} MB)")
            item["chk"].setToolTip(license_tooltip(voice))
            item.update(kind="voice", voice_id=voice.id, name=f"Voice {tag} ({lang.starter_voice_label})")
            self._register_item(layout, lang.code, item, f"chk_{lang.code}_voice", lang.code)

    def _add_translation_rows(self, layout: QVBoxLayout) -> None:
        """Add the translation-pair rows (both directions with English) of every secondary language."""
        for lang in secondary_language_choices("en"):
            for from_code, to_code in (("en", lang.code), (lang.code, "en")):
                pair = get_translation_pair(from_code, to_code)
                if pair is None:
                    continue
                size = f" ({pair.size})" if pair.size[:1] in "~0123456789" else ""
                label = f"{from_code.upper()} → {to_code.upper()}: {LANGUAGES[from_code].name} to {LANGUAGES[to_code].name}{size}"
                item = self._make_item(label)
                item.update(
                    kind="translation",
                    from_code=from_code,
                    to_code=to_code,
                    name=f"Translation model ({from_code.upper()} → {to_code.upper()})",
                )
                base = f"trans_{from_code}_{to_code}"
                self._register_item(layout, lang.code, item, f"chk_{base}", base)

    def _set_item_state(self, item: dict, installed: bool) -> None:
        """Show a registry-built row as installed (locked) or as pending (ready to download)."""
        chk = item["chk"]
        chk.setChecked(True)
        chk.setEnabled(not installed)
        if installed:
            chk.setToolTip(
                "This neural voice is already installed on your system."
                if item["kind"] == "voice"
                else "This offline translation package is already installed on your system."
            )
        item["lbl_inst"].setVisible(installed)
        item["lbl_not"].setVisible(not installed)
        item["pbar"].hide()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(24, 22, 24, 18)

        # 1. Header Banner
        header_layout = QHBoxLayout()
        header_layout.setSpacing(16)

        lbl_icon = QLabel("📖🎙️")
        set_prop(lbl_icon, role="bigicon")
        header_layout.addWidget(lbl_icon)

        title_vbox = QVBoxLayout()
        title_vbox.setSpacing(4)
        lbl_title = QLabel("Welcome to ReadGoblin!")
        set_prop(lbl_title, role="heading")
        lbl_sub = QLabel(
            "To enjoy high-quality neural speech narration and 100% private offline "
            "translation, we recommend downloading the official starter bundle:"
        )
        set_prop(lbl_sub, role="hint")
        lbl_sub.setWordWrap(True)
        title_vbox.addWidget(lbl_title)
        title_vbox.addWidget(lbl_sub)
        header_layout.addLayout(title_vbox)
        layout.addLayout(header_layout)

        # Divider
        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setFrameShadow(QFrame.Shadow.Sunken)
        layout.addWidget(divider)

        # Helper for section headers
        def _add_section_header(title_text: str) -> None:
            lbl = QLabel(title_text)
            set_prop(lbl, role="section")
            layout.addWidget(lbl)

        # Piper warning banner if piper executable is not installed
        from readgoblin.speech.piper_engine import piper_available

        self.lbl_piper_warning = QLabel(
            "Piper engine not found. Neural voices can be downloaded, but they will only play once "
            "Piper is installed (piper_bin/). See README → Getting Started."
        )
        self.lbl_piper_warning.setObjectName("lbl_piper_warning")
        self.lbl_piper_warning.setWordWrap(True)
        set_prop(self.lbl_piper_warning, role="notice")
        self.lbl_piper_warning.setVisible(not piper_available())
        layout.addWidget(self.lbl_piper_warning)

        # Optional secondary language (English is always included)
        secondary_row = QHBoxLayout()
        secondary_row.setSpacing(10)
        lbl_secondary = QLabel("Secondary language (optional):")
        set_prop(lbl_secondary, role="body")
        secondary_row.addWidget(lbl_secondary)
        self.cmb_secondary = QComboBox()
        self.cmb_secondary.setObjectName("cmb_secondary")
        self.cmb_secondary.addItem("None — English only", None)
        for lang in secondary_language_choices("en"):
            self.cmb_secondary.addItem(lang.name, lang.code)
        saved = get_secondary_language()
        idx = self.cmb_secondary.findData(saved)
        self.cmb_secondary.setCurrentIndex(max(idx, 0))
        self.cmb_secondary.currentIndexChanged.connect(self._on_secondary_changed)
        secondary_row.addWidget(self.cmb_secondary)
        secondary_row.addStretch()
        layout.addLayout(secondary_row)

        # 2. Section 1: Neural Voices (English first, then the selected secondary language)
        _add_section_header("NEURAL VOICES")
        self._add_voice_rows(layout)

        # 3. Section 2: Translation Models (every pair involves the secondary language)
        self._lbl_translation_header = QLabel("TRANSLATION MODELS")
        set_prop(self._lbl_translation_header, role="section")
        layout.addWidget(self._lbl_translation_header)
        self._add_translation_rows(layout)

        # Status Label
        self.lbl_status = QLabel("Ready to download recommended components.")
        set_prop(self.lbl_status, role="small")
        layout.addWidget(self.lbl_status)

        # 4. Do not show again checkbox
        self.chk_dont_show = QCheckBox("Do not show this setup wizard on startup again")
        set_prop(self.chk_dont_show, role="small")
        layout.addWidget(self.chk_dont_show)

        # 5. Action Buttons
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)
        btn_layout.addStretch()

        self.btn_skip = QPushButton("Setup Later")
        self.btn_skip.setFixedHeight(34)
        set_prop(self.btn_skip, variant="secondary")
        self.btn_skip.clicked.connect(self._on_skip_clicked)

        self.btn_install = QPushButton("Download and Install (Recommended)")
        self.btn_install.setFixedHeight(34)
        self.btn_install.clicked.connect(self._start_download_queue)

        btn_layout.addWidget(self.btn_skip)
        btn_layout.addWidget(self.btn_install)
        layout.addLayout(btn_layout)

        self._apply_secondary_visibility()
        self._check_installed_components()

    def _secondary_code(self) -> str | None:
        """Code of the selected secondary language, or None when English only."""
        return self.cmb_secondary.currentData()

    def _items_for_selection(self) -> list[dict]:
        """Rows that belong to the current choice: English plus the selected secondary language."""
        code = self._secondary_code()
        codes = ["en", code] if code else ["en"]
        return [item for lang_code in codes for item in self._language_items.get(lang_code, [])]

    def _apply_secondary_visibility(self) -> None:
        """Show the English rows and only the rows of the selected secondary language."""
        code = self._secondary_code()
        for lang_code, rows in self._language_rows.items():
            for widget in rows:
                widget.setVisible(lang_code == "en" or lang_code == code)
        # The translation header is shared by every secondary language.
        self._lbl_translation_header.setVisible(code is not None)

    def _on_secondary_changed(self, _index: int = 0) -> None:
        """React to a new secondary language: remember the choice and refresh the checklist."""
        self._secondary_changed = True
        self._apply_secondary_visibility()
        self._check_installed_components()

    def _persist_secondary_language(self) -> None:
        """Save the secondary language, but only if the user actually changed it."""
        if self._secondary_changed:
            set_secondary_language(self.cmb_secondary.currentData())

    def _is_voice_installed(self, voice_id: str) -> bool:
        """Check if a specific voice model is already present on disk."""
        from readgoblin.speech import voice_catalog

        return voice_catalog.is_voice_installed(voice_id)

    def _is_translation_installed(self, from_code: str, to_code: str) -> bool:
        """Check if an offline translation pair is already installed in Argos."""
        try:
            from readgoblin.translation.argos_translator import is_translation_pair_installed

            return is_translation_pair_installed(from_code, to_code)
        except Exception:
            return False

    def _check_installed_components(self) -> None:
        """Detect already installed voices or translation packages and block/disable their checkboxes."""
        from readgoblin.speech.piper_engine import piper_available

        if hasattr(self, "lbl_piper_warning"):
            self.lbl_piper_warning.setVisible(not piper_available())
        for items in self._language_items.values():
            for item in items:
                if item["kind"] == "voice":
                    self._set_item_state(item, self._is_voice_installed(item["voice_id"]))
                else:
                    self._set_item_state(item, self._is_translation_installed(item["from_code"], item["to_code"]))

        relevant = [item["chk"] for item in self._items_for_selection()]
        has_any_available = any(chk.isEnabled() for chk in relevant)
        if not has_any_available:
            self.lbl_status.setText("All recommended starter components are already installed.")
            self.btn_install.setEnabled(False)
        else:
            self.lbl_status.setText("Ready to download recommended components.")
            self.btn_install.setEnabled(True)

    def _persist_skip_setting(self) -> None:
        """Save the skip wizard preference to QSettings if checked."""
        if self.chk_dont_show.isChecked():
            settings = app_settings()
            settings.setValue("setup/skip_first_run_wizard", True)

    def _on_skip_clicked(self) -> None:
        """Handle skip/cancel button."""
        if self._is_downloading:
            self._cancel_current_download()
        self._persist_skip_setting()
        self._persist_secondary_language()
        self.reject()

    def _cancel_current_download(self) -> None:
        """Cancel active worker cleanly."""
        self._is_downloading = False
        self._download_queue.clear()
        if self._active_worker is not None:
            if hasattr(self._active_worker, "cancel"):
                try:
                    self._active_worker.cancel()
                except Exception:
                    pass
            try:
                if self._active_worker.isRunning():
                    self._active_worker.wait(2000)
            except Exception:
                pass
            _safe_cleanup_retired_worker(self._active_worker)
            self._active_worker = None

        self.cmb_secondary.setEnabled(True)

        # Hide any active progress bars
        for items in self._language_items.values():
            for item in items:
                item["pbar"].hide()

    def closeEvent(self, event) -> None:
        """Ensure clean background thread disconnection on window close."""
        self._persist_skip_setting()
        self._persist_secondary_language()
        if self._is_downloading or (self._active_worker is not None and self._active_worker.isRunning()):
            self._cancel_current_download()
        super().closeEvent(event)

    def _start_download_queue(self) -> None:
        """Build the task queue and start sequential execution."""
        catalog = get_full_catalog()
        voices_by_id = {v.id: v for v in catalog}

        self._download_queue = []

        for item in self._items_for_selection():
            chk = item["chk"]
            if not (chk.isEnabled() and chk.isChecked()):
                continue
            entry = {
                "type": item["kind"],
                "name": item["name"],
                "pbar": item["pbar"],
                "lbl_installed": item["lbl_inst"],
                "lbl_not_installed": item["lbl_not"],
                "chk": chk,
            }
            if item["kind"] == "voice":
                voice = voices_by_id.get(item["voice_id"])
                if voice is None:
                    continue
                entry["voice"] = voice
            else:
                entry["from_code"] = item["from_code"]
                entry["to_code"] = item["to_code"]
            self._download_queue.append(entry)

        if not self._download_queue:
            QMessageBox.information(
                self,
                "No Items Selected",
                "Please select at least one component to download, or click 'Setup Later'.",
            )
            return

        self._persist_secondary_language()
        self._is_downloading = True
        self._total_queue_items = len(self._download_queue)
        self._completed_queue_items = 0
        self._downloaded_voices_count = 0
        self._failed_items = []

        # UI updates during active download
        for items in self._language_items.values():
            for item in items:
                item["chk"].setEnabled(False)
        self.btn_install.setEnabled(False)
        self.cmb_secondary.setEnabled(False)
        self.btn_skip.setText("✕ Cancel Download")

        self._process_next_in_queue()

    def _process_next_in_queue(self) -> None:
        """Dispatch next item in queue or finish setup."""
        if not self._download_queue or not self._is_downloading:
            self._on_all_finished()
            return

        item = self._download_queue.pop(0)
        item_name = item["name"]
        pbar: QProgressBar = item["pbar"]
        lbl_installed: QLabel = item["lbl_installed"]
        lbl_not_installed: QLabel = item.get("lbl_not_installed")
        chk: QCheckBox = item["chk"]

        if lbl_not_installed is not None:
            lbl_not_installed.hide()
        lbl_installed.hide()
        pbar.setRange(0, 100)
        pbar.setValue(0)
        pbar.show()
        self._set_cancel_enabled(True)

        self.lbl_status.setText(f"Downloading [{self._completed_queue_items + 1}/{self._total_queue_items}]: {item_name}...")

        if item["type"] == "voice":
            target_dir = get_voices_dir()
            worker = VoiceDownloadWorker(item["voice"], target_dir, parent=None)
            self._active_worker = worker

            def _on_progress(pct, downloaded, total):
                if self._is_downloading:
                    pbar.setValue(pct)
                    self.lbl_status.setText(f"Downloading {item_name}: {downloaded} of {total} ({pct}%)")

            def _on_voice_done(voice_id, success, err):
                try:
                    if worker.isRunning():
                        worker.wait(2000)
                except Exception:
                    pass
                _safe_cleanup_retired_worker(worker)
                self._active_worker = None
                if not self._is_downloading:
                    return
                if success:
                    self._downloaded_voices_count = getattr(self, "_downloaded_voices_count", 0) + 1
                    pbar.hide()
                    if lbl_not_installed is not None:
                        lbl_not_installed.hide()
                    lbl_installed.show()
                    chk.setChecked(True)
                    chk.setEnabled(False)
                    self._completed_queue_items += 1
                    self._process_next_in_queue()
                else:
                    self._on_item_failed(item_name, err, pbar, lbl_not_installed)

            worker.progress.connect(_on_progress)
            worker.download_completed.connect(_on_voice_done)
            worker.start()

        elif item["type"] == "translation":
            worker = DownloadTranslateModelWorker(item["from_code"], item["to_code"], parent=None)
            self._active_worker = worker

            def _on_trans_progress(pct, downloaded, total):
                if self._is_downloading:
                    pbar.setValue(pct)
                    self.lbl_status.setText(f"Downloading {item_name}: {downloaded} of {total} ({pct}%)")

            def _on_trans_status(msg):
                if not self._is_downloading:
                    return
                if msg.startswith("Installing"):
                    # Unpacking cannot be interrupted: animated bar, explanation, Cancel disabled.
                    pbar.setRange(0, 0)
                    self.lbl_status.setText(f"Installing {item_name}… this can take a few seconds.")
                    self._set_cancel_enabled(False)
                    return
                self.lbl_status.setText(f"{item_name}: {msg}")
                m = re.search(r"(\d+)%", msg)
                if m:
                    pbar.setValue(int(m.group(1)))

            def _on_trans_success():
                try:
                    if worker.isRunning():
                        worker.wait(2000)
                except Exception:
                    pass
                _safe_cleanup_retired_worker(worker)
                self._active_worker = None
                if not self._is_downloading:
                    return
                pbar.hide()
                if lbl_not_installed is not None:
                    lbl_not_installed.hide()
                lbl_installed.show()
                chk.setChecked(True)
                chk.setEnabled(False)
                self._completed_queue_items += 1
                self._process_next_in_queue()

            def _on_trans_failed(err):
                try:
                    if worker.isRunning():
                        worker.wait(2000)
                except Exception:
                    pass
                _safe_cleanup_retired_worker(worker)
                self._active_worker = None
                if not self._is_downloading:
                    return
                self._on_item_failed(item_name, err, pbar, lbl_not_installed)

            worker.progress.connect(_on_trans_progress)
            worker.status.connect(_on_trans_status)
            worker.finished_success.connect(_on_trans_success)
            worker.failed.connect(_on_trans_failed)
            worker.start()

    def _set_cancel_enabled(self, enabled: bool) -> None:
        """Cancel is unavailable while a translation model is being installed (it cannot be cut)."""
        self.btn_skip.setEnabled(enabled)
        self.btn_skip.setToolTip(
            "" if enabled else "The installation cannot be interrupted; it finishes in a few seconds."
        )

    def _on_item_failed(
        self,
        item_name: str,
        error_msg: str,
        pbar: QProgressBar | None = None,
        lbl_not_installed: QLabel | None = None,
    ) -> None:
        """Handle individual item failure gracefully and continue queue."""
        if not hasattr(self, "_failed_items"):
            self._failed_items = []
        self._failed_items.append((item_name, error_msg))

        if pbar is not None:
            pbar.hide()
        if lbl_not_installed is not None:
            lbl_not_installed.show()

        self._process_next_in_queue()

    def _on_all_finished(self) -> None:
        """Handle completion of the entire download queue."""
        self._set_cancel_enabled(True)
        self._is_downloading = False
        if self._active_worker is not None:
            try:
                if self._active_worker.isRunning():
                    self._active_worker.wait(2000)
            except Exception:
                pass
            self._active_worker = None

        failed = getattr(self, "_failed_items", [])
        if failed:
            failed_summary = "\n".join(f"• {name}: {err}" for name, err in failed)
            self.lbl_status.setText(f"Setup completed with {len(failed)} error(s).")
            self._check_installed_components()
            self.btn_install.setEnabled(True)
            self.cmb_secondary.setEnabled(True)
            self.btn_skip.setText("Setup Later")
            QMessageBox.warning(
                self,
                "Downloads Incomplete",
                f"The following component(s) could not be downloaded:\n\n"
                f"{failed_summary}\n\n"
                "You can click 'Download and Install' to retry, or 'Setup Later' to continue.",
            )
            return

        from readgoblin.speech.piper_engine import piper_available

        if not piper_available() and getattr(self, "_downloaded_voices_count", 0) > 0:
            self.lbl_status.setText("Components downloaded, but Piper engine is missing.")
            self._persist_skip_setting()
            QMessageBox.information(
                self,
                "Setup Incomplete — Piper Missing",
                "The voice models were downloaded successfully, but the Piper engine "
                "binaries were not found in 'piper_bin/'.\n\n"
                "To enable speech playback with these voices, please download and extract "
                "Piper into 'piper_bin/'. See README → Getting Started for instructions.",
            )
        else:
            self.lbl_status.setText("All selected components installed successfully!")
            self._persist_skip_setting()
            QMessageBox.information(
                self,
                "Setup Complete",
                "The recommended bundle has been installed successfully!\n"
                "You can now enjoy 100% offline neural speech and document translation.",
            )
        self.accept()
