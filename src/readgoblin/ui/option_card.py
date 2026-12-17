"""A bordered, clickable card holding one choice of a dialog (export and translation windows).

Purpose:
    Radio buttons alone are hard to tell apart in the Forge theme. Each choice sits in a card with a
    short hint; clicking anywhere on the card selects its radio button, and the theme highlights the
    selected card (``QFrame[role="option"][selected="true"]``).
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QRadioButton, QVBoxLayout, QWidget


class OptionCard(QFrame):
    """A bordered card holding one option (radio button, optional extra widget and a short hint).

    Clicking anywhere on the card selects its option; the selected card is highlighted by the theme
    (``QFrame[role="option"][selected="true"]``).
    """

    def __init__(self, radio: QRadioButton, hint: str, extra: QWidget | None = None) -> None:
        super().__init__()
        self.radio = radio
        self.setProperty("role", "option")
        self.setProperty("selected", "false")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 8)
        layout.setSpacing(2)
        top = QHBoxLayout()
        top.addWidget(radio)
        if extra is not None:
            top.addWidget(extra)
        top.addStretch(1)
        layout.addLayout(top)
        self.hint = QLabel(hint)
        self.hint.setWordWrap(True)
        self.hint.setProperty("role", "small")
        self.hint.setContentsMargins(24, 0, 0, 0)
        layout.addWidget(self.hint)
        radio.toggled.connect(self._show_selected)
        self.installEventFilter(self)
        self.hint.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.MouseButtonRelease:
            self.radio.setChecked(True)
        return False

    def _show_selected(self, checked: bool) -> None:
        self.setProperty("selected", "true" if checked else "false")
        self.style().unpolish(self)
        self.style().polish(self)
