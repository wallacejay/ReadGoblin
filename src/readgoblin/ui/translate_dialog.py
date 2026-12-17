"""Translate window: choose the language an English document is translated into.

Purpose:
    Shown when a document can be translated into more than one installed language (an English document
    with several English -> language models). The last choice is preselected, so OK or Enter keeps it.
    A document with a single possible direction is translated without asking.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from readgoblin.text.languages import LANGUAGES
from readgoblin.ui.option_card import OptionCard

# done() code when the user asks for the Translation Model Manager instead of translating.
MANAGE_MODELS = 2
# direction() value when the user picks the original text (offered once the document is translated).
ORIGINAL = ("", "")


def direction_label(source: str, target: str) -> str:
    """'English → Spanish'."""

    def name(code: str) -> str:
        lang = LANGUAGES.get(code)
        return lang.name if lang is not None else code.upper()

    return f"{name(source)} → {name(target)}"


class TranslateTargetDialog(QDialog):
    """One card per available direction; ``direction()`` is the chosen ``(source, target)`` pair.

    With ``offer_original`` (the document is already translated) the first card is the original text,
    and choosing it returns ``ORIGINAL``.
    """

    def __init__(
        self,
        directions: list[tuple[str, str]],
        current: tuple[str, str] | None = None,
        parent: QWidget | None = None,
        offer_original: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Translate Document")
        self.setMinimumWidth(380)
        self.directions = ([ORIGINAL] if offer_original else []) + list(directions)
        layout = QVBoxLayout(self)
        layout.setSpacing(8)
        layout.addWidget(QLabel("Show this document in:" if offer_original else "Translate this document into:"))

        self.group = QButtonGroup(self)
        self.cards: list[OptionCard] = []
        for i, (source, target) in enumerate(self.directions):
            if (source, target) == ORIGINAL:
                radio = QRadioButton("Original text")
                hint = "The document as it was opened."
            else:
                radio = QRadioButton(direction_label(source, target))
                hint = f"Translated from the original with the {source.upper()} → {target.upper()} model."
            self.group.addButton(radio, i)
            card = OptionCard(radio, hint)
            self.cards.append(card)
            layout.addWidget(card)
        chosen = self.directions.index(current) if current in self.directions else 0
        if self.cards:
            self.cards[chosen].radio.setChecked(True)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Show" if offer_original else "Translate")
        self.btn_manage = QPushButton("Manage Models…")
        self.btn_manage.setToolTip("Download or remove translation models")
        buttons.addButton(self.btn_manage, QDialogButtonBox.ButtonRole.ResetRole)
        self.btn_manage.clicked.connect(lambda: self.done(MANAGE_MODELS))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def direction(self) -> tuple[str, str] | None:
        index = self.group.checkedId()
        return self.directions[index] if 0 <= index < len(self.directions) else None
