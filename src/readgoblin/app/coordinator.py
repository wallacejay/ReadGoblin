"""
Application Coordinator for document management and reading state.

Acts as the central business logic controller, coordinating document reading,
paragraph chunking, speed settings, translation triggers, and playback position.
"""

from __future__ import annotations

import dataclasses
import pathlib
from collections.abc import Callable

from readgoblin.app.errors import (
    DocumentReadError,
    OperationCancelledError,
    TranslationError,
    TtsError,
)
from readgoblin.app.state import AppState, PlaybackStateMachine
from readgoblin.document.base import ExtractedDocument
from readgoblin.document.registry import get_reader
from readgoblin.speech.sanitize.document_profile import (
    NEUTRAL,
    DocumentProfile,
    profile_text,
    set_document_profile,
)

# Placeholder for a paragraph the reading rules keep silent: it has no speakable characters but keeps indices aligned.
SILENT_CHUNK = "\u200b"


class Coordinator:
    """
    Central controller orchestrating document lifecycle, reading position, and playback state.

    Purpose:
        Serves as the bridge between document readers, text normalization, translation,
        and user interface controls. Maintains reading progress and coordinates state machine transitions.

    Usage:
        coord = Coordinator()
        extracted = coord.open_document("paper.pdf")
        coord.start()
    """

    def __init__(self) -> None:
        """
        Initialize a new Coordinator instance with default state and parameters.

        Purpose:
            Prepares the playback state machine, zeroed position, 1.0x speed,
            and cleared document slots.

        Usage:
            coord = Coordinator()
        """
        self.state = PlaybackStateMachine()
        self._extracted: ExtractedDocument | None = None
        self.position: int = 0
        self.speed: float = 1.0
        self.translate_enabled: bool = False
        self._sections_cache: tuple[ExtractedDocument, bool, list[tuple[int, str]]] | None = None

    @property
    def extracted(self) -> ExtractedDocument | None:
        """The open document (None when there is none)."""
        return self._extracted

    @extracted.setter
    def extracted(self, value: ExtractedDocument | None) -> None:
        # Every way of opening a document (file, paste, clear) goes through here, so the speech
        # sanitizer's document profile always describes the open document.
        self._extracted = value
        set_document_profile(_profile_of(value))

    def begin_load(self) -> bool:
        """
        Transition coordinator state through LOADING to PROCESSING for document ingestion.

        Must be called on the main/GUI thread prior to launching background extraction.
        """
        if not self.state.transition(AppState.LOADING):
            self.state.force_error("Cannot load in current state.")
            return False
        self.state.transition(AppState.PROCESSING)
        return True

    def apply_extracted(self, extracted: ExtractedDocument) -> None:
        """
        Apply newly extracted document to coordinator and transition state to READY.

        Must be called on the main/GUI thread upon completion of extraction.
        """
        self._sections_cache = None
        self.extracted = extracted
        self.position = 0
        self.state.transition(AppState.READY)

    def open_document(
        self,
        path: str | pathlib.Path,
        progress_callback: Callable[[int, int], None] | None = None,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> ExtractedDocument:
        """
        Load and parse a document from disk, transitioning state through LOADING, PROCESSING, to READY.

        Purpose:
            Resolves the appropriate format reader, extracts text, builds paragraph chunks,
            and resets the reading position to the beginning.

        Usage:
            doc = coord.open_document("chapter1.pdf")

        Args:
            path: Path to the target document (.pdf, .docx, .md, .txt).
            progress_callback: Optional progress callback invoked with (current, total).
            is_cancelled: Optional cancellation probe returning True if cancelled.

        Returns:
            ExtractedDocument containing raw, cleaned text, and extracted structure.

        Raises:
            OperationCancelledError: If reading was cancelled by user.
            DocumentReadError: If the document cannot be opened or is in an invalid format.
        """
        p = pathlib.Path(path)
        if not self.begin_load():
            raise DocumentReadError(self.state.message or "Invalid state")
        try:
            reader = get_reader(p)
            import inspect

            sig = inspect.signature(reader.read)
            kwargs = {}
            if "progress_callback" in sig.parameters:
                kwargs["progress_callback"] = progress_callback
            if "is_cancelled" in sig.parameters:
                kwargs["is_cancelled"] = is_cancelled
            extracted = reader.read(p, **kwargs)
            self.apply_extracted(extracted)
            return extracted
        except OperationCancelledError:
            self.state.transition(AppState.IDLE)
            raise
        except Exception as e:
            self.state.force_error(str(e))
            raise

    def set_translate(self, enabled: bool) -> None:
        """
        Toggle translation mode on or off.

        Purpose:
            Controls whether playback and text rendering should prioritize translated text.

        Usage:
            coord.set_translate(True)

        Args:
            enabled: True to enable translation view/reading, False for original.
        """
        self.translate_enabled = enabled

    def get_translated(self) -> str | None:
        """
        Retrieve translated text if translation is enabled and available.

        Purpose:
            Provides the translated text string for UI preview or audio synthesis.

        Usage:
            text = coord.get_translated()

        Returns:
            Translated string if available and enabled, None otherwise.
        """
        if self.extracted and self.translate_enabled and self.extracted.translated_text:
            return self.extracted.translated_text
        return None

    def get_active_text(self) -> str | None:
        """
        Retrieve the currently active text (translated if enabled, otherwise original cleaned).

        Purpose:
            Determines the exact text content that should be displayed or spoken.

        Usage:
            active_content = coord.get_active_text()

        Returns:
            The active text string, or None if no document is loaded.
        """
        if self.extracted is None:
            return None
        return self.get_translated() or self.extracted.cleaned_text

    def is_translated(self) -> bool:
        """
        Check if translated text is actively selected and ready.

        Purpose:
            Quick boolean query for UI elements (e.g. status labels, tab selection).

        Usage:
            if coord.is_translated():
                print("Reading in Spanish")

        Returns:
            True if translated text is active, False otherwise.
        """
        return self.get_translated() is not None

    def set_translated(self, translated: str, target_lang: str = "es") -> None:
        """
        Store translated text into the current ExtractedDocument.

        Purpose:
            Updates the document record with newly synthesized translation from background workers.

        Usage:
            coord.set_translated("Texto traducido...", target_lang="es")

        Args:
            translated: Completed translation string.
            target_lang: Language code for the translated text (default: 'es').
        """
        if self.extracted is None:
            return
        self._sections_cache = None
        self.extracted = dataclasses.replace(
            self.extracted,
            selected_language=target_lang,
            translated_text=translated,
        )

    def clear_translation(self) -> None:
        """Drop the stored translation so the document reads in its own language again."""
        if self.extracted is None:
            return
        self._sections_cache = None
        self.translate_enabled = False
        self.extracted = dataclasses.replace(
            self.extracted,
            selected_language=self.extracted.detected_language or self.extracted.selected_language,
            translated_text=None,
        )

    def translate_current(self) -> str | None:
        """
        Synchronously translate the loaded document from English to Spanish via Argos Translate.

        Purpose:
            Performs local offline translation of the document's cleaned text.

        Usage:
            es_text = coord.translate_current()

        Returns:
            Translated string on success, or None if translation is disabled.

        Raises:
            TranslationError: If translation model is missing or translation fails.
        """
        if not self.extracted or not self.translate_enabled:
            return None
        from readgoblin.translation.argos_translator import ArgosTranslator

        t = ArgosTranslator()
        if not t.is_available():
            raise TranslationError("English→Spanish model not installed.")
        try:
            translated = t.translate(self.extracted.cleaned_text)
            self._sections_cache = None
            self.extracted = dataclasses.replace(
                self.extracted,
                selected_language="es",
                translated_text=translated,
            )
            return translated
        except Exception as e:
            raise TranslationError(str(e)) from e

    def _silenced_chunk_indices(self, chunks: list[str]) -> set[int]:
        """Chunk indices the active reading rules keep silent (bibliography, author affiliations)."""
        from readgoblin.speech.reading_options import get_reading_options

        options = get_reading_options()
        flags = (options.skip_references, options.skip_affiliations, options.skip_captions, options.skip_tables)
        if not any(flags):
            return set()
        key = (len(chunks), *flags)
        cached = getattr(self, "_silenced_cache", None)
        if cached is not None and cached[0] is self.extracted and cached[1] == key:
            return cached[2]
        from readgoblin.text.skipping import (
            find_affiliation_paragraphs,
            find_caption_paragraphs,
            find_data_table_paragraphs,
            find_reference_paragraphs,
        )

        headings = list(getattr(self.extracted, "headings", None) or [])
        heading_chunks = list(getattr(self.extracted, "heading_chunks", None) or [])
        silenced: set[int] = set()
        if options.skip_references:
            silenced |= find_reference_paragraphs(chunks, headings, heading_chunks)
        if options.skip_affiliations:
            silenced |= find_affiliation_paragraphs(chunks, headings, heading_chunks)
        if options.skip_captions:
            silenced |= find_caption_paragraphs(chunks)
        if options.skip_tables:
            silenced |= find_data_table_paragraphs(chunks)
        self._silenced_cache = (self.extracted, key, silenced)
        return silenced

    def get_chunks(self) -> list[str]:
        """
        Split the active document text into paragraph chunks.

        Purpose:
            Produces discrete narrative segments for TTS synthesis and seek-bar calculations.
            Prioritizes the structured paragraphs list from ExtractedDocument.

        Usage:
            chunks = coord.get_chunks()

        Returns:
            List of non-empty paragraph strings.
        """
        if self.extracted is None:
            return []
        if self.translate_enabled and self.extracted.translated_text:
            text = self.extracted.translated_text
            translated = [c for c in text.split("\n\n") if c.strip()] or [text]
            # Translation keeps the paragraph structure, so the original's silenced paragraphs
            # map one-to-one; when the counts differ the mapping is unknown and nothing is silenced.
            original = [p.strip() for p in (getattr(self.extracted, "paragraphs", None) or []) if p.strip()]
            if original and len(original) == len(translated):
                for i in self._silenced_chunk_indices(original):
                    translated[i] = SILENT_CHUNK
            return translated
        if getattr(self.extracted, "paragraphs", None):
            chunks = [p.strip() for p in self.extracted.paragraphs if p.strip()]
            for i in self._silenced_chunk_indices(chunks):
                chunks[i] = SILENT_CHUNK
            return chunks
        text = self.extracted.cleaned_text or ""
        return [c for c in text.split("\n\n") if c.strip()] or ([text] if text else [])

    def get_sections(self) -> list[tuple[int, str]]:
        """
        Map document chapter headings to their corresponding chunk indices.

        Purpose:
            Provides chapter markers and section names for the seek-bar timeline.

        Usage:
            sections = coord.get_sections()
            # [(0, 'Introduction'), (12, 'Methods'), ...]

        Returns:
            List of tuples of (chunk_index, section_title).
        """
        chunks = self.get_chunks()
        if not chunks or self.extracted is None:
            return []

        cached = getattr(self, "_sections_cache", None)
        is_trans = self.is_translated()
        if cached is not None and cached[0] is self.extracted and cached[1] == is_trans:
            return cached[2]

        # 1. Non-translated text: prioritize precalculated high-fidelity reader heading chunks
        if not is_trans and self.extracted.heading_chunks:
            sections = [
                (i, t)
                for i, t in zip(self.extracted.heading_chunks, self.extracted.headings, strict=False)
                if 0 <= i < len(chunks)
            ]
            if sections:
                self._sections_cache = (self.extracted, is_trans, sections)
                return sections

        # 2. Translated text: check for Markdown ATX headings in translated chunks
        if is_trans:
            import re
            md_sections: list[tuple[int, str]] = []
            for i, c in enumerate(chunks):
                first_line = c.strip().split("\n")[0].strip()
                m = re.match(r"^#{1,6}\s+(.+)$", first_line)
                if m:
                    md_sections.append((i, m.group(1).strip()))
            if md_sections:
                self._sections_cache = (self.extracted, is_trans, md_sections)
                return md_sections

        # 3. Dynamic heading detection across active chunks
        from readgoblin.text.normalize import detect_headings

        detected = [(i, t) for i, t in detect_headings(chunks) if 0 <= i < len(chunks)]
        self._sections_cache = (self.extracted, is_trans, detected)
        return detected

    def get_chunk_offsets(self) -> list[int]:
        """
        Return the cumulative character offsets for each chunk in the active document.

        Purpose:
            Enables character-weighted smooth progress calculation and intra-chunk positioning.
            Returns a list of length len(chunks) + 1 where offsets[0] == 0 and offsets[-1] == total_chars.
        """
        chunks = self.get_chunks()
        offsets = [0]
        curr = 0
        for c in chunks:
            curr += max(1, len(c))
            offsets.append(curr)
        return offsets

    def get_progress_fraction(
        self,
        chunk_idx: int,
        phrase_idx: int = 0,
        word_idx: int = 0,
        total_words_in_phrase: int = 0,
    ) -> float:
        """
        Calculate precise normalized reading progress (0.0 to 1.0) based on character volume.

        Purpose:
            Provides continuous, uniform progress scaling that accounts for paragraph length variations
            and sub-paragraph phrase/word progression, eliminating abrupt percentage jumps.
        """
        chunks = self.get_chunks()
        if not chunks:
            return 0.0
        total_chunks = len(chunks)
        if total_chunks == 1 and not chunks[0].strip():
            return 0.0

        offsets = self.get_chunk_offsets()
        total_chars = offsets[-1]
        if total_chars <= 0:
            return 0.0

        chunk_idx = max(0, min(total_chunks - 1, chunk_idx))
        chunk_start_char = offsets[chunk_idx]
        chunk_end_char = offsets[chunk_idx + 1]
        chunk_len = chunk_end_char - chunk_start_char

        # Calculate intra-chunk offset if phrase/word info is available
        intra_chunk_offset = 0.0
        from readgoblin.text.normalize import split_sentences
        sentences = split_sentences(chunks[chunk_idx])
        if sentences and 0 <= phrase_idx < len(sentences):
            prev_sentence_len = sum(len(s) for s in sentences[:phrase_idx])
            curr_sentence = sentences[phrase_idx]
            phrase_sub_offset = 0.0
            if total_words_in_phrase > 0 and word_idx > 0:
                word_frac = min(1.0, max(0.0, word_idx / total_words_in_phrase))
                phrase_sub_offset = word_frac * len(curr_sentence)
            intra_chunk_offset = prev_sentence_len + phrase_sub_offset

        intra_chunk_offset = min(float(chunk_len), max(0.0, intra_chunk_offset))
        current_char = chunk_start_char + intra_chunk_offset
        return min(1.0, max(0.0, current_char / total_chars))

    def fraction_to_position(self, fraction: float) -> tuple[int, int, int]:
        """
        Map a normalized progress fraction (0.0 to 1.0) back to (chunk_idx, phrase_idx, word_idx).

        Purpose:
            Translates seek bar scrubbing percentages into the exact paragraph, sentence,
            and word offset for seamless playback seeking.
        """
        chunks = self.get_chunks()
        if not chunks:
            return (0, 0, 0)
        fraction = min(1.0, max(0.0, float(fraction)))
        offsets = self.get_chunk_offsets()
        total_chars = offsets[-1]
        target_char = fraction * total_chars

        # Find target chunk
        chunk_idx = 0
        for i in range(len(chunks)):
            if offsets[i + 1] > target_char or i == len(chunks) - 1:
                chunk_idx = i
                break

        # Find phrase and word within target chunk
        from readgoblin.text.normalize import split_sentences
        sentences = split_sentences(chunks[chunk_idx])
        phrase_idx = 0
        word_idx = 0
        if sentences:
            char_in_chunk = target_char - offsets[chunk_idx]
            acc = 0
            for p_i, s in enumerate(sentences):
                s_len = len(s)
                if acc + s_len > char_in_chunk or p_i == len(sentences) - 1:
                    phrase_idx = p_i
                    rem = char_in_chunk - acc
                    words = s.split()
                    if words and s_len > 0:
                        word_frac = min(1.0, max(0.0, rem / s_len))
                        word_idx = int(word_frac * len(words))
                    break
                acc += s_len

        return (chunk_idx, phrase_idx, word_idx)

    def get_section_fractions(self) -> list[tuple[float, str]]:
        """
        Return section headings with exact character-weighted timeline fractions (0.0 to 1.0).

        Purpose:
            Places timeline tick marks at their true proportional location on the seek bar.
        """
        sections = self.get_sections()
        if not sections:
            return []
        chunks = self.get_chunks()
        if not chunks:
            return []
        offsets = self.get_chunk_offsets()
        total_chars = offsets[-1]
        if total_chars <= 0:
            return []
        result = []
        for chunk_idx, title in sections:
            if 0 <= chunk_idx < len(chunks):
                frac = min(1.0, max(0.0, offsets[chunk_idx] / total_chars))
                result.append((frac, title))

        # Minimum visual distance clamping (at least 2% / 0.02 spacing between consecutive ticks)
        if not result:
            return []
        clamped = [result[0]]
        for frac, title in result[1:]:
            if (frac - clamped[-1][0]) >= 0.02:
                clamped.append((frac, title))
        return clamped

    def advance(self) -> None:
        """
        Advance the reading position index by one chunk.

        Purpose:
            Moves playback forward sequentially. Automatically transitions to FINISHED
            when the last chunk is completed.

        Usage:
            coord.advance()
        """
        self.position += 1
        if self.position >= len(self.get_chunks()):
            self.state.transition(AppState.FINISHED)

    def start(self, tts_engine=None) -> None:
        """
        Initiate playback, transitioning the state machine to PLAYING.

        Purpose:
            Validates document readiness and optionally invokes the speech engine directly.

        Usage:
            coord.start()

        Args:
            tts_engine: Optional TTS engine instance to speak the first chunk immediately.

        Raises:
            TtsError: If no document is loaded or current state cannot transition to PLAYING.
        """
        if self.extracted is None:
            raise TtsError("No document loaded.")
        if self.state.state in (AppState.STOPPED, AppState.IDLE) or self.state.state == AppState.ERROR and self.extracted is not None:
            self.state.transition(AppState.READY)
        if not self.state.transition(AppState.PLAYING):
            if self.state.state == AppState.PAUSED:
                self.state.transition(AppState.PLAYING)
                return
            raise TtsError(f"Cannot start from {self.state.state}")
        chunks = self.get_chunks()
        if self.position >= len(chunks):
            self.position = 0
        if tts_engine is not None:
            from readgoblin.speech.base import Voice

            voice = Voice(id="default", name="Default", language=self.extracted.selected_language, engine="auto")
            tts_engine.start(chunks[self.position], voice, self.speed)

    def pause(self) -> None:
        """
        Pause playback, preserving the current chunk and word position.

        Purpose:
            Transitions the state machine to PAUSED without altering `self.position`.

        Usage:
            coord.pause()
        """
        self.state.transition(AppState.PAUSED)

    def resume(self) -> None:
        """
        Resume playback from the paused state.

        Purpose:
            Transitions state from PAUSED to PLAYING.

        Usage:
            coord.resume()
        """
        self.state.transition(AppState.PLAYING)

    def stop(self) -> None:
        """
        Stop playback completely and reset reading position to the start.

        Purpose:
            Transitions state to STOPPED and resets `self.position` to 0.

        Usage:
            coord.stop()
        """
        self.state.transition(AppState.STOPPED)
        self.position = 0

    def set_speed(self, speed: float) -> None:
        """
        Update the playback speech rate multiplier, clamped between 0.5x and 2.0x.

        Purpose:
            Controls speech synthesis pacing.

        Usage:
            coord.set_speed(1.2)

        Args:
            speed: Float rate multiplier (e.g. 1.0 is normal speed).
        """
        self.speed = max(0.5, min(2.0, speed))


def _profile_of(extracted: ExtractedDocument | None) -> DocumentProfile:
    """Document profile of ``extracted`` from its paragraphs (or cleaned text); NEUTRAL when there is none."""
    if extracted is None:
        return NEUTRAL
    paragraphs = getattr(extracted, "paragraphs", None)
    if isinstance(paragraphs, list) and paragraphs:
        text = "\n\n".join(p for p in paragraphs if isinstance(p, str))
    else:
        text = getattr(extracted, "cleaned_text", "")
    return profile_text(text) if isinstance(text, str) else NEUTRAL
