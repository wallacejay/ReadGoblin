"""
Controllers package for ReadGoblin UI.

Contains modular, decoupled controllers that orchestrate specific UI domains:
- DocumentController: Coordinates document loading, drag-and-drop, format validation, and cancellation.
- PasteController: Manages raw clipboard pasting, manual text typing, paragraph splitting,
  language auto-detection, and editing states.
- ExportController: Orchestrates MP3 audio generation, progress tracking, and cancellations.
- TranslationController: Manages offline neural translation, progress UI, and tab switching.
- TabSyncController: Coordinates preview tabs, user interaction timeouts, and language syncing.
- PlaybackController: Governs speech synthesis workers, transport controls, and navigation.
- MenuController: Governs main menu bars, recent files history, and modal dialogs.
- ThemeController: Governs dark/light theme switching, stylesheet application, and visual styling.
- MascotController: Governs goblin mascot animations, click gestures, and sound effects.
"""

from __future__ import annotations

from readgoblin.ui.controllers.document_controller import DocumentController
from readgoblin.ui.controllers.export_controller import ExportController
from readgoblin.ui.controllers.mascot_controller import MascotController
from readgoblin.ui.controllers.menu_controller import MenuController, RightAlignedMenu
from readgoblin.ui.controllers.paste_controller import PasteController
from readgoblin.ui.controllers.playback_controller import PlaybackController
from readgoblin.ui.controllers.tab_sync_controller import TabSyncController
from readgoblin.ui.controllers.theme_controller import ThemeController
from readgoblin.ui.controllers.translation_controller import TranslationController

__all__ = [
    "DocumentController",
    "ExportController",
    "MascotController",
    "MenuController",
    "PasteController",
    "PlaybackController",
    "RightAlignedMenu",
    "TabSyncController",
    "ThemeController",
    "TranslationController",
]
