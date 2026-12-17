"""
Asynchronous background worker threads for ReadGoblin.

Provides QThread implementations for document extraction, batch translation,
speech synthesis, and audio file export to keep the UI responsive.
"""

from __future__ import annotations

import concurrent.futures
import contextlib
import logging
import pathlib
import threading
from typing import Any

from PySide6.QtCore import QThread, Signal

from readgoblin.speech.sanitize import sanitize_for_tts
from readgoblin.speech.sanitize.document_profile import get_document_profile
from readgoblin.text.languages import speech_language
from readgoblin.text.normalize import split_sentences

logger = logging.getLogger(__name__)


class ExtractWorker(QThread):
    """
    Background worker for loading and parsing document files.

    Purpose:
        Offloads document reading and text normalization from disk to a background thread,
        preventing the UI from freezing when opening large multi-page PDFs or DOCX files.

    Signals:
        finished_text: Emitted with the ExtractedDocument instance upon successful parsing.
        progress: Emitted with (current_page, total_pages) during extraction.
        failed: Emitted with an error description string if reading fails.
        cancelled: Emitted if extraction was stopped by user request.

    Usage:
        worker = ExtractWorker("thesis.pdf", coord=coordinator)
        worker.progress.connect(on_progress)
        worker.finished_text.connect(on_doc_loaded)
        worker.start()
    """

    finished_text = Signal(object)
    progress = Signal(int, int)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, path: str | pathlib.Path, coord: object | None = None) -> None:
        """
        Initialize the extraction worker with the target file path and optional coordinator.

        Args:
            path: Absolute or relative path to the document file.
            coord: Optional Coordinator instance to update application state via main thread signals.
        """
        super().__init__()
        self.path = pathlib.Path(path)
        self.coord = coord
        self._cancelled = False
        if self.coord is not None:
            self.finished_text.connect(self._apply_to_coord)
            self.cancelled.connect(self._on_cancelled_coord)
            self.failed.connect(self._on_failed_coord)

    def _apply_to_coord(self, extracted: Any) -> None:
        if self.coord is not None and hasattr(self.coord, "apply_extracted"):
            try:
                self.coord.apply_extracted(extracted)
            except Exception:
                pass

    def _on_cancelled_coord(self) -> None:
        if self.coord is not None and hasattr(self.coord, "state"):
            try:
                from readgoblin.app.state import AppState

                if self.coord.state.state != AppState.IDLE:
                    self.coord.state.transition(AppState.IDLE)
            except Exception:
                pass

    def _on_failed_coord(self, err_msg: str) -> None:
        if self.coord is not None and hasattr(self.coord, "state"):
            try:
                self.coord.state.force_error(err_msg)
            except Exception:
                pass

    def start(self, priority: QThread.Priority = QThread.Priority.InheritPriority) -> None:
        """Begin extraction, transitioning coordinator state on the calling thread if attached."""
        if self.coord is not None and hasattr(self.coord, "begin_load"):
            try:
                self.coord.begin_load()
            except Exception:
                pass
        super().start(priority)

    def cancel(self) -> None:
        """
        Signal the worker to halt extraction and exit early.

        Usage:
            worker.cancel()
        """
        self._cancelled = True

    request_stop = cancel

    def is_cancelled(self) -> bool:
        """Return True if cancellation has been requested."""
        return self._cancelled

    def run(self) -> None:
        """
        Execute document extraction in the background thread.

        Purpose:
            Resolves the format reader, reads text content, and emits result signals.
            Pure document parsing: does not mutate coordinator or GUI state directly.
        """
        try:
            import inspect

            from readgoblin.app.errors import OperationCancelledError
            from readgoblin.document.registry import get_reader

            def progress_cb(cur: int, tot: int) -> None:
                if not self._cancelled:
                    self.progress.emit(cur, tot)

            def is_canc() -> bool:
                return self._cancelled

            reader = get_reader(self.path)
            sig = inspect.signature(reader.read)
            kwargs = {}
            if "progress_callback" in sig.parameters:
                kwargs["progress_callback"] = progress_cb
            if "is_cancelled" in sig.parameters:
                kwargs["is_cancelled"] = is_canc
            extracted = reader.read(self.path, **kwargs)

            if self._cancelled:
                self.cancelled.emit()
                return

            self.finished_text.emit(extracted)
        except Exception as e:
            from readgoblin.app.errors import OperationCancelledError

            if isinstance(e, OperationCancelledError) or self._cancelled:
                self.cancelled.emit()
            else:
                self.failed.emit(str(e))


def split_translation_units(text: str, max_chars: int = 800) -> list[list[str]]:
    """
    Split text into paragraphs, each as a list of pieces of at most ``max_chars`` characters.

    Purpose:
        Translation must keep one translated paragraph per source paragraph (so reading rules,
        highlighting and the seek bar line up with the original). A long paragraph is cut at
        sentence boundaries into several pieces that the worker translates one by one and
        re-joins with a space.
    """
    from readgoblin.text.normalize import split_sentences
    from readgoblin.translation.argos_translator import collapse_spaced_letters

    text = collapse_spaced_letters(text)
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    units: list[list[str]] = []
    for p in paragraphs:
        if len(p) <= max_chars:
            units.append([p])
            continue
        pieces: list[str] = []
        cur: list[str] = []
        cur_len = 0
        for sentence in split_sentences(p):
            if cur_len + len(sentence) + 1 > max_chars and cur:
                pieces.append(" ".join(cur))
                cur, cur_len = [sentence], len(sentence)
            else:
                cur.append(sentence)
                cur_len += len(sentence) + 1
        if cur:
            pieces.append(" ".join(cur))
        units.append(pieces or [p])
    return units


def batch_text_for_translation(text: str, max_chars: int = 800) -> list[str]:
    """
    Partition text into bounded sentence-preserved batches for translation.

    Purpose:
        Argos Translate can degrade or crash on large paragraphs. This helper groups
        paragraphs and sentences into clusters of at most `max_chars` characters,
        preserving paragraph boundaries (\\n\\n) and punctuation.

    Usage:
        batches = batch_text_for_translation(full_document_text, max_chars=800)

    Args:
        text: Full document text string to translate.
        max_chars: Upper character limit per batch (default 800).

    Returns:
        List of batch strings.
    """
    from readgoblin.text.normalize import split_sentences
    from readgoblin.translation.argos_translator import collapse_spaced_letters

    text = collapse_spaced_letters(text)
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    if not paragraphs:
        return [text] if text.strip() else []

    items: list[str] = []
    for p in paragraphs:
        if len(p) <= max_chars:
            items.append(p)
        else:
            sentences = split_sentences(p)
            cur: list[str] = []
            cur_len = 0
            for s in sentences:
                if cur_len + len(s) + 1 > max_chars and cur:
                    items.append(" ".join(cur))
                    cur = [s]
                    cur_len = len(s)
                else:
                    cur.append(s)
                    cur_len += len(s) + 1
            if cur:
                items.append(" ".join(cur))

    batches: list[str] = []
    current_group: list[str] = []
    current_len = 0
    for item in items:
        if current_len + len(item) + 2 > max_chars and current_group:
            batches.append("\n\n".join(current_group))
            current_group = [item]
            current_len = len(item)
        else:
            current_group.append(item)
            current_len += len(item) + 2
    if current_group:
        batches.append("\n\n".join(current_group))

    return batches or [text]


class TranslateWorker(QThread):
    """
    Background worker executing offline batch translation.

    Purpose:
        Translates text in chunks without freezing the UI, emitting progress updates
        as each batch finishes.

    Signals:
        finished_text: Emitted with the full joined translated text string.
        progress: Emitted with (current_batch_index, total_batches).
        failed: Emitted with an error message string if translation fails.

    Usage:
        worker = TranslateWorker(english_text)
        worker.progress.connect(update_progress_bar)
        worker.finished_text.connect(display_translated)
        worker.start()
    """

    finished_text = Signal(str)
    progress = Signal(int, int)
    failed = Signal(str)

    def __init__(self, text: str, source_lang: str = "en", target_lang: str = "es") -> None:
        """
        Initialize the translation worker with source text and language pair.

        Args:
            text: Text to translate.
            source_lang: Source language code (e.g. 'en' or 'es').
            target_lang: Target language code (e.g. 'es' or 'en').
        """
        super().__init__()
        self.text = text
        self.source_lang = source_lang
        self.target_lang = target_lang
        self._cancelled = False

    def cancel(self) -> None:
        """
        Signal the worker to halt batch translation and exit early.

        Usage:
            worker.cancel()
        """
        self._cancelled = True

    request_stop = cancel

    def run(self) -> None:
        """
        Iterate over translation batches, emitting progress and assembling the result.

        Purpose:
            Checks for model availability, translates each batch using ArgosTranslator,
            and emits the combined translated text.
        """
        try:
            from readgoblin.translation.argos_translator import ArgosTranslator

            try:
                t = ArgosTranslator(source_lang=self.source_lang, target_lang=self.target_lang)
            except TypeError:
                t = ArgosTranslator()

            if not t.is_available():
                msg = (
                    "English→Spanish model not installed."
                    if (self.source_lang == "en" and self.target_lang == "es")
                    else f"{self.source_lang.upper()}→{self.target_lang.upper()} model not installed."
                )
                self.failed.emit(msg)
                return
            from readgoblin.app.processing_cache import make_key, shared_cache
            from readgoblin.translation.argos_translator import (
                TRANSLATION_CODE_VERSION,
                installed_models_fingerprint,
            )

            # Pieces translated before (this document again, or an interrupted run) come from the disk cache.
            cache = shared_cache()
            models = installed_models_fingerprint() if cache.enabled else ""
            units = split_translation_units(self.text)
            if not units:
                units = [[self.text]]
            total = sum(len(pieces) for pieces in units)
            done_pieces = 0
            out: list[str] = []
            for pieces in units:
                translated_pieces: list[str] = []
                for piece in pieces:
                    if self._cancelled:
                        return
                    done_pieces += 1
                    self.progress.emit(done_pieces, total)
                    key = make_key(
                        "translation", TRANSLATION_CODE_VERSION, models, self.source_lang, self.target_lang, piece
                    )
                    translated = cache.get(key)
                    if translated is None:
                        translated = t.translate(piece).strip()
                        cache.put(key, translated)
                    translated_pieces.append(translated)
                # One translated paragraph per source paragraph; never an empty or split one.
                paragraph = " ".join(x for x in translated_pieces if x)
                paragraph = "\n".join(line.strip() for line in paragraph.split("\n\n") if line.strip())
                out.append(paragraph or " ".join(pieces))
            if self._cancelled:
                return
            self.finished_text.emit("\n\n".join(out))
        except Exception as e:
            if not self._cancelled:
                self.failed.emit(str(e))


class _ChunkFailed(Exception):
    """Internal exception raised when speech synthesis fails for a specific chunk."""


class PrefetchQueue:
    """
    Thread-safe prefetch queue for background speech synthesis.
    Guarantees strict atomicity on internal dictionary operations
    without holding locks during I/O or inference waits (fut.result).
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tasks: dict[tuple[str, float, str], concurrent.futures.Future] = {}

    def pop(self, key: tuple[str, float, str]) -> concurrent.futures.Future | None:
        with self._lock:
            return self._tasks.pop(key, None)

    def prune(self, valid_keys: set[tuple[str, float, str]]) -> list[concurrent.futures.Future]:
        to_cancel: list[concurrent.futures.Future] = []
        with self._lock:
            for old_k in list(self._tasks.keys()):
                if old_k not in valid_keys:
                    fut = self._tasks.pop(old_k, None)
                    if fut is not None:
                        to_cancel.append(fut)
        return to_cancel

    def ensure(self, key: tuple[str, float, str], submit_fn: Any) -> bool:
        with self._lock:
            if key not in self._tasks:
                self._tasks[key] = submit_fn()
                return True
            return False

    def clear(self) -> list[concurrent.futures.Future]:
        with self._lock:
            to_cancel = list(self._tasks.values())
            self._tasks.clear()
        return to_cancel

    def __len__(self) -> int:
        with self._lock:
            return len(self._tasks)

    def __contains__(self, key: Any) -> bool:
        with self._lock:
            return key in self._tasks

    def __getitem__(self, key: Any) -> Any:
        with self._lock:
            return self._tasks[key]

    def __setitem__(self, key: Any, val: Any) -> None:
        with self._lock:
            self._tasks[key] = val

    def keys(self) -> list[Any]:
        with self._lock:
            return list(self._tasks.keys())

    def values(self) -> list[Any]:
        with self._lock:
            return list(self._tasks.values())

    def items(self) -> list[tuple[Any, Any]]:
        with self._lock:
            return list(self._tasks.items())


class SpeakWorker(QThread):
    """
    Background worker synthesizing and speaking document paragraphs sequentially.

    Purpose:
        Manages speech synthesis in a separate thread so audio playback and UI rendering
        (such as word-by-word karaoke highlighting) run concurrently with high responsiveness.

    Signals:
        chunk_started: Emitted with (chunk_index, chunk_text) when beginning a paragraph.
        phrase_started: Emitted with (chunk_idx, phrase_idx, phrase_text, start_word_idx, duration_sec)
                        when audio playback of a specific sentence starts.
        chunk_done: Emitted with (chunk_index) when a paragraph finishes playing.
        finished_all: Emitted when the entire document has been read.
        skipped: Emitted with a list of chunk indices that failed to synthesize.
        failed: Emitted with an error message string on fatal engine errors.

    Usage:
        worker = SpeakWorker(engine_factory, voice, chunks, start_index=0, speed=1.0)
        worker.phrase_started.connect(on_phrase_started)
        worker.start()
    """

    chunk_started = Signal(int, str)
    phrase_started = Signal(int, int, str, int, float)
    chunk_done = Signal(int)
    finished_all = Signal()
    skipped = Signal(list)
    failed = Signal(str)

    def __init__(
        self,
        engine_factory,
        voice,
        chunks: list[str],
        start_index: int = 0,
        speed: float = 1.0,
        volume: float = 1.0,
        start_phrase_index: int = 0,
        start_word_index: int = 0,
        document_lang: str | None = None,
    ) -> None:
        """
        Initialize the speech worker with playback parameters.

        Args:
            engine_factory: Callable returning a clean TTS engine instance.
            voice: Voice model descriptor.
            chunks: List of document paragraph chunks.
            start_index: Paragraph chunk index to begin playing from.
            speed: Initial playback rate multiplier.
            volume: Audio gain from 0.0 to 1.0.
            start_phrase_index: Sentence index within the starting chunk.
            start_word_index: Word index within the starting sentence.
            document_lang: Language detected for the document, used when the voice declares none.
        """
        super().__init__()
        # The open document's profile, fixed for this run even if another document is opened meanwhile.
        self.profile = get_document_profile()
        # Reading rules follow the voice's language; a voice without one uses the document's (else English).
        self.document_lang = document_lang
        self.engine_factory = engine_factory
        self.engine = None
        self.voice = voice
        self.chunks = chunks
        self.start_index = start_index
        self.index = start_index
        self.speed = speed
        self.volume = volume
        self.start_phrase_index = start_phrase_index
        self.start_word_index = start_word_index
        self._stop = False
        self._prefetch_executor = None
        self._prefetch_queue = PrefetchQueue()
        self._prefetch_tasks = self._prefetch_queue
        self.prefetch_depth: int = 2

    def _clear_prefetch(self) -> None:
        """Cancel and purge all pending background synthesis tasks."""
        for fut in self._prefetch_queue.clear():
            with contextlib.suppress(Exception):
                fut.cancel()

    def _get_upcoming_pieces(
        self,
        current_p_idx: int,
        speech_pieces: list[tuple[int, str, int]],
        lang_code: str,
        depth: int = 2,
    ) -> list[str]:
        """
        Collect up to `depth` upcoming sentence pieces across active and subsequent chunks.

        Purpose:
            Supplies the depth-2 sequential prefetch pipeline so future sentences
            are warm and synthesized in memory before audio playback reaches them.
        """
        upcoming: list[str] = []
        for idx in range(current_p_idx + 1, len(speech_pieces)):
            text = speech_pieces[idx][1]
            if text and text.strip():
                upcoming.append(text)
                if len(upcoming) >= depth:
                    return upcoming

        c_idx = self.index + 1
        while c_idx < len(self.chunks) and len(upcoming) < depth:
            try:
                next_chunk = self.chunks[c_idx]
                future_pieces = self._get_chunk_speech_pieces(next_chunk, lang_code, is_start_chunk=False)
                for _, piece_text, _ in future_pieces:
                    if piece_text and piece_text.strip():
                        upcoming.append(piece_text)
                        if len(upcoming) >= depth:
                            return upcoming
            except Exception:
                pass
            c_idx += 1

        return upcoming

    def _get_chunk_speech_pieces(
        self, chunk: str, lang_code: str, is_start_chunk: bool
    ) -> list[tuple[int, str, int]]:
        """
        Produce speech pieces for a chunk with (raw_phrase_idx, piece_text, start_word_idx).

        Ensures that when seeking into a phrase with start_word_idx > 0, the phrase is sliced
        on raw text first before sanitization, so that TTS expansion of symbols/formulas never
        shifts the starting spoken word.
        """

        raw_sentences = split_sentences(chunk)
        if not raw_sentences:
            return []

        pieces_info: list[tuple[int, str, int]] = []
        for p_idx, s in enumerate(raw_sentences):
            if is_start_chunk and p_idx < self.start_phrase_index:
                continue

            cur_start_w = self.start_word_index if (is_start_chunk and p_idx == self.start_phrase_index) else 0
            if cur_start_w > 0:
                words = s.split()
                if cur_start_w < len(words):
                    tail = " ".join(words[cur_start_w:])
                    sub_pieces = split_sentences(sanitize_for_tts(tail, lang=lang_code, profile=self.profile))
                    for i, sp in enumerate(sub_pieces):
                        if any(ch.isalnum() for ch in sp):
                            pieces_info.append((p_idx, sp, cur_start_w if i == 0 else 0))
                continue

            sub_pieces = split_sentences(sanitize_for_tts(s, lang=lang_code, profile=self.profile))
            for sp in sub_pieces:
                if any(ch.isalnum() for ch in sp):
                    pieces_info.append((p_idx, sp, 0))

        return pieces_info

    def request_stop(self) -> None:
        """
        Request the speech worker to abort synthesis and halt current audio.

        Usage:
            worker.request_stop()
        """
        self._stop = True
        self._clear_prefetch()
        if self._prefetch_executor is not None:
            with contextlib.suppress(Exception):
                self._prefetch_executor.shutdown(wait=False, cancel_futures=True)
            self._prefetch_executor = None
        if self.engine is not None:
            with contextlib.suppress(Exception):
                self.engine.stop()

    cancel = request_stop

    def set_volume(self, volume: float) -> None:
        """
        Update volume on the active speech engine.

        Args:
            volume: Float gain from 0.0 to 1.0.
        """
        self.volume = max(0.0, min(1.0, float(volume)))
        if self.engine is not None and hasattr(self.engine, "set_volume"):
            with contextlib.suppress(Exception):
                self.engine.set_volume(self.volume)

    def update_chunks(self, chunks: list[str]) -> bool:
        """
        Swap in a re-evaluated paragraph list while playing (e.g. after the reading rules changed).

        Silencing replaces paragraphs in place, so the count must match; the list is otherwise ignored.
        Prefetched audio was synthesized under the previous rules and is discarded. The paragraph that
        is being spoken is not interrupted: the change applies from the next paragraph on.

        Returns:
            True when the new list was applied.
        """
        if len(chunks) != len(self.chunks):
            return False
        self.chunks = chunks
        self._clear_prefetch()
        return True

    def set_speed(self, speed: float) -> None:
        """
        Update playback speed for subsequent phrases on the active speech engine.

        Args:
            speed: Playback rate multiplier (0.5 to 2.0).
        """
        self.speed = max(0.5, min(2.0, float(speed)))
        self._clear_prefetch()
        if self.engine is not None and hasattr(self.engine, "set_speed"):
            with contextlib.suppress(Exception):
                self.engine.set_speed(self.speed)

    def _speak_piece(
        self,
        piece: str,
        on_playback_start=None,
        lead_in_ms: int | None = None,
        pre_synthesized_wav: bytes | None = None,
    ) -> bool:
        """
        Speak an individual sentence piece using the engine, forwarding playback start signals.

        Args:
            piece: Sanitized sentence string to speak.
            on_playback_start: Callback fired when speech output starts.
            lead_in_ms: Optional lead-in silence in ms (e.g. 10ms continuous clause, 100ms sentence, 220ms cold start).
            pre_synthesized_wav: Optional pre-synthesized WAV byte data from background pipeline.

        Returns:
            True on successful speech, False on error.
        """
        import inspect

        assert self.engine is not None
        try:
            self.engine.set_speed(self.speed)
        except Exception as e:
            logger.warning("[SpeakWorker] set_speed failed: %s", e)
        try:
            if hasattr(self.engine, "set_volume"):
                self.engine.set_volume(self.volume)
        except Exception as e:
            logger.warning("[SpeakWorker] set_volume failed: %s", e)

        # 1. Play pre-synthesized WAV if available and engine supports play_wav
        if pre_synthesized_wav and hasattr(self.engine, "play_wav"):
            try:
                dur = self.engine._wav_duration(pre_synthesized_wav) if hasattr(self.engine, "_wav_duration") else 0.0
                sig = inspect.signature(self.engine.play_wav)
                kwargs = {}
                if "lead_in_ms" in sig.parameters:
                    kwargs["lead_in_ms"] = lead_in_ms
                self.engine.play_wav(pre_synthesized_wav, on_playback_start=on_playback_start, duration=dur, **kwargs)
                return True
            except Exception as e:
                logger.warning(f"[SpeakWorker] Direct play_wav error: {e}, falling back to start()")

        # 2. Standard synthesis & playback via engine.start
        try:
            sig = inspect.signature(self.engine.start)
            kwargs = {}
            if "on_playback_start" in sig.parameters:
                kwargs["on_playback_start"] = on_playback_start
            else:
                if on_playback_start is not None:
                    try:
                        on_playback_start(0.0)
                    except Exception:
                        pass
            if "lead_in_ms" in sig.parameters:
                kwargs["lead_in_ms"] = lead_in_ms
            self.engine.start(piece, self.voice, self.speed, **kwargs)
        except Exception as e:
            is_stopped = self._stop
            try:
                from readgoblin.speech.piper_engine import _Stopped as _PiperStopped
                if isinstance(e, _PiperStopped):
                    is_stopped = True
            except Exception:
                pass
            if is_stopped:
                logger.debug(f"[SpeakWorker] TTS playback/synthesis cancelled: {e}")
                return False

            msg = f"[SpeakWorker] TTS engine error ({type(self.engine).__name__}): {e}"
            logger.error(msg, exc_info=True)
            from readgoblin.app.errors import TtsError

            # A TtsError already explains the problem to the user; other errors keep the technical text.
            self.failed.emit(str(e) if isinstance(e, TtsError) else msg)
            return False
        return True

    def run(self) -> None:
        """
        Main worker execution loop iterating through document chunks and sentences.

        Purpose:
            Initializes COM if needed, instantiates the TTS engine via factory,
            sanitizes text, segments chunks into sentences, and speaks each piece.
        """

        com_init = False
        try:
            try:
                import pythoncom  # type: ignore

                pythoncom.CoInitialize()
                com_init = True
            except Exception:
                pass
            try:
                self.engine = self.engine_factory()
            except Exception as e:
                msg = f"Could not start speech engine: {e}"
                logger.error(msg, exc_info=True)
                self.failed.emit(msg)
                return
            import concurrent.futures

            self._prefetch_executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
            self._clear_prefetch()
            is_continuous = False
            is_cold_start = True
            last_piece_text = ""

            skipped: list[int] = []
            while self.index < len(self.chunks):
                if self._stop:
                    return
                current_chunk = self.chunks[self.index]
                self.chunk_started.emit(self.index, current_chunk)
                try:
                    lang_code = speech_language(getattr(self.voice, "language", None), self.document_lang)
                    speech_pieces = self._get_chunk_speech_pieces(
                        current_chunk, lang_code, is_start_chunk=(self.index == self.start_index)
                    )
                    chunk_spoken = False
                    for p_idx, (raw_p_idx, piece, piece_start_w) in enumerate(speech_pieces):
                        if self._stop:
                            return
                        if not piece or not any(ch.isalnum() for ch in piece):
                            continue
                        speak_text = piece

                        # 1. Retrieve pre-synthesized WAV if available and matching text, speed, and voice
                        wav_to_play = None
                        voice_id = getattr(self.voice, "id", "")
                        cur_key = (speak_text, self.speed, voice_id)
                        fut = self._prefetch_queue.pop(cur_key)
                        if fut is not None:
                            try:
                                # Awaited strictly outside any lock
                                wav_to_play = fut.result(timeout=25.0)
                            except Exception as e:
                                logger.debug(f"[SpeakWorker] Prefetch future error: {e}")
                                wav_to_play = None
                            if not wav_to_play or len(wav_to_play) < 44:
                                wav_to_play = None

                        # 2. Look ahead up to depth pieces and enqueue background pre-synthesis
                        executor = self._prefetch_executor
                        if (
                            not self._stop
                            and hasattr(self.engine, "synthesize_wav")
                            and hasattr(self.engine, "play_wav")
                            and executor is not None
                        ):
                            upcoming_pieces = self._get_upcoming_pieces(
                                p_idx, speech_pieces, lang_code, depth=self.prefetch_depth
                            )
                            target_spd = self.speed
                            target_v = self.voice

                            # Prune tasks that are no longer in upcoming
                            valid_keys = {(up, target_spd, voice_id) for up in upcoming_pieces}
                            for old_fut in self._prefetch_queue.prune(valid_keys):
                                with contextlib.suppress(Exception):
                                    old_fut.cancel()

                            # Dispatch upcoming pieces to single-thread sequential executor
                            for up_piece in upcoming_pieces:
                                up_k = (up_piece, target_spd, voice_id)
                                try:
                                    def _prefetch_task(_p=up_piece, _v=target_v, _s=target_spd):
                                        if self._stop:
                                            return None
                                        return self.engine.synthesize_wav(_p, _v, _s)

                                    self._prefetch_queue.ensure(
                                        up_k,
                                        lambda: executor.submit(_prefetch_task),  # noqa: B023  # False positive: ensure() is synchronous
                                    )
                                except Exception as e:
                                    logger.debug(f"[SpeakWorker] Error submitting prefetch task: {e}")

                        # 4. Determine natural lead_in_ms for speech prosody
                        if not is_continuous:
                            lead_in_ms = 220 if is_cold_start else 100
                            is_cold_start = False
                        else:
                            stripped_prev = last_piece_text.rstrip()
                            if stripped_prev and stripped_prev[-1] in ".!?…":
                                lead_in_ms = 100
                            else:
                                lead_in_ms = 10

                        def _handle_start(dur: float = 0.0, wav_data: bytes | None = None, _c=self.index, _p=raw_p_idx, _t=piece, _w=piece_start_w) -> None:
                            self.phrase_started.emit(_c, _p, _t, _w, float(dur))

                        if not self._speak_piece(
                            speak_text,
                            on_playback_start=_handle_start,
                            lead_in_ms=lead_in_ms,
                            pre_synthesized_wav=wav_to_play,
                        ):
                            if self._stop:
                                return
                            raise _ChunkFailed()

                        chunk_spoken = True
                        is_continuous = True
                        last_piece_text = piece
                    # Only treat as skipped if the chunk had real alphanumeric content but was filtered out (e.g. non-Latin scripts)
                    # Formatting separators like '---' or '***' are legitimate non-spoken breaks and should not cause skipped warnings
                    if not chunk_spoken and any(c.isalnum() for c in current_chunk):
                        skipped.append(self.index)
                except _ChunkFailed:
                    skipped.append(self.index)
                done = self.index
                self.index += 1
                self.chunk_done.emit(done)
            remaining_chunks = self.chunks[self.start_index:]
            meaningful_chunks_count = sum(1 for c in remaining_chunks if any(ch.isalnum() for ch in c))
            whole_doc_empty = not any(any(ch.isalnum() for ch in c) for c in self.chunks)
            if (meaningful_chunks_count > 0 and len(skipped) >= meaningful_chunks_count) or (
                meaningful_chunks_count == 0 and whole_doc_empty and self.chunks
            ):
                msg = "Could not speak any of the document chunks. The document may be empty or written in an unsupported alphabet."
                logger.error(msg)
                self.failed.emit(msg)
                return
            if skipped:
                self.skipped.emit(skipped)
            self.finished_all.emit()
        except Exception as e:
            if self._stop:
                logger.debug(f"[SpeakWorker] Cleanly halted during cancellation: {e}")
                return
            logger.error(f"[SpeakWorker] Unexpected error in run: {e}", exc_info=True)
            self.failed.emit(str(e))
        finally:
            self._clear_prefetch()
            if self._prefetch_executor is not None:
                with contextlib.suppress(Exception):
                    self._prefetch_executor.shutdown(wait=False, cancel_futures=True)
                self._prefetch_executor = None
            if com_init:
                try:
                    import pythoncom  # type: ignore

                    pythoncom.CoUninitialize()
                except Exception:
                    pass


class ExportAudioWorker(QThread):
    """
    Background worker synthesizing full document audio into a standalone MP3 audio file.

    Purpose:
        Iterates over all document paragraphs, synthesizes raw PCM audio frames in memory,
        and encodes them directly to MP3 using lameenc without writing intermediate WAV files to disk.

    Signals:
        progress: Emitted with (current_chunk, total_chunks) for progress bar dialogs.
        finished: Emitted with the saved MP3 file path string on completion.
        failed: Emitted with an error message string on failure.

    Usage:
        worker = ExportAudioWorker(factory, voice, chunks, "output.mp3", speed=1.0)
        worker.progress.connect(dialog.setValue)
        worker.start()
    """

    @staticmethod
    def _is_disk_full_error(exc: Exception) -> bool:
        import errno
        if isinstance(exc, OSError):
            if exc.errno in (errno.ENOSPC, errno.EFBIG):
                return True
            winerror = getattr(exc, 'winerror', None)
            if winerror == 112:  # Windows ERROR_DISK_FULL
                return True
            err_str = str(exc).lower()
            if 'no space left on device' in err_str or 'not enough space' in err_str:
                return True
        return False

    progress = Signal(int, int)  # current_chunk, total_chunks
    export_finished = Signal(str)  # output_file_path (distinct from QThread.finished)
    failed = Signal(str)         # error message

    def __init__(
        self,
        engine_factory,
        voice,
        chunks: list[str],
        output_path: str | pathlib.Path,
        speed: float = 1.0,
        volume: float = 1.0,
        document_lang: str | None = None,
    ) -> None:
        """
        Initialize the audio export worker.

        Args:
            engine_factory: Factory returning a TTS engine.
            voice: Selected voice model.
            chunks: Document paragraphs to synthesize.
            output_path: Destination .mp3 file path.
            speed: Speech rate multiplier.
            volume: Audio gain.
            document_lang: Language detected for the document, used when the voice declares none.
        """
        super().__init__()
        # The open document's profile, fixed for this export even if another document is opened meanwhile.
        self.profile = get_document_profile()
        # Reading rules follow the voice's language; a voice without one uses the document's (else English).
        self.document_lang = document_lang
        self.engine_factory = engine_factory
        self.voice = voice
        self.chunks = chunks
        self.output_path = pathlib.Path(output_path)
        if not self.output_path.suffix:
            self.output_path = self.output_path.with_suffix(".mp3")
        self.speed = speed
        self.volume = volume
        self._stop = False
        self._is_cancelled = False
        self.engine = None

    def request_stop(self) -> None:
        """
        Cancel audio export and abort in-flight synthesis.

        Usage:
            worker.request_stop()
        """
        self._stop = True
        self._is_cancelled = True
        if self.engine is not None:
            proc_mgr = getattr(self.engine, "_process_manager", None)
            if proc_mgr is not None:
                try:
                    proc_mgr.cancel_current()
                except Exception:
                    pass
            if hasattr(self.engine, "stop"):
                try:
                    self.engine.stop()
                except Exception:
                    pass

    cancel = request_stop

    def force_shutdown_engine(self) -> None:
        """Force-terminate any dedicated TTS subprocesses to unblock worker exit."""
        self._stop = True
        self._is_cancelled = True
        if self.engine is not None:
            proc_mgr = getattr(self.engine, "_process_manager", None)
            if proc_mgr is not None:
                from readgoblin.speech.piper_service import get_piper_process_manager

                if proc_mgr is not get_piper_process_manager():
                    try:
                        proc_mgr.shutdown()
                    except Exception:
                        pass

    @staticmethod
    def _batch_sentences(pieces: list[str], max_words: int = 120, max_chars: int = 750) -> list[str]:
        """
        Group consecutive sentence units into cohesive paragraph blocks for TTS export.

        Purpose:
            Reduces subprocess invocation overhead and neural inference resets by ~50%
            while preventing audio timeouts or memory bloat on large paragraphs.

        Args:
            pieces: Individual sentence strings returned by split_sentences.
            max_words: Word count threshold before closing a block.
            max_chars: Character count threshold before closing a block.

        Returns:
            List of combined sentence blocks.
        """
        batches: list[str] = []
        current_batch: list[str] = []
        current_words = 0
        current_chars = 0

        for piece in pieces:
            text = piece.strip()
            if not text:
                continue
            words = len(text.split())
            chars = len(text)
            if current_batch and (current_words + words > max_words or current_chars + chars > max_chars):
                batches.append(" ".join(current_batch))
                current_batch = [text]
                current_words = words
                current_chars = chars
            else:
                if current_batch and not current_batch[-1].endswith((".", "!", "?", ":", ";", "…", "—", "-")):
                    current_batch[-1] = current_batch[-1] + "."
                current_batch.append(text)
                current_words += words
                current_chars += chars

        if current_batch:
            batches.append(" ".join(current_batch))
        return batches

    def run(self) -> None:
        """
        Main worker execution loop synthesizing chunks and streaming directly to MP3.

        Purpose:
            Iterates through chunks, batches sentences into natural paragraph blocks for high performance,
            synthesizes PCM audio in memory, passes PCM bytes directly to lameenc without writing intermediate
            WAV files to disk, and writes compressed MP3 frames.
        """
        import io
        import wave

        if not self.chunks:
            self.failed.emit("No text chunks to export.")
            return

        is_mp3 = self.output_path.suffix.lower() == ".mp3"
        lameenc_mod = None
        if is_mp3:
            try:
                import lameenc
                lameenc_mod = lameenc
            except ImportError:
                self.failed.emit("The 'lameenc' module is required to export MP3. Install with: pip install lameenc")
                return

        part_path = self.output_path.with_suffix(self.output_path.suffix + ".part")
        com_init = False
        outfile = None
        f_mp3 = None
        encoder = None
        params_set = False

        try:
            try:
                import pythoncom  # type: ignore

                pythoncom.CoInitialize()
                com_init = True
            except Exception:
                pass

            self.engine = self.engine_factory()
            if hasattr(self.engine, "set_speed"):
                self.engine.set_speed(self.speed)
            if hasattr(self.engine, "set_volume"):
                self.engine.set_volume(self.volume)

            part_path.parent.mkdir(parents=True, exist_ok=True)
            if is_mp3:
                f_mp3 = open(str(part_path), "wb")
            else:
                outfile = wave.open(str(part_path), "wb")

            total = len(self.chunks)
            for idx, chunk in enumerate(self.chunks):
                if self._stop or self._is_cancelled:
                    break
                lang_code = speech_language(getattr(self.voice, "language", None), self.document_lang)
                pieces = split_sentences(sanitize_for_tts(chunk, lang=lang_code, profile=self.profile))
                blocks = self._batch_sentences(pieces, max_words=120, max_chars=750)
                for block in blocks:
                    if self._stop or self._is_cancelled:
                        break
                    if not block.strip():
                        continue

                    wav_data = None
                    retries = 1
                    while retries >= 0:
                        if self._stop or self._is_cancelled:
                            break
                        try:
                            if hasattr(self.engine, "synthesize_wav"):
                                import inspect as _insp
                                _sig = _insp.signature(self.engine.synthesize_wav)
                                _accepts_cache = "use_cache" in _sig.parameters or any(
                                    p.kind == _insp.Parameter.VAR_KEYWORD for p in _sig.parameters.values()
                                )
                                _kwargs = {"use_cache": False} if _accepts_cache else {}
                                wav_data = self.engine.synthesize_wav(block, self.voice, self.speed, **_kwargs)
                                if hasattr(self.engine, "_scale_volume"):
                                    wav_data = self.engine._scale_volume(wav_data)
                            elif hasattr(self.engine, "synthesize"):
                                parts = list(self.engine.synthesize(block, self.voice, self.speed))
                                if parts:
                                    wav_data = b"".join(parts)
                            break
                        except Exception as synth_err:
                            if self._stop or self._is_cancelled:
                                break
                            if retries > 0:
                                retries -= 1
                                continue
                            raise synth_err

                    if self._stop or self._is_cancelled:
                        break

                    if wav_data:
                        try:
                            with wave.open(io.BytesIO(wav_data), "rb") as r:
                                framerate = r.getframerate()
                                channels = r.getnchannels()
                                pcm_bytes = r.readframes(r.getnframes())

                                if is_mp3:
                                    if encoder is None:
                                        encoder = lameenc_mod.Encoder()
                                        encoder.set_bit_rate(64)
                                        encoder.set_in_sample_rate(framerate)
                                        encoder.set_channels(channels)
                                        encoder.set_quality(2)
                                        params_set = True
                                    mp3_chunk = encoder.encode(pcm_bytes)
                                    if mp3_chunk:
                                        f_mp3.write(mp3_chunk)
                                else:
                                    if not params_set:
                                        outfile.setparams(r.getparams())
                                        params_set = True
                                    outfile.writeframes(pcm_bytes)
                        except Exception as write_err:
                            if ExportAudioWorker._is_disk_full_error(write_err):
                                raise write_err
                            raise RuntimeError(f"Error encoding chunk {idx + 1}: {write_err}") from write_err

                if self._stop or self._is_cancelled:
                    break
                self.progress.emit(idx + 1, total)

            if is_mp3:
                if encoder is not None:
                    tail = encoder.flush()
                    if tail and f_mp3 is not None:
                        f_mp3.write(tail)
                if f_mp3 is not None:
                    f_mp3.close()
                    f_mp3 = None
            else:
                if outfile is not None:
                    outfile.close()
                    outfile = None

            if self._stop or self._is_cancelled:
                part_path.unlink(missing_ok=True)
                return

            if not params_set or not part_path.exists() or part_path.stat().st_size == 0:
                part_path.unlink(missing_ok=True)
                self.failed.emit("Failed to export audio frames.")
                return

            part_path.replace(self.output_path)
            self.export_finished.emit(str(self.output_path))
        except Exception as e:
            if f_mp3 is not None:
                try:
                    f_mp3.close()
                except Exception:
                    pass
            if outfile is not None:
                try:
                    outfile.close()
                except Exception:
                    pass
            part_path.unlink(missing_ok=True)
            if not self._stop and not self._is_cancelled:
                if self._is_disk_full_error(e):
                    self.failed.emit(
                        "DISK_FULL: There is not enough free disk space to complete the audio export. "
                        "Please free up disk space and try again."
                    )
                else:
                    self.failed.emit(str(e))
        finally:
            if f_mp3 is not None:
                try:
                    f_mp3.close()
                except Exception:
                    pass
            if outfile is not None:
                try:
                    outfile.close()
                except Exception:
                    pass
            if self.engine is not None:
                proc_mgr = getattr(self.engine, "_process_manager", None)
                if proc_mgr is not None:
                    from readgoblin.speech.piper_service import get_piper_process_manager

                    if proc_mgr is not get_piper_process_manager():
                        try:
                            proc_mgr.shutdown()
                        except Exception:
                            pass
            if com_init:
                try:
                    import pythoncom  # type: ignore

                    pythoncom.CoUninitialize()
                except Exception:
                    pass


class SplitExportWorker(QThread):
    """
    Export a document as several MP3 files (a split export) by running :class:`ExportAudioWorker` per part.

    Purpose:
        Reuses the single-file exporter unchanged for each part, inside this thread, adds ID3 tags (title,
        album, track) to every finished file, and reports progress over the whole document. If the export
        is cancelled or fails, every file it wrote is removed, and so is the folder when it created it.

    Signals (same as ExportAudioWorker): progress(current_chunk, total_chunks), export_finished(folder),
    failed(message).
    """

    progress = Signal(int, int)
    export_finished = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        engine_factory,
        voice,
        chunks: list[str],
        parts: list,
        folder: str | pathlib.Path,
        file_names: list[str],
        album: str,
        speed: float = 1.0,
        volume: float = 1.0,
        document_lang: str | None = None,
        created_folder: bool = False,
    ) -> None:
        super().__init__()
        self.engine_factory = engine_factory
        self.voice = voice
        self.chunks = chunks
        self.parts = list(parts)
        self.folder = pathlib.Path(folder)
        self.file_names = list(file_names)
        self.album = album
        self.speed = speed
        self.volume = volume
        self.document_lang = document_lang
        self.created_folder = created_folder
        self.profile = get_document_profile()
        self._stop = False
        self._current: ExportAudioWorker | None = None

    def request_stop(self) -> None:
        """Stop after the current block; the files written so far are removed."""
        self._stop = True
        current = self._current
        if current is not None:
            current.request_stop()

    cancel = request_stop

    def force_shutdown_engine(self) -> None:
        self.request_stop()
        current = self._current
        if current is not None and hasattr(current, "force_shutdown_engine"):
            current.force_shutdown_engine()

    def _cleanup(self, written: list[pathlib.Path]) -> None:
        for path in written:
            for p in (path, path.with_suffix(path.suffix + ".part"), path.with_suffix(path.suffix + ".tag")):
                try:
                    p.unlink(missing_ok=True)
                except OSError:
                    pass
        if self.created_folder:
            try:
                self.folder.rmdir()  # only when empty
            except OSError:
                pass

    def run(self) -> None:
        from PySide6.QtCore import Qt

        from readgoblin.export.id3 import id3_tag, prepend_tag

        total = len(self.chunks)
        written: list[pathlib.Path] = []
        error: list[str] = []
        try:
            for n, (part, name) in enumerate(zip(self.parts, self.file_names, strict=True), 1):
                if self._stop:
                    break
                path = self.folder / name
                written.append(path)
                base = part.start
                sub = ExportAudioWorker(
                    self.engine_factory,
                    self.voice,
                    self.chunks[part.start : part.end],
                    path,
                    self.speed,
                    self.volume,
                    document_lang=self.document_lang,
                )
                sub.profile = self.profile
                done: list[str] = []
                sub.progress.connect(
                    lambda cur, _tot, b=base: self.progress.emit(b + cur, total), Qt.ConnectionType.DirectConnection
                )
                sub.export_finished.connect(done.append, Qt.ConnectionType.DirectConnection)
                sub.failed.connect(error.append, Qt.ConnectionType.DirectConnection)
                self._current = sub
                if self._stop:
                    sub.request_stop()
                sub.run()
                self._current = None
                if error or self._stop or not done:
                    break
                prepend_tag(path, id3_tag(part.title, self.album, n, len(self.parts)))
        except Exception as e:  # never leave half an export behind
            error.append(str(e))
        if error or self._stop or len(written) != len(self.parts):
            self._cleanup(written)
            if error and not self._stop:
                self.failed.emit(error[0])
            return
        self.export_finished.emit(str(self.folder))


class DownloadTranslateModelWorker(QThread):
    """
    Background worker that downloads and installs the Argos translation model.
    Supports atomic chunked downloads with progress reporting (pct, downloaded, total)
    and responsive cooperative cancellation.
    """

    status = Signal(str)
    progress = Signal(int, str, str)
    finished_success = Signal()
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, from_code: str = "en", to_code: str = "es", parent=None) -> None:
        super().__init__(parent)
        self.from_code = from_code
        self.to_code = to_code
        self._cancelled = False

    def cancel(self) -> None:
        """Request cancellation of model download."""
        self._cancelled = True

    def run(self) -> None:
        try:
            from readgoblin.translation.argos_translator import (
                download_and_install_translation_model,
            )

            def _on_status(msg: str) -> None:
                if not self._cancelled:
                    self.status.emit(msg)

            def _on_progress(pct: int, dl_str: str, tot_str: str) -> None:
                if not self._cancelled:
                    self.progress.emit(pct, dl_str, tot_str)

            res = download_and_install_translation_model(
                self.from_code,
                self.to_code,
                status_callback=_on_status,
                progress_callback=_on_progress,
                is_cancelled=lambda: self._cancelled,
            )
            if self._cancelled:
                self.cancelled.emit()
            elif res:
                self.finished_success.emit()
        except Exception as e:
            if self._cancelled:
                self.cancelled.emit()
            else:
                self.failed.emit(str(e))

