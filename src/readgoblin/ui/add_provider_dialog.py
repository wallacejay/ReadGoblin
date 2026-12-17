"""
Streamlined dialog for adding a custom voice provider in ReadGoblin.

Prompts for:
- Provider Name (Required)
- Model Source: folder or Hugging Face download URL (Required)
- Repository: project link, defaults to 'Third-party Repo' (Optional)
"""

from __future__ import annotations

import uuid
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from readgoblin.security import validate_provider_source_input
from readgoblin.speech.voice_catalog import VoiceProvider, add_custom_provider
from readgoblin.ui.styling import set_prop


class AddProviderDialog(QDialog):
    """
    Modal dialog asking for Provider Name, Model Source, and an optional Repository.

    Signals:
        provider_added(VoiceProvider): Emitted when a new provider is saved.
    """

    provider_added = Signal(VoiceProvider)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add Custom Provider — ReadGoblin")
        self.setMinimumWidth(520)
        self.setModal(True)
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)

        header = QLabel("<h3>➕ Add Custom Provider</h3>")
        layout.addWidget(header)

        info = QLabel(
            "Enter a Model Source (local folder or Hugging Face URL) containing <code>.onnx</code> models "
            "and their <code>.json</code> configs.<br>"
            "<i>An optional repository link can be provided, or left as <b>Third-party Repo</b>.</i>"
        )
        info.setTextFormat(Qt.RichText)
        info.setWordWrap(True)
        set_prop(info, role="hint")
        layout.addWidget(info)

        form = QFormLayout()
        form.setSpacing(12)

        # 1. Provider Name (Required)
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("e.g. Community Models, Custom Voices")
        form.addRow("Provider Name:", self.name_input)

        # 2. Model Source (Required: Folder or Hugging Face URL)
        source_box = QHBoxLayout()
        source_box.setSpacing(6)
        self.source_input = QLineEdit()
        self.source_input.setPlaceholderText("Folder path or https://huggingface.co/...")
        self.source_input.textChanged.connect(self._inspect_source)
        source_box.addWidget(self.source_input)

        self.btn_browse = QPushButton("📂 Browse...")
        self.btn_browse.setToolTip("Select a folder containing .onnx voice models on your computer")
        self.btn_browse.clicked.connect(self._browse_folder)
        source_box.addWidget(self.btn_browse)

        form.addRow("Model Source:", source_box)

        # 3. Repository (Optional, defaults to 'Third-party Repo')
        self.repo_input = QLineEdit("Third-party Repo")
        self.repo_input.setPlaceholderText("https://github.com/... or Third-party Repo")
        form.addRow("Repository (Optional):", self.repo_input)

        layout.addLayout(form)

        # 4. Live Verification Status Label
        self.lbl_status = QLabel("Enter a model source link or select a folder to check for voices.")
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

        self.btn_save = QPushButton("💾 Save Provider")
        self.btn_save.setDefault(True)
        self.btn_save.clicked.connect(self._on_save)
        btn_box.addWidget(self.btn_save)

        layout.addLayout(btn_box)

    def _browse_folder(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, "Select Voice Models Folder")
        if selected:
            self.source_input.setText(selected)

    def _inspect_source(self) -> None:
        raw = self.source_input.text().strip()
        if not raw:
            self.lbl_status.setText("Enter a model source link or select a folder to check for voices.")
            set_prop(self.lbl_status, role="statusbox", state="neutral")
            return

        p = Path(raw)
        if p.is_dir():
            onnx_files = list(p.glob("*.onnx"))
            onnx_count = len(onnx_files)
            if onnx_count > 0:
                json_count = len(list(p.glob("*.onnx.json")))
                self.lbl_status.setText(
                    f"✓ Found {onnx_count} compatible .onnx voice{'s' if onnx_count != 1 else ''} "
                    f"({json_count} config files) in this folder."
                )
                set_prop(self.lbl_status, role="statusbox", state="ok")
            else:
                self.lbl_status.setText("⚠️ No compatible .onnx voice models found in this folder.")
                set_prop(self.lbl_status, role="statusbox", state="warn")
        elif raw.startswith("http://"):
            self.lbl_status.setText("⚠️ Insecure HTTP is not allowed. Please use HTTPS (https://).")
            set_prop(self.lbl_status, role="statusbox", state="error")
        elif raw.startswith("https://"):
            self.lbl_status.setText(
                "✓ Online model source linked. Both .onnx neural weights and .onnx.json configs "
                "from this source will be accessible."
            )
            set_prop(self.lbl_status, role="statusbox", state="info")
        else:
            self.lbl_status.setText("ℹ️ Please enter a valid URL (https://...) or an existing folder path.")
            set_prop(self.lbl_status, role="statusbox", state="neutral")

    def _on_save(self) -> None:
        name = self.name_input.text().strip()
        if not name:
            QMessageBox.warning(self, "Validation Error", "Please provide a name for the provider.")
            self.name_input.setFocus()
            return

        raw_source = self.source_input.text().strip()
        if not raw_source:
            QMessageBox.warning(self, "Validation Error", "Please provide a model source (folder path or URL).")
            self.source_input.setFocus()
            return

        raw_repo = self.repo_input.text().strip() or "Third-party Repo"

        cleaned_source, source_type, needs_confirm, error_msg = validate_provider_source_input(raw_source)
        if error_msg:
            QMessageBox.warning(self, "Invalid Model Source", error_msg)
            self.source_input.setFocus()
            return

        if needs_confirm:
            reply = QMessageBox.question(
                self,
                "Third-Party Source Confirmation",
                f"The URL '{cleaned_source}' is hosted on an unverified third-party domain.\n\n"
                "Do you want to proceed and save this provider?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        source_path = cleaned_source

        provider = VoiceProvider(
            id=f"custom_{uuid.uuid4().hex[:8]}",
            name=name,
            github_url=raw_repo,
            license="Open Source",
            description=f"Custom voice provider ({name})",
            is_custom=True,
            source_type=source_type,
            source_path=source_path,
        )

        add_custom_provider(provider)
        self.provider_added.emit(provider)
        self.accept()
