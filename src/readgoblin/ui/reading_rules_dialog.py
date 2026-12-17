"""Dialog to switch the speech-stage reading rules (what narration skips or spells out)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from readgoblin.speech.reading_options import (
    PROFILES,
    ReadingOptions,
    get_reading_options,
    matching_profile,
    save_reading_options,
    set_reading_options,
)

# Short names for the selector; the description is shown under it and as each item's tooltip.
_PROFILE_LABELS = {
    "standard": "Standard",
    "content_only": "Content only",
    "literal": "Literal",
}
_PROFILE_DESCRIPTIONS = {
    "standard": "Skips e-mails, affiliations and captions.",
    "content_only": "Every rule on: skips e-mails, affiliations, references, captions, tables and long formulas.",
    "literal": "Reads everything as written.",
    None: "Your own selection of the rules below.",
}

# (field, label, description, group)
_RULES = [
    ("skip_links", "Skip web links and DOIs", "Addresses such as https://… and doi:10.… are not spoken.", "Skip"),
    ("skip_emails", "Skip e-mail addresses", "Addresses such as name@lab.edu are not spoken.", "Skip"),
    (
        "strip_footnote_marks",
        "Skip footnote numbers",
        "Note numbers glued to words (regulated1,2) are not spoken.",
        "Skip",
    ),
    (
        "skip_affiliations",
        "Skip author affiliations",
        "Departments, institutes and contact lines at the start of a paper stay silent (still shown on screen).",
        "Skip",
    ),
    (
        "skip_references",
        "Skip the reference list",
        "The bibliography stays silent (still shown on screen and not exported to audio).",
        "Skip",
    ),
    (
        "skip_captions",
        "Skip figure and table captions",
        "Paragraphs starting 'Figure 3.' or 'Table 2:' stay silent (still shown on screen).",
        "Skip",
    ),
    (
        "skip_tables",
        "Skip table data",
        "Blocks made mostly of numbers or table rows stay silent, so cells are not read as loose numbers.",
        "Skip",
    ),
    (
        "condense_formulas",
        "Condense long formulas",
        "A long run of mathematical symbols is read as the single word 'equation' instead of symbol by symbol.",
        "Spell out",
    ),
    ("spell_dates", "Read ISO dates as dates", "2020-12-05 is read as 'December 5, 2020'.", "Spell out"),
]


class ReadingRulesPage(QWidget):
    """Profile selector and rule checkboxes bound to :class:`ReadingOptions` (used by the dialog and Settings)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel("Profile:"))
        layout.setSpacing(6)
        self.profile_combo = QComboBox()
        for key, label in [*_PROFILE_LABELS.items(), (None, "Custom")]:
            self.profile_combo.addItem(label, key)
            self.profile_combo.setItemData(
                self.profile_combo.count() - 1, _PROFILE_DESCRIPTIONS[key], Qt.ItemDataRole.ToolTipRole
            )
        self.profile_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.profile_combo.setMinimumContentsLength(24)
        layout.addWidget(self.profile_combo)
        self.profile_description = QLabel()
        self.profile_description.setObjectName("profile_description")
        self.profile_description.setWordWrap(True)
        self.profile_description.setContentsMargins(2, 0, 0, 4)
        layout.addWidget(self.profile_description)
        self.profile_combo.currentIndexChanged.connect(self._show_profile_description)

        self.checks: dict[str, QCheckBox] = {}
        groups: dict[str, QVBoxLayout] = {}
        for field, label, description, group in _RULES:
            if group not in groups:
                box = QGroupBox(group)
                groups[group] = QVBoxLayout(box)
                layout.addWidget(box)
            check = QCheckBox(label)
            check.setToolTip(description)
            hint = QLabel(description)
            hint.setWordWrap(True)
            hint.setContentsMargins(22, 0, 0, 4)
            groups[group].addWidget(check)
            groups[group].addWidget(hint)
            self.checks[field] = check
            check.toggled.connect(self._sync_profile_combo)
        layout.addStretch(1)

        self._set_checks(get_reading_options())
        self._sync_profile_combo()
        self._show_profile_description()
        self.profile_combo.activated.connect(self._on_profile_chosen)

    def _show_profile_description(self, _index: int = 0) -> None:
        self.profile_description.setText(_PROFILE_DESCRIPTIONS.get(self.profile_combo.currentData(), ""))

    def options(self) -> ReadingOptions:
        """Return the options currently shown by the checkboxes."""
        return ReadingOptions(**{field: check.isChecked() for field, check in self.checks.items()})

    def apply(self) -> None:
        """Make the shown options the active ones and save them."""
        options = self.options()
        set_reading_options(options)
        save_reading_options(options)

    def _set_checks(self, options: ReadingOptions) -> None:
        for field, check in self.checks.items():
            check.blockSignals(True)
            check.setChecked(getattr(options, field))
            check.blockSignals(False)

    def _sync_profile_combo(self) -> None:
        name = matching_profile(self.options())
        self.profile_combo.setCurrentIndex(self.profile_combo.findData(name))

    def _on_profile_chosen(self, index: int) -> None:
        key = self.profile_combo.itemData(index)
        if key in PROFILES:
            self._set_checks(PROFILES[key])


class ReadingRulesDialog(QDialog):
    """Stand-alone dialog around :class:`ReadingRulesPage`; changes apply to the next narrated text."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Reading rules")
        self.setMinimumWidth(500)
        layout = QVBoxLayout(self)
        self.page = ReadingRulesPage(self)
        layout.addWidget(self.page)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        # The page's widgets, exposed as before.
        self.profile_combo = self.page.profile_combo
        self.checks = self.page.checks

    def options(self) -> ReadingOptions:
        """Return the options currently shown by the checkboxes."""
        return self.page.options()

    def _on_profile_chosen(self, index: int) -> None:
        self.page._on_profile_chosen(index)

    def _accept(self) -> None:
        self.page.apply()
        self.accept()
