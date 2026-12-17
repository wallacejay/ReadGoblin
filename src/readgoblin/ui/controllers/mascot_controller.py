"""
Mascot Interaction Controller for ReadGoblin UI.

Manages:
- Goblin mascot animations (normal pose, eye flare, wink).
- Mouse interaction timers (single click action vs double click About dialog).
- Cross-platform sound effect playback with fallback.
- Dynamic asset resource path resolution.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Qt, QTimer, QUrl
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QLabel

if TYPE_CHECKING:
    from readgoblin.ui.main_window import MainWindow


# Header mascot size in px (Forge header deck).
MASCOT_SIZE = 36


def find_app_resource(relative_subpath: str) -> Path | None:
    """
    Resolve a relative resource path dynamically without hardcoding absolute paths.

    Supports development from repository root, installed package layout, or PyInstaller frozen bundle.
    """
    # 1. PyInstaller frozen bundle (_MEIPASS)
    if hasattr(sys, "_MEIPASS"):
        p = Path(sys._MEIPASS) / relative_subpath
        if p.exists():
            return p
    # 1b. Frozen exe directory
    if getattr(sys, "frozen", False):
        p = Path(sys.executable).resolve().parent / relative_subpath
        if p.exists():
            return p
    # 2. Repo root (parents[4] from src/readgoblin/ui/controllers/mascot_controller.py)
    repo_root = Path(__file__).resolve().parents[4]
    p = repo_root / relative_subpath
    if p.exists():
        return p
    # 3. Source tree fallback (parents[3])
    p = Path(__file__).resolve().parents[3] / relative_subpath
    if p.exists():
        return p
    # 4. Current working directory fallback
    p = Path.cwd() / relative_subpath
    if p.exists():
        return p
    return None


class MascotController(QObject):
    """
    Coordinates goblin mascot icon state, animations, click timers, and sound effects.
    """

    def __init__(self, window: MainWindow) -> None:
        super().__init__(window)
        self.window = window

        self._mascot_normal_path = find_app_resource("resources/icons/goblin_mascot.svg")
        self._mascot_flare_path = find_app_resource("resources/icons/goblin_mascot_eye_flare_cruz.svg")
        self._mascot_wink_path = find_app_resource("resources/icons/goblin_mascot_wink.svg")
        if not self._mascot_wink_path or not self._mascot_wink_path.exists():
            self._mascot_wink_path = find_app_resource("resources/icons/backup/goblin_mascot_con_lentes_wink.svg")

        self._flare_sound_path = find_app_resource("resources/sounds/goblin_flare.wav")
        self._wink_sound_path = find_app_resource("resources/sounds/goblin_wink.wav")
        self._pending_mascot_action: str = "flare"

        self.click_timer = QTimer(self)
        self.click_timer.setSingleShot(True)
        self.click_timer.setInterval(max(220, QApplication.doubleClickInterval()))
        self.click_timer.timeout.connect(self.on_mascot_single_click)

        self.revert_timer = QTimer(self)
        self.revert_timer.setSingleShot(True)
        self.revert_timer.setInterval(450)
        self.revert_timer.timeout.connect(self.revert_mascot_icon)

        self._sound_effect = None

    def setup_mascot(self, lbl_mascot: QLabel, lbl_title: QLabel) -> None:
        """Configure mascot and title labels with icons, tooltips, and mouse event handlers."""
        lbl_mascot.setObjectName("lbl_mascot")
        if self._mascot_normal_path and self._mascot_normal_path.exists():
            lbl_mascot.setPixmap(QIcon(str(self._mascot_normal_path)).pixmap(MASCOT_SIZE, MASCOT_SIZE))

        lbl_mascot.setCursor(Qt.PointingHandCursor)
        lbl_title.setCursor(Qt.PointingHandCursor)

        lbl_mascot.mousePressEvent = self.on_mascot_pressed
        lbl_mascot.mouseDoubleClickEvent = self.on_mascot_double_click
        lbl_title.mousePressEvent = self.on_title_pressed
        lbl_title.mouseDoubleClickEvent = self.on_mascot_double_click

    def on_mascot_pressed(self, event) -> None:
        """Handle mouse press on goblin mascot (sets eye flare effect and starts timer)."""
        if event.button() == Qt.LeftButton:
            self._pending_mascot_action = "flare"
            self.click_timer.start()

    def on_title_pressed(self, event) -> None:
        """Handle mouse press on ReadGoblin title text (sets wink effect and starts timer)."""
        if event.button() == Qt.LeftButton:
            self._pending_mascot_action = "wink"
            self.click_timer.start()

    def on_mascot_double_click(self, event) -> None:
        """Handle double-click on goblin mascot or title to open About dialog."""
        if event.button() == Qt.LeftButton:
            self.click_timer.stop()
            self.window._show_about_dialog()

    def on_mascot_single_click(self) -> None:
        """Execute single-click animation (flare for mascot, wink for title) and corresponding sound effect."""
        action = getattr(self, "_pending_mascot_action", "flare")
        if action == "wink":
            target_path = self._mascot_wink_path or self._mascot_flare_path
            sound_path = self._wink_sound_path
        else:
            target_path = self._mascot_flare_path or self._mascot_wink_path
            sound_path = self._flare_sound_path or self._wink_sound_path

        if target_path and target_path.exists() and hasattr(self.window, "lbl_mascot"):
            self.window.lbl_mascot.setPixmap(QIcon(str(target_path)).pixmap(MASCOT_SIZE, MASCOT_SIZE))
            self.revert_timer.start()
        self.window._play_sound(sound_path)

    def revert_mascot_icon(self) -> None:
        """Revert mascot icon to the default normal pose after wink or flare."""
        if self._mascot_normal_path and self._mascot_normal_path.exists() and hasattr(self.window, "lbl_mascot"):
            self.window.lbl_mascot.setPixmap(QIcon(str(self._mascot_normal_path)).pixmap(MASCOT_SIZE, MASCOT_SIZE))

    def play_sound(self, sound_path: Path | None) -> None:
        """Play audio sound effect asynchronously using cross-platform QtMultimedia with Win32 fallback."""
        try:
            if sound_path and sound_path.exists():
                try:
                    from PySide6.QtMultimedia import QSoundEffect

                    if self._sound_effect is None:
                        self._sound_effect = QSoundEffect(self)
                    self._sound_effect.setSource(QUrl.fromLocalFile(str(sound_path)))
                    self._sound_effect.play()
                except Exception:
                    if sys.platform == "win32":
                        import winsound

                        winsound.PlaySound(str(sound_path), winsound.SND_ASYNC | winsound.SND_FILENAME)
        except Exception:
            pass
