"""
Tab Synchronization Controller for ReadGoblin.

Orchestrates:
- Document preview tab switching between Original/Reading and Translated tabs.
- Synchronization of language dropdown, voice selection, and translation coordinator state.
- Seamless audio continuity when browsing non-playback tabs during active playback (BUG-036).
- Auto-return timer to smoothly return viewport to active playback tab after idle interaction (BUG-037).
- Anti-recursion reentrancy guard (sync_guard) during programmatic tab/language updates.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QWidget

from readgoblin.app.state import AppState

if TYPE_CHECKING:
    from readgoblin.ui.main_window import MainWindow


class TabSyncController(QObject):
    """
    Coordinates tab switching, view synchronization, and idle auto-return timers.
    """

    def __init__(self, window: MainWindow) -> None:
        super().__init__(window)
        self.window = window
        self.playback_source: QWidget | None = None
        self.is_syncing: bool = False

        self.auto_return_timer = QTimer(self)
        self.auto_return_timer.setSingleShot(True)
        self.auto_return_timer.setInterval(7000)
        self.auto_return_timer.timeout.connect(self.on_tab_auto_return_timeout)

        self.window.preview.user_interacted.connect(self.on_preview_user_interacted)

    @contextmanager
    def sync_guard(self):
        """Context manager to prevent recursive tab synchronization events."""
        self.is_syncing = True
        try:
            yield
        finally:
            self.is_syncing = False

    def on_preview_user_interacted(self) -> None:
        """Reset auto-return timer if user is actively interacting with a non-playback tab."""
        if self.auto_return_timer.isActive():
            self.auto_return_timer.start(7000)

    def on_tab_auto_return_timeout(self) -> None:
        """
        Handle auto-return timer timeout: if audio is still playing in another tab
        and user has been idle on the current tab, smoothly switch back to the playing tab.
        """
        if self.window.coord.state.state != AppState.PLAYING:
            return
        playback_w = self.playback_source
        if playback_w is None or self.window.preview.currentWidget() == playback_w:
            return

        # Check if user has an active text selection on the visible tab
        active_editor = self.window.preview.get_active_editor()
        if active_editor is not None:
            cursor = active_editor.textCursor()
            if cursor is not None and cursor.hasSelection():
                # User is selecting/copying text: postpone auto-return
                self.auto_return_timer.start(3000)
                return

        self.window.preview.setCurrentWidget(playback_w)

    def on_preview_tab_changed(self, index: int) -> None:
        """
        Handle tab switching in the document preview widget.

        Purpose:
            Synchronizes coordinator translation state, language selector, and voice
            dropdown with the active tab (e.g. Original / Reading vs. Translated),
            while maintaining seamless audio continuity during active playback.
        """
        if self.is_syncing or index < 0 or self.window.coord.extracted is None:
            return

        # If audio is currently playing, do NOT pause or alter active speech playback
        if self.window.coord.state.state == AppState.PLAYING:
            current_w = self.window.preview.currentWidget()
            playback_w = self.playback_source
            if playback_w is not None and current_w != playback_w:
                self.auto_return_timer.start(7000)
            else:
                self.auto_return_timer.stop()
            return

        # If audio is paused and we have an active playback session, do not disrupt it
        if self.window.coord.state.state == AppState.PAUSED and self.playback_source is not None:
            return

        is_translated_tab = (
            self.window.preview.currentWidget() == self.window.preview.translated_edit
            and bool(self.window.coord.extracted and self.window.coord.extracted.translated_text)
        )

        # If translation worker is currently running in background, do not disengage translation mode
        if getattr(self.window, "translate_worker", None) is not None:
            return

        src_lang, tgt_lang = self.window._get_translation_direction()
        if is_translated_tab:
            desired_lang = tgt_lang
        else:
            desired_lang = (self.window.coord.extracted.detected_language if self.window.coord.extracted else None) or src_lang or "en"

        mode_changed = (self.window.coord.translate_enabled != is_translated_tab)
        lang_changed = (self.window.lang_combo.currentText() != desired_lang)

        if not mode_changed and not lang_changed:
            return

        self.window.coord.translate_enabled = is_translated_tab
        self.window.chk_translate.blockSignals(True)
        self.window.chk_translate.setChecked(is_translated_tab)
        self.window.chk_translate.blockSignals(False)
        if hasattr(self.window, "action_translate_menu") and self.window.action_translate_menu is not None:
            self.window.action_translate_menu.blockSignals(True)
            self.window.action_translate_menu.setChecked(is_translated_tab)
            self.window.action_translate_menu.blockSignals(False)

        with self.sync_guard():
            if lang_changed:
                self.window.lang_combo.blockSignals(True)
                self.window.lang_combo.setCurrentText(desired_lang)
                self.window.lang_combo.blockSignals(False)
                self.window._on_language_changed()
            else:
                self.window._populate_voice_combo_for_current_language()

        chunks = self.window.coord.get_chunks()
        if chunks:
            self.window.coord.position = max(0, min(len(chunks) - 1, self.window.coord.position))
        else:
            self.window.coord.position = 0

        self.window._refresh()
        self.window._refresh_seek()
