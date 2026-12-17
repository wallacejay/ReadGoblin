"""
Unit tests for Drag & Drop document import in ReadGoblin.

Tests single file drop, multiple file rejection, unsupported format rejection,
legacy .doc guidance, and verification that clipboard paste / editing is unaffected.
"""

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QApplication

from readgoblin.ui.main_window import MainWindow
from readgoblin.ui.preview import DocumentPreviewWidget, InteractiveTextEdit



def _create_mock_drop_event(urls: list[str] | None = None, text: str | None = None):
    mock_event = MagicMock()
    mock_mime = MagicMock()

    if urls is not None:
        mock_mime.hasUrls.return_value = True
        mock_mime.urls.return_value = [QUrl.fromLocalFile(u) for u in urls]
    else:
        mock_mime.hasUrls.return_value = False
        mock_mime.urls.return_value = []

    if text is not None:
        mock_mime.hasText.return_value = True
        mock_mime.text.return_value = text
    else:
        mock_mime.hasText.return_value = False

    mock_event.mimeData.return_value = mock_mime
    return mock_event


def test_interactive_text_edit_file_drop_signal(qapp, tmp_path: Path):
    """Test that InteractiveTextEdit emits files_dropped when file_drop_enabled is True."""
    edit = InteractiveTextEdit()
    edit.file_drop_enabled = True

    received_paths: list[list[str]] = []
    edit.files_dropped.connect(lambda paths: received_paths.append(paths))

    test_file = tmp_path / "sample.pdf"
    test_file.write_text("dummy")

    event = _create_mock_drop_event(urls=[str(test_file)])
    edit.dragEnterEvent(event)
    event.acceptProposedAction.assert_called()

    edit.dragMoveEvent(event)
    event.acceptProposedAction.assert_called()

    edit.dropEvent(event)
    assert len(received_paths) == 1
    assert Path(received_paths[0][0]) == test_file


def test_interactive_text_edit_disabled_drop_ignores_files(qapp, tmp_path: Path, monkeypatch):
    """Test that InteractiveTextEdit does NOT emit files_dropped when file_drop_enabled is False."""
    super_called = []
    monkeypatch.setattr("PySide6.QtWidgets.QTextEdit.dropEvent", lambda self, ev: super_called.append(True))

    edit = InteractiveTextEdit()
    assert edit.file_drop_enabled is False

    received_paths: list[list[str]] = []
    edit.files_dropped.connect(lambda paths: received_paths.append(paths))

    test_file = tmp_path / "sample.pdf"
    test_file.write_text("dummy")

    event = _create_mock_drop_event(urls=[str(test_file)])
    # By default, file drops are disabled on this editor
    edit.dropEvent(event)
    assert len(received_paths) == 0
    assert len(super_called) == 1


def test_interactive_text_edit_text_drag_preserves_native_behavior(qapp, monkeypatch):
    """Test that text drag-and-drop without URLs delegates to native QTextEdit."""
    super_called = []
    monkeypatch.setattr("PySide6.QtWidgets.QTextEdit.dropEvent", lambda self, ev: super_called.append(True))

    edit = InteractiveTextEdit()
    edit.file_drop_enabled = True
    edit.setReadOnly(False)

    received_paths: list[list[str]] = []
    edit.files_dropped.connect(lambda paths: received_paths.append(paths))

    event = _create_mock_drop_event(text="Pasted plain text")
    edit.dropEvent(event)
    assert len(received_paths) == 0
    assert len(super_called) == 1


def test_main_window_drop_single_valid_file(qapp, tmp_path: Path, monkeypatch):
    """Test dropping a single valid document calls open_path identically to Open Document."""
    win = MainWindow()
    opened_paths: list[str] = []
    monkeypatch.setattr(win, "open_path", lambda p: opened_paths.append(p))

    warning_dialogs: list[str] = []
    monkeypatch.setattr(
        "PySide6.QtWidgets.QMessageBox.warning",
        lambda parent, title, text: warning_dialogs.append(text),
    )

    valid_extensions = [".pdf", ".docx", ".txt", ".md", ".epub", ".odt", ".html", ".htm", ".rtf"]
    for ext in valid_extensions:
        doc = tmp_path / f"test_doc{ext}"
        doc.write_text("content")

        win._on_files_dropped([str(doc)])
        assert opened_paths[-1] == str(doc)
        assert len(warning_dialogs) == 0

    win.close()


def test_main_window_drop_multiple_files_shows_warning(qapp, tmp_path: Path, monkeypatch):
    """Test dropping multiple files warns the user and does not open anything."""
    win = MainWindow()
    opened_paths: list[str] = []
    monkeypatch.setattr(win, "open_path", lambda p: opened_paths.append(p))

    warnings: list[str] = []
    monkeypatch.setattr(
        "PySide6.QtWidgets.QMessageBox.warning",
        lambda parent, title, text: warnings.append(text),
    )

    f1 = str(tmp_path / "doc1.pdf")
    f2 = str(tmp_path / "doc2.pdf")

    win._on_files_dropped([f1, f2])

    assert len(opened_paths) == 0
    assert len(warnings) == 1
    assert "Please drop only one document at a time" in warnings[0]

    win.close()


def test_main_window_drop_unsupported_format_shows_warning(qapp, tmp_path: Path, monkeypatch):
    """Test dropping an unsupported file format warns the user and lists allowed formats."""
    win = MainWindow()
    opened_paths: list[str] = []
    monkeypatch.setattr(win, "open_path", lambda p: opened_paths.append(p))

    warnings: list[str] = []
    monkeypatch.setattr(
        "PySide6.QtWidgets.QMessageBox.warning",
        lambda parent, title, text: warnings.append(text),
    )

    bad_file = tmp_path / "image.png"
    bad_file.write_text("dummy")

    win._on_files_dropped([str(bad_file)])

    assert len(opened_paths) == 0
    assert len(warnings) == 1
    assert ".png" in warnings[0]
    assert "Allowed formats: PDF, DOCX, TXT, MD, EPUB, ODT, HTML, RTF" in warnings[0]

    win.close()


def test_main_window_drop_legacy_doc_shows_conversion_guide(qapp, tmp_path: Path, monkeypatch):
    """Test dropping a legacy .doc file instructs the user to convert to .docx."""
    win = MainWindow()
    opened_paths: list[str] = []
    monkeypatch.setattr(win, "open_path", lambda p: opened_paths.append(p))

    warnings: list[str] = []
    monkeypatch.setattr(
        "PySide6.QtWidgets.QMessageBox.warning",
        lambda parent, title, text: warnings.append(text),
    )

    doc_file = tmp_path / "old_resume.doc"
    doc_file.write_text("dummy")

    win._on_files_dropped([str(doc_file)])

    assert len(opened_paths) == 0
    assert len(warnings) == 1
    assert "Legacy .doc format is not supported" in warnings[0]
    assert "convert to .docx" in warnings[0]

    win.close()


def test_main_window_drop_folder_shows_warning(qapp, tmp_path: Path, monkeypatch):
    """Test dropping a folder warns the user that directories cannot be opened."""
    win = MainWindow()
    opened_paths: list[str] = []
    monkeypatch.setattr(win, "open_path", lambda p: opened_paths.append(p))

    warnings: list[str] = []
    monkeypatch.setattr(
        "PySide6.QtWidgets.QMessageBox.warning",
        lambda parent, title, text: warnings.append(text),
    )

    folder = tmp_path / "my_documents"
    folder.mkdir()

    win._on_files_dropped([str(folder)])

    assert len(opened_paths) == 0
    assert len(warnings) == 1
    assert "Folders cannot be opened directly" in warnings[0]

    win.close()
