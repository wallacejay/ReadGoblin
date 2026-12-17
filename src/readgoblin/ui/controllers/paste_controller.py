"""
Paste and Text Editing Controller for ReadGoblin.

Manages:
- Direct text editing, clipboard paste detection, and debounced parsing.
- Natural paragraph chunk segmentation for raw text.
- Automatic language detection (any registered language) and voice preselection.
- Transitions between file-based read-only documents and editable paste mode.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QTimer

from readgoblin.app.state import AppState

if TYPE_CHECKING:
    from readgoblin.ui.main_window import MainWindow


class PasteController(QObject):
    """
    Orchestrates typed and pasted text lifecycle, debounced extraction, and editing locks.
    """

    def __init__(self, window: MainWindow) -> None:
        super().__init__(window)
        self.window = window

        self._is_file_document: bool = False
        self._is_internal_text_update: bool = False

        self.debounce_timer = QTimer(self)
        self.debounce_timer.setSingleShot(True)
        self.debounce_timer.setInterval(300)
        self.debounce_timer.timeout.connect(self.process_pasted_text)

        self.window.preview.original_edit.textChanged.connect(self.on_original_text_changed)

    @property
    def is_file_document(self) -> bool:
        return self._is_file_document

    @is_file_document.setter
    def is_file_document(self, value: bool) -> None:
        self._is_file_document = bool(value)

    @property
    def is_internal_text_update(self) -> bool:
        return self._is_internal_text_update

    @is_internal_text_update.setter
    def is_internal_text_update(self, value: bool) -> None:
        self._is_internal_text_update = bool(value)

    def on_original_text_changed(self) -> None:
        """Handle user typing or pasting text into the Original tab."""
        if self._is_file_document or self._is_internal_text_update:
            return
        if self.window.coord.state.state == AppState.PAUSED:
            self.window.preview.clear_highlight()
        self.debounce_timer.start(300)

    def split_pasted_paragraphs(self, text: str) -> list[str]:
        """
        Split raw pasted or typed text into natural paragraph chunks for speech synthesis.

        Purpose:
            Unlike pre-formatted documents, pasted clipboard text often has paragraphs
            separated by single newlines instead of double newlines, or consists of very
            long prose blocks. This method:
            1. Splits primarily on double newlines (standard paragraphs).
            2. For blocks with single newlines, checks sentence boundaries (including quotes/punctuation) and headings.
            3. Segments oversized blocks (>500 chars and >2 sentences) into clean 2-3 sentence chunks.
        """
        if not text or not text.strip():
            return []

        raw_blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
        if not raw_blocks:
            raw_blocks = [text.strip()]

        paragraphs: list[str] = []
        for block in raw_blocks:
            lines = [line.strip() for line in block.split("\n") if line.strip()]
            if len(lines) <= 1:
                paragraphs.append(block)
                continue

            cur_para: list[str] = [lines[0]]
            for nxt in lines[1:]:
                prev = cur_para[-1]
                prev_trimmed = prev.rstrip()

                # Terminal punctuation check: ., !, ?, …
                # Note: Colons (:) and semicolons (;) are prosodic speech boundaries for TTS, NOT visual paragraph breaks!
                prev_ended = bool(
                    re.search(r'[.!?…](?:[\"\'»”’)\s]|\[.*?\](?:\(.*?\))?)*$', prev_trimmed)
                    or re.search(r'[\"\'»”’)][.!?…]$', prev_trimmed)
                )

                # Check if previous line looked like a short headline / title
                prev_is_heading = (
                    len(prev.split()) <= 16
                    and len(prev) <= 120
                    and not prev.endswith((",", ";", "-", "–", "—"))
                    and bool(re.match(r"^[«\"“\'‘]?[A-ZÁÉÍÓÚÑ0-9¿¡#]", prev))
                )

                # Check if next line starts with bullet, number, or capital letter (even after quotes/dashes)
                nxt_clean = re.sub(r'^[«"“\'‘(\[—–-]\s*', '', nxt)
                nxt_starts_upper = bool(re.match(r"^[A-ZÁÉÍÓÚÑ0-9¿¡]", nxt_clean))
                nxt_starts_bullet = bool(re.match(r'^(?:[*•-]|\d+[.)])\s+', nxt))

                # Split whenever:
                # 1. Next line is a bullet/list item
                # 2. Previous line was a short heading and next line starts fresh
                # 3. Previous line ended with terminal punctuation and next line is a new sentence/paragraph
                should_split = False
                if nxt_starts_bullet or prev_is_heading and nxt_starts_upper:
                    should_split = True
                elif prev_ended:
                    if nxt_starts_upper or not re.match(r"^[a-záéíóúñ]", nxt):
                        should_split = True

                if should_split:
                    paragraphs.append(" ".join(cur_para))
                    cur_para = [nxt]
                else:
                    cur_para.append(nxt)

            if cur_para:
                paragraphs.append(" ".join(cur_para))

        return paragraphs if paragraphs else [text.strip()]

    def process_pasted_text(self) -> None:
        """
        Process raw pasted or typed text into an ExtractedDocument with detected language.
        """
        if self._is_file_document or self._is_internal_text_update:
            return

        raw_text = self.window.preview.original_edit.toPlainText().strip()
        if not raw_text:
            if self.window.coord.state.state in (AppState.PLAYING, AppState.PAUSED):
                self.window.on_stop()
            self.window._unsupported_alphabet = False
            self.window.lbl_status.setToolTip("")
            self.window.coord.extracted = None
            self.window.coord.position = 0
            if self.window.coord.state.state != AppState.IDLE:
                self.window.coord.state.transition(AppState.IDLE)
            self.window.lbl_name.setText("No document")
            if hasattr(self.window, "btn_clear_doc"):
                self.window.btn_clear_doc.hide()
            self.window.preview.original_edit.set_chunks([])
            self.window.playback_ctl.refresh_seek()
            self.window._refresh()
            return

        from readgoblin.document.base import (
            Document,
            DocumentFormat,
            DocumentStatus,
            ExtractedDocument,
        )
        from readgoblin.text.language import HeuristicDetector
        from readgoblin.text.languages import is_supported
        from readgoblin.text.normalize import detect_headings, normalize_text

        cleaned, warnings = normalize_text(raw_text)
        paragraphs = self.split_pasted_paragraphs(cleaned)
        detected = HeuristicDetector().detect(cleaned) or "en"
        if not is_supported(detected):
            detected = "en"

        doc = Document(
            path=Path("pasted_text.txt"),
            name="Pasted Text",
            format=DocumentFormat.TXT,
            size_bytes=len(raw_text.encode("utf-8")),
            status=DocumentStatus.PENDING,
        )
        # Check Latin character ratio for unsupported alphabet warning in pasted text
        total_letters = sum(1 for c in cleaned if c.isalpha())
        if total_letters >= 30:
            latin_letters = sum(
                1 for c in cleaned if ("a" <= c <= "z") or ("A" <= c <= "Z") or (0x00C0 <= ord(c) <= 0x024F)
            )
            ratio = latin_letters / total_letters
            if ratio < 0.20:
                self.window._unsupported_alphabet = True
                warning_msg = (
                    "WARNING: Document appears to use an unsupported alphabet. "
                    "No ReadGoblin neural voice covers this alphabet."
                )
                warnings.append(warning_msg)
                self.window.lbl_status.setToolTip(warning_msg)
            else:
                self.window._unsupported_alphabet = False
                self.window.lbl_status.setToolTip("")
        else:
            self.window._unsupported_alphabet = False
            self.window.lbl_status.setToolTip("")

        found_headings = detect_headings(paragraphs)
        extracted = ExtractedDocument(
            document=doc,
            original_text=raw_text,
            cleaned_text="\n\n".join(paragraphs),
            paragraphs=paragraphs,
            headings=[t for _, t in found_headings],
            heading_chunks=[i for i, _ in found_headings],
            reading_order=list(range(len(paragraphs))),
            warnings=warnings,
            detected_language=detected,
            selected_language=detected,
        )

        self.window.coord.extracted = extracted
        self.window.preview.original_edit.set_chunks(paragraphs)
        if hasattr(self.window.preview, "plain_reading_edit") and self.window.preview.plain_reading_edit is not None:
            self.window.preview.plain_reading_edit.setPlainText("\n\n".join(paragraphs))
            self.window.preview.plain_reading_edit.set_chunks(paragraphs)
        if self.window.coord.state.state == AppState.PAUSED:
            cursor_pos = self.window.preview.original_edit.textCursor().position()
            chunk_idx, phrase_idx, word_idx = self.window.preview.original_edit._resolve_chunk_phrase_and_word(cursor_pos)
            if chunk_idx != -1 and chunk_idx < len(paragraphs):
                self.window.coord.position = chunk_idx
                self.window.playback_ctl.active_phrase_idx = phrase_idx
                if hasattr(self.window.preview, "_last_word_idx"):
                    self.window.preview._last_word_idx = word_idx
            else:
                self.window.coord.position = min(self.window.coord.position, max(0, len(paragraphs) - 1))
        else:
            self.window.coord.position = 0

        self.window.lbl_name.setText("📋 Pasted Text")
        if hasattr(self.window, "btn_clear_doc"):
            self.window.btn_clear_doc.show()

        # Update language combo to detected language
        self.window.lang_combo.blockSignals(True)
        self.window.lang_combo.setCurrentText(detected)
        self.window.lang_combo.blockSignals(False)
        self.window._populate_voice_combo_for_current_language()

        if self.window.coord.state.state == AppState.IDLE:
            self.window.coord.state.transition(AppState.READY)

        self.window._refresh()
        self.window.playback_ctl.refresh_seek()

    def flush_pending_paste(self) -> None:
        """
        Immediately process any pending typed or pasted text if an action (play, export, translate) is triggered.
        """
        if not self._is_file_document and self.debounce_timer.isActive():
            self.debounce_timer.stop()
            self.process_pasted_text()

        if self.window.coord.extracted is None:
            if not self._is_file_document and self.window.preview.original_edit.toPlainText().strip():
                self.process_pasted_text()
