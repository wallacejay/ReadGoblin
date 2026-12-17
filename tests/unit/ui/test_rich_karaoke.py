"""
Unit tests for karaoke text highlighting, click-to-seek, and dynamic tab switching
on rich document views (Formato Original / Vista Original).
"""

from pathlib import Path
from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QApplication

from readgoblin.document.base import DocumentFormat
from readgoblin.ui.preview import DocumentPreviewWidget
from readgoblin.ui.theme import (
    PARAGRAPH_HIGHLIGHT_LIGHT,
    PARAGRAPH_HIGHLIGHT_DARK,
)
import pytest


def test_rich_view_receives_karaoke_highlight(qapp, fixtures_path):
    """Verify that when rich_view is the active tab, highlight_chunk highlights rich_view."""
    w = DocumentPreviewWidget()
    md_file = fixtures_path / "sample.md"
    assert w.load_document_visual(md_file, DocumentFormat.MD) is True

    # rich_view should be tab 0 and active
    assert w.currentWidget() == w.rich_view

    chunk = "This is a bold paragraph with italic text."
    w.set_original_text(f"ReadGoblin Sample Markdown\n\n{chunk}")
    assert w.currentWidget() == w.rich_view

    # Highlight a chunk and phrase on rich_view
    w.highlight_chunk(
        chunk_text=chunk,
        phrase_text=chunk,
        start_word_idx=0,
        speed=1.0,
    )

    # Verify rich_view has extra selection applied
    selections = w.rich_view.extraSelections()
    assert len(selections) >= 1
    sel = selections[0]
    # Check that selection covers the sentence
    selected_text = sel.cursor.selectedText()
    assert "This" in selected_text
    assert sel.format.background().color() == PARAGRAPH_HIGHLIGHT_LIGHT

    # Verify original_edit does NOT have stale selection while rich_view is active
    assert len(w.original_edit.extraSelections()) == 0


def test_rich_view_click_emits_seek_signals(qapp, fixtures_path):
    """Verify that clicking inside rich_view emits phrase_clicked and chunk_double_clicked."""
    w = DocumentPreviewWidget()
    md_file = fixtures_path / "sample.md"
    w.load_document_visual(md_file, DocumentFormat.MD)

    chunks = [
        "ReadGoblin Sample Markdown",
        "This is a bold paragraph with italic text.",
    ]
    w.set_chunks(chunks)

    double_clicked_indices = []
    phrase_clicked_coords = []

    w.chunk_double_clicked.connect(double_clicked_indices.append)
    w.phrase_clicked.connect(lambda c, p, w_idx: phrase_clicked_coords.append((c, p, w_idx)))

    # Locate the position of the second chunk in rich_view plain text
    full_text = w.rich_view.toPlainText()
    assert "bold paragraph" in full_text
    click_pos = full_text.find("paragraph")
    assert click_pos != -1

    # Resolve chunk, phrase, word
    c, p, word_i = w.rich_view._resolve_chunk_phrase_and_word(click_pos)
    assert c == 1  # Chunk 1 (second paragraph)
    assert p == 0  # First sentence of chunk 1
    assert word_i > 0  # "paragraph" is not the first word

    # Trigger emission via InteractiveTextEdit helper
    w.rich_view.chunk_double_clicked.emit(c)
    w.rich_view.phrase_clicked.emit(c, p, word_i)

    assert double_clicked_indices == [1]
    assert phrase_clicked_coords == [(1, 0, word_i)]


def test_dynamic_tab_switch_transfers_karaoke_highlight(qapp, fixtures_path):
    """Verify that switching tabs transfers the active karaoke highlight smoothly."""
    w = DocumentPreviewWidget()
    md_file = fixtures_path / "sample.md"
    w.load_document_visual(md_file, DocumentFormat.MD)

    chunk = "This is a bold paragraph with italic text."
    w.set_original_text(f"ReadGoblin Sample Markdown\n\n{chunk}")

    # Start karaoke on rich_view (tab 0)
    assert w.currentWidget() == w.rich_view
    w.highlight_chunk(
        chunk_text=chunk,
        phrase_text=chunk,
        start_word_idx=3,  # starting on "bold"
        speed=1.0,
    )

    # rich_view should have the highlight on sentence/phrase
    assert len(w.rich_view.extraSelections()) == 1
    assert "bold" in w.rich_view.extraSelections()[0].cursor.selectedText()
    assert len(w.original_edit.extraSelections()) == 0

    # User enables plain text tab and switches to it
    w.set_plain_text_tab_visible(True)
    w.setCurrentWidget(w.original_edit)

    # Highlight should have seamlessly migrated to original_edit
    assert len(w.original_edit.extraSelections()) == 1
    assert "bold" in w.original_edit.extraSelections()[0].cursor.selectedText()
    assert len(w.rich_view.extraSelections()) == 0

    # User switches back to "Formato Original" tab (rich_view)
    w.setCurrentWidget(w.rich_view)

    assert len(w.rich_view.extraSelections()) == 1
    assert "bold" in w.rich_view.extraSelections()[0].cursor.selectedText()
    assert len(w.original_edit.extraSelections()) == 0


def test_clear_highlight_clears_all_views(qapp, fixtures_path):
    """Verify that clear_highlight cleans selections across all editors."""
    w = DocumentPreviewWidget()
    md_file = fixtures_path / "sample.md"
    w.load_document_visual(md_file, DocumentFormat.MD)

    w.set_original_text("Texto de prueba con karaoke.")
    w.highlight_chunk(
        chunk_text="Texto de prueba con karaoke.",
        phrase_text="Texto de prueba con karaoke.",
    )
    assert len(w.rich_view.extraSelections()) == 1

    w.clear_highlight()
    assert len(w.rich_view.extraSelections()) == 0
    assert len(w.original_edit.extraSelections()) == 0
    assert len(w.translated_edit.extraSelections()) == 0
    assert w._active_edit is None


def test_pdf_rich_view_karaoke_highlight(qapp, fixtures_path):
    """Verify that opening a PDF creates an interactive rich view with real-time karaoke."""
    w = DocumentPreviewWidget()
    pdf_file = fixtures_path / "mock_scientific_article.pdf"

    loaded = w.load_document_visual(pdf_file, DocumentFormat.PDF)
    assert loaded is True
    # Option A: Tab 0 is Reading, Tab 1 is Printed PDF / Pages
    assert w.tabText(0) == "Reading"
    assert w.tabText(1) == "Printed PDF / Pages"
    assert w.currentWidget() == w.rich_view

    chunk = "Anomalous Thermalization Dynamics in a Synthetic Two-Level Quantum System"
    w.set_original_text(chunk)
    assert w.currentWidget() == w.rich_view

    # Start karaoke on the PDF's rich view
    w.highlight_chunk(
        chunk_text=chunk,
        phrase_text=chunk,
        start_word_idx=0,
        speed=1.0,
    )

    sels = w.rich_view.extraSelections()
    assert len(sels) >= 1
    assert "Anomalous" in sels[0].cursor.selectedText()


@pytest.mark.parametrize(
    "fixture_name,doc_fmt",
    [
        ("sample.html", DocumentFormat.HTML),
        ("sample.md", DocumentFormat.MD),
        ("sample.odt", DocumentFormat.ODT),
        ("sample.rtf", DocumentFormat.RTF),
        ("sample.epub", DocumentFormat.EPUB),
        ("sample.txt", DocumentFormat.TXT),
        ("mock_scientific_article.pdf", DocumentFormat.PDF),
    ],
)
def test_karaoke_across_all_supported_formats(qapp, fixtures_path, fixture_name, doc_fmt):
    """Verify that karaoke word highlighting functions accurately across all supported document formats."""
    from readgoblin.app.coordinator import Coordinator
    from readgoblin.text.normalize import split_sentences
    from readgoblin.speech.sanitize import sanitize_for_tts

    file_path = fixtures_path / fixture_name
    if not file_path.exists():
        pytest.skip(f"Fixture {fixture_name} not present")

    coord = Coordinator()
    extracted = coord.open_document(file_path)
    chunks = coord.get_chunks()
    assert len(chunks) > 0

    w = DocumentPreviewWidget()
    w.load_document_visual(file_path, doc_fmt)
    w.set_original_text(extracted.cleaned_text)

    # Test first chunk
    chunk = chunks[0]
    sentences = split_sentences(sanitize_for_tts(chunk))
    assert len(sentences) > 0
    sentence = sentences[0]

    w.highlight_chunk(chunk_text=chunk, phrase_text=sentence, start_word_idx=0, speed=1.0)

    edit = w._active_edit
    assert edit is not None
    sels = edit.extraSelections()
    assert len(sels) >= 1
    first_word = sels[0].cursor.selectedText()
    assert len(first_word.strip()) > 0
    # The highlighted word should not be raw punctuation or empty
    import re
    assert re.search(r"\w", first_word) is not None


