"""Confirmation window for Restore Factory Defaults (Settings > Storage).

Purpose:
    Lets the user pick what to restore, shows how much disk space each part frees and warns that the
    deletion cannot be undone. The dialog only collects the choice; the reset itself lives in
    ``readgoblin.app.factory_reset``.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from readgoblin.app.factory_reset import (
    ResetOptions,
    cache_size,
    translation_models_size,
    voices_size,
)


def _human_size(size: int) -> str:
    from readgoblin.ui.settings_dialog import human_size

    return human_size(size)


class FactoryResetDialog(QDialog):
    """Checkboxes for each part of a factory reset, with sizes, a warning and a destructive confirm button."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Restore Factory Defaults")
        self.setMinimumWidth(460)
        layout = QVBoxLayout(self)

        intro = QLabel("Choose what to restore:")
        layout.addWidget(intro)

        self._sizes = {
            "cache": cache_size(),
            "voices": voices_size(),
            "translation_models": translation_models_size(),
        }
        self.chk_settings = QCheckBox("Settings (theme, reading rules, languages, voice choices)")
        self.chk_recent = QCheckBox("Recent files list")
        self.chk_cache = QCheckBox(f"Translation cache ({_human_size(self._sizes['cache'])})")
        self.chk_voices = QCheckBox(f"Downloaded voices ({_human_size(self._sizes['voices'])})")
        self.chk_models = QCheckBox(
            f"Translation models ({_human_size(self._sizes['translation_models'])})"
        )
        for chk, default in (
            (self.chk_settings, True),
            (self.chk_recent, True),
            (self.chk_cache, True),
            (self.chk_voices, False),
            (self.chk_models, False),
        ):
            chk.setChecked(default)
            chk.toggled.connect(self._update)
            layout.addWidget(chk)

        self.lbl_keep = QLabel(
            "The English starter voice is always kept, and voices in folders you added yourself are not touched."
        )
        self.lbl_keep.setWordWrap(True)
        self.lbl_keep.setObjectName("reset_hint")
        layout.addWidget(self.lbl_keep)

        self.lbl_summary = QLabel()
        self.lbl_summary.setWordWrap(True)
        self.lbl_summary.setObjectName("reset_summary")
        layout.addWidget(self.lbl_summary)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.btn_reset = self.buttons.addButton("Restore Defaults", QDialogButtonBox.ButtonRole.DestructiveRole)
        self.btn_reset.clicked.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setDefault(True)
        self._update()

    def options(self) -> ResetOptions:
        return ResetOptions(
            settings=self.chk_settings.isChecked(),
            recent_files=self.chk_recent.isChecked(),
            cache=self.chk_cache.isChecked(),
            voices=self.chk_voices.isChecked(),
            translation_models=self.chk_models.isChecked(),
        )

    def freed_bytes(self) -> int:
        opts = self.options()
        return (
            (self._sizes["cache"] if opts.cache else 0)
            + (self._sizes["voices"] if opts.voices else 0)
            + (self._sizes["translation_models"] if opts.translation_models else 0)
        )

    def _update(self) -> None:
        opts = self.options()
        self.btn_reset.setEnabled(opts.any())
        lines = []
        freed = self.freed_bytes()
        if freed:
            lines.append(f"Frees about {_human_size(freed)}.")
        if opts.voices or opts.translation_models:
            lines.append("Deleted voices and models must be downloaded again (internet needed).")
        if opts.settings:
            lines.append("ReadGoblin will close afterwards; open it again to start with default settings and the initial setup.")
        lines.append("⚠ This cannot be undone.")
        self.lbl_summary.setText("\n".join(lines))
