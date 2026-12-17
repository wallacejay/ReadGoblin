"""
Unit tests for double-click event handling, stable viewport scrolling, and word-accurate speech alignment.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PySide6.QtCore import QPointF, Qt, QEvent
from PySide6.QtGui import QMouseEvent, QTextCursor
from PySide6.QtWidgets import QApplication

# Ensure QApplication exists
app = QApplication.instance() or QApplication([])

from readgoblin.ui.main_window import MainWindow
from readgoblin.ui.preview import InteractiveTextEdit
from readgoblin.ui.workers import SpeakWorker


SAMPLE_SCIENTIFIC_TEXT = """Energy exchange in a toy model of two coupled oscillators
A. Example, B. Sample, and C. Placeholder
Department of Physics, Example Institute of Science, Example University, Exampletown, Exampleland
We study how energy moves between two weakly coupled oscillators when one of them is driven by a slow periodic force, and we compare a simple analytic estimate with a direct numerical integration of the equations of motion.
For small coupling κ ≪ ω0 the exchange period follows T ≈ 2π/κ, and the amplitude of the driven oscillator grows until the energy flows back to its partner, so the total energy E = ½(x1² + x2²) + ½ω0²(q1² + q2²) oscillates around a mean value.
A second-order expansion in κ/ω0 gives a correction that stays below one percent over the whole range of parameters we tried, while a stronger coupling quickly breaks the simple picture and mixes the two normal modes.
Near the resonance ω → ω0 the response grows like 1/|ω − ω0| until damping γ limits it, and the width of the peak scales as γ, in line with the textbook result for a single driven oscillator.
Finally, we show that a small mismatch δ between the two natural frequencies slows the exchange, giving T ≈ 2π/√(κ² + δ²), and we check this formula against the numerical runs at several values of δ.
I. INTRODUCTION
Coupled oscillators are a standard example in mechanics because they show, in a very small system, how energy can move back and forth between parts [3–5].
We consider two identical masses joined by a weak spring, described by the Hamiltonian H0 = ½(p1² + p2²) + ½ω0²(q1² + q2²) + κ q1 q2, (1) with q1, q2 the positions, p1, p2 the momenta, ω0 the natural frequency, and κ the coupling strength."""


class TestDoubleClickAndSpeechAlignment(unittest.TestCase):
    def test_double_click_emits_single_signal_and_flashes_word(self):
        """Verify that a double-click emits phrase_clicked once and creates a temporary word flash highlight."""
        edit = InteractiveTextEdit()
        edit.setPlainText("Hello world test paragraph.")
        edit.set_chunks(["Hello world test paragraph."])

        signals = []
        edit.phrase_clicked.connect(lambda c, p, w: signals.append((c, p, w)))

        pt = QPointF(20, 20)
        p1 = QMouseEvent(QEvent.Type.MouseButtonPress, pt, pt, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        r1 = QMouseEvent(QEvent.Type.MouseButtonRelease, pt, pt, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        dbl = QMouseEvent(QEvent.Type.MouseButtonDblClick, pt, pt, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        r2 = QMouseEvent(QEvent.Type.MouseButtonRelease, pt, pt, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)

        edit.mousePressEvent(p1)
        edit.mouseReleaseEvent(r1)
        edit.mouseDoubleClickEvent(dbl)
        edit.mouseReleaseEvent(r2)

        self.assertEqual(len(signals), 1, "Expected exactly 1 phrase_clicked signal from a double-click")
        self.assertEqual(len(edit._word_flash_selection), 1, "Expected 1 word flash selection created")

        # Color should match drag selection palette
        flash_sel = edit._word_flash_selection[0]
        self.assertEqual(flash_sel.format.background().color(), edit.palette().highlight().color())
        self.assertEqual(flash_sel.format.foreground().color(), edit.palette().highlightedText().color())

        # Test expiration
        edit._clear_word_flash()
        self.assertEqual(len(edit._word_flash_selection), 0, "Word flash should be cleared after timeout")
        edit.deleteLater()

    def test_scroll_to_paragraph_does_not_jump_when_already_visible(self):
        """Verify that _scroll_to_paragraph avoids scrolling if the target is already comfortably visible."""
        mw = MainWindow()
        mw.resize(1000, 700)
        mw.show()
        QApplication.processEvents()

        edit = mw.preview.original_edit
        edit.setPlainText(SAMPLE_SCIENTIFIC_TEXT * 3)
        QApplication.processEvents()

        max_scroll = edit.verticalScrollBar().maximum()
        if max_scroll > 50:
            edit.verticalScrollBar().setValue(50)
            initial_scroll = edit.verticalScrollBar().value()
            cursor = QTextCursor(edit.document())
            cursor.setPosition(100)
            cursor_rect = edit.cursorRect(cursor)

            if 40 <= cursor_rect.y() <= edit.viewport().height() - 60:
                mw.preview._scroll_to_paragraph(edit, 100)
                self.assertEqual(edit.verticalScrollBar().value(), initial_scroll)

        mw.close()
        mw.deleteLater()

    def test_speak_worker_speech_pieces_start_with_clicked_word(self):
        """Verify that SpeakWorker._get_chunk_speech_pieces begins precisely with the clicked word even on formula-dense text."""
        voice = MagicMock()
        voice.id = "mock_voice"
        voice.language = "en"
        engine_factory = MagicMock()

        chunk_with_formulas = (
            "Our toy model links one two-level atom to one light mode through the quantum Rabi "
            "Hamiltonian H0 = ωca † a + ωa σz + g σx(a + a † ), (1) where a † , a raise and lower the photon number."
        )

        from readgoblin.text.normalize import split_sentences
        raw_sentences = split_sentences(chunk_with_formulas)
        raw_words = raw_sentences[0].split()
        rabi_idx = -1
        for idx, w in enumerate(raw_words):
            if "Rabi" in w:
                rabi_idx = idx
                break
        self.assertGreaterEqual(rabi_idx, 0, "Word 'Rabi' should exist in test sentence")

        worker = SpeakWorker(
            engine_factory=engine_factory,
            voice=voice,
            chunks=[chunk_with_formulas],
            start_index=0,
            start_phrase_index=0,
            start_word_index=rabi_idx,
        )

        pieces = worker._get_chunk_speech_pieces(chunk_with_formulas, lang_code="en", is_start_chunk=True)
        self.assertGreater(len(pieces), 0, "Pieces should not be empty")

        first_piece_text = pieces[0][1]
        first_spoken_word = first_piece_text.split()[0].strip(".,:;()[]")
        self.assertEqual(first_spoken_word.lower(), "rabi", f"Expected TTS to start with 'rabi', got '{first_spoken_word}'")

    def test_word_flash_coexists_with_playback_and_search_selections(self):
        """Verify that word flash, playback sentence, and search selections coexist cleanly."""
        edit = InteractiveTextEdit()
        edit.setPlainText("First sentence with searchable words. Second sentence.")

        # Simulate playback selection
        from PySide6.QtWidgets import QTextEdit
        playback_sel = QTextEdit.ExtraSelection()
        playback_sel.cursor = edit.textCursor()
        edit._playback_selections = [playback_sel]

        # Simulate search selection
        search_sel = QTextEdit.ExtraSelection()
        search_sel.cursor = edit.textCursor()
        edit._search_selections = [search_sel]

        # Trigger word flash
        edit.flash_word_at_position(5, duration_ms=2000)

        # Extra selections must have all 3: playback + search + word_flash
        all_sels = edit.extraSelections()
        self.assertEqual(len(all_sels), 3, "Expected 3 extra selections combined")

        # After clearing word flash, playback and search should remain
        edit._clear_word_flash()
        self.assertEqual(len(edit.extraSelections()), 2, "Expected 2 extra selections after word flash cleared")
        edit.deleteLater()


if __name__ == "__main__":
    unittest.main()
