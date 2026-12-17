"""Non-modal alert shown when an opened document's language has no available voice."""

from __future__ import annotations

import logging
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from readgoblin.app.missing_voice import (
    language_display_name,
    set_alert_suppressed,
    should_alert,
)
from readgoblin.app.state import AppState
from readgoblin.ui.styling import set_prop

logger = logging.getLogger(__name__)


class MissingVoiceDialog(QDialog):
    """Small informational dialog: what is missing, a shortcut to the Voice Manager, and an opt-out.

    It is a plain QDialog (not a QMessageBox) shown with ``show()``, so it never blocks the
    window behind it.
    """

    def __init__(self, parent: Any, language_name: str) -> None:
        super().__init__(parent)
        self.setObjectName("missing_voice_alert")
        self.setWindowTitle("No voice for this language")
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 14)
        layout.setSpacing(10)

        self.lbl_message = QLabel()
        self.lbl_message.setWordWrap(True)
        set_prop(self.lbl_message, role="strong")
        layout.addWidget(self.lbl_message)

        self.lbl_detail = QLabel(
            "You can still read and translate it. To hear it aloud, install a voice in "
            "Voices → Manage Voices, or connect your system voices there."
        )
        self.lbl_detail.setWordWrap(True)
        set_prop(self.lbl_detail, role="hint")
        layout.addWidget(self.lbl_detail)

        self.chk_dont_show = QCheckBox("Don't show this alert again")
        set_prop(self.chk_dont_show, role="small")
        layout.addWidget(self.chk_dont_show)

        buttons = QHBoxLayout()
        buttons.addStretch()
        self.btn_manage = QPushButton("Open Voice Manager")
        self.btn_close = QPushButton("Close")
        self.btn_close.setDefault(True)
        buttons.addWidget(self.btn_manage)
        buttons.addWidget(self.btn_close)
        layout.addLayout(buttons)

        self.btn_close.clicked.connect(self.close)
        self.set_language_name(language_name)

    def set_language_name(self, language_name: str) -> None:
        """Point the message at a language and clear a previous "don't show again" tick."""
        self.lbl_message.setText(
            f"This document looks like {language_name}, but no {language_name} voice is available."
        )
        self.chk_dont_show.setChecked(False)


def _playback_is_active(window: Any) -> bool:
    state = getattr(getattr(getattr(window, "coord", None), "state", None), "state", None)
    return state in (AppState.PLAYING, AppState.PAUSED) or getattr(window, "worker", None) is not None


def maybe_show_missing_voice_alert(window: Any, language: str | None) -> bool:
    """Warn that ``language`` has no voice, unless that would be intrusive.

    The alert is skipped while audio is playing or paused (it must never interrupt a session),
    when the user turned it off, and when one is already on screen. It is not modal: the
    document stays fully usable behind it.

    Returns:
        True when an alert was shown.
    """
    try:
        if getattr(window, "is_testing_environment", False):
            return False  # same convention as the first-run wizard: no pop-ups in test runs
        if _playback_is_active(window):
            return False
        if not should_alert(language, getattr(window, "voices", []) or []):
            return False
        name = language_display_name(language)
        dialog = getattr(window, "_missing_voice_box", None)
        if dialog is not None:
            if dialog.isVisible():
                return False
            dialog.set_language_name(name)  # reuse the same dialog: it is never destroyed early
        else:
            dialog = MissingVoiceDialog(window, name)

            def on_manage() -> None:
                try:
                    window._open_voice_manager()
                except Exception:
                    logger.exception("Could not open the Voice Manager from the missing-voice alert")

            def on_finished(_result: int = 0) -> None:
                if dialog.chk_dont_show.isChecked():
                    set_alert_suppressed(True)
                    action = getattr(window, "action_missing_voice_alert", None)
                    if action is not None:
                        action.blockSignals(True)
                        action.setChecked(False)
                        action.blockSignals(False)

            dialog.btn_manage.clicked.connect(on_manage)
            dialog.finished.connect(on_finished)
            window._missing_voice_box = dialog
        dialog.show()
        return True
    except Exception:
        logger.exception("Missing-voice alert failed")
        return False
