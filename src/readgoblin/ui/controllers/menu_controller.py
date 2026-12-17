"""
Menu and Dialog Controller for ReadGoblin.

Manages:
- Menu bar and popup main menu configuration.
- Recent documents history persistence and dynamic submenu rebuilding.
- Voice manager, keyboard shortcuts, and about dialog presentation.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QPoint, Qt
from PySide6.QtGui import QAction, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QMessageBox, QWidget

from readgoblin.app.settings import app_settings
from readgoblin import __version__
from readgoblin.ui.theme_tokens import get_tokens

if TYPE_CHECKING:
    from readgoblin.ui.main_window import MainWindow



def _svg_pixmap(path, size: int, ratio: float) -> QPixmap:
    """A sharp ``size`` x ``size`` pixmap of an SVG on a screen scaled by ``ratio`` (1.25, 1.5, 2...)."""
    from PySide6.QtSvg import QSvgRenderer

    ratio = max(1.0, float(ratio))
    real = max(1, round(size * ratio))
    pixmap = QPixmap(real, real)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(str(path)).render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


RECENT_NAME_MAX_CHARS = 45  # longer file names are shortened in the middle so the menu keeps its width


def elide_middle(text: str, limit: int = RECENT_NAME_MAX_CHARS) -> str:
    """Shorten ``text`` to ``limit`` characters with '…' in the middle, keeping the start and the extension."""
    if len(text) <= limit:
        return text
    tail = max(8, limit // 3)
    head = limit - tail - 1
    return f"{text[:head].rstrip()}…{text[-tail:].lstrip()}"

class RightAlignedMenu(QMenu):
    """
    QMenu popup that positions itself right-aligned to its anchor widget,
    ensuring menus opened near the right window boundary flow inward without clipping.
    """

    def __init__(self, parent: QWidget | None = None, anchor_widget: QWidget | None = None) -> None:
        super().__init__(parent)
        self._anchor_widget = anchor_widget

    def showEvent(self, event) -> None:
        super().showEvent(event)
        anchor = self._anchor_widget
        if anchor is not None and anchor.isVisible():
            menu_width = self.sizeHint().width()
            target_x = anchor.mapToGlobal(QPoint(anchor.width() - menu_width, 0)).x()
            if self.parentWidget() is not None:
                parent_left = self.parentWidget().mapToGlobal(QPoint(0, 0)).x()
                target_x = max(parent_left, target_x)
            self.move(target_x, self.pos().y())


class MenuController(QObject):
    """
    Coordinates menu bar actions, popup navigation menus, recent files, and modal dialogs.
    """

    def __init__(self, window: MainWindow) -> None:
        super().__init__(window)
        self.window = window

    def setup_menu_bar(self) -> None:
        """
        Build and configure the main window menu bar and right-aligned popup button menu.
        """
        win = self.window
        menubar = win.menuBar()

        # --- File ---
        menu_file = menubar.addMenu("&File")

        win.action_open = QAction("📂 &Open Document...", win)
        win.action_open.setShortcut(QKeySequence.Open)
        win.action_open.triggered.connect(win.on_open)
        menu_file.addAction(win.action_open)

        win.action_clear_doc = QAction("✕ &Clear Document", win)
        win.action_clear_doc.setShortcut(QKeySequence("Ctrl+W"))
        win.action_clear_doc.triggered.connect(win.clear_document)
        menu_file.addAction(win.action_clear_doc)

        win.menu_recent = menu_file.addMenu("🕒 &Recent Documents")
        win.menu_recent.setToolTipsVisible(True)  # long names are shortened; hovering shows the full path
        self.rebuild_recent_menu()

        win.action_export_menu = QAction("💾 &Export Audio (.mp3)...", win)
        win.action_export_menu.setShortcut(QKeySequence("Ctrl+E"))
        win.action_export_menu.triggered.connect(win.on_export_audio)
        menu_file.addAction(win.action_export_menu)

        menu_file.addSeparator()
        win.action_settings = QAction("⚙️ &Settings...", win)
        win.action_settings.setShortcut(QKeySequence("Ctrl+,"))
        win.action_settings.triggered.connect(self.open_settings)
        menu_file.addAction(win.action_settings)

        menu_file.addSeparator()
        action_exit = QAction("🚪 &Exit", win)
        action_exit.setShortcut(QKeySequence("Alt+F4"))
        action_exit.triggered.connect(win.close)
        menu_file.addAction(action_exit)

        # --- Edit ---
        menu_edit = menubar.addMenu("&Edit")
        win.action_find = QAction("🔍 &Find in Document...", win)
        win.action_find.setShortcut(QKeySequence.Find)
        win.action_find.triggered.connect(win._on_action_find)
        menu_edit.addAction(win.action_find)

        # --- Voices ---
        menu_voices = menubar.addMenu("&Voices")
        action_manage_voices = QAction("🗣️ Manage Voices...", win)
        action_manage_voices.triggered.connect(self.open_voice_manager)
        menu_voices.addAction(action_manage_voices)

        from readgoblin.app.missing_voice import is_alert_suppressed, set_alert_suppressed

        win.action_missing_voice_alert = QAction("🔔 Alert when a document's language has no voice", win)
        win.action_missing_voice_alert.setCheckable(True)
        win.action_missing_voice_alert.setChecked(not is_alert_suppressed())
        win.action_missing_voice_alert.toggled.connect(lambda on: set_alert_suppressed(not on))
        # Not in a menu any more: the setting lives in Settings > General; the action keeps its state in sync.

        # --- Translation ---
        menu_trans = menubar.addMenu("&Translation")
        win.action_translate_menu = QAction("🌐 &Translate Document", win)
        win.action_translate_menu.setShortcut(QKeySequence("Ctrl+T"))
        win.action_translate_menu.setCheckable(False)
        win.action_translate_menu.triggered.connect(win._on_action_translate_clicked)
        menu_trans.addAction(win.action_translate_menu)

        from readgoblin.translation.argos_translator import has_installed_translation_models

        manage_text = (
            "📦 &Manage Translation Models..."
            if has_installed_translation_models()
            else "📥 &Download Translation Models..."
        )
        win.action_manage_trans_models = QAction(manage_text, win)
        win.action_manage_trans_models.triggered.connect(win._open_translation_manager)
        menu_trans.addAction(win.action_manage_trans_models)

        # --- Reading rules (edited in Settings > Reading Rules) ---
        from readgoblin.speech.reading_options import load_reading_options, set_reading_options

        try:
            set_reading_options(load_reading_options())
        except Exception:  # corrupt or unavailable settings must never block start-up
            pass

        # --- View ---
        menu_view = menubar.addMenu("&View")
        win.action_theme = QAction(
            "☀️ Switch to Light Mode (Ctrl+M)" if win.is_dark_theme else "🌙 Switch to Dark Mode (Ctrl+M)",
            win,
        )
        win.action_theme.setShortcut(QKeySequence("Ctrl+M"))
        win.action_theme.triggered.connect(win.toggle_theme)
        menu_view.addAction(win.action_theme)

        menu_view.addSeparator()
        action_zoom_in = QAction("🔍 Increase Font Size (A+)", win)
        action_zoom_in.setShortcut(QKeySequence.ZoomIn)
        action_zoom_in.triggered.connect(win.preview.zoom_in)
        menu_view.addAction(action_zoom_in)

        action_zoom_out = QAction("🔍 Decrease Font Size (A-)", win)
        action_zoom_out.setShortcut(QKeySequence.ZoomOut)
        action_zoom_out.triggered.connect(win.preview.zoom_out)
        menu_view.addAction(action_zoom_out)

        menu_view.addSeparator()
        win.action_show_plain_text = QAction("📄 Show Plain Text Tab (Reading)", win)
        win.action_show_plain_text.setCheckable(True)
        win.action_show_plain_text.setChecked(False)
        win.action_show_plain_text.toggled.connect(win._toggle_plain_text_tab)
        menu_view.addAction(win.action_show_plain_text)

        # --- Help ---
        menu_help = menubar.addMenu("&Help")
        action_shortcuts = QAction("⌨️ Keyboard Shortcuts...", win)
        action_shortcuts.setShortcut(QKeySequence("F1"))
        action_shortcuts.triggered.connect(self.show_shortcuts_dialog)
        menu_help.addAction(action_shortcuts)

        menu_help.addSeparator()
        action_about = QAction("🧙 About ReadGoblin...", win)
        action_about.triggered.connect(self.show_about_dialog)
        menu_help.addAction(action_about)

        # Hide horizontal menubar by default to preserve tactile, clean styling
        menubar.hide()

        # Build unified popup menu for tactile button [ ⚙️ Menu ▾ ]
        win.main_menu = RightAlignedMenu(win, anchor_widget=win.btn_menu)
        win.main_menu.setObjectName("popup_main_menu")

        # --- Documents section ---
        win.main_menu.addAction(win.action_open)
        win.main_menu.addAction(win.action_clear_doc)
        win.main_menu.addMenu(win.menu_recent)

        win.main_menu.addSeparator()

        # --- Audio & Voices section ---
        win.main_menu.addAction(win.action_export_menu)
        win.main_menu.addAction(action_manage_voices)

        win.main_menu.addSeparator()

        # --- Translation section ---
        win.main_menu.addAction(win.action_translate_menu)
        win.main_menu.addAction(win.action_manage_trans_models)

        win.main_menu.addSeparator()

        # --- Settings section ---
        win.main_menu.addAction(win.action_settings)

        win.main_menu.addSeparator()

        # --- Info / exit section ---
        # Theme, font size, the Plain Text tab and the shortcuts list live in Settings; their keyboard
        # shortcuts stay registered on the window so they keep working without a menu entry.
        win.addActions([win.action_theme, action_zoom_in, action_zoom_out, action_shortcuts])
        win.main_menu.addAction(action_about)
        win.main_menu.addAction(action_exit)

        win.btn_menu.setMenu(win.main_menu)

    def load_recent_files(self) -> list[str]:
        """Load stored recent document file paths from QSettings with drive-letter remapping tolerance."""
        settings = app_settings()
        val = settings.value("recent_files", [])
        raw = []
        if isinstance(val, list):
            raw = [str(v) for v in val if v]
        elif isinstance(val, str) and val.strip():
            raw = [val.strip()]
        cur_drive = Path.cwd().drive or (Path(sys.executable).drive if getattr(sys, "frozen", False) else "")
        resolved = []
        for p_str in raw:
            p = Path(p_str)
            if p.exists():
                resolved.append(str(p))
            elif cur_drive and len(p_str) >= 2 and p_str[1] == ":":
                remapped = Path(cur_drive + p_str[2:])
                if remapped.exists():
                    resolved.append(str(remapped))
        return resolved

    def save_recent_file(self, path: str | Path) -> None:
        """Add a valid document path to the recent files list and persist it."""
        p_str = str(Path(path).resolve())
        recent = self.load_recent_files()
        if p_str in recent:
            recent.remove(p_str)
        recent.insert(0, p_str)
        recent = recent[:8]
        settings = app_settings()
        settings.setValue("recent_files", recent)
        self.rebuild_recent_menu()

    def clear_recent_files(self) -> None:
        """Clear all stored recent document file paths from QSettings, wipe log file, and update UI."""
        settings = app_settings()
        settings.remove("recent_files")
        self.rebuild_recent_menu()
        try:
            from readgoblin.app.logging_config import clear_log_file

            clear_log_file()
        except Exception:
            pass

    def rebuild_recent_menu(self) -> None:
        """Rebuild the Recent Documents submenu items."""
        win = self.window
        if not hasattr(win, "menu_recent") or win.menu_recent is None:
            return
        win.menu_recent.clear()
        recent = [p for p in self.load_recent_files() if Path(p).exists()]
        if not recent:
            action_empty = QAction("(No recent documents)", win)
            action_empty.setEnabled(False)
            win.menu_recent.addAction(action_empty)
        else:
            for idx, file_path in enumerate(recent, 1):
                label = elide_middle(Path(file_path).name, RECENT_NAME_MAX_CHARS).replace("&", "&&")
                action = QAction(f"{idx}. {label}", win)
                action.setToolTip(file_path)
                action.triggered.connect(lambda checked=False, p=file_path: self.open_recent_path(p))
                win.menu_recent.addAction(action)

            win.menu_recent.addSeparator()
            action_clear = QAction("🗑️ Clear History", win)
            action_clear.triggered.connect(self.clear_recent_files)
            win.menu_recent.addAction(action_clear)

    def open_recent_path(self, path: str) -> None:
        """Open a document from the Recent Documents menu after verifying active tasks."""
        if not self.window._confirm_cancel_active_task("opening a new document"):
            return
        self.window.open_path(path)

    def open_settings(self, tab: str | None = None) -> None:
        """Open the Settings dialog (General, Reading Rules, Storage), optionally on the tab named ``tab``."""
        from readgoblin.ui.settings_dialog import SettingsDialog

        dlg = SettingsDialog(self.window)
        if tab:
            for i in range(dlg.tabs.count()):
                if dlg.tabs.tabText(i) == tab:
                    dlg.tabs.setCurrentIndex(i)
        dlg.exec()

    def open_voice_manager(self) -> None:
        """Open the Voice Manager & Downloader dialog."""
        from readgoblin.ui.voice_manager_dialog import VoiceManagerDialog

        dlg = VoiceManagerDialog(self.window)
        dlg.voices_updated.connect(self.window._refresh_voices)
        dlg.voice_uninstalled.connect(self.window.playback_ctl.clear_cached_engine)
        dlg.exec()
        self.window._refresh_voices()

    def show_shortcuts_dialog(self) -> None:
        """Show the keyboard shortcuts list (F1): the Keyboard Shortcuts tab of Settings."""
        self.open_settings("Keyboard Shortcuts")

    def show_about_dialog(self) -> None:
        """Display the About dialog with version, description, technology stack, and provider credits."""
        win = self.window
        is_dark = getattr(win, "is_dark_theme", True)
        tk = get_tokens(is_dark)
        text_color, link_color, link_hover = tk["text"], tk["linkText"], tk["linkHover"]

        about_text = (
            f"<style>"
            f"body, p, li, h2 {{ color: {text_color}; }}"
            f"a {{ color: {link_color}; font-weight: bold; text-decoration: underline; }}"
            f"a:hover {{ color: {link_hover}; }}"
            f"</style>"
            "<h2>ReadGoblin</h2>"
            f"<p><b>Version:</b> {__version__} (Goblin Edition)</p>"
            "<p>Offline document reader with neural voice text-to-speech (TTS), "
            "synchronized follow-along highlighting, and local translation.</p>"
            "<p><b>Supported Formats:</b> PDF, DOCX, TXT, Markdown (.md), EPUB, OpenDocument (.odt), HTML, and RTF.</p>"
            "<p><b>Included Voice:</b> <i>LJSpeech (Medium)</i>, English — a Piper voice trained from scratch on "
            "the public-domain LJ Speech recordings. Voices you download keep the license of their own recordings; "
            "the Voice Manager shows it for each one.</p>"
            "<p><b>Special Thanks to Our TTS Providers:</b></p>"
            "<ul>"
            f"<li><b>Piper TTS (<a href='https://github.com/rhasspy/piper'>Rhasspy &amp; Nabu Casa</a>):</b> "
            "Enormous gratitude to Michael Hansen and the Nabu Casa team for their groundbreaking, ultra-fast local neural voice engine (MIT License) and its voice models.</li>"
            f"<li><b>Sherpa-ONNX (<a href='https://github.com/k2-fsa/sherpa-onnx'>k2-fsa</a>):</b> "
            "Sincere thanks to the Next-gen Kaldi team for their state-of-the-art offline speech synthesis and VITS ONNX model ecosystem (Apache-2.0).</li>"
            "</ul>"
            "<p><b>Technologies &amp; Libraries:</b></p>"
            "<ul>"
            "<li><b>Argos Translate:</b> Offline neural translation powered by OpenNMT.</li>"
            "<li><b>pypdf, python-docx &amp; PySide6:</b> Document parsing and reactive Qt UI.</li>"
            "</ul>"
            f"<p><b>GitHub:</b> <a href='https://github.com/wallacejay/ReadGoblin'>github.com/wallacejay/ReadGoblin</a></p>"
            "<p><b>License:</b> ReadGoblin is free software under the GNU AGPL v3. Third-party components and "
            "their licenses are listed in THIRD-PARTY-NOTICES.md.</p>"
            "<p>Built for private, fast, and 100% offline reading.</p>"
        )
        msg = QMessageBox(win)
        msg.setWindowTitle("About ReadGoblin")
        msg.setTextFormat(Qt.RichText)
        msg.setText(about_text)
        mascot = getattr(win, "_mascot_normal_path", None)
        if mascot and mascot.exists():
            # Render the SVG at the screen's scale (125 %, 150 %...) instead of enlarging a 48 px bitmap.
            msg.setIconPixmap(_svg_pixmap(mascot, 48, win.devicePixelRatioF()))
        else:
            msg.setIcon(QMessageBox.NoIcon)
        msg.exec()
