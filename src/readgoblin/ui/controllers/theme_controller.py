"""
Theme Controller for ReadGoblin UI.

Manages:
- Dark Mode / Light Mode state transitions.
- Application stylesheet switching via `get_theme_stylesheet`.
- Document preview theme updates.
- READ/GOBLIN wordmark colors.
- Theme preference persistence in QSettings.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QSize, Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication

from readgoblin.app.settings import app_settings
from readgoblin.ui.theme import get_theme_stylesheet
from readgoblin.ui.theme_tokens import get_tokens, qcolor

if TYPE_CHECKING:
    from readgoblin.ui.main_window import MainWindow


class ThemeController(QObject):
    """
    Orchestrates application visual theme appearance (Dark / Light) across widgets.
    """

    def __init__(self, window: MainWindow) -> None:
        super().__init__(window)
        self.window = window
        self.is_dark: bool = True

    def load_theme_preference(self) -> bool:
        """Load theme preference from QSettings and apply it."""
        settings = app_settings()
        saved_dark = settings.value("preferences/is_dark_theme", True)
        if isinstance(saved_dark, str):
            self.is_dark = saved_dark.lower() in ("true", "1")
        else:
            self.is_dark = bool(saved_dark)
        self.apply_theme(self.is_dark, save_preference=False)
        return self.is_dark

    def apply_theme(self, is_dark: bool, save_preference: bool = False) -> None:
        """
        Apply visual stylesheet, preview mode, and tactile colors according to the theme.
        """
        self.is_dark = is_dark
        win = self.window

        if save_preference:
            settings = app_settings()
            settings.setValue("preferences/is_dark_theme", self.is_dark)

        q_app = QApplication.instance()
        if q_app is not None:
            q_app.setStyleSheet(get_theme_stylesheet(self.is_dark))
            # Rich-text links (About, Voice Manager, ...) take their color from the palette.
            link = qcolor(get_tokens(self.is_dark)["linkText"])
            palette = q_app.palette()
            palette.setColor(QPalette.ColorRole.Link, link)
            palette.setColor(QPalette.ColorRole.LinkVisited, link)
            q_app.setPalette(palette)

        if hasattr(win, "preview") and win.preview is not None:
            win.preview.set_dark_mode(self.is_dark)
            # Re-apply the user's reading font: a new app stylesheet re-polishes
            # the editors and would otherwise reset their font size.
            if hasattr(win.preview, "_apply_font"):
                win.preview._apply_font()

        if hasattr(win, "lcd_panel") and win.lcd_panel is not None:
            win.lcd_panel.apply_tokens(get_tokens(self.is_dark))

        if hasattr(win, "lbl_app_title") and win.lbl_app_title is not None:
            self.update_brand_title(win.lbl_app_title)

        if hasattr(win, "btn_theme") and win.btn_theme is not None:
            win.btn_theme.setText("☀️ Light Mode" if self.is_dark else "🌙 Dark Mode")

        if hasattr(win, "btn_menu") and hasattr(win, "icon_menu") and not win.icon_menu.isNull():
            win.btn_menu.setIcon(win.icon_menu)
            win.btn_menu.setIconSize(QSize(16, 16))

        if hasattr(win, "action_theme") and win.action_theme is not None:
            win.action_theme.setText(
                "☀️ Switch to Light Mode (Ctrl+M)" if self.is_dark else "🌙 Switch to Dark Mode (Ctrl+M)"
            )


    def update_brand_title(self, label) -> None:
        """Render the two-tone READGOBLIN wordmark with the active theme's accent."""
        tokens = get_tokens(self.is_dark)
        label.setTextFormat(Qt.RichText)
        label.setText(
            f'<span style="color:{tokens["brandText"]}">READ</span>'
            f'<span style="color:{tokens["brandAccent"]}">GOBLIN</span>'
        )
        label.setAccessibleName("ReadGoblin")

    def toggle_theme(self) -> None:
        """Toggle between dark and light UI themes and persist the preference."""
        self.apply_theme(not self.is_dark, save_preference=True)
