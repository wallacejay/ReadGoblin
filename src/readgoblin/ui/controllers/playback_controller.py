"""
Playback Controller for ReadGoblin.

Orchestrates:
- Background SpeakWorker thread lifecycle (creation, wiring, retirement, safe cancellation).
- Playback transport actions: play/start, pause, resume, stop, play/pause toggle.
- Real-time synthesis callbacks (chunk started, phrase started, karaoke word advancement,
  chunk done, skipped, finished, failed).
"""

from __future__ import annotations

import contextlib
import sys
import time
from typing import TYPE_CHECKING, Any

# Tests patch QSettings through this module, so the import stays even though it is unused here.
from PySide6.QtCore import QObject, QSettings, QTimer  # noqa: F401

from readgoblin.app.coordinator import SILENT_CHUNK
from readgoblin.app.settings import app_settings
from readgoblin.app.state import AppState
from readgoblin.speech.voices import pick_voice
from readgoblin.text.languages import speech_language
from readgoblin.text.normalize import split_sentences
from readgoblin.ui.worker_manager import get_worker_manager
from readgoblin.ui.workers import SpeakWorker

if TYPE_CHECKING:
    from readgoblin.ui.main_window import MainWindow


class PlaybackController(QObject):
    """
    Manages speech playback lifecycle, background worker threads, and transport state.
    """

    def __init__(self, window: MainWindow) -> None:
        super().__init__(window)
        self.window = window
        self.worker: SpeakWorker | None = None
        self.worker_manager = get_worker_manager()
        self._skipped_count: int = 0
        self.active_phrase_idx: int = 0
        self._current_phrase_start_time: float = 0.0
        self._last_prev_action_time: float = 0.0
        self._saved_speed_word_idx: int = 0
        self._last_seek_info: tuple[float, int, int, int] = (0.0, -1, -1, -1)
        self._cached_sherpa_engine: Any = None
        from readgoblin.speech.piper_service import get_piper_process_manager
        self._piper_manager = get_piper_process_manager()
        self.volume: float = 1.0

        # Continuous LCD stopwatch: the estimate only moves with the reading position, so a short timer
        # draws it in between (see SmoothElapsed).
        from readgoblin.ui.playback_clock import SmoothElapsed

        self._smooth_clock = SmoothElapsed()
        self._clock_snap = False  # the next spoken phrase sets the clock exactly (reading just (re)started)
        self._clock_timer = QTimer(self.window)
        self._clock_timer.setInterval(250)
        self._clock_timer.timeout.connect(self._tick_clock)
        self._clock_timer.start()

        self._speed_timer = QTimer(self.window)
        self._speed_timer.setSingleShot(True)
        self._speed_timer.setInterval(250)
        self._speed_timer.timeout.connect(self.apply_live_speed)

        self._jump_timer = QTimer(self.window)
        self._jump_timer.setSingleShot(True)
        self._jump_timer.setInterval(180)
        self._jump_timer.timeout.connect(self._on_debounced_jump_launch)

    @property
    def _retired(self) -> list[Any]:
        return self.worker_manager._retired

    @_retired.setter
    def _retired(self, val: list[Any]) -> None:
        self.worker_manager._retired = val

    def _on_debounced_jump_launch(self) -> None:
        """Launch worker for the final destination sentence after jump burst settles."""
        if self.window.coord.state.state != AppState.PLAYING:
            return
        voice = self.current_voice()
        lang = self.window.lang_combo.currentText()
        if voice is None or not voice.available or getattr(voice, "language", None) != lang:
            voice = self.pick_available(lang)
        if voice is not None:
            self.window._launch_worker(voice, start_phrase_idx=self.active_phrase_idx, start_word_idx=0)

    def toggle_play_pause(self) -> None:
        """
        Toggle between playing and paused states.

        Purpose:
            Provides a single action handler for the Spacebar shortcut and play/pause button.
        """
        state = self.window.coord.state.state
        if state == AppState.PLAYING:
            self.on_pause()
            return

        if self.window.preview.original_edit.hasFocus() and not self.window.preview.original_edit.isReadOnly():
            self.window.preview.original_edit.insertPlainText(" ")
            return

        if state == AppState.PAUSED:
            self.on_resume()
        elif state in (AppState.READY, AppState.STOPPED, AppState.FINISHED):
            self.on_start()

    def apply_reading_rules(self) -> None:
        """Make a running narration pick up changed reading rules from the next paragraph on."""
        worker = self.worker
        if worker is not None and hasattr(worker, "update_chunks"):
            worker.update_chunks(self.window.coord.get_chunks())

    def wire_worker(self, w: Any) -> None:
        """
        Connect signals from a SpeakWorker thread to handler slots.

        Purpose:
            Sets up event listening for chunk starts, phrase/karaoke progress,
            chunk completion, skips, and failure events.
        """
        w.chunk_started.connect(self.on_chunk_started)
        if hasattr(w, "phrase_started"):
            w.phrase_started.connect(self.on_phrase_started)
        w.chunk_done.connect(self.on_chunk_done)
        w.finished_all.connect(self.on_finished)
        w.skipped.connect(self.on_skipped)
        w.failed.connect(self.on_worker_failed)

    def unwire_worker(self, w: Any) -> None:
        """
        Disconnect all signal connections from a SpeakWorker thread safely.

        Purpose:
            Prevents retired or stopping workers from emitting stale signals into the UI.
        """
        slots = [
            (w.chunk_started, self.on_chunk_started),
            (w.chunk_done, self.on_chunk_done),
            (w.finished_all, self.on_finished),
            (w.skipped, self.on_skipped),
            (w.failed, self.on_worker_failed),
        ]
        if hasattr(w, "phrase_started"):
            slots.append((w.phrase_started, self.on_phrase_started))
        for signal, slot in slots:
            try:
                signal.disconnect(slot)
            except (RuntimeError, RuntimeWarning, Exception):
                pass

    def on_chunk_started(self, index: int, chunk_text: str) -> None:
        """
        Handle notification that synthesis has begun for a chunk/paragraph.

        Purpose:
            Updates coordinator position, seek slider, and applies paragraph highlighting.
        """
        self.window.coord.position = index
        if self.worker is None or index != getattr(self.worker, "start_index", -1):
            self.active_phrase_idx = 0
        self.window._refresh_seek()
        is_first_chunk = (self.worker is not None and index == getattr(self.worker, "start_index", -1))
        # A paragraph silenced by the reading rules is not spoken: keep the current highlight
        # instead of letting the unmatched placeholder highlight the whole document.
        if chunk_text == SILENT_CHUNK:
            return
        if not is_first_chunk:
            self.window.preview.highlight_chunk(
                chunk_text,
                phrase_idx=self.active_phrase_idx,
                speed=self.window.coord.speed,
            )

    def on_phrase_started(self, *args: Any) -> None:
        """
        Handle phrase and word playback timing events from the speech worker.

        Purpose:
            Updates the active phrase index and triggers karaoke-style synchronized word
            highlighting in the document preview widget.
        """
        duration_sec = 0.0
        if len(args) >= 5:
            index, phrase_idx, phrase_text, word_idx, duration_sec = args[0], args[1], args[2], args[3], float(args[4])
        elif len(args) == 4:
            index, phrase_idx, phrase_text, word_idx = args[0], args[1], args[2], args[3]
        elif len(args) == 3:
            index, phrase_idx, phrase_text = args[0], args[1], args[2]
            word_idx = 0
        elif len(args) == 2:
            index, phrase_text = args[0], args[1]
            phrase_idx = 0
            word_idx = 0
        else:
            return

        self.active_phrase_idx = phrase_idx
        self._saved_speed_word_idx = 0
        self._current_phrase_start_time = time.time()
        clock = getattr(self.window, "playback_clock", None)
        if clock is not None:
            clock.observe(len(phrase_text.strip()), duration_sec, self.window.coord.speed)
        chunks = self.window.coord.get_chunks()
        chunk_text = chunks[index] if 0 <= index < len(chunks) else ""
        self.window.preview.highlight_chunk(
            chunk_text,
            phrase_text,
            phrase_idx=phrase_idx,
            start_word_idx=word_idx,
            speed=self.window.coord.speed,
            duration_sec=duration_sec,
            lang=self.window.lang_combo.currentText(),
        )
        if not self.window.seek.isSliderDown() and self.window.coord.extracted is not None:
            frac = self.window.coord.get_progress_fraction(index, phrase_idx, word_idx, 0)
            target_val = round(frac * self.window.seek.maximum())
            self.window.seek.set_smooth_value(target_val)
            self.window._update_seek_label()
            # The clock uses the exact position of the phrase now heard, not the animated slider value
            # the line above used; the first phrase after (re)starting the reading sets it exactly.
            self.update_clock(jump=self._clock_snap, fraction=frac)
            self._clock_snap = False

    def on_karaoke_word_advanced(self, word_idx: int, total_words: int) -> None:
        """
        Handle progressive word highlight advance from karaoke timer to update seek position smoothly.

        Purpose:
            Advances the seek bar and percentage continuously word-by-word while reading,
            eliminating abrupt jumps between paragraph boundaries.
        """
        if self.window.seek.isSliderDown():
            return
        if self.window.coord.extracted is None or self.window.coord.state.state != AppState.PLAYING:
            return
        frac = self.window.coord.get_progress_fraction(
            self.window.coord.position,
            self.active_phrase_idx,
            word_idx,
            total_words,
        )
        target_val = round(frac * self.window.seek.maximum())
        self.window.seek.set_smooth_value(target_val)
        self.window._update_seek_label()

    def launch_worker(self, voice: Any, start_phrase_idx: int = 0, start_word_idx: int = 0) -> bool:
        """
        Instantiate, wire, and start a background SpeakWorker thread.

        Purpose:
            Kicks off asynchronous speech synthesis and playback from the specified
            phrase and word offsets.
        """
        self._clock_snap = True
        self._skipped_count = 0
        self._current_phrase_start_time = time.time()
        factory = self.window._engine_factory_for(voice)
        chunks = self.window.coord.get_chunks()
        if not chunks:
            return False

        if self.window.coord.translate_enabled and bool(self.window.coord.extracted and self.window.coord.extracted.translated_text):
            source_widget = self.window.preview.translated_edit
        else:
            if self.window.preview.pdf_view is not None and self.window.preview.currentWidget() == self.window.preview.pdf_view:
                source_widget = self.window.preview.pdf_view
            elif hasattr(self.window.preview, "rich_view") and self.window.preview.rich_view is not None and self.window.preview.currentWidget() == self.window.preview.rich_view:
                source_widget = self.window.preview.rich_view
            else:
                source_widget = self.window.preview.original_edit
        if hasattr(self.window, "tab_sync_ctl"):
            self.window.tab_sync_ctl.playback_source = source_widget
        self.window.preview.playback_source = source_widget
        if self.window.coord.position >= len(chunks):
            self.window.coord.position = 0
        self.worker = SpeakWorker(
            factory,
            voice,
            chunks,
            self.window.coord.position,
            self.window.coord.speed,
            self.window.volume,
            start_phrase_index=start_phrase_idx,
            start_word_index=start_word_idx,
            document_lang=self._document_language(),
        )
        self.wire_worker(self.worker)
        self.worker.start()
        return True

    def on_start(self) -> None:
        """
        Begin speech playback from the current position.

        Purpose:
            Validates document presence and available voice model, transitions state
            to PLAYING, and launches the speech worker.
        """
        paste_ctl = getattr(self.window, "paste_ctl", None)
        if paste_ctl is not None and not getattr(paste_ctl, "is_file_document", False) and paste_ctl.debounce_timer.isActive():
            paste_ctl.debounce_timer.stop()
            paste_ctl.process_pasted_text()

        if self.window.coord.extracted is None:
            if not getattr(self.window.paste_ctl, "is_file_document", False) and self.window.preview.original_edit.toPlainText().strip():
                self.window.paste_ctl.process_pasted_text()
            if self.window.coord.extracted is None:
                self.window.lbl_status.setText("ERROR: open a document first")
                return
        if self.window.coord.state.state == AppState.PLAYING:
            self.window._refresh()
            return
        if self.window.coord.state.state == AppState.ERROR:
            if self.window.coord.extracted is not None:
                self.window.coord.state.transition(AppState.READY)
            else:
                self.window.coord.state.transition(AppState.IDLE)
        if self.window.coord.state.state in (AppState.STOPPED, AppState.IDLE) and self.window.coord.extracted is not None:
            self.window.coord.state.transition(AppState.READY)

        # Ensure coordinator translation state and language match the active tab
        is_translated_tab = (
            self.window.preview.currentWidget() == self.window.preview.translated_edit
            and bool(self.window.coord.extracted and self.window.coord.extracted.translated_text)
        )
        if self.window.coord.translate_enabled != is_translated_tab:
            self.window.coord.translate_enabled = is_translated_tab

        src_lang, tgt_lang = self.window._get_translation_direction()
        if is_translated_tab:
            desired_lang = tgt_lang
        else:
            desired_lang = (self.window.coord.extracted.detected_language if self.window.coord.extracted else None) or src_lang or "en"

        if self.window.lang_combo.currentText() != desired_lang:
            self.window.lang_combo.blockSignals(True)
            self.window.lang_combo.setCurrentText(desired_lang)
            self.window.lang_combo.blockSignals(False)
            self.window._on_language_changed()

        lang = self.window.lang_combo.currentText()
        voice = self.window._current_voice()
        if voice is None or not voice.available or getattr(voice, "language", None) != lang:
            voice = self.window._pick_available(lang)
        if voice is None:
            self.window.lbl_status.setText(f"ERROR: no voice available for [{lang}]")
            return
        start_phrase = getattr(self, "active_phrase_idx", 0)
        self.window._stop_worker()
        self.window.tab_sync_ctl.auto_return_timer.stop()
        try:
            self.window.coord.start()
        except Exception as e:
            self.window.lbl_status.setText(f"ERROR: {e}")
            return
        self.window._launch_worker(voice, start_phrase_idx=start_phrase, start_word_idx=0)
        self.window._refresh()
        if getattr(self.window, "_active_task", None):
            self.window._flash_player_action("PLAYING")

    def stop_worker(self, timeout_ms: int = 200, clear_visual: bool = True) -> None:
        """
        Request cancellation of active speech worker and safely disconnect it.

        Purpose:
            Halts audio synthesis and playback cleanly without blocking the UI thread
            or causing race conditions with queued Qt signals.
        """
        if hasattr(self, "_jump_timer") and self._jump_timer.isActive():
            self._jump_timer.stop()

        if clear_visual:
            self.window.preview.clear_highlight()
        else:
            self.window.preview.pause_highlight()

        # Halt hardware audio playback on Windows immediately
        if sys.platform == "win32":
            with contextlib.suppress(Exception):
                import winsound
                winsound.PlaySound(None, winsound.SND_PURGE)

        w = self.worker
        self.worker = None
        if w is not None:
            # Signal worker stop before canceling engine to prevent prefetch tasks from racing
            if hasattr(w, "request_stop"):
                with contextlib.suppress(Exception):
                    w.request_stop()
            else:
                w._stop = True
            # Disconnect first: Qt drops queued events on disconnect, so a
            # stopping worker can never corrupt the next session with stale
            # chunk_done/finished_all signals.
            self.window._unwire_worker(w)
            self.worker_manager.retire_worker(w, timeout_ms=timeout_ms)

        # Cancel in-flight synthesis on shared Piper manager immediately
        if hasattr(self, "_piper_manager") and self._piper_manager is not None:
            with contextlib.suppress(Exception):
                self._piper_manager.cancel_current()

    def retire_worker(self, w: Any, timeout_ms: int = 150) -> None:
        """
        Safely register an un-joined background worker via WorkerLifecycleManager.
        """
        self.worker_manager.retire_worker(w, timeout_ms=timeout_ms)

    def retire_done(self, w: Any) -> None:
        """
        Clean up reference to a retired worker once it has finished terminating.
        """
        self.worker_manager._on_worker_finished(w)

    def on_chunk_done(self, index: int) -> None:
        """
        Advance coordinator position and update seek UI when a chunk finishes speaking.

        Purpose:
            Maintains continuous synchronization between spoken chunks and document position.
        """
        self.window.coord.position = index + 1
        self.window._refresh()
        self.window._refresh_seek()

    def on_skipped(self, indices: list[int]) -> None:
        """
        Record chunk indices skipped by the synthesis worker (e.g. whitespace-only).

        Purpose:
            Keeps an accurate count of skipped segments to report to the user upon finish.
        """
        self._skipped_count = len(indices)

    def on_finished(self) -> None:
        """
        Handle playback completion of the entire document.

        Purpose:
            Stops worker, transitions coordinator state to FINISHED, resets position
            to beginning, and updates UI status.
        """
        self.window._stop_worker()
        self.window.coord.state.transition(AppState.FINISHED)
        self.window.coord.position = 0
        self.active_phrase_idx = 0
        self.window._refresh()
        self.window._refresh_seek()
        skipped = getattr(self, "_skipped_count", 0)
        if skipped:
            self.window.lbl_status.setText(f"FINISHED · {skipped} chunks skipped")
        self._skipped_count = 0

    def on_worker_failed(self, message: str) -> None:
        """
        Handle speech worker failure.

        Purpose:
            Stops worker, sets coordinator error state, and updates status UI.
        """
        self.window._stop_worker()
        self.window.coord.state.force_error(message)
        self.window._refresh()
        if message and not message.startswith("[SpeakWorker]"):
            # Reading stopped for a reason the user can act on (e.g. a voice that produces no audio).
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.warning(self.window, "Reading stopped", message)

    def on_pause(self) -> None:
        """
        Pause speech playback.

        Purpose:
            Halts audio synthesis and pauses the coordinator while preserving the exact position
            and keeping the visual highlight frozen on the paused word.
        """
        self.window.tab_sync_ctl.auto_return_timer.stop()
        self.stop_worker(clear_visual=False)
        self.window.coord.pause()
        self.window._refresh()
        if getattr(self.window, "_active_task", None):
            self.window._flash_player_action("PAUSED")

    def on_resume(self) -> None:
        """
        Resume speech playback from the paused word and phrase.

        Purpose:
            Transitions coordinator to PLAYING and restarts the SpeakWorker at the
            exact word index where playback was paused.
        """
        paste_ctl = getattr(self.window, "paste_ctl", None)
        if paste_ctl is not None and not getattr(paste_ctl, "is_file_document", False) and paste_ctl.debounce_timer.isActive():
            paste_ctl.debounce_timer.stop()
            paste_ctl.process_pasted_text()

        if self.window.coord.extracted is None:
            return
        lang = self.window.lang_combo.currentText()
        voice = self.window._current_voice()
        if voice is None or not voice.available or getattr(voice, "language", None) != lang:
            voice = self.window._pick_available(lang)
        if voice is None:
            # Stay paused: resuming first would leave the state PLAYING with no worker running.
            self.window.lbl_status.setText("ERROR: no voice available")
            return
        self.window.coord.resume()
        phrase_idx = self.active_phrase_idx
        word_idx = 0
        if hasattr(self.window.preview, "get_current_word_index"):
            word_idx = self.window.preview.get_current_word_index()
        if word_idx == 0 and getattr(self.window.preview, "_last_word_idx", 0) > 0:
            word_idx = self.window.preview._last_word_idx
        if self.worker is not None:
            self.stop_worker(clear_visual=False)
        self.window._launch_worker(voice, start_phrase_idx=phrase_idx, start_word_idx=word_idx)
        if (
            self.window.tab_sync_ctl.playback_source is not None
            and self.window.preview.currentWidget() != self.window.tab_sync_ctl.playback_source
        ):
            self.window.tab_sync_ctl.auto_return_timer.start(7000)
        self.window._refresh()
        if getattr(self.window, "_active_task", None):
            self.window._flash_player_action("PLAYING")

    def on_stop(self) -> None:
        """
        Stop speech playback and reset position to start of document.

        Purpose:
            Cancels workers and timers, transitions coordinator state to STOPPED,
            resets active phrase and chunk position, and refreshes UI.
        """
        self.window.tab_sync_ctl.auto_return_timer.stop()
        self.window.tab_sync_ctl.playback_source = None
        self.window.preview.playback_source = None
        if hasattr(self, "_speed_timer") and self._speed_timer is not None:
            self._speed_timer.stop()
        self._saved_speed_word_idx = 0
        if hasattr(self.window.preview, "_last_rich_pos"):
            self.window.preview._last_rich_pos = 0
        self.window._stop_worker()
        self.window.coord.stop()
        self.active_phrase_idx = 0
        self.window._refresh()
        self.window._refresh_seek()
        if getattr(self.window, "_active_task", None):
            self.window._flash_player_action("STOPPED")

    def _document_language(self) -> str | None:
        """Language detected for the open document (None when unknown or no document is open)."""
        extracted = getattr(getattr(self.window, "coord", None), "extracted", None)
        return getattr(extracted, "detected_language", None) if extracted is not None else None

    def current_voice(self) -> Any:
        """
        Retrieve the currently active voice selection.

        Purpose:
            Returns the voice chosen in the voice combobox, or falls back to
            an available voice matching the current language.
        """
        combo = getattr(self.window, "voice_combo", None)
        if combo is not None and hasattr(combo, "currentData"):
            v = combo.currentData()
            if v is not None:
                return v
        lang_combo = getattr(self.window, "lang_combo", None)
        lang = lang_combo.currentText() if lang_combo is not None and hasattr(lang_combo, "currentText") else "all"
        return self.pick_available(lang)

    def pick_available(self, lang: str) -> Any:
        """
        Pick an available voice model for the specified language.

        Purpose:
            Finds an available voice from the loaded voices list matching the language code,
            or delegates to pick_voice for engine selection.
        """
        voices = getattr(self.window, "voices", None)
        if voices is None:
            return None
        if lang.lower() == "all":
            for v in voices:
                if v.available:
                    return v
            return None
        for v in voices:
            if (v.language == lang or v.language.startswith(f"{lang}_") or v.language.startswith(f"{lang}-")) and v.available:
                return v
        sherpa = getattr(self.window, "sherpa", False)
        fallback = getattr(self.window, "fallback", True)
        return pick_voice(lang, sherpa, fallback)

    def clear_cached_engine(self, voice_id: str | None = None) -> None:
        """
        Invalidate and release the cached Sherpa engine instance and trigger garbage collection.

        Purpose:
            Releases ONNX runtime file locks on Windows and frees hundreds of MB of model weights
            when a voice is uninstalled or changed.
        """
        import gc
        if hasattr(self, "_piper_manager") and self._piper_manager is not None:
            try:
                self._piper_manager.shutdown()
            except Exception:
                pass
        if self._cached_sherpa_engine is not None:
            model_path_str = str(getattr(self._cached_sherpa_engine, "_model_path", ""))
            if voice_id is None or (voice_id in model_path_str):
                try:
                    if hasattr(self._cached_sherpa_engine, "stop"):
                        self._cached_sherpa_engine.stop()
                except Exception:
                    pass
                self._cached_sherpa_engine = None
                gc.collect()

    def engine_factory_for(self, voice: Any, for_export: bool = False) -> Any:
        """
        Create a zero-argument callable that initializes the appropriate TTS engine.

        Purpose:
            Provides a thread-safe factory for background workers (SpeakWorker, ExportAudioWorker)
            to construct their own TTS engine instances.
        """
        if voice is not None and voice.engine == "piper":
            if for_export:
                from readgoblin.speech.piper_service import PiperProcessManager

                export_mgr = PiperProcessManager(max_cache_bytes=0)

                def make_export_piper():
                    from readgoblin.speech.piper_engine import PiperEngine

                    return PiperEngine(process_manager=export_mgr)

                return make_export_piper

            mgr = self._piper_manager

            def make_piper():
                from readgoblin.speech.piper_engine import PiperEngine

                return PiperEngine(process_manager=mgr)

            return make_piper
        if voice is not None and voice.engine == "sherpa":
            model_path = voice.id

            def make_sherpa():
                if not for_export and getattr(self, "_cached_sherpa_engine", None) is not None:
                    if getattr(self._cached_sherpa_engine, "_model_path", None) == str(model_path):
                        return self._cached_sherpa_engine
                from readgoblin.speech.sherpa_engine import SherpaEngine

                eng = SherpaEngine()
                eng.load(model_path)
                if not for_export:
                    self._cached_sherpa_engine = eng
                return eng

            return make_sherpa

        def make_fallback():
            from readgoblin.speech.pyttsx3_engine import Pyttsx3Engine

            return Pyttsx3Engine()

        return make_fallback

    def jump_chunk(self, delta: int) -> None:
        """
        Jump backward or forward by a given number of paragraphs/chunks.

        Purpose:
            Provides chunk-level navigation and restarts active playback at the new target chunk.
        """
        chunks = self.window.coord.get_chunks()
        if not chunks or self.window.coord.extracted is None:
            return
        new_pos = max(0, min(len(chunks) - 1, self.window.coord.position + delta))
        if new_pos == self.window.coord.position:
            return
        was_playing = self.window.coord.state.state == AppState.PLAYING
        self.window._stop_worker()
        self.window.coord.position = new_pos
        if was_playing:
            voice = self.current_voice()
            lang = self.window.lang_combo.currentText()
            if voice is None or not voice.available:
                voice = self.pick_available(lang)
            if voice is not None:
                self.window._launch_worker(voice)
            else:
                self.window.coord.pause()
        self.window._refresh()
        self.refresh_seek()

    def jump_sentence(self, delta: int) -> None:
        """
        Jump backward or forward by a sentence, crossing paragraph boundaries if needed.

        Purpose:
            Enables fine-grained sentence-level stepping (Left/Right arrow keys and PREV/NEXT buttons).
            When moving backward (delta == -1) during playback:
              - A single click while mid-sentence restarts the CURRENT sentence from the beginning.
              - A second click in rapid succession (or when already near the start of the sentence)
                jumps to the PREVIOUS sentence.
              - Skips non-speakable / empty divider chunks (such as markdown '---').
        """
        if self.window.preview.original_edit.hasFocus() and not self.window.preview.original_edit.isReadOnly():
            from PySide6.QtGui import QTextCursor
            self.window.preview.original_edit.moveCursor(
                QTextCursor.MoveOperation.Left if delta < 0 else QTextCursor.MoveOperation.Right
            )
            return

        chunks = self.window.coord.get_chunks()
        if not chunks or self.window.coord.extracted is None:
            return
        self.window.preview.reset_scroll_grace()
        import time

        from readgoblin.speech.sanitize import sanitize_for_tts

        active_v = self.current_voice()
        combo_lang = getattr(self.window, "lang_combo", None) and self.window.lang_combo.currentText()
        active_lang = speech_language(getattr(active_v, "language", None), combo_lang, self._document_language())

        def _get_speakable_sentences(chunk_text: str) -> list[str]:
            raw_s = split_sentences(chunk_text)
            out: list[str] = []
            for s in raw_s:
                if not s.strip():
                    continue
                san = sanitize_for_tts(s, lang=active_lang)
                if san.strip():
                    out.append(s)
            return out

        curr_chunk_idx = self.window.coord.position
        if curr_chunk_idx < 0 or curr_chunk_idx >= len(chunks):
            curr_chunk_idx = 0

        curr_phrase_idx = getattr(self, "active_phrase_idx", 0)
        was_playing = (self.window.coord.state.state == AppState.PLAYING)
        now = time.time()

        if delta == -1 and was_playing:
            current_word = self.window.preview.get_current_word_index() if hasattr(self.window.preview, "get_current_word_index") else 0
            phrase_elapsed = now - getattr(self, "_current_phrase_start_time", 0.0)
            last_prev_time = getattr(self, "_last_prev_action_time", 0.0)
            is_quick_double_prev = (now - last_prev_time < 1.5)

            if not is_quick_double_prev and (current_word > 1 or phrase_elapsed > 1.2):
                self._last_prev_action_time = now
                self.window._stop_worker()
                target_chunk_text = chunks[curr_chunk_idx] if 0 <= curr_chunk_idx < len(chunks) else ""
                cur_sentences = _get_speakable_sentences(target_chunk_text)
                if not cur_sentences and target_chunk_text:
                    cur_sentences = split_sentences(target_chunk_text)
                target_phrase_text = cur_sentences[curr_phrase_idx] if 0 <= curr_phrase_idx < len(cur_sentences) else None

                self.window.preview.highlight_chunk(
                    target_chunk_text,
                    target_phrase_text,
                    phrase_idx=curr_phrase_idx,
                    start_word_idx=0,
                    speed=self.window.coord.speed,
                )

                self._jump_timer.start()

                self.window._refresh()
                self.refresh_seek()
                return

        self._last_prev_action_time = now

        current_sentences = _get_speakable_sentences(chunks[curr_chunk_idx])
        if not current_sentences:
            current_sentences = split_sentences(chunks[curr_chunk_idx]) or [chunks[curr_chunk_idx]]

        has_highlight = bool(
            self.window.preview.original_edit.extraSelections()
            or self.window.preview.translated_edit.extraSelections()
            or (hasattr(self.window.preview, "rich_view") and self.window.preview.rich_view and self.window.preview.rich_view.extraSelections())
        )

        if not was_playing and not has_highlight and delta > 0 and curr_phrase_idx == 0:
            target_chunk_idx = curr_chunk_idx
            target_phrase_idx = 0
        else:
            target_chunk_idx = curr_chunk_idx
            target_phrase_idx = curr_phrase_idx + delta

        if delta < 0:
            if target_phrase_idx < 0:
                found = False
                for idx in range(curr_chunk_idx - 1, -1, -1):
                    s_list = _get_speakable_sentences(chunks[idx])
                    if s_list:
                        target_chunk_idx = idx
                        target_phrase_idx = len(s_list) - 1
                        found = True
                        break
                if not found:
                    target_chunk_idx = 0
                    target_phrase_idx = 0
        elif delta > 0:
            if target_phrase_idx >= len(current_sentences):
                found = False
                for idx in range(curr_chunk_idx + 1, len(chunks)):
                    s_list = _get_speakable_sentences(chunks[idx])
                    if s_list:
                        target_chunk_idx = idx
                        target_phrase_idx = 0
                        found = True
                        break
                if not found:
                    target_chunk_idx = curr_chunk_idx
                    target_phrase_idx = len(current_sentences) - 1

        self.window.coord.position = target_chunk_idx
        self.active_phrase_idx = target_phrase_idx
        self.window._stop_worker()

        target_chunk_text = chunks[target_chunk_idx] if 0 <= target_chunk_idx < len(chunks) else ""
        target_sentences = _get_speakable_sentences(target_chunk_text)
        if not target_sentences and target_chunk_text:
            target_sentences = split_sentences(target_chunk_text)
        target_phrase_text = target_sentences[target_phrase_idx] if 0 <= target_phrase_idx < len(target_sentences) else None

        self.window.preview.highlight_chunk(
            target_chunk_text,
            target_phrase_text,
            phrase_idx=target_phrase_idx,
            start_word_idx=0,
            speed=self.window.coord.speed,
        )

        if was_playing:
            self._jump_timer.start()

        self.window._refresh()
        self.refresh_seek()

    def adjust_speed(self, delta: float) -> None:
        """
        Adjust current reading speed by a delta step and update the speed slider.

        Purpose:
            Provides keyboard shortcut handler (+, -, =) for adjusting reading speed.
        """
        val = int(round((self.window.coord.speed + delta) * 10))
        clamped_val = max(self.window.slider.minimum(), min(self.window.slider.maximum(), val))
        self.window.slider.setValue(clamped_val)
        settings = app_settings()
        settings.setValue("preferences/speed", clamped_val)

    def refresh_seek(self) -> None:
        """
        Synchronize seek slider range, sections, and current value with document state.

        Purpose:
            Reflects document chunk count, section markers, and playback position on the seek bar.
        """
        total = len(self.window.coord.get_chunks())
        if total == 0:
            self.window.seek.setEnabled(False)
            self.window.lbl_seek.setText("—")
            self.update_clock()
            return
        self.window.seek.setEnabled(True)
        self.window.seek.set_sections(self.window.coord.get_sections(), total, fractions=self.window.coord.get_section_fractions())
        if not self.window.seek.isSliderDown():
            frac = self.window.coord.get_progress_fraction(self.window.coord.position, self.active_phrase_idx, 0, 0)
            slider_val = round(frac * self.window.seek.maximum())
            self.window.seek.blockSignals(True)
            self.window.seek.setValue(slider_val)
            self.window.seek.blockSignals(False)
            if hasattr(self.window.seek, "_target_value"):
                self.window.seek._target_value = float(slider_val)
        self.update_seek_label()

    def update_seek_label(self) -> None:
        """
        Format and update the seek position label showing percentage.

        Purpose:
            Displays human-readable integer position feedback (e.g. '45%').
        """
        total = len(self.window.coord.get_chunks())
        if total == 0:
            self.window.lbl_seek.setText("—")
            return
        pct = int(round(self.window.seek.value() / self.window.seek.maximum() * 100))
        self.window.lbl_seek.setText(f"{pct}%")
        self.update_clock()

    def update_clock(self, jump: bool = False, fraction: float | None = None) -> None:
        """Refresh the LCD stopwatch from the current progress, document size and speed.

        While reading, the new estimate is handed to the continuous clock, which blends small
        differences in; ``jump`` (speed change, reading just started) or a large difference shows it at
        once. ``fraction`` is the exact reading position when known (else the slider value).
        """
        from readgoblin.ui.playback_clock import format_clock

        w = self.window
        if getattr(w, "lcd_panel", None) is None or getattr(w, "playback_clock", None) is None:
            return
        now = time.monotonic()
        if w.coord.extracted is None or not w.coord.get_chunks():
            self._smooth_clock.set_target(0.0, now, jump=True, limit=0.0)
            w.lcd_panel.set_clock_text("00:00")
            return
        if fraction is None:
            fraction = w.seek.value() / max(1, w.seek.maximum())
        frac = min(max(fraction, 0.0), 1.0)
        total_chars = w.coord.get_chunk_offsets()[-1]
        total = w.playback_clock.total_seconds(total_chars, w.coord.speed)
        self._smooth_clock.set_target(frac * total, now, jump=jump, limit=total)
        shown = self._smooth_clock.value(now)
        w.lcd_panel.set_clock_text(format_clock(shown))

    def _tick_clock(self) -> None:
        """Run the stopwatch continuously while reading; freeze it otherwise."""
        from readgoblin.ui.playback_clock import format_clock

        w = self.window
        lcd = getattr(w, "lcd_panel", None)
        if lcd is None:
            return
        now = time.monotonic()
        playing = w.coord.state.state == AppState.PLAYING and w.coord.extracted is not None
        if playing and not self._smooth_clock.running:
            self._smooth_clock.start(now)
        elif not playing and self._smooth_clock.running:
            self._smooth_clock.stop(now)
        if self._smooth_clock.running:
            lcd.set_clock_text(format_clock(self._smooth_clock.value(now)))

    def on_seek_moved(self, value: int) -> None:
        """
        Update seek percentage and label while the user is actively dragging the slider.

        Purpose:
            Provides responsive visual feedback without triggering audio restarts mid-drag.
        """
        total = len(self.window.coord.get_chunks())
        if total == 0:
            return
        self.window.seek.stop_walking()
        if hasattr(self.window.seek, "_smooth_timer") and self.window.seek._smooth_timer.isActive():
            self.window.seek._smooth_timer.stop()
        self.window.seek.blockSignals(True)
        self.window.seek.setValue(value)
        self.window.seek.blockSignals(False)
        self.window.seek.reset_walk()
        self.update_seek_label()

    def on_seek_released(self) -> None:
        """
        Seek to chunk and phrase position corresponding to slider value upon mouse release.

        Purpose:
            Maps slider position to chunk and phrase index, updates coordinator position,
            and restarts playback if speech was active.
        """
        total = len(self.window.coord.get_chunks())
        if total == 0 or self.window.coord.extracted is None:
            return
        self.window.seek.reset_walk()
        self.window.preview.reset_scroll_grace()
        was_playing = self.window.coord.state.state == AppState.PLAYING
        self.window._stop_worker()
        frac = self.window.seek.value() / self.window.seek.maximum()
        chunk_idx, phrase_idx, word_idx = self.window.coord.fraction_to_position(frac)
        self.window.coord.position = chunk_idx
        self.active_phrase_idx = phrase_idx
        if was_playing:
            voice = self.current_voice()
            lang = self.window.lang_combo.currentText()
            if voice is None or not voice.available or getattr(voice, "language", None) != lang:
                voice = self.pick_available(lang)
            if voice is None:
                self.window.coord.pause()
            else:
                self.window._launch_worker(voice, start_phrase_idx=phrase_idx, start_word_idx=word_idx)
        else:
            chunks = self.window.coord.get_chunks()
            if 0 <= chunk_idx < len(chunks):
                ch_text = chunks[chunk_idx]
                sents = split_sentences(ch_text)
                p_text = sents[phrase_idx] if 0 <= phrase_idx < len(sents) else None
                self.window.preview.highlight_chunk(
                    ch_text,
                    p_text,
                    phrase_idx=phrase_idx,
                    start_word_idx=word_idx,
                    speed=self.window.coord.speed,
                )
        self.window._refresh()
        self.refresh_seek()

    def on_voice_changed(self) -> None:
        """
        Restart playback with the newly selected voice if currently playing.

        Purpose:
            Enables dynamic voice switching during active speech synthesis.
        """
        v = self.window.voice_combo.currentData()
        if v is not None and getattr(v, "id", None):
            current_lang = self.window.lang_combo.currentText()
            settings = app_settings()
            settings.setValue(f"preferences/voice_{current_lang}", v.id)

        if self.window.coord.extracted is None:
            return
        if self.window.coord.state.state != AppState.PLAYING or self.worker is None:
            return

        # Flush debounced speed preference immediately
        if hasattr(self, "_speed_timer") and self._speed_timer.isActive():
            self._speed_timer.stop()
            self.apply_live_speed()

        voice = self.current_voice()
        lang = self.window.lang_combo.currentText()
        if voice is None or not voice.available or getattr(voice, "language", None) != lang:
            voice = self.pick_available(lang)
        if voice is None:
            self.window.lbl_status.setText(f"ERROR: no voice available for [{lang}]")
            return
        phrase_idx = self.active_phrase_idx
        word_idx = 0
        if hasattr(self.window.preview, "get_current_word_index"):
            word_idx = self.window.preview.get_current_word_index()
        if word_idx == 0 and getattr(self.window.preview, "_last_word_idx", 0) > 0:
            word_idx = self.window.preview._last_word_idx
        self.window._stop_worker()
        self.window._launch_worker(voice, start_phrase_idx=phrase_idx, start_word_idx=word_idx)
        self.window._refresh()

    def on_speed(self, v: int) -> None:
        """
        Handle user adjustment of playback speed slider.

        Purpose:
            Updates coordinator speed, syncs worker speed, and schedules a debounced live restart
            if playback is active so the user hears the speed change immediately.
        """
        speed = v / 10.0
        self.window.coord.set_speed(speed)
        if self.worker is not None:
            if hasattr(self.worker, "set_speed"):
                self.worker.set_speed(speed)
            else:
                self.worker.speed = speed
        self.window._refresh()
        self.update_clock(jump=True)  # the estimate is rescaled, not a reading step
        if self.window.coord.state.state == AppState.PLAYING and self.worker is not None:
            self._speed_timer.start()

    def on_speed_slider_released(self) -> None:
        """Handle speed slider release with immediate live playback update at new speed."""
        if self._speed_timer.isActive():
            self._speed_timer.stop()
        self.apply_live_speed()

    def apply_live_speed(self) -> None:
        """
        Apply speed change live to the coordinator and running worker smoothly.

        Purpose:
            Persists user speed preference to QSettings, forwards the new rate
            multiplier to the active worker, and if actively playing, restarts cleanly
            from the active phrase so the user hears the speed change immediately.
        """
        settings = app_settings()
        settings.setValue("preferences/speed", int(round(self.window.coord.speed * 10)))
        if self.worker is not None:
            if hasattr(self.worker, "set_speed"):
                self.worker.set_speed(self.window.coord.speed)
            else:
                self.worker.speed = self.window.coord.speed
        self.window._refresh()

        if getattr(self.window.coord, "state", None) and self.window.coord.state.state == AppState.PLAYING and self.worker is not None:
            voice = self.current_voice()
            lang_combo = getattr(self.window, "lang_combo", None)
            lang = lang_combo.currentText() if lang_combo is not None and hasattr(lang_combo, "currentText") else ""
            if voice is None or not getattr(voice, "available", True) or (lang and getattr(voice, "language", None) != lang):
                voice = self.pick_available(lang)
            if voice is None:
                return
            phrase_idx = self.active_phrase_idx
            word_idx = 0
            preview = getattr(self.window, "preview", None)
            if preview is not None and hasattr(preview, "get_current_word_index"):
                word_idx = preview.get_current_word_index()
            if word_idx == 0 and preview is not None and getattr(preview, "_last_word_idx", 0) > 0:
                word_idx = preview._last_word_idx
            self.stop_worker(clear_visual=False)
            self.window._launch_worker(voice, start_phrase_idx=phrase_idx, start_word_idx=word_idx)

    def on_volume(self, val: int) -> None:
        """
        Handle user adjustment of volume slider.

        Purpose:
            Updates local volume (0.0 - 1.0), adjusts system audio volume if supported,
            and updates the running worker's volume. QSettings are saved here.
        """
        self.volume = max(0.0, min(1.0, val / 100.0))
        self.window.lbl_volume.setText(f"{val}%")
        try:
            from readgoblin.speech.audio import set_process_audio_volume

            set_process_audio_volume(self.volume)
        except Exception:
            pass
        if self.worker is not None:
            self.worker.set_volume(self.volume)

    def on_volume_slider_released(self) -> None:
        """Save volume preference when user releases the slider."""
        settings = app_settings()
        settings.setValue("preferences/volume", self.window.vol_slider.value())

    def adjust_volume(self, delta: int) -> None:
        """Adjust volume by delta percentage points via keyboard shortcut."""
        cur = self.window.vol_slider.value()
        new_val = max(0, min(100, cur + delta))
        self.window.vol_slider.setValue(new_val)
        settings = app_settings()
        settings.setValue("preferences/volume", new_val)

    def seek_to_chunk(self, chunk_idx: int, phrase_idx: int = 0) -> None:
        """Seek to a specific chunk/paragraph and phrase."""
        self.seek_to_phrase(chunk_idx, phrase_idx, 0)

    def seek_to_phrase(self, chunk_idx: int, phrase_idx: int = 0, word_idx: int = 0) -> None:
        """
        Seek playback to an exact chunk, sentence, and word position.

        Purpose:
            Implements interactive click-to-seek from the document preview widget.
            Provides immediate visual highlight feedback and launches audio synthesis
            from the clicked word.
        """
        paste_ctl = getattr(self.window, "paste_ctl", None)
        if paste_ctl is not None and not getattr(paste_ctl, "is_file_document", False) and paste_ctl.debounce_timer.isActive():
            paste_ctl.debounce_timer.stop()
            paste_ctl.process_pasted_text()

        import time

        now = time.time()
        last_time, last_c, last_p, last_w = getattr(self, "_last_seek_info", (0.0, -1, -1, -1))
        if (now - last_time < 0.15) and last_c == chunk_idx and last_p == phrase_idx and last_w == word_idx:
            return
        self._last_seek_info = (now, chunk_idx, phrase_idx, word_idx)

        # Stop auto-return countdown and transfer playback home tab to the double-clicked tab
        self.window.tab_sync_ctl.auto_return_timer.stop()
        self.window.tab_sync_ctl.playback_source = self.window.preview.currentWidget()
        self.window.preview.playback_source = self.window.tab_sync_ctl.playback_source

        # Ensure coordinator translation state and language match the active tab
        is_translated_tab = (
            self.window.preview.currentWidget() == self.window.preview.translated_edit
            and bool(self.window.coord.extracted and self.window.coord.extracted.translated_text)
        )
        if self.window.coord.translate_enabled != is_translated_tab:
            self.window.coord.translate_enabled = is_translated_tab

        src_lang, tgt_lang = self.window._get_translation_direction()
        if is_translated_tab:
            desired_lang = tgt_lang
        else:
            desired_lang = (self.window.coord.extracted.detected_language if self.window.coord.extracted else None) or src_lang or "en"

        if self.window.lang_combo.currentText() != desired_lang:
            self.window.lang_combo.blockSignals(True)
            self.window.lang_combo.setCurrentText(desired_lang)
            self.window.lang_combo.blockSignals(False)
            self.window._on_language_changed()

        # Flush debounced speed preference immediately
        if hasattr(self, "_speed_timer") and self._speed_timer.isActive():
            self._speed_timer.stop()
            self.apply_live_speed()

        chunks = self.window.coord.get_chunks()
        total = len(chunks)
        if total == 0:
            return
        chunk_idx = max(0, min(total - 1, chunk_idx))
        self.window.coord.position = chunk_idx
        self.active_phrase_idx = phrase_idx
        self._current_phrase_start_time = now
        self._last_prev_action_time = 0.0
        self.window.preview.reset_scroll_grace()
        state = self.window.coord.state.state
        self.window._stop_worker()

        sentences = split_sentences(chunks[chunk_idx])
        p_text = sentences[phrase_idx] if 0 <= phrase_idx < len(sentences) else None
        self.window.preview.highlight_chunk(
            chunks[chunk_idx],
            p_text,
            phrase_idx=phrase_idx,
            start_word_idx=word_idx,
            speed=self.window.coord.speed,
        )

        voice = self.current_voice()
        lang = self.window.lang_combo.currentText()
        if voice is None or not voice.available or getattr(voice, "language", None) != lang:
            voice = self.pick_available(lang)
        if voice is not None:
            if state != AppState.PLAYING:
                if self.window.coord.state.state == AppState.ERROR:
                    if self.window.coord.extracted is not None:
                        self.window.coord.state.transition(AppState.READY)
                    else:
                        self.window.coord.state.transition(AppState.IDLE)
                elif self.window.coord.state.state in (AppState.STOPPED, AppState.IDLE) and self.window.coord.extracted is not None:
                    self.window.coord.state.transition(AppState.READY)
                try:
                    self.window.coord.start()
                except Exception:
                    pass
            self.window._launch_worker(voice, start_phrase_idx=phrase_idx, start_word_idx=word_idx)
        self.window._refresh()
        self.refresh_seek()
