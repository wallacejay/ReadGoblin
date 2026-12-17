"""
Unit tests for ReadGoblin search bar functionality.

Verifies:
1. Accent- and case-insensitive text search.
2. Match navigation (Next / Prev / wrapping).
3. Match count display.
4. Active and inactive match highlight rendering.
5. Coexistence with speech playback extra selections.
6. Integration with DocumentPreviewWidget and MainWindow shortcuts.
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QTextCursor
from PySide6.QtWidgets import QApplication, QTextEdit

from readgoblin.ui.main_window import MainWindow
from readgoblin.ui.preview import DocumentPreviewWidget, InteractiveTextEdit
from readgoblin.ui.search_bar import SearchBarWidget, strip_accents


def test_strip_accents_preserves_length():
    """Verify that strip_accents normalizes vowels and tildes while keeping character indices 1:1."""
    orig = "¡Rápido, veloz y con más energía en otoño!"
    stripped = strip_accents(orig)
    assert len(orig) == len(stripped)
    assert "Rapido" in stripped
    assert "mas" in stripped
    assert "energia" in stripped
    assert "otono" in stripped


def test_search_case_and_accent_insensitive(qapp):
    """
    Verify that searching 'rapido' finds 'rápido', 'Rapido', 'rápidos', etc.
    """
    edit = InteractiveTextEdit()
    sample_text = (
        "El buey rápido cruza el valle.\n"
        "Un conejo muy veloz y rápidos pensamientos.\n"
        "Rapido como el rayo, todo terminó."
    )
    edit.setPlainText(sample_text)

    search_bar = SearchBarWidget()
    search_bar.open_search(edit)

    # Search for unaccented lowercase "rapido"
    search_bar.edit_input.setText("rapido")
    assert len(search_bar._matches) == 3
    assert search_bar.lbl_counter.text() == "1 of 3"

    # Verify matching character slices
    m0_s, m0_e = search_bar._matches[0]
    m1_s, m1_e = search_bar._matches[1]
    m2_s, m2_e = search_bar._matches[2]
    assert sample_text[m0_s:m0_e] == "rápido"
    assert sample_text[m1_s:m1_e] == "rápido"
    assert sample_text[m2_s:m2_e] == "Rapido"

    # Verify extra selections in edit
    sels = edit.extraSelections()
    assert len(sels) == 3

    search_bar.close_search()
    assert len(edit.extraSelections()) == 0


def test_search_navigation_next_and_prev(qapp):
    """
    Verify Next (Down) and Prev (Up) button stepping and wrapping.
    """
    edit = InteractiveTextEdit()
    edit.setPlainText("manzana roja, manzana verde, manzana amarilla.")

    search_bar = SearchBarWidget()
    search_bar.open_search(edit)
    search_bar.edit_input.setText("manzana")

    assert len(search_bar._matches) == 3
    assert search_bar._current_index == 0
    assert search_bar.lbl_counter.text() == "1 of 3"

    # Step Next -> 2 of 3
    search_bar.find_next()
    assert search_bar._current_index == 1
    assert search_bar.lbl_counter.text() == "2 of 3"

    # Step Next -> 3 of 3
    search_bar.find_next()
    assert search_bar._current_index == 2
    assert search_bar.lbl_counter.text() == "3 of 3"

    # Step Next -> Wrap to 1 of 3
    search_bar.find_next()
    assert search_bar._current_index == 0
    assert search_bar.lbl_counter.text() == "1 of 3"

    # Step Prev -> Wrap to 3 of 3
    search_bar.find_prev()
    assert search_bar._current_index == 2
    assert search_bar.lbl_counter.text() == "3 of 3"

    # Step Prev -> 2 of 3
    search_bar.find_prev()
    assert search_bar._current_index == 1
    assert search_bar.lbl_counter.text() == "2 of 3"

    search_bar.close_search()


def test_search_empty_and_no_matches(qapp):
    """Verify clean state when query has no matches or is cleared."""
    edit = InteractiveTextEdit()
    edit.setPlainText("Texto simple sin coincidencias complejas.")

    search_bar = SearchBarWidget()
    search_bar.open_search(edit)

    # Inexistent query
    search_bar.edit_input.setText("palabra_fantasma")
    assert len(search_bar._matches) == 0
    assert search_bar.lbl_counter.text() == "0 of 0"
    assert len(edit.extraSelections()) == 0

    # Type matching then clear
    search_bar.edit_input.setText("simple")
    assert len(search_bar._matches) == 1
    assert len(edit.extraSelections()) == 1

    search_bar.edit_input.setText("")
    assert len(search_bar._matches) == 0
    assert search_bar.lbl_counter.text() == "0 of 0"
    assert len(edit.extraSelections()) == 0

    search_bar.close_search()


def test_search_coexists_with_speech_highlight(qapp):
    """
    Verify that speech playback sentence highlight and search match highlights
    peacefully coexist in the editor without clobbering each other.
    """
    preview = DocumentPreviewWidget()
    text = (
        "Primera oración de prueba. "
        "Segunda oración que contiene la palabra clave manzana. "
        "Tercera oración con otra manzana dulce."
    )
    preview.set_original_text(text)

    # 1. Simulate speech reading sentence 0
    preview.highlight_chunk(text, phrase_text="Primera oración de prueba.", phrase_idx=0)
    assert len(preview.original_edit.extraSelections()) == 1

    # 2. Open search and search for "manzana"
    preview.show_search()
    preview.search_bar.edit_input.setText("manzana")

    # There should now be 1 speech selection + 2 search selections = 3 total selections!
    sels = preview.original_edit.extraSelections()
    assert len(sels) == 3

    # 3. Speech advances to sentence 1
    preview.highlight_chunk(text, phrase_text="Segunda oración que contiene la palabra clave manzana.", phrase_idx=1)
    # Search selections must still be preserved!
    sels = preview.original_edit.extraSelections()
    assert len(sels) == 3

    # 4. Close search
    preview.search_bar.close_search()
    # Search selections removed, speech highlight remains intact!
    sels = preview.original_edit.extraSelections()
    assert len(sels) == 1
    assert "Segunda oración" in sels[0].cursor.selectedText()


def test_main_window_ctrl_f_opens_search_bar(qapp):
    """Verify that MainWindow triggers search bar on _on_action_find."""
    win = MainWindow()
    win.show()
    win.activateWindow()
    qapp.processEvents()
    assert not win.preview.search_bar.isVisible()

    win._on_action_find()
    qapp.processEvents()
    assert win.preview.search_bar.isVisible()
    assert win.preview.search_bar.edit_input.hasFocus()

    win.preview.search_bar.close_search()
    assert not win.preview.search_bar.isVisible()

    win.close()


def test_search_bar_pdf_view_navigation(qapp):
    """Verify that search bar finds words and scrolls in Printed PDF / Pages tab."""
    from pathlib import Path
    from PySide6.QtCore import QEventLoop, QTimer

    preview = DocumentPreviewWidget()
    preview.resize(800, 600)
    preview.show()
    qapp.processEvents()

    pdf_path = Path("tests/fixtures/mock_scientific_article.pdf")
    loaded = preview.load_document_visual(pdf_path)
    if not loaded or preview.pdf_view is None:
        preview.close()
        pytest.skip("PDF visual view not available or mock PDF could not be loaded")

    # Switch to 'Printed PDF / Pages' tab
    preview.setCurrentWidget(preview.pdf_view)
    qapp.processEvents()

    # Open search bar
    preview.show_search()
    assert preview.search_bar.isVisible()

    # Search for 'references' (located on page 2)
    loop = QEventLoop()
    if preview.search_bar._pdf_search_model is not None:
        preview.search_bar._pdf_search_model.countChanged.connect(loop.quit)
    QTimer.singleShot(1500, loop.quit)
    preview.search_bar.edit_input.setText("references")
    loop.exec()
    qapp.processEvents()

    # Verify counter and active result index
    assert preview.search_bar.lbl_counter.text() == "1 of 1"
    assert preview.pdf_view.currentSearchResultIndex() == 0
    # Verify scrolling occurred (page 2 is down the document)
    assert preview.pdf_view.verticalScrollBar().value() > 0

    # Search for 'thermalization' (matches on page 0)
    loop2 = QEventLoop()
    if preview.search_bar._pdf_search_model is not None:
        preview.search_bar._pdf_search_model.countChanged.connect(loop2.quit)
    QTimer.singleShot(1500, loop2.quit)
    preview.search_bar.edit_input.setText("thermalization")
    loop2.exec()
    qapp.processEvents()

    assert "of 2" in preview.search_bar.lbl_counter.text()
    assert preview.pdf_view.currentSearchResultIndex() == 0

    # Step to next match
    preview.search_bar.find_next()
    assert preview.pdf_view.currentSearchResultIndex() == 1
    assert "2 of 2" in preview.search_bar.lbl_counter.text()

    # Wrap back to match 0
    preview.search_bar.find_next()
    assert preview.pdf_view.currentSearchResultIndex() == 0

    # Close search bar
    preview.search_bar.close_search()
    assert not preview.search_bar.isVisible()
    assert preview.pdf_view.currentSearchResultIndex() == -1
    assert preview.search_bar.lbl_counter.text() == "0 of 0"

    preview.close()



def test_search_in_table_rich_document_exact_offset(qapp):
    """Verify that searching inside and after complex HTML/DOCX/ODT tables does not drift offsets."""
    edit = InteractiveTextEdit()
    html_content = (
        "<h1>Capítulo 1</h1>"
        "<table>"
        "<tr><td>Celda A1</td><td>Celda A2 con canción</td></tr>"
        "<tr><td>Celda B1</td><td>Celda B2 con solución</td></tr>"
        "</table>"
        "<p>Párrafo final con conclusión importante.</p>"
    )
    edit.setHtml(html_content)

    search_bar = SearchBarWidget()
    search_bar.open_search(edit)

    # Search for 'conclusion' (without accent) in paragraph after table
    search_bar.edit_input.setText("conclusion")
    assert search_bar.lbl_counter.text() == "1 of 1"
    assert len(search_bar._matches) == 1

    s, e = search_bar._matches[0]
    cursor = QTextCursor(edit.document())
    cursor.setPosition(s)
    cursor.setPosition(e, QTextCursor.KeepAnchor)
    assert cursor.selectedText() == "conclusión"

    # Search for 'cancion' inside table cell
    search_bar.edit_input.setText("cancion")
    assert search_bar.lbl_counter.text() == "1 of 1"
    s, e = search_bar._matches[0]
    cursor = QTextCursor(edit.document())
    cursor.setPosition(s)
    cursor.setPosition(e, QTextCursor.KeepAnchor)
    assert cursor.selectedText() == "canción"

    search_bar.close_search()
    edit.close()


def test_search_with_embedded_image_and_ufffc(qapp):
    """Verify that searching around embedded images (U+FFFC) does not cause coordinate drift."""
    edit = InteractiveTextEdit()
    html_content = (
        "<p>Texto inicial con gráfico ilustrativo "
        "<img src='dummy.png' width='16' height='16' /> "
        "y descripción posterior con éxito rotundo.</p>"
    )
    edit.setHtml(html_content)

    search_bar = SearchBarWidget()
    search_bar.open_search(edit)

    # 1. Search before the image
    search_bar.edit_input.setText("grafico")
    assert search_bar.lbl_counter.text() == "1 of 1"
    s, e = search_bar._matches[0]
    cursor = QTextCursor(edit.document())
    cursor.setPosition(s)
    cursor.setPosition(e, QTextCursor.KeepAnchor)
    assert cursor.selectedText() == "gráfico"

    # 2. Search after the image (past U+FFFC object replacement character)
    search_bar.edit_input.setText("exito")
    assert search_bar.lbl_counter.text() == "1 of 1"
    s, e = search_bar._matches[0]
    cursor.setPosition(s)
    cursor.setPosition(e, QTextCursor.KeepAnchor)
    assert cursor.selectedText() == "éxito"

    search_bar.close_search()
    edit.close()


def test_search_in_html_lists_and_cross_block_behavior(qapp):
    """
    Verify searching inside HTML lists across multiple items, and verify that
    cross-block phrases (spanning across separate list items or paragraphs) are
    intentionally isolated per block.
    """
    edit = InteractiveTextEdit()
    html_content = (
        "<ul>"
        "<li>Primera opción: manzana fresca</li>"
        "<li>Segunda opción: limón ácido</li>"
        "</ul>"
    )
    edit.setHtml(html_content)

    search_bar = SearchBarWidget()
    search_bar.open_search(edit)

    # 1. Search occurring in multiple list items
    search_bar.edit_input.setText("opcion")
    assert search_bar.lbl_counter.text() == "1 of 2"
    assert len(search_bar._matches) == 2

    # Verify first item match
    s0, e0 = search_bar._matches[0]
    cursor0 = QTextCursor(edit.document())
    cursor0.setPosition(s0)
    cursor0.setPosition(e0, QTextCursor.KeepAnchor)
    assert cursor0.selectedText() == "opción"

    # Verify second item match
    s1, e1 = search_bar._matches[1]
    cursor1 = QTextCursor(edit.document())
    cursor1.setPosition(s1)
    cursor1.setPosition(e1, QTextCursor.KeepAnchor)
    assert cursor1.selectedText() == "opción"

    # 2. Search within a specific list item past an accent
    search_bar.edit_input.setText("acido")
    assert search_bar.lbl_counter.text() == "1 of 1"
    s, e = search_bar._matches[0]
    cursor = QTextCursor(edit.document())
    cursor.setPosition(s)
    cursor.setPosition(e, QTextCursor.KeepAnchor)
    assert cursor.selectedText() == "ácido"

    # 3. Cross-block search query:
    # First verify both components individually exist in the document:
    search_bar.edit_input.setText("fresca")
    assert search_bar.lbl_counter.text() == "1 of 1"
    search_bar.edit_input.setText("Segunda")
    assert search_bar.lbl_counter.text() == "1 of 1"

    # In toPlainText(), the serializer joins items with '\n', meaning 'fresca\nSegunda'
    # was matchable in legacy plain-text find.
    # In block-based searching, blocks are semantic boundaries; queries spanning across
    # block breaks intentionally yield 0 matches.
    search_bar.edit_input.setText("fresca\nSegunda")
    assert len(search_bar._matches) == 0
    assert search_bar.lbl_counter.text() == "0 of 0"

    search_bar.close_search()
    edit.close()


def test_search_offset_divergence_demonstration(qapp):
    """
    Demonstrate that the legacy toPlainText() search logic suffers from coordinate drift
    when text contains non-BMP characters / surrogate pairs or block formatting, whereas
    the block-based search accurately highlights the target.
    """
    edit = InteractiveTextEdit()
    sample = "Mascota 📖🎙️ lector con palabra diana."
    edit.setPlainText(sample)

    # Legacy approach: toPlainText() string find
    plain = edit.toPlainText()
    old_idx = plain.find("diana")
    # In legacy logic, old_idx was applied directly to QTextCursor without UTF-16 code unit mapping:
    cursor_old = QTextCursor(edit.document())
    cursor_old.setPosition(old_idx)
    cursor_old.setPosition(old_idx + 5, QTextCursor.KeepAnchor)
    # The legacy approach drifted by 2 positions due to UTF-16 surrogate pairs in 📖 and 🎙
    assert cursor_old.selectedText() == "a dia", f"Expected drift to select 'a dia', got '{cursor_old.selectedText()}'"

    # New SearchBarWidget logic with UTF-16 code unit offset:
    search_bar = SearchBarWidget()
    search_bar.open_search(edit)
    search_bar.edit_input.setText("diana")
    assert len(search_bar._matches) == 1
    s, e = search_bar._matches[0]
    cursor_new = QTextCursor(edit.document())
    cursor_new.setPosition(s)
    cursor_new.setPosition(e, QTextCursor.KeepAnchor)
    assert cursor_new.selectedText() == "diana", f"New logic must select exact word 'diana', got '{cursor_new.selectedText()}'"
    search_bar.close_search()
    edit.close()


