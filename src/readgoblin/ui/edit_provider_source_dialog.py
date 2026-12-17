"""
Dialog for viewing and editing the model source (Hugging Face / download repository) of a voice provider.

Allows advanced users to inspect, redirect, or restore the Model Hub URL if upstream links change.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from readgoblin.security import validate_provider_source_input
from readgoblin.speech.voice_catalog import (
    VoiceProvider,
    get_provider_source_url,
    is_provider_source_modified,
    restore_provider_source_url,
    set_provider_source_url,
)
from readgoblin.ui.styling import set_prop


class EditProviderSourceDialog(QDialog):
    """
    Modal dialog allowing users to view and update the Hugging Face / Model Hub URL for a provider.
    """

    def __init__(self, provider: VoiceProvider, parent=None) -> None:
        super().__init__(parent)
        self.provider = provider
        self.setWindowTitle(f"Configure Source — {provider.name}")
        self.setMinimumWidth(560)
        self.setModal(True)
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        header = QLabel(f"<h3>⚙️ Configure Source — {self.provider.name}</h3>")
        layout.addWidget(header)

        info = QLabel(
            "Configure the Model Hub or download repository URL for neural voices.<br>"
            "<i>Advanced users can update this URL if the upstream repository changed branches/paths "
            "or when connecting to a private/local model mirror.</i>"
        )
        info.setTextFormat(Qt.RichText)
        info.setWordWrap(True)
        set_prop(info, role="hint")
        layout.addWidget(info)

        form = QFormLayout()
        form.setSpacing(12)

        # 1. Provider Name (read-only)
        lbl_name = QLabel(f"<b>{self.provider.name}</b>")
        set_prop(lbl_name, role="body")
        form.addRow("Provider:", lbl_name)

        # 2. Repository (clickable hyperlink)
        repo_url = self.provider.github_url if self.provider.github_url else "Third-party Repo"
        if repo_url and (repo_url.startswith("http://") or repo_url.startswith("https://")):
            lbl_repo = QLabel(f"<a href='{repo_url}'>{repo_url}</a>")
            lbl_repo.setOpenExternalLinks(True)
        else:
            lbl_repo = QLabel(repo_url)
            set_prop(lbl_repo, role="hint")
        lbl_repo.setTextInteractionFlags(Qt.TextBrowserInteraction)
        form.addRow("Repository:", lbl_repo)

        # 3. Model Source / Download URL (Editable QLineEdit)
        current_source = get_provider_source_url(self.provider.id, default_url=self.provider.source_path)
        self.source_input = QLineEdit(current_source)
        self.source_input.setPlaceholderText("https://huggingface.co/... or folder path")

        source_box = QHBoxLayout()
        source_box.setSpacing(8)
        source_box.addWidget(self.source_input, stretch=1)

        self.btn_restore = QPushButton("↺ Restore Default")
        self.btn_restore.setCursor(Qt.PointingHandCursor)
        self.btn_restore.setFixedHeight(26)
        self.btn_restore.setToolTip("Reset to the factory default download source")
        set_prop(self.btn_restore, variant="compact")
        if self.provider.is_custom:
            self.btn_restore.setVisible(False)
        else:
            self.btn_restore.setEnabled(is_provider_source_modified(self.provider.id, current_source))
            self.btn_restore.clicked.connect(self._on_restore)
        source_box.addWidget(self.btn_restore)

        self.source_input.textChanged.connect(self._on_text_changed)
        form.addRow("Model Source:", source_box)

        layout.addLayout(form)

        # Status note
        self.lbl_status = QLabel(
            "Default source is verified for offline neural voices. "
            "Leave default unless upstream files were moved."
        )
        set_prop(self.lbl_status, role="statusbox", state="neutral")
        self.lbl_status.setWordWrap(True)
        layout.addWidget(self.lbl_status)

        # Buttons
        btn_box = QHBoxLayout()
        btn_box.addStretch()

        self.btn_cancel = QPushButton("Cancel")
        set_prop(self.btn_cancel, variant="danger")
        self.btn_cancel.clicked.connect(self.reject)
        btn_box.addWidget(self.btn_cancel)

        self.btn_save = QPushButton("💾 Save Changes")
        self.btn_save.setDefault(True)
        self.btn_save.clicked.connect(self._on_save)
        btn_box.addWidget(self.btn_save)

        layout.addLayout(btn_box)

    def _on_text_changed(self, text: str) -> None:
        self.btn_restore.setEnabled(is_provider_source_modified(self.provider.id, text.strip()))

    def _on_restore(self) -> None:
        default_url = restore_provider_source_url(self.provider.id)
        self.source_input.setText(default_url)
        self.btn_restore.setEnabled(False)

    def _on_save(self) -> None:
        val = self.source_input.text().strip()
        cleaned_source, _source_type, needs_confirm, error_msg = validate_provider_source_input(val)
        if error_msg:
            QMessageBox.warning(self, "Invalid Source", error_msg)
            self.source_input.setFocus()
            return
        if needs_confirm:
            reply = QMessageBox.question(
                self,
                "Third-Party Source Confirmation",
                f"The URL '{cleaned_source}' is hosted on an unverified third-party domain.\n\n"
                "Do you want to proceed and save this source?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
        set_provider_source_url(self.provider.id, cleaned_source)
        self.accept()
