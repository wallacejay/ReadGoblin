from PySide6.QtTest import QTest
from readgoblin.ui.preview import InteractiveTextEdit
from readgoblin.ui.search_bar import SearchBarWidget


def test_search_bar_debounce_collapses_rapid_keystrokes(qapp) -> None:
    """Validate that rapid keystrokes are debounced and result in a single perform_search execution."""
    edit = InteractiveTextEdit()
    edit.setPlainText("El rápido zorro marrón salta sobre el perro perezoso.")

    search_bar = SearchBarWidget()
    search_bar.open_search(edit)

    # Spy on perform_search
    original_perform = search_bar.perform_search
    calls = []

    def spy_perform():
        calls.append(search_bar.edit_input.text())
        original_perform()

    search_bar.perform_search = spy_perform

    # Rapid user keystrokes (simulating user typing fast in the UI)
    QTest.keyClicks(search_bar.edit_input, "rap")

    # Immediate check: without waiting for debounce timer, perform_search must not have run for each keystroke
    assert len(calls) == 0, f"Expected 0 immediate calls due to debounce, got {len(calls)}"
    assert search_bar._debounce_timer.isActive()

    # Fast forward: trigger timer timeout to simulate the 200 ms interval elapsed
    search_bar._debounce_timer.timeout.emit()

    # Only a single perform_search execution should have occurred for the final query
    assert len(calls) == 1, f"Expected 1 debounced call, got {len(calls)}"
    assert calls[0] == "rap"
    assert len(search_bar._matches) == 1
    assert search_bar.lbl_counter.text() == "1 of 1"

    search_bar.close_search()
    edit.close()


def test_search_bar_enter_flushes_pending_debounce_immediately(qapp) -> None:
    """Validate that pressing Enter or calling find_next flushes pending debounce without delay."""
    edit = InteractiveTextEdit()
    edit.setPlainText("Primera ocurrencia de palabra. Segunda ocurrencia de palabra.")

    search_bar = SearchBarWidget()
    search_bar.open_search(edit)

    # User types "palabra"
    QTest.keyClicks(search_bar.edit_input, "palabra")

    # Verify debounce timer is active
    assert hasattr(search_bar, "_debounce_timer") and search_bar._debounce_timer.isActive()

    # Immediate find_next (Enter) without waiting for 200 ms timer
    search_bar.find_next()

    # Must have performed search and navigated immediately to match 1
    assert not search_bar._debounce_timer.isActive()
    assert len(search_bar._matches) == 2
    assert search_bar.lbl_counter.text() == "1 of 2"

    # Subsequent find_next advances to match 2
    search_bar.find_next()
    assert search_bar.lbl_counter.text() == "2 of 2"

    # find_prev goes back to match 1
    search_bar.find_prev()
    assert search_bar.lbl_counter.text() == "1 of 2"

    search_bar.close_search()
    edit.close()


def test_search_bar_shift_enter_flushes_pending_debounce_to_last_match(qapp) -> None:
    """Validate that pressing Shift+Enter or calling find_prev flushes pending debounce to last match."""
    edit = InteractiveTextEdit()
    edit.setPlainText("Match uno. Match dos. Match tres.")

    search_bar = SearchBarWidget()
    search_bar.open_search(edit)

    # User types "Match"
    QTest.keyClicks(search_bar.edit_input, "Match")
    assert search_bar._debounce_timer.isActive()

    # Immediate find_prev (Shift+Enter) without waiting for 200 ms timer
    search_bar.find_prev()

    # Must have performed search and navigated to the last match (3 of 3)
    assert not search_bar._debounce_timer.isActive()
    assert len(search_bar._matches) == 3
    assert search_bar.lbl_counter.text() == "3 of 3"

    search_bar.close_search()
    edit.close()


def test_search_bar_open_with_selection_is_immediate(qapp) -> None:
    """Validate that opening search bar with preselected editor text executes immediately."""
    edit = InteractiveTextEdit()
    edit.setPlainText("Texto con selección inicial.")
    cursor = edit.textCursor()
    cursor.setPosition(10)
    cursor.setPosition(19, cursor.MoveMode.KeepAnchor)
    edit.setTextCursor(cursor)
    assert edit.textCursor().selectedText() == "selección"

    search_bar = SearchBarWidget()
    search_bar.open_search(edit)

    # Search must have executed immediately on open without waiting for debounce
    assert not search_bar._debounce_timer.isActive()
    assert len(search_bar._matches) == 1
    assert search_bar.lbl_counter.text() == "1 of 1"

    search_bar.close_search()
    edit.close()


def test_cumulative_utf16_offsets_exact_equivalence() -> None:
    """
    Validate that cumulative UTF-16 code unit offset precomputation produces
    100% identical results to len(text[:i].encode('utf-16-le')) // 2 across
    BMP, non-BMP (surrogate pairs), emojis, accents, and variation selectors.
    """
    test_samples = [
        "Texto plano simple sin acentos",
        "El rápido camión marrón cargó más de 100 güiras en Cañete",
        "Mascota \U0001f4d6\U0001f399\ufe0f lector con \U0001f9d1\u200d\U0001f3eb palabra diana",
        "Tabla: \ufffc celda 1 \ufffc celda 2 con símbolos € and 𐍈 Gothic letter hwair",
    ]

    for sample in test_samples:
        # Precomputed cumulative array
        utf16_offsets = [0] * (len(sample) + 1)
        cum = 0
        for i, ch in enumerate(sample):
            cum += 2 if ord(ch) > 0xFFFF else 1
            utf16_offsets[i + 1] = cum

        # Compare every single character offset against exact UTF-16 encoding
        for i in range(len(sample) + 1):
            expected = len(sample[:i].encode("utf-16-le")) // 2
            actual = utf16_offsets[i]
            assert actual == expected, (
                f"Mismatch at index {i} in sample '{sample}': expected {expected}, got {actual}"
            )
