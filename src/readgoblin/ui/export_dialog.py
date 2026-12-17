"""Export options dialog: one file (default), one file per chapter, or files of a chosen length.

Purpose:
    Shown every time audio is exported, with "Single file" preselected so OK keeps the usual behavior.
    It shows the estimated duration and size of the export and, for a split export, how many files
    it will produce. The minutes of the by-duration option are remembered.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QRadioButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from readgoblin.export.split_plan import (
    FALLBACK_MINUTES,
    MAX_CHAPTER_MINUTES,
    MIN_CHAPTER_MINUTES,
    Part,
    by_chapters,
    by_duration,
    estimate_bytes,
    estimate_seconds,
    format_duration,
    single_file,
)
from readgoblin.ui.option_card import OptionCard

SINGLE, CHAPTERS, DURATION = "single", "chapters", "duration"
MINUTES_KEY = "export/split_minutes"
MIN_SPLIT_MINUTES = 3  # shortest file length offered for "Files of about"


def _human_mb(size: int) -> str:
    return f"≈ {max(1, round(size / (1024 * 1024)))} MB"


class ExportOptionsDialog(QDialog):
    """Choose how to export: ``mode()`` is SINGLE, CHAPTERS or DURATION; ``plan()`` gives the files."""

    def __init__(
        self,
        chunks: list[str],
        sections: list[tuple[int, str]],
        speed: float,
        title: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        from readgoblin.app.settings import app_settings

        self.chunks = chunks
        self.sections = sections
        self.speed = speed
        self.title = title
        self.setWindowTitle("Export Audio")
        self.setMinimumWidth(460)

        seconds = estimate_seconds(chunks, speed)
        layout = QVBoxLayout(self)
        layout.setSpacing(8)
        summary = QLabel(f"Estimated length: {format_duration(seconds)} · {_human_mb(estimate_bytes(seconds))}")
        summary.setObjectName("export_estimate")
        layout.addWidget(summary)

        self.group = QButtonGroup(self)
        self.radio_single = QRadioButton("Single file")
        self.radio_chapters = QRadioButton("One file per chapter")
        self.radio_duration = QRadioButton("Files of about")
        for i, radio in enumerate((self.radio_single, self.radio_chapters, self.radio_duration)):
            self.group.addButton(radio, i)

        self.spin_minutes = QSpinBox()
        self.spin_minutes.setRange(MIN_SPLIT_MINUTES, 240)
        self.spin_minutes.setSingleStep(5)
        self.spin_minutes.setSuffix(" min")
        try:
            minutes = int(app_settings().value(MINUTES_KEY, FALLBACK_MINUTES))
        except (TypeError, ValueError):
            minutes = FALLBACK_MINUTES
        self.spin_minutes.setValue(max(MIN_SPLIT_MINUTES, min(240, minutes)))
        self.spin_minutes.setMaximumWidth(120)

        self.cards = [
            OptionCard(self.radio_single, "The whole document in one MP3."),
            OptionCard(
                self.radio_chapters,
                f"Chapters under {MIN_CHAPTER_MINUTES:.0f} min are joined, over {MAX_CHAPTER_MINUTES:.0f} min "
                f"are split. Without chapters: every {FALLBACK_MINUTES} min.",
            ),
            OptionCard(self.radio_duration, "Each file ends at the end of a paragraph.", extra=self.spin_minutes),
        ]
        for card in self.cards:
            layout.addWidget(card)
        self.radio_single.setChecked(True)

        self.lbl_files = QLabel()
        self.lbl_files.setObjectName("export_files")
        layout.addWidget(self.lbl_files)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.group.idToggled.connect(lambda *_: self._refresh())
        self.spin_minutes.valueChanged.connect(lambda *_: self._on_minutes_changed())
        self._refresh()

    def mode(self) -> str:
        if self.radio_chapters.isChecked():
            return CHAPTERS
        if self.radio_duration.isChecked():
            return DURATION
        return SINGLE

    def plan(self) -> list[Part]:
        """The files the chosen option produces."""
        mode = self.mode()
        if mode == CHAPTERS:
            return by_chapters(self.chunks, self.sections, self.speed, title="Part")
        if mode == DURATION:
            return by_duration(self.chunks, self.spin_minutes.value(), self.speed, title="Part")
        return single_file(self.chunks, self.title)

    def _on_minutes_changed(self) -> None:
        if not self.radio_duration.isChecked():
            self.radio_duration.setChecked(True)
        self._refresh()

    def _refresh(self) -> None:
        if self.mode() == SINGLE:
            self.lbl_files.setText("One MP3 file.")
            return
        count = len(self.plan())
        self.lbl_files.setText(f"{count} MP3 files in a new folder named after the document.")

    def _accept(self) -> None:
        from readgoblin.app.settings import app_settings

        app_settings().setValue(MINUTES_KEY, self.spin_minutes.value())
        self.accept()
