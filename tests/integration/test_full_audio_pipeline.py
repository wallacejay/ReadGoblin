"""
End-to-end integration test suite with continuous in-memory synthetic audio.

Validates the full speech and document pipeline:
1. Document loading into Coordinator -> chunking and sentence boundary detection.
2. In-memory synthetic audio generation, loudness normalization, and PCM volume scaling.
3. Audio buffer preparation with DAC lead-in silence.
4. SpeakWorker playback execution across sentences with signal emission (chunk_started, phrase_started, chunk_done, finished_all).
5. State transitions (IDLE -> READY -> PLAYING -> PAUSED -> PLAYING -> STOPPED -> IDLE).
6. Character-weighted seek calculation and round-trip position mapping (fraction_to_position, get_progress_fraction).
7. Seeking to specific paragraph and sentence indices and resuming without re-reading prior content.
8. Dynamic live speed and volume updates during continuous playback.
9. Cooperative thread cancellation.
"""

from __future__ import annotations

import io
import math
import struct
import threading
import time
import wave

import numpy as np
import pytest

from readgoblin.app.coordinator import Coordinator
from readgoblin.app.errors import TtsError
from readgoblin.app.state import AppState
from readgoblin.speech.audio import normalize_speech_audio, scale_pcm_volume
from readgoblin.speech.audio_player import AudioPlayer
from readgoblin.speech.base import Voice
from readgoblin.ui.workers import SpeakWorker


def _generate_synthetic_pcm_wav(
    duration_sec: float = 0.05,
    sample_rate: int = 16000,
    frequency: float = 440.0,
    amplitude: float = 0.6,
) -> bytes:
    """Generate an in-memory 16-bit mono PCM WAV byte stream for integration tests."""
    num_samples = int(duration_sec * sample_rate)
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        frames = bytearray()
        for i in range(num_samples):
            val = int(32767.0 * amplitude * math.sin(2.0 * math.pi * frequency * i / sample_rate))
            frames.extend(struct.pack("<h", max(-32768, min(32767, val))))
        w.writeframes(frames)
    return out.getvalue()


class SyntheticAudioEngine:
    """
    In-memory TTS engine that synthesizes and plays audio without external dependencies.
    """

    def __init__(self, sentence_duration: float = 0.03) -> None:
        self.sentence_duration = sentence_duration
        self.speed: float = 1.0
        self.volume: float = 1.0
        self.spoken_texts: list[str] = []
        self.speed_history: list[float] = []
        self.volume_history: list[float] = []
        self.player = AudioPlayer()
        self._stop_event = threading.Event()

    def set_speed(self, speed: float) -> None:
        self.speed = float(speed)
        self.speed_history.append(self.speed)

    def set_volume(self, volume: float) -> None:
        self.volume = max(0.0, min(1.0, float(volume)))
        self.volume_history.append(self.volume)
        self.player.set_volume(self.volume)

    def _wav_duration(self, wav: bytes) -> float:
        try:
            with wave.open(io.BytesIO(wav), "rb") as r:
                return r.getnframes() / float(r.getframerate())
        except Exception:
            return self.sentence_duration

    def start(
        self,
        text: str,
        voice: Voice,
        speed: float,
        on_playback_start=None,
        lead_in_ms: int | None = None,
    ) -> None:
        self.set_speed(speed)
        self.spoken_texts.append(text)

        # 1. Generate synthetic WAV for this sentence
        raw_wav = _generate_synthetic_pcm_wav(
            duration_sec=self.sentence_duration,
            sample_rate=16000,
            amplitude=0.5,
        )

        # 2. Pipeline processing: normalize and scale
        normalized_wav = normalize_speech_audio(raw_wav)
        scaled_wav = scale_pcm_volume(normalized_wav, self.volume)

        # 3. Simulate continuous playback with start callback
        dur = self._wav_duration(scaled_wav)
        if on_playback_start:
            try:
                on_playback_start(dur, scaled_wav)
            except TypeError:
                on_playback_start(dur)

        # Brief sleep to simulate real-time playback pacing
        time.sleep(dur / max(0.5, self.speed))

    def play_wav(
        self,
        wav: bytes,
        on_playback_start=None,
        duration: float | None = None,
        lead_in_ms: int | None = None,
    ) -> None:
        dur = duration if duration is not None else self._wav_duration(wav)
        if on_playback_start:
            try:
                on_playback_start(dur, wav)
            except TypeError:
                on_playback_start(dur)
        time.sleep(dur / max(0.5, self.speed))

    def stop(self) -> None:
        self._stop_event.set()
        self.player.stop()

    def pause(self) -> None:
        self.player.pause()

    def resume(self) -> None:
        self.player.resume()


class TestFullAudioPipelineIntegration:
    """Integration tests verifying full audio, state machine, and SpeakWorker coordination."""

    def test_synthetic_audio_generation_and_normalization_pipeline(self):
        """Verify generation, loudness normalization, and buffer prep with lead-in silence."""
        raw_wav = _generate_synthetic_pcm_wav(duration_sec=0.1, sample_rate=16000, amplitude=0.8)
        assert len(raw_wav) > 44

        norm_wav = normalize_speech_audio(raw_wav, target_rms=0.145, max_peak=0.92)
        assert len(norm_wav) > 44

        scaled_wav = scale_pcm_volume(norm_wav, volume=0.5)
        assert len(scaled_wav) > 44

        player = AudioPlayer()
        prep_wav, prep_dur = player._prepare_playback_wav(scaled_wav, volume=1.0, target_lead_ms=100)
        assert prep_dur > 0.1

        # Check lead-in silence was added
        with wave.open(io.BytesIO(prep_wav), "rb") as r:
            frames = r.readframes(r.getnframes())
            pcm = np.frombuffer(frames, dtype=np.int16)
        # Leading 80ms should be digital silence (all zeros or near zero)
        leading_samples = pcm[: int(0.08 * 16000)]
        assert np.max(np.abs(leading_samples)) == 0

    def test_e2e_coordinator_to_worker_audio_playback_flow(self, qapp, tmp_path):
        """Verify Coordinator document parsing through SpeakWorker playback execution."""
        doc_path = tmp_path / "test_pipeline.txt"
        doc_path.write_text(
            "Quantum state vector represents a physical state. Let |psi> be normalized.\n\n"
            "The Hamiltonian governs time evolution. Energy eigenvalues are discrete.\n\n"
            "Measurements collapse the wave function to an eigenstate.",
            encoding="utf-8",
        )

        coord = Coordinator()
        extracted = coord.open_document(doc_path)
        assert coord.state.state == AppState.READY
        assert len(extracted.paragraphs) == 3

        chunks = coord.get_chunks()
        assert len(chunks) == 3

        engine = SyntheticAudioEngine(sentence_duration=0.01)
        voice = Voice(id="synth-voice", name="Synthetic Voice", language="en", engine="synthetic")

        chunks_started: list[tuple[int, str]] = []
        phrases_started: list[tuple[int, int, str, int, float]] = []
        chunks_done: list[int] = []
        finished_events: list[bool] = []

        worker = SpeakWorker(
            engine_factory=lambda: engine,
            voice=voice,
            chunks=chunks,
            start_index=0,
            speed=1.25,
            volume=0.8,
        )

        worker.chunk_started.connect(lambda idx, text: chunks_started.append((idx, text)))
        worker.phrase_started.connect(
            lambda c_idx, p_idx, text, w_idx, dur: phrases_started.append(
                (c_idx, p_idx, text, w_idx, dur)
            )
        )
        worker.chunk_done.connect(chunks_done.append)
        worker.finished_all.connect(lambda: finished_events.append(True))

        coord.start()
        assert coord.state.state == AppState.PLAYING

        # Run worker to completion
        worker.run()

        coord.stop()
        assert coord.state.state == AppState.STOPPED

        # 1. Verify chunks
        assert len(chunks_started) == 3
        assert [c[0] for c in chunks_started] == [0, 1, 2]
        assert chunks_done == [0, 1, 2]

        # 2. Verify phrases (sentences)
        assert len(phrases_started) >= 5
        assert len(engine.spoken_texts) >= 5

        # 3. Verify finished event
        assert finished_events == [True]

    def test_e2e_playback_state_transitions_pause_resume_stop(self, tmp_path):
        """Verify valid state transitions and guard against illegal state changes."""
        coord = Coordinator()
        assert coord.state.state == AppState.IDLE

        # Cannot play from IDLE without a document
        with pytest.raises(TtsError):
            coord.start()

        # Cannot pause from IDLE
        assert coord.state.can_transition(AppState.PAUSED) is False
        coord.pause()
        assert coord.state.state == AppState.IDLE

        # Load a document to reach READY
        doc_path = tmp_path / "doc.txt"
        doc_path.write_text("First paragraph.\n\nSecond paragraph.", encoding="utf-8")
        coord.open_document(doc_path)
        assert coord.state.state == AppState.READY

        # READY -> PLAYING
        coord.start()
        assert coord.state.state == AppState.PLAYING

        # PLAYING -> PAUSED
        coord.pause()
        assert coord.state.state == AppState.PAUSED

        # PAUSED -> PLAYING (resume)
        coord.resume()
        assert coord.state.state == AppState.PLAYING

        # PLAYING -> STOPPED
        coord.stop()
        assert coord.state.state == AppState.STOPPED
        assert coord.position == 0

        # STOPPED -> IDLE
        assert coord.state.transition(AppState.IDLE) is True
        assert coord.state.state == AppState.IDLE

    def test_e2e_character_weighted_seek_time_and_position_mapping(self, tmp_path):
        """Verify seek calculations, character offsets, and round-trip position mapping."""
        doc_path = tmp_path / "mapping_test.txt"
        doc_path.write_text(
            "Short paragraph.\n\n"
            "A slightly longer second paragraph with more sentences. Here is another sentence.\n\n"
            "Final concluding paragraph with additional discussion points.",
            encoding="utf-8",
        )

        coord = Coordinator()
        coord.open_document(doc_path)

        offsets = coord.get_chunk_offsets()
        assert len(offsets) == 4
        assert offsets[0] == 0
        total_chars = offsets[-1]
        assert total_chars > 0

        # Progress fraction at start
        frac_start = coord.get_progress_fraction(0, 0, 0)
        assert frac_start == 0.0

        # Fraction in middle paragraph
        frac_mid = coord.get_progress_fraction(1, 0, 0)
        assert 0.0 < frac_mid < 1.0

        # Map fraction back to position
        chunk_idx, phrase_idx, word_idx = coord.fraction_to_position(frac_mid)
        assert chunk_idx == 1
        assert phrase_idx == 0

        # Seek to 50% through document
        seek_chunk, seek_phrase, _ = coord.fraction_to_position(0.50)
        assert seek_chunk in (1, 2)

        # Progress fraction at end
        frac_end = coord.get_progress_fraction(2, 0, 0)
        assert frac_end > frac_mid

    def test_e2e_playback_seek_and_resume_position(self, tmp_path):
        """Verify seeking to a specific paragraph starts playback from that exact position."""
        doc_path = tmp_path / "seek_test.txt"
        doc_path.write_text(
            "Paragraph zero text.\n\n"
            "Paragraph one text.\n\n"
            "Paragraph two first sentence. Paragraph two second sentence.\n\n"
            "Paragraph three concluding text.",
            encoding="utf-8",
        )

        coord = Coordinator()
        coord.open_document(doc_path)
        chunks = coord.get_chunks()
        assert len(chunks) == 4

        engine = SyntheticAudioEngine(sentence_duration=0.01)
        voice = Voice(id="synth-voice", name="Synthetic", language="en", engine="synthetic")

        chunks_started: list[int] = []
        phrases_started: list[tuple[int, int]] = []

        # Seek to Paragraph 2, sentence 1 (second sentence)
        worker = SpeakWorker(
            engine_factory=lambda: engine,
            voice=voice,
            chunks=chunks,
            start_index=2,
            start_phrase_index=1,
            speed=1.0,
        )

        worker.chunk_started.connect(lambda idx, _: chunks_started.append(idx))
        worker.phrase_started.connect(
            lambda c_idx, p_idx, *args: phrases_started.append((c_idx, p_idx))
        )

        worker.run()

        # Should only have spoken Paragraph 2 and Paragraph 3
        assert chunks_started == [2, 3]
        # In paragraph 2, it only spoke sentence 1 (skipping sentence 0)
        assert (2, 0) not in phrases_started
        assert (2, 1) in phrases_started
        assert (3, 0) in phrases_started

    def test_e2e_speed_and_volume_dynamic_update_during_playback(self):
        """Verify dynamic speed and volume updates propagate to the TTS engine."""
        engine = SyntheticAudioEngine(sentence_duration=0.01)
        voice = Voice(id="synth", name="Synth", language="en", engine="synth")
        chunks = ["Paragraph one.", "Paragraph two.", "Paragraph three."]

        worker = SpeakWorker(
            engine_factory=lambda: engine,
            voice=voice,
            chunks=chunks,
            start_index=0,
            speed=1.0,
            volume=0.5,
        )

        def on_chunk_done(idx: int):
            if idx == 0:
                worker.set_speed(1.5)
                worker.set_volume(0.8)

        worker.chunk_done.connect(on_chunk_done)
        worker.run()

        assert 1.5 in engine.speed_history
        assert 0.8 in engine.volume_history

    def test_e2e_cooperative_cancellation_during_continuous_speech(self):
        """Verify worker halts playback cleanly when stopped midway through chunks."""
        engine = SyntheticAudioEngine(sentence_duration=0.02)
        voice = Voice(id="synth", name="Synth", language="en", engine="synth")
        chunks = [f"Paragraph number {i} with some long text to speak." for i in range(20)]

        worker = SpeakWorker(
            engine_factory=lambda: engine,
            voice=voice,
            chunks=chunks,
            start_index=0,
            speed=1.0,
        )

        chunks_played: list[int] = []

        def on_chunk_started(idx: int, text: str):
            chunks_played.append(idx)
            if idx >= 2:
                worker.cancel()

        worker.chunk_started.connect(on_chunk_started)
        worker.run()

        # Should have stopped after chunk 2
        assert len(chunks_played) <= 3
        assert worker.index <= 3
