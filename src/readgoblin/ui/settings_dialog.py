"""Settings dialog: General, Reading Rules, Storage and Keyboard Shortcuts tabs (File > Settings, Ctrl+,).

Purpose:
    Gathers preferences that were spread over several menus. Changes apply when the dialog is accepted;
    Cancel leaves everything as it was. The Storage tab reports disk usage, opens the existing managers
    and offers Restore Factory Defaults, which asks what to restore before deleting anything.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from readgoblin.ui.reading_rules_dialog import ReadingRulesPage


def folder_size(path: Path | None) -> int:
    """Total size in bytes of the files under ``path`` (0 when it is missing or unreadable)."""
    if path is None:
        return 0
    total = 0
    try:
        for root, _dirs, files in os.walk(path):
            for name in files:
                try:
                    total += (Path(root) / name).stat().st_size
                except OSError:
                    continue
    except OSError:
        return 0
    return total


def human_size(size: int) -> str:
    """'0 B', '512 KB', '61.2 MB', '1.4 GB'."""
    if size < 1024:
        return f"{size} B"
    for unit in ("KB", "MB", "GB"):
        size /= 1024
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "KB" else f"{size:.1f} {unit}"
    return f"{size:.1f} GB"


def translation_models_dir() -> Path | None:
    """Folder of the installed Argos translation packages, or None when it cannot be determined."""
    try:
        from readgoblin.translation.argos_translator import get_argos_packages_dir

        return get_argos_packages_dir()
    except Exception:
        return None


class SettingsDialog(QDialog):
    """Tabbed settings window bound to a main window (theme, alerts, reading rules, storage)."""

    def __init__(self, window: QWidget, parent: QWidget | None = None) -> None:
        super().__init__(parent or window)
        self.window = window
        self.setWindowTitle("Settings")
        self.setMinimumWidth(560)
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)

        self.tabs.addTab(self._build_general(), "General")
        self.reading_page = ReadingRulesPage()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(self.reading_page)
        self.tabs.addTab(scroll, "Reading Rules")
        self.tabs.addTab(self._build_storage(), "Storage")
        self.tabs.addTab(self._build_shortcuts(), "Keyboard Shortcuts")

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    # --- General ---------------------------------------------------------------------------------------
    def _build_general(self) -> QWidget:
        from readgoblin.app.missing_voice import is_alert_suppressed

        page = QWidget()
        form = QFormLayout(page)
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Dark", True)
        self.theme_combo.addItem("Light", False)
        self.theme_combo.setCurrentIndex(0 if bool(getattr(self.window, "is_dark_theme", True)) else 1)
        form.addRow("Theme:", self.theme_combo)

        self.chk_missing_voice = QCheckBox("Alert when a document's language has no voice")
        self.chk_missing_voice.setChecked(not is_alert_suppressed())
        form.addRow(self.chk_missing_voice)

        action = getattr(self.window, "action_show_plain_text", None)
        self.chk_plain_text = QCheckBox("Show the Plain Text tab (the text as it is read)")
        self.chk_plain_text.setChecked(bool(action is not None and action.isChecked()))
        form.addRow(self.chk_plain_text)

        preview = getattr(self.window, "preview", None)
        self.spin_font_size = QSpinBox()
        self.spin_font_size.setRange(8, 28)  # the bounds of DocumentPreview.set_font_size
        self.spin_font_size.setSuffix(" pt")
        self.spin_font_size.setMaximumWidth(120)
        self.spin_font_size.setValue(preview.get_font_size() if preview is not None else 12)
        self.spin_font_size.setToolTip("Also Ctrl++ and Ctrl+- while reading.")
        form.addRow("Reading text size:", self.spin_font_size)
        return page

    # --- Keyboard shortcuts (read-only for now) -------------------------------------------------------------
    def _build_shortcuts(self) -> QWidget:
        from PySide6.QtCore import Qt

        from readgoblin.ui.shortcuts import shortcuts_table_html

        page = QWidget()
        layout = QVBoxLayout(page)
        table = QLabel(shortcuts_table_html())
        table.setTextFormat(Qt.TextFormat.RichText)
        table.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(table)
        layout.addStretch(1)
        return page

    # --- Storage ---------------------------------------------------------------------------------------
    def _build_storage(self) -> QWidget:
        from readgoblin.app.paths import voices_dir

        page = QWidget()
        layout = QVBoxLayout(page)
        box = QGroupBox("Disk usage")
        form = QFormLayout(box)
        self.lbl_voices = QLabel(human_size(folder_size(voices_dir())))
        form.addRow("Voices:", self._row(self.lbl_voices, "Manage Voices…", self._open_voice_manager))
        self.lbl_models = QLabel(human_size(folder_size(translation_models_dir())))
        form.addRow(
            "Translation models:", self._row(self.lbl_models, "Manage Models…", self._open_translation_manager)
        )
        layout.addWidget(box)

        from readgoblin.app.processing_cache import DEFAULT_LIMIT_MB, MAX_LIMIT_MB, cache_limit_bytes, shared_cache

        cache_box = QGroupBox("Translation cache")
        cache_form = QFormLayout(cache_box)
        note = QLabel(
            "Translated text is kept on this computer so translating a document again, or resuming an "
            "interrupted translation, is fast. It holds text of the documents you translated."
        )
        note.setWordWrap(True)
        cache_form.addRow(note)
        self.spin_cache = QSpinBox()
        self.spin_cache.setRange(0, MAX_LIMIT_MB)
        self.spin_cache.setSingleStep(10)
        self.spin_cache.setSuffix(" MB")
        self.spin_cache.setMaximumWidth(160)
        self.spin_cache.setSpecialValueText("Off")
        self.spin_cache.setValue(cache_limit_bytes() // (1024 * 1024))
        self.spin_cache.setToolTip(f"0 turns the cache off. Default: {DEFAULT_LIMIT_MB} MB.")
        cache_form.addRow("Maximum size:", self.spin_cache)
        self.lbl_cache = QLabel(human_size(shared_cache().usage_bytes()))
        cache_form.addRow("In use:", self._row(self.lbl_cache, "Clear Cache", self._clear_cache))
        layout.addWidget(cache_box)

        reset_box = QGroupBox("Factory defaults")
        reset_layout = QVBoxLayout(reset_box)
        reset_note = QLabel(
            "Restore settings and delete stored data such as the recent files list, the cache, downloaded "
            "voices or translation models. You choose what to restore before anything is deleted."
        )
        reset_note.setWordWrap(True)
        reset_layout.addWidget(reset_note)
        self.btn_factory_reset = QPushButton("Restore Factory Defaults…")
        self.btn_factory_reset.clicked.connect(self._restore_factory_defaults)
        reset_row = QHBoxLayout()
        reset_row.addStretch(1)
        reset_row.addWidget(self.btn_factory_reset)
        reset_layout.addLayout(reset_row)
        layout.addWidget(reset_box)
        layout.addStretch(1)
        return page

    def _busy_task(self) -> str | None:
        """Name of a running task that a reset would disturb, or None."""
        if getattr(self.window, "export_worker", None) is not None:
            return "audio export"
        translation_ctl = getattr(self.window, "translation_ctl", None)
        if translation_ctl is not None and (
            getattr(translation_ctl, "worker", None) is not None
            or getattr(translation_ctl, "dl_worker", None) is not None
        ):
            return "translation"
        from readgoblin.ui.translation_download import get_translation_download_manager

        if get_translation_download_manager().is_active():
            return "translation model download"
        return None

    def _restore_factory_defaults(self) -> None:
        from PySide6.QtWidgets import QMessageBox

        from readgoblin.app.factory_reset import factory_reset
        from readgoblin.ui.factory_reset_dialog import FactoryResetDialog

        busy = self._busy_task()
        if busy is not None:
            QMessageBox.information(
                self, "Restore Factory Defaults", f"Please wait until the {busy} finishes, then try again."
            )
            return
        dialog = FactoryResetDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        options = dialog.options()
        stop = getattr(self.window, "_stop_worker", None)
        if stop is not None and (options.voices or options.settings):
            stop(timeout_ms=1000)
        report = factory_reset(options)

        message = "Factory defaults restored."
        if report.freed_bytes:
            message += f" Freed {human_size(report.freed_bytes)}."
        if report.failed:
            message += (
                f"\n\n{len(report.failed)} item(s) could not be removed because they are in use. "
                "Restart ReadGoblin and try again to remove them."
            )
        if options.settings:
            message += "\n\nReadGoblin will close now. Open it again to start with default settings and the initial setup."
            QMessageBox.information(self, "Restore Factory Defaults", message)
            self.window._skip_save_preferences = True
            self.reject()
            self.window.close()
            return

        QMessageBox.information(self, "Restore Factory Defaults", message)
        self._refresh_after_reset(options)

    def _refresh_after_reset(self, options) -> None:
        """Bring the open windows in line with what was deleted (no restart needed)."""
        from readgoblin.app.paths import voices_dir
        from readgoblin.app.processing_cache import shared_cache

        menu_ctl = getattr(self.window, "menu_ctl", None)
        if options.recent_files and menu_ctl is not None:
            menu_ctl.rebuild_recent_menu()
        if options.voices:
            refresh = getattr(self.window, "_refresh_voices", None)
            if refresh is not None:
                refresh()
        if options.translation_models:
            translation_ctl = getattr(self.window, "translation_ctl", None)
            if translation_ctl is not None:
                translation_ctl.on_translation_models_updated()
        self.lbl_voices.setText(human_size(folder_size(voices_dir())))
        self.lbl_models.setText(human_size(folder_size(translation_models_dir())))
        self.lbl_cache.setText(human_size(shared_cache().usage_bytes()))

    def _clear_cache(self) -> None:
        from readgoblin.app.processing_cache import shared_cache

        shared_cache().clear()
        self.lbl_cache.setText(human_size(shared_cache().usage_bytes()))

    @staticmethod
    def _row(label: QLabel, button_text: str, on_click: Callable[[], None]) -> QWidget:
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(label, 1)
        button = QPushButton(button_text)
        button.clicked.connect(on_click)
        h.addWidget(button)
        return row

    def _open_voice_manager(self) -> None:
        menu_ctl = getattr(self.window, "menu_ctl", None)
        if menu_ctl is not None:
            menu_ctl.open_voice_manager()
        from readgoblin.app.paths import voices_dir

        self.lbl_voices.setText(human_size(folder_size(voices_dir())))

    def _open_translation_manager(self) -> None:
        opener = getattr(self.window, "_open_translation_manager", None)
        if opener is not None:
            opener()
        self.lbl_models.setText(human_size(folder_size(translation_models_dir())))

    # --- Apply -----------------------------------------------------------------------------------------
    def _accept(self) -> None:
        from readgoblin.app.missing_voice import set_alert_suppressed

        want_dark = bool(self.theme_combo.currentData())
        if want_dark != bool(getattr(self.window, "is_dark_theme", True)):
            self.window.toggle_theme()

        set_alert_suppressed(not self.chk_missing_voice.isChecked())
        alert_action = getattr(self.window, "action_missing_voice_alert", None)
        if alert_action is not None:
            alert_action.blockSignals(True)
            alert_action.setChecked(self.chk_missing_voice.isChecked())
            alert_action.blockSignals(False)

        plain_action = getattr(self.window, "action_show_plain_text", None)
        if plain_action is not None and plain_action.isChecked() != self.chk_plain_text.isChecked():
            plain_action.setChecked(self.chk_plain_text.isChecked())

        from readgoblin.app.processing_cache import SETTINGS_KEY, shared_cache
        from readgoblin.app.settings import app_settings

        preview = getattr(self.window, "preview", None)
        if preview is not None and preview.get_font_size() != self.spin_font_size.value():
            preview.set_font_size(self.spin_font_size.value())

        app_settings().setValue(SETTINGS_KEY, self.spin_cache.value())
        shared_cache().set_limit(self.spin_cache.value() * 1024 * 1024)

        self.reading_page.apply()
        playback_ctl = getattr(self.window, "playback_ctl", None)
        if playback_ctl is not None:
            playback_ctl.apply_reading_rules()
        self.accept()
