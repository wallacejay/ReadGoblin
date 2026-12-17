import pytest
from PySide6.QtWidgets import QApplication

from readgoblin.app.state import AppState
from readgoblin.ui.main_window import MainWindow
from readgoblin.ui.preview import DocumentPreviewWidget, HAS_QT_PDF


def test_preview_karaoke_highlight_and_clear(qapp):
    w = DocumentPreviewWidget()
    w.set_original_text("Paragraph one.\n\nParagraph two with specific text.\n\nParagraph three.")

    # Highlight second paragraph
    w.highlight_chunk("Paragraph two with specific text.")
    selections = w.original_edit.extraSelections()
    assert len(selections) == 1
    selected_text = selections[0].cursor.selectedText()
    assert "Paragraph two" in selected_text

    # Clear highlight
    w.clear_highlight()
    assert len(w.original_edit.extraSelections()) == 0


def test_preview_zoom_in_and_out(qapp):
    w = DocumentPreviewWidget()
    init_size = w._font_size
    w.zoom_in()
    assert w._font_size == init_size + 1
    assert w.original_edit.font().pointSize() == init_size + 1

    w.zoom_out()
    assert w._font_size == init_size
    assert w.original_edit.font().pointSize() == init_size


def test_preview_load_pdf_creates_pdf_tab_if_available(qapp, tmp_path):
    if not HAS_QT_PDF:
        pytest.skip("QtPdf not installed")

    w = DocumentPreviewWidget()
    p = tmp_path / "dummy.pdf"
    p.write_bytes(b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF")

    ok = w.load_pdf(p)
    assert ok is True
    assert w.indexOf(w.pdf_view) == 0
    assert "PDF" in w.tabText(0)


def test_main_window_keyboard_shortcuts_play_pause(qapp, tmp_path, monkeypatch):
    win = MainWindow()
    p = tmp_path / "test.txt"
    p.write_text("Hello world testing shortcuts.", encoding="utf-8")
    win.open_path(str(p))

    class FakeEngine:
        def set_speed(self, s): pass
        def start(self, t, v, s): pass
        def stop(self): pass

    monkeypatch.setattr(win, "_engine_factory_for", lambda voice: lambda: FakeEngine())

    # Trigger space shortcut: should start playing
    win.sc_space.activated.emit()
    assert win.coord.state.state == AppState.PLAYING

    # Trigger space shortcut: should pause
    win.sc_space.activated.emit()
    assert win.coord.state.state == AppState.PAUSED

    # Trigger space shortcut: should resume
    win.sc_space.activated.emit()
    assert win.coord.state.state == AppState.PLAYING

    win.on_stop()


def test_main_window_keyboard_shortcuts_navigation_and_speed(qapp, tmp_path, monkeypatch):
    win = MainWindow()
    p = tmp_path / "test.txt"
    p.write_text("Chunk 0.\n\nChunk 1.\n\nChunk 2.", encoding="utf-8")
    win.open_path(str(p))

    class FakeEngine:
        def set_speed(self, s): pass
        def start(self, t, v, s): pass
        def stop(self): pass

    monkeypatch.setattr(win, "_engine_factory_for", lambda voice: lambda: FakeEngine())

    win.preview.highlight_chunk("Chunk 0.")

    # Jump chunk forward
    win.sc_right.activated.emit()
    assert win.coord.position == 1

    win.sc_right.activated.emit()
    assert win.coord.position == 2

    # Jump chunk backward
    win.sc_left.activated.emit()
    assert win.coord.position == 1

    # Speed adjust via shortcuts
    init_speed = win.coord.speed
    win.sc_plus.activated.emit()
    assert round(win.coord.speed, 2) == round(init_speed + 0.1, 2)

    win.sc_minus.activated.emit()
    assert round(win.coord.speed, 2) == round(init_speed, 2)


def test_main_window_unified_play_pause_button_and_transport(qapp, tmp_path, monkeypatch):
    win = MainWindow()
    p = tmp_path / "song_lyrics.txt"
    p.write_text("Track 1: Introduction.\n\nTrack 2: Development.\n\nTrack 3: Outro.", encoding="utf-8")
    win.open_path(str(p))

    class FakeEngine:
        def set_speed(self, s): pass
        def start(self, t, v, s): pass
        def stop(self): pass

    monkeypatch.setattr(win, "_engine_factory_for", lambda voice: lambda: FakeEngine())

    # Initially in READY state: button says "▶ PLAY", LCD says "TXT LOADED"
    assert "PLAY" in win.btn_play_pause.text()
    assert win.lbl_status.text() in ("READY", "TXT LOADED")

    # Click PLAY -> transitions to PLAYING, button becomes "⏸ PAUSE"
    win.btn_play_pause.click()
    assert win.coord.state.state == AppState.PLAYING
    assert "PAUSE" in win.btn_play_pause.text()
    assert win.lbl_status.text() == "PLAYING"

    # Click PAUSE -> transitions to PAUSED, button toggles back to "▶ PLAY"
    win.btn_play_pause.click()
    assert win.coord.state.state == AppState.PAUSED
    assert "PLAY" in win.btn_play_pause.text()
    assert win.lbl_status.text() == "PAUSED"

    win.preview.highlight_chunk("Track 1: Introduction.")

    # Test transport buttons: NEXT and PREV
    win.btn_next.click()
    assert win.coord.position == 1
    win.btn_next.click()
    assert win.coord.position == 2
    win.btn_prev.click()
    assert win.coord.position == 1

    # Test STOP button
    win.btn_stop.click()
    assert win.coord.state.state == AppState.STOPPED
    assert win.coord.position == 0
    assert "PLAY" in win.btn_play_pause.text()

    # Click PLAY again after STOP: must restart cleanly without error
    win.btn_play_pause.click()
    assert win.coord.state.state == AppState.PLAYING
    assert "PAUSE" in win.btn_play_pause.text()
    assert win.lbl_status.text() == "PLAYING"
    assert "ERROR" not in win.lbl_status.text()

    win.btn_stop.click()
    assert win.coord.state.state == AppState.STOPPED

    # Verify backward compatibility aliases
    assert win.btn_start is win.btn_play_pause
    assert win.btn_pause is win.btn_play_pause
    assert win.btn_resume is win.btn_play_pause
    win.close()


def test_sentence_by_sentence_navigation_and_word_click(qapp, tmp_path, monkeypatch):
    win = MainWindow()
    p = tmp_path / "multi_sentence.txt"
    p.write_text(
        "First para sent 1. First para sent 2. First para sent 3.\n\n"
        "Second para sent 1. Second para sent 2.",
        encoding="utf-8",
    )
    win.open_path(str(p))

    class FakeEngine:
        def set_speed(self, s): pass
        def start(self, t, v, s): pass
        def stop(self): pass

    monkeypatch.setattr(win, "_engine_factory_for", lambda voice: lambda: FakeEngine())

    win.preview.highlight_chunk(
        "First para sent 1. First para sent 2. First para sent 3.",
        "First para sent 1.",
        phrase_idx=0,
    )
    assert win.coord.position == 0
    assert win.active_phrase_idx == 0

    # Advance sentence 1 -> sentence 2 (inside first chunk)
    win.btn_next.click()
    assert win.coord.position == 0
    assert win.active_phrase_idx == 1

    # Advance sentence 2 -> sentence 3 (inside first chunk)
    win.btn_next.click()
    assert win.coord.position == 0
    assert win.active_phrase_idx == 2

    # Advance sentence 3 -> jumps to chunk 1, sentence 0 ("punto y aparte")
    win.btn_next.click()
    assert win.coord.position == 1
    assert win.active_phrase_idx == 0

    # Advance sentence in second chunk
    win.btn_next.click()
    assert win.coord.position == 1
    assert win.active_phrase_idx == 1

    # Jump backward -> chunk 1, sentence 0
    win.btn_prev.click()
    assert win.coord.position == 1
    assert win.active_phrase_idx == 0

    # Jump backward -> jumps to chunk 0, last sentence (sentence 2, "punto y aparte" backwards)
    win.btn_prev.click()
    assert win.coord.position == 0
    assert win.active_phrase_idx == 2

    # Test word-level click seeking
    win.preview.phrase_clicked.emit(1, 0, 2)
    assert win.coord.position == 1
    assert win.active_phrase_idx == 0

    win.close()


def test_live_speed_adjustment_during_playback(qapp, tmp_path, monkeypatch):
    win = MainWindow()
    p = tmp_path / "speed_test.txt"
    p.write_text("First sentence of chunk. Second sentence of chunk.", encoding="utf-8")
    win.open_path(str(p))

    launched_speeds = []

    class FakeEngine:
        def set_speed(self, s): pass
        def start(self, t, v, s): pass
        def stop(self): pass

    def fake_launch_worker(voice, start_phrase_idx=0, start_word_idx=0):
        launched_speeds.append((win.coord.speed, start_phrase_idx, start_word_idx))
        return True

    monkeypatch.setattr(win, "_launch_worker", fake_launch_worker)

    # Start playback at 1.0x
    win.on_start()
    assert len(launched_speeds) == 1
    assert launched_speeds[-1] == (1.0, 0, 0)
    assert win.coord.state.state == AppState.PLAYING

    # Advance to phrase 1
    win.active_phrase_idx = 1

    # Adjust speed slider to 1.5x (value 15) while PLAYING
    win.slider.setValue(15)
    assert win.coord.speed == 1.5
    assert win.lbl_speed.text() == "1.5x"
    if win.playback_ctl.worker is not None:
        assert win.playback_ctl.worker.speed == 1.5

    # Verify that speech was not interrupted or relaunched from sentence start
    win._apply_live_speed()
    assert len(launched_speeds) == 1

    win.close()


def test_prev_button_restarts_or_jumps_and_skips_empty_chunks(qapp, tmp_path):
    """Test that PREV restarts current sentence mid-sentence and skips empty divider chunks on backward step."""
    import time
    win = MainWindow()
    p = tmp_path / "test_nav.txt"
    p.write_text("First paragraph.\n\n---\n\nSecond paragraph Architecture.", encoding="utf-8")
    win.open_path(str(p))

    chunks = win.coord.get_chunks()
    arch_idx = next(i for i, c in enumerate(chunks) if "Architecture" in c)

    win.seek_to_phrase(arch_idx, 0, 0)
    win.coord.state.transition(AppState.PLAYING)
    win._current_phrase_start_time = time.time() - 2.0
    win._last_prev_action_time = 0.0

    launched = []
    win._launch_worker = lambda v, start_phrase_idx=0, start_word_idx=0: launched.append((start_phrase_idx, start_word_idx))

    from PySide6.QtTest import QTest

    # Click 1: mid-sentence -> restarts current sentence from word 0 (debounced)
    win._jump_sentence(-1)
    assert win.coord.position == arch_idx
    assert win.active_phrase_idx == 0
    QTest.qWait(250)
    assert launched[-1] == (0, 0)

    # Click 2: quick succession (< 1.5s) -> jumps to previous speakable chunk, skipping '---'
    launched.clear()
    win._jump_sentence(-1)
    assert win.coord.position < arch_idx - 1  # skipped divider chunk
    win.close()


def test_preview_user_scroll_grace_period_10s(qapp):
    """Test that manual user scrolling grants a 10s grace period where auto-scroll is suspended."""
    w = DocumentPreviewWidget()
    text = "Line 1.\n\n" + "\n\n".join(f"Paragraph {i} with some sample text to scroll through." for i in range(2, 50))
    w.set_original_text(text)

    # Initial state
    assert not w._user_scrolling_active

    # User initiates manual scrolling (e.g. mouse wheel or scrollbar drag)
    w.original_edit.user_scrolled.emit()
    assert w._user_scrolling_active is True
    assert w._user_scroll_grace_timer.isActive()
    assert w._user_scroll_grace_timer.interval() == 10000

    # During karaoke ticks, auto-scroll is paused while highlight continues
    w.highlight_chunk("Paragraph 2 with some sample text to scroll through.", "Paragraph 2 with some sample text")
    assert w._user_scrolling_active is True

    # When 10s grace timer fires without further scrolling, auto-scroll re-engages
    w._on_user_scroll_grace_timeout()
    assert w._user_scrolling_active is False

    # When user scrolls again and then clicks a word/phrase to seek, grace period resets immediately
    w.original_edit.user_scrolled.emit()
    assert w._user_scrolling_active is True
    w.reset_scroll_grace()
    assert w._user_scrolling_active is False
    assert not w._user_scroll_grace_timer.isActive()

    w.close()


def test_robust_chunk_indexing_with_whitespace_and_newlines(qapp):
    """Test that chunks with newlines or spaces index reliably even when rendered in HTML."""
    from readgoblin.ui.preview import InteractiveTextEdit

    edit = InteractiveTextEdit()
    edit.setPlainText("Heading paragraph.\nSecond paragraph with multiple\nlines of text.\nFinal paragraph.")
    chunks = [
        "Heading paragraph.",
        "Second paragraph with multiple lines of text.",
        "Final paragraph.",
    ]
    edit.set_chunks(chunks)

    # All 3 chunks must have positive offsets and be in ascending order
    assert len(edit._offsets) == 3
    assert edit._offsets[0][0] == 0
    assert edit._offsets[1][0] > edit._offsets[0][1]
    assert edit._offsets[2][0] > edit._offsets[1][1]
    edit.close()


def test_preview_clear_highlight_includes_plain_reading_and_preserves_search(qapp):
    """Verify clear_highlight resets _playback_selections on plain_reading_edit and preserves search selections."""
    from PySide6.QtWidgets import QTextEdit
    from PySide6.QtGui import QTextCursor

    w = DocumentPreviewWidget()
    w.plain_reading_edit.setPlainText("Some cleaned reading text for testing.")

    # Simulate an active search selection on plain_reading_edit
    search_sel = QTextEdit.ExtraSelection()
    search_sel.cursor = QTextCursor(w.plain_reading_edit.document())
    search_sel.cursor.setPosition(0)
    search_sel.cursor.setPosition(4, QTextCursor.MoveMode.KeepAnchor)
    w.plain_reading_edit._search_selections = [search_sel]

    # Simulate an active playback selection on plain_reading_edit
    play_sel = QTextEdit.ExtraSelection()
    play_sel.cursor = QTextCursor(w.plain_reading_edit.document())
    play_sel.cursor.setPosition(5)
    play_sel.cursor.setPosition(12, QTextCursor.MoveMode.KeepAnchor)
    w.plain_reading_edit._playback_selections = [play_sel]
    w.plain_reading_edit._update_all_extra_selections()

    # Pre-condition: both selections active
    assert len(w.plain_reading_edit.extraSelections()) == 2

    # Clear highlight
    w.clear_highlight()

    # Playback selections must be empty, but search selections preserved!
    assert w.plain_reading_edit._playback_selections == []
    assert len(w.plain_reading_edit.extraSelections()) == 1
    assert w.plain_reading_edit.extraSelections()[0].cursor.selectedText() == "Some"

    w.close()
