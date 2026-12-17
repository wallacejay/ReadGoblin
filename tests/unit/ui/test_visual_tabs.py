"""
Unit tests for the 'Vista Original' / 'Formato Original' visual tabs.

Verifies that rich formats (.md, .html, .rtf, .docx, .odt, .pdf) dynamically insert
a visual layout tab while preserving the clean 'Texto / Lectura' tab for TTS,
and that plain text (.txt) displays cleanly without redundant tabs.
"""

import pathlib
import pytest

from readgoblin.document.base import DocumentFormat
from readgoblin.document.rich_view import get_document_html
from readgoblin.ui.main_window import MainWindow
from readgoblin.ui.preview import DocumentPreviewWidget


def test_rich_view_converter_markdown(fixtures_path):
    md_file = fixtures_path / "sample.md"
    html_out = get_document_html(md_file, DocumentFormat.MD)
    assert html_out is not None
    assert "<h1>" in html_out or "<h2>" in html_out or "<p>" in html_out
    assert "Sample Markdown" in html_out or "Heading" in html_out or "ReadGoblin" in html_out


def test_rich_view_converter_html(fixtures_path):
    html_file = fixtures_path / "sample.html"
    html_out = get_document_html(html_file, DocumentFormat.HTML)
    assert html_out is not None
    assert "La Rebelión de los Goblins" in html_out
    assert "<script" not in html_out.lower()


def test_rich_view_converter_odt(fixtures_path):
    odt_file = fixtures_path / "sample.odt"
    html_out = get_document_html(odt_file, DocumentFormat.ODT)
    assert html_out is not None
    assert "Documento Oficial de LibreOffice" in html_out


def test_rich_view_converter_docx_tables(tmp_path):
    try:
        import docx
    except ImportError:
        pytest.skip("python-docx not installed")

    p = tmp_path / "table_preview.docx"
    d = docx.Document()
    d.add_paragraph("Header Title")
    tbl = d.add_table(2, 2)
    tbl.rows[0].cells[0].text = "H1"
    tbl.rows[0].cells[1].text = "H2"
    tbl.rows[1].cells[0].text = "D1"
    tbl.rows[1].cells[1].text = "D2"
    d.save(str(p))

    html_out = get_document_html(p, DocumentFormat.DOCX)
    assert html_out is not None
    assert "<table>" in html_out
    assert "<th>" in html_out
    assert "<td>" in html_out
    assert "H1" in html_out
    assert "D1" in html_out


def test_rich_view_converter_rtf(fixtures_path):
    rtf_file = fixtures_path / "sample.rtf"
    html_out = get_document_html(rtf_file, DocumentFormat.RTF)
    assert html_out is not None
    assert "NOTA INFORMATIVA EN TEXTO ENRIQUECIDO" in html_out


def test_preview_load_document_visual_md(qapp, fixtures_path):
    w = DocumentPreviewWidget()
    md_file = fixtures_path / "sample.md"

    loaded = w.load_document_visual(md_file, DocumentFormat.MD)
    assert loaded is True
    # Tab 0 must be Original Format
    assert w.tabText(0) in ("Original Format", "Original View")
    assert w.indexOf(w.rich_view) == 0
    # Plain text tab is hidden by default
    assert w.indexOf(w.original_edit) == -1

    # Toggle plain text tab visible
    w.set_plain_text_tab_visible(True)
    assert w.indexOf(w.original_edit) != -1
    assert "Plain Text" in w.tabText(w.indexOf(w.original_edit))

    # Toggle plain text tab off again
    w.set_plain_text_tab_visible(False)
    assert w.indexOf(w.original_edit) == -1

    # Now load a plain txt: visual tab must be cleared and original_edit is primary
    txt_file = fixtures_path / "sample.txt"
    loaded_txt = w.load_document_visual(txt_file, DocumentFormat.TXT)
    assert loaded_txt is False
    assert w.indexOf(w.rich_view) == -1
    assert w.tabText(0) == "Original"
    assert w.indexOf(w.original_edit) == 0


def test_main_window_opens_md_with_visual_tab(qapp, fixtures_path):
    win = MainWindow()
    md_file = fixtures_path / "sample.md"

    win.open_path(str(md_file))
    # Should have visual tab
    assert win.preview.indexOf(win.preview.rich_view) == 0
    assert win.preview.tabText(0) in ("Original Format", "Original View")
    # Plain text tab is hidden by default
    assert win.preview.indexOf(win.preview.original_edit) == -1

    # Toggle plain text tab via menu action
    win.action_show_plain_text.setChecked(True)
    assert win.preview.indexOf(win.preview.original_edit) != -1
    assert "Plain Text" in win.preview.tabText(win.preview.indexOf(win.preview.original_edit))

    # Open txt file: should restore regular tabs
    txt_file = fixtures_path / "sample.txt"
    win.open_path(str(txt_file))
    assert win.preview.indexOf(win.preview.rich_view) == -1
    assert win.preview.tabText(0) == "Original"

def test_plain_text_tab_in_pasted_text_mode(qapp):
    """Verify that toggling the plain text tab in pasted/raw text mode shows a secondary reading tab."""
    w = DocumentPreviewWidget()
    # Initial state: only Original tab is present
    assert w.tabText(0) == "Original"
    assert w.indexOf(w.original_edit) == 0
    assert w.indexOf(w.plain_reading_edit) == -1

    # User types or pastes text in Original
    w.original_edit.setPlainText("First paragraph here.\n\nSecond paragraph here.")

    # User toggles Show Plain Text Tab (Reading) via menu
    w.set_plain_text_tab_visible(True)
    # Original remains at Tab 0 and editable
    assert w.indexOf(w.original_edit) == 0
    assert w.tabText(0) == "Original"
    # Secondary reading tab appears
    reading_idx = w.indexOf(w.plain_reading_edit)
    assert reading_idx == 1
    assert w.tabText(reading_idx) == "Plain Text (Reading)"
    assert w.plain_reading_edit.isReadOnly() is True

    # User toggles it off
    w.set_plain_text_tab_visible(False)
    assert w.indexOf(w.plain_reading_edit) == -1
    assert w.indexOf(w.original_edit) == 0

