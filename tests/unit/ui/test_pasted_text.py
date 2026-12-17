"""
Unit tests for copy-paste raw text support, automatic language detection (EN/ES),
editing lock/unlock behaviors, and the Clear Document action in ReadGoblin.
"""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent

from readgoblin.app.state import AppState
from readgoblin.ui.main_window import MainWindow


def test_initial_state_is_editable(qapp, tmp_path: Path, monkeypatch):
    """Test that upon initial startup without a file, Original tab is editable with shadow placeholder."""
    monkeypatch.setattr("readgoblin.speech.voices.get_voices_dir", lambda: tmp_path)
    win = MainWindow()

    # Original edit must be editable
    assert win.preview.original_edit.isReadOnly() is False
    assert win.preview.is_original_editable() is True

    # Check placeholder text
    placeholder = win.preview.original_edit.placeholderText()
    assert "Open or drag & drop a document to start, or paste your raw text here" in placeholder

    # Document title and clear button initial state
    assert win.lbl_name.text() == "No document"
    assert win.btn_clear_doc.isHidden() is True
    assert win._is_file_document is False

    win.close()


def test_pasted_text_spanish_detection(qapp, tmp_path: Path, monkeypatch):
    """Test pasting Spanish text automatically detects Spanish and creates an ExtractedDocument."""
    monkeypatch.setattr("readgoblin.speech.voices.get_voices_dir", lambda: tmp_path)
    win = MainWindow()

    spanish_text = (
        "Había una vez en un bosque encantado un duende que leía historias mágicas. "
        "A todos los animales del bosque les gustaba escuchar su voz."
    )

    win.preview.original_edit.setPlainText(spanish_text)
    win._process_pasted_text()

    assert win.coord.extracted is not None
    assert win.coord.extracted.detected_language == "es"
    assert win.lang_combo.currentText() == "es"
    assert win.lbl_name.text() == "📋 Pasted Text"
    assert not win.btn_clear_doc.isHidden()
    assert win.coord.state.state == AppState.READY
    assert len(win.coord.get_chunks()) >= 1

    # Verify pasted text is NOT saved in recent documents history
    recent = win._load_recent_files()
    assert not any("pasted" in p.lower() for p in recent)

    win.close()


def test_pasted_text_english_detection(qapp, tmp_path: Path, monkeypatch):
    """Test pasting English text automatically detects English and sets language combo."""
    monkeypatch.setattr("readgoblin.speech.voices.get_voices_dir", lambda: tmp_path)
    win = MainWindow()

    english_text = (
        "The quick brown fox jumps over the lazy dog. "
        "Artificial intelligence and speech synthesis work completely offline."
    )

    win.preview.original_edit.setPlainText(english_text)
    win._process_pasted_text()

    assert win.coord.extracted is not None
    assert win.coord.extracted.detected_language == "en"
    assert win.lang_combo.currentText() == "en"
    assert win.lbl_name.text() == "📋 Pasted Text"

    win.close()


def test_clear_document_resets_state_and_enables_paste(qapp, tmp_path: Path, monkeypatch):
    """Test clicking Clear Document button halts playback, clears text, and restores editable Original tab."""
    monkeypatch.setattr("readgoblin.speech.voices.get_voices_dir", lambda: tmp_path)
    win = MainWindow()

    win.preview.original_edit.setPlainText("Some temporary notes to read.")
    win._process_pasted_text()
    assert win.coord.extracted is not None
    assert not win.btn_clear_doc.isHidden()

    # Click Clear Document
    win.clear_document()

    assert win.coord.extracted is None
    assert win.coord.state.state == AppState.IDLE
    assert win.preview.original_edit.toPlainText() == ""
    assert win.preview.original_edit.isReadOnly() is False
    assert win.btn_clear_doc.isHidden() is True
    assert win.lbl_name.text() == "No document"
    assert win._is_file_document is False

    win.close()


def test_open_document_replaces_pasted_text_and_makes_read_only(qapp, tmp_path: Path, monkeypatch):
    """Test that opening a file-based document overrides pasted text and locks editing."""
    monkeypatch.setattr("readgoblin.speech.voices.get_voices_dir", lambda: tmp_path)
    win = MainWindow()

    # First, paste some text
    win.preview.original_edit.setPlainText("Temporary pasted text before opening file.")
    win._process_pasted_text()
    assert win._is_file_document is False
    assert win.preview.original_edit.isReadOnly() is False

    # Create dummy text file
    sample_file = tmp_path / "chapter_one.txt"
    sample_file.write_text("This is the official chapter one from a file on disk.", encoding="utf-8")

    # Open file
    win.open_path(str(sample_file))

    # File document properties
    assert win._is_file_document is True
    assert win.coord.extracted.document.name == "chapter_one.txt"
    assert "chapter one from a file" in win.preview.original_edit.toPlainText()
    # Must be read-only!
    assert win.preview.original_edit.isReadOnly() is True
    assert not win.btn_clear_doc.isHidden()

    # Now clear document to verify it returns to editable copy-paste mode
    win.clear_document()
    assert win._is_file_document is False
    assert win.preview.original_edit.isReadOnly() is False
    assert win.preview.original_edit.toPlainText() == ""
    assert win.lbl_name.text() == "No document"

    win.close()


def test_playback_locks_edit_and_unlocks_on_stop(qapp, tmp_path: Path, monkeypatch):
    """Test that in copy-paste mode, editing is locked during playback and unlocked when stopped."""
    monkeypatch.setattr("readgoblin.speech.voices.get_voices_dir", lambda: tmp_path)
    win = MainWindow()

    win.preview.original_edit.setPlainText("A quick sentence to test playback locking.")
    win._process_pasted_text()
    assert win.preview.original_edit.isReadOnly() is False

    # Simulate entering PLAYING state (editing locked via is_playing)
    win.coord.state.transition(AppState.PLAYING)
    win._refresh()
    assert win.preview.original_edit.is_playing is True

    # Simulate entering PAUSED state (editing unlocked for interactive edits)
    win.coord.state.transition(AppState.PAUSED)
    win._refresh()
    assert win.preview.original_edit.is_playing is False

    # Stop playback
    win.on_stop()
    assert win.preview.original_edit.is_playing is False

    win.close()


def test_empty_pasted_text_resets_to_idle(qapp, tmp_path: Path, monkeypatch):
    """Test clearing all text manually in the Original tab resets the coordinator to IDLE."""
    monkeypatch.setattr("readgoblin.speech.voices.get_voices_dir", lambda: tmp_path)
    win = MainWindow()

    win.preview.original_edit.setPlainText("Text that will be erased.")
    win._process_pasted_text()
    assert win.coord.extracted is not None
    assert not win.btn_clear_doc.isHidden()

    # User erases all text
    win.preview.original_edit.setPlainText("")
    win._process_pasted_text()

    assert win.coord.extracted is None
    assert win.coord.state.state == AppState.IDLE
    assert win.lbl_name.text() == "No document"
    assert win.btn_clear_doc.isHidden() is True

    win.close()


def test_pasted_text_keeps_any_registered_language(qapp, tmp_path: Path, monkeypatch):
    """A pasted text detected as a registered non-en/es language must not be coerced to English."""
    monkeypatch.setattr("readgoblin.speech.voices.get_voices_dir", lambda: tmp_path)
    monkeypatch.setattr("readgoblin.text.language.HeuristicDetector.detect", lambda self, text: "fr")
    win = MainWindow()

    win.preview.original_edit.setPlainText("Le chat dort sur le canapé pendant que la pluie tombe sur la ville.")
    win._process_pasted_text()

    assert win.coord.extracted.detected_language == "fr"
    assert win.coord.extracted.selected_language == "fr"

    win.close()
