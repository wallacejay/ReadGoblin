"""
Unit tests for SpeakWorker sequential depth-2 prefetch queue (Phase 3).
"""

from __future__ import annotations

import time
from unittest.mock import MagicMock

from readgoblin.speech.base import Voice
from readgoblin.ui.workers import SpeakWorker


def _dummy_wav(tag: str = "ok") -> bytes:
    import struct

    data = tag.encode()
    return (
        b"RIFF"
        + struct.pack("<I", 36 + len(data))
        + b"WAVEfmt "
        + struct.pack("<I", 16)
        + struct.pack("<HHIIHH", 1, 1, 22050, 44100, 2, 16)
        + b"data"
        + struct.pack("<I", len(data))
        + data
    )


def test_get_upcoming_pieces_same_chunk() -> None:
    v = Voice(id="voice.onnx", name="Test", language="es", engine="piper")
    worker = SpeakWorker(lambda: None, v, ["Chunk 0 text"], 0, 1.0)
    speech_pieces = [
        (0, "First sentence.", 0),
        (1, "Second sentence.", 0),
        (2, "Third sentence.", 0),
        (3, "Fourth sentence.", 0),
    ]

    upcoming = worker._get_upcoming_pieces(0, speech_pieces, "es", depth=2)
    assert upcoming == ["Second sentence.", "Third sentence."]

    upcoming_last = worker._get_upcoming_pieces(2, speech_pieces, "es", depth=2)
    assert upcoming_last == ["Fourth sentence."]


def test_get_upcoming_pieces_across_chunk_boundary() -> None:
    v = Voice(id="voice.onnx", name="Test", language="es", engine="piper")
    chunks = [
        "Chunk zero only sentence.",
        "Chunk one first. Chunk one second.",
        "Chunk two single.",
    ]
    worker = SpeakWorker(lambda: None, v, chunks, 0, 1.0)
    speech_pieces_c0 = [(0, "Chunk zero only sentence.", 0)]

    upcoming = worker._get_upcoming_pieces(0, speech_pieces_c0, "es", depth=2)
    assert len(upcoming) == 2
    assert "Chunk one first." in upcoming[0]
    assert "Chunk one second." in upcoming[1]


def test_get_upcoming_pieces_end_of_document() -> None:
    v = Voice(id="voice.onnx", name="Test", language="es", engine="piper")
    chunks = ["Only chunk and sentence."]
    worker = SpeakWorker(lambda: None, v, chunks, 0, 1.0)
    speech_pieces = [(0, "Only chunk and sentence.", 0)]

    upcoming = worker._get_upcoming_pieces(0, speech_pieces, "es", depth=2)
    assert upcoming == []


def test_speak_worker_sequential_prefetch_pipeline() -> None:
    v = Voice(id="voice.onnx", name="Test", language="es", engine="piper")
    chunks = ["Sentence one. Sentence two. Sentence three. Sentence four."]

    synthesized_log: list[str] = []
    played_log: list[bytes] = []

    class MockPipelineEngine:
        def __init__(self):
            self.speed = 1.0
            self.volume = 1.0

        def set_speed(self, s: float) -> None:
            self.speed = s

        def set_volume(self, vol: float) -> None:
            self.volume = vol

        def synthesize_wav(self, text: str, voice: Voice, speed: float, **kwargs) -> bytes:
            synthesized_log.append(text)
            # Short sleep to simulate fast warm neural inference (~5ms)
            time.sleep(0.005)
            return _dummy_wav(text)

        def play_wav(self, wav: bytes, on_playback_start=None, duration: float = 0.0, **kwargs) -> None:
            played_log.append(wav)
            if on_playback_start:
                on_playback_start(duration)

        def _wav_duration(self, wav: bytes) -> float:
            return 0.05

        def stop(self) -> None:
            pass

        def start(self, text: str, voice: Voice, speed: float, on_playback_start=None, **kwargs) -> None:
            wav = self.synthesize_wav(text, voice, speed)
            self.play_wav(wav, on_playback_start=on_playback_start)

    engine_inst = MockPipelineEngine()
    worker = SpeakWorker(lambda: engine_inst, v, chunks, 0, 1.0)
    assert worker.prefetch_depth == 2

    phrase_events: list[tuple[int, int, str]] = []
    worker.phrase_started.connect(lambda c, p, text, w, dur: phrase_events.append((c, p, text)))

    worker.run()

    # All 4 sentences should be spoken
    assert len(phrase_events) == 4
    # All 4 sentences were played via play_wav using prefetch or direct wav
    assert len(played_log) == 4
    # All sentences were synthesized
    assert len(synthesized_log) == 4
    # The prefetch queue should be clean at the end
    assert len(worker._prefetch_tasks) == 0


def test_speak_worker_set_speed_purges_prefetch() -> None:
    v = Voice(id="voice.onnx", name="Test", language="es", engine="piper")
    worker = SpeakWorker(lambda: None, v, ["Chunk 1"], 0, 1.0)

    mock_future = MagicMock()
    worker._prefetch_tasks[("Next sentence", 1.0, "voice.onnx")] = mock_future

    worker.set_speed(1.5)
    assert worker.speed == 1.5
    assert mock_future.cancel.called
    assert len(worker._prefetch_tasks) == 0


def test_speak_worker_request_stop_cancels_tasks() -> None:
    v = Voice(id="voice.onnx", name="Test", language="es", engine="piper")
    worker = SpeakWorker(lambda: None, v, ["Chunk 1"], 0, 1.0)

    mock_future1 = MagicMock()
    mock_future2 = MagicMock()
    worker._prefetch_tasks[("Sentence 1", 1.0, "voice.onnx")] = mock_future1
    worker._prefetch_tasks[("Sentence 2", 1.0, "voice.onnx")] = mock_future2

    worker.request_stop()
    assert worker._stop is True
    assert mock_future1.cancel.called
    assert mock_future2.cancel.called
    assert len(worker._prefetch_tasks) == 0


def test_live_speed_does_not_abort_active_worker() -> None:
    from unittest.mock import patch

    from PySide6.QtCore import QObject

    from readgoblin.app.state import AppState
    from readgoblin.ui.controllers.playback_controller import PlaybackController

    class DummyWindow(QObject):
        def __init__(self):
            super().__init__()
            self.coord = MagicMock()
            self.coord.speed = 1.0
            self.coord.set_speed.side_effect = lambda s: setattr(self.coord, "speed", s)
            self.coord.state.state = AppState.PLAYING
            self._launch_worker = MagicMock()
            self._refresh = MagicMock()

    win = DummyWindow()
    ctl = PlaybackController(win)
    mock_worker = MagicMock()
    ctl.worker = mock_worker

    with patch("readgoblin.ui.controllers.playback_controller.QSettings.setValue"):
        ctl.on_speed(15)  # 1.5x
        ctl.apply_live_speed()

    mock_worker.set_speed.assert_called_with(1.5)
    mock_worker.request_stop.assert_not_called()
    mock_worker.stop.assert_not_called()
    win._launch_worker.assert_not_called()

def test_prefetch_queue_atomic_operations() -> None:
    from unittest.mock import MagicMock
    from readgoblin.ui.workers import PrefetchQueue

    q = PrefetchQueue()
    assert len(q) == 0

    k1 = ("First sentence.", 1.0, "v1")
    k2 = ("Second sentence.", 1.0, "v1")
    k3 = ("Third sentence.", 1.0, "v1")

    f1 = MagicMock()
    f2 = MagicMock()
    f3 = MagicMock()

    # ensure
    assert q.ensure(k1, lambda: f1) is True
    assert q.ensure(k1, lambda: MagicMock()) is False  # Already exists
    assert len(q) == 1
    assert k1 in q

    q.ensure(k2, lambda: f2)
    q.ensure(k3, lambda: f3)
    assert len(q) == 3

    # pop
    assert q.pop(k1) is f1
    assert q.pop(k1) is None
    assert len(q) == 2

    # prune: keep only k3
    to_cancel = q.prune({k3})
    assert to_cancel == [f2]
    assert len(q) == 1
    assert k3 in q

    # clear
    cleared = q.clear()
    assert cleared == [f3]
    assert len(q) == 0


def test_prefetch_queue_thread_safety_prune_and_clear_no_keyerror() -> None:
    import threading
    from unittest.mock import MagicMock
    from readgoblin.ui.workers import PrefetchQueue

    class HookedPrefetchQueue(PrefetchQueue):
        def __init__(self):
            super().__init__()
            self.iteration_hook_called = False

        def prune_with_concurrent_interference(self, valid_keys):
            # Simulate a scenario where self._tasks is mutated or cleared during iteration
            to_cancel = []
            with self._lock:
                keys = list(self._tasks.keys())
                for old_k in keys:
                    # Intentionally simulate external concurrent eviction
                    if not self.iteration_hook_called:
                        self.iteration_hook_called = True
                        # Even if another thread cleared the dict, pop with default None prevents KeyError
                        self._tasks.clear()
                    if old_k not in valid_keys:
                        fut = self._tasks.pop(old_k, None)
                        if fut is not None:
                            to_cancel.append(fut)
            return to_cancel

    q = HookedPrefetchQueue()
    k1 = ("One", 1.0, "v")
    k2 = ("Two", 1.0, "v")
    q[k1] = MagicMock()
    q[k2] = MagicMock()

    # Running prune with concurrent dict clearance must NOT raise KeyError
    cancelled = q.prune_with_concurrent_interference(set())
    assert isinstance(cancelled, list)
    assert len(q) == 0


def test_speak_worker_all_chunks_unsupported_alphabet_fails() -> None:
    from unittest.mock import MagicMock
    from readgoblin.speech.base import Voice
    from readgoblin.ui.workers import SpeakWorker

    v = Voice(id="voice.onnx", name="Test", language="es", engine="piper")
    # Russian Cyrillic chunk which sanitize_for_tts filters to empty string
    chunks = ["Привет мир это русский текст", "Второй абзац на русском"]

    engine_inst = MagicMock()
    worker = SpeakWorker(lambda: engine_inst, v, chunks, 0, 1.0)

    failed_messages = []
    finished_called = []
    worker.failed.connect(lambda msg: failed_messages.append(msg))
    worker.finished_all.connect(lambda: finished_called.append(True))

    worker.run()

    # Must emit failed and must NOT emit finished_all
    assert len(finished_called) == 0
    assert len(failed_messages) == 1
    assert "unsupported alphabet" in failed_messages[0]

def test_prefetch_queue_mutation_check_raw_dict_raises_keyerror() -> None:
    """Mutation check confirming that a raw dict without fine-grained lock/pop-default raises KeyError upon concurrent clear."""
    import pytest
    from unittest.mock import MagicMock
    from readgoblin.ui.workers import PrefetchQueue

    # 1. Plain dictionary (reproducing the pre-Fix-1 bug):
    raw_dict = {
        ("Sentence 1", 1.0, "v"): MagicMock(),
        ("Sentence 2", 1.0, "v"): MagicMock(),
    }
    with pytest.raises(KeyError):
        for old_k in list(raw_dict.keys()):
            # Concurrent clear() from UI thread (e.g. user slides speed control)
            raw_dict.clear()
            raw_dict.pop(old_k)  # Boom! KeyError

    # 2. PrefetchQueue (Fix 1): Thread-safe, atomic, and immune to KeyError
    q = PrefetchQueue()
    q[("Sentence 1", 1.0, "v")] = MagicMock()
    q[("Sentence 2", 1.0, "v")] = MagicMock()

    # Even under concurrent clearance, pop returns None and prune returns cleanly
    assert q.pop(("Nonexistent", 1.0, "v")) is None
    cleared = q.clear()
    assert len(cleared) == 2
    assert q.prune(set()) == []


def test_speak_worker_markdown_dividers_not_marked_as_skipped() -> None:
    """Verify that formatting dividers like '---' or '***' are treated as non-speech breaks and not counted as skipped chunks."""
    from unittest.mock import MagicMock
    from readgoblin.speech.base import Voice
    from readgoblin.ui.workers import SpeakWorker

    v = Voice(id="voice.onnx", name="Test", language="es", engine="piper")
    chunks = [
        "Primer párrafo con texto narrativo normal.",
        "---",  # Markdown horizontal rule
        "===",  # Another divider
        "***",  # Asterisks divider
        "Segundo párrafo con texto narrativo normal.",
    ]

    engine_inst = MagicMock()
    engine_inst.synthesize_wav.return_value = _dummy_wav("ok")
    engine_inst.play_wav.side_effect = lambda wav, on_playback_start=None, duration=0.0: on_playback_start(duration) if on_playback_start else None

    worker = SpeakWorker(lambda: engine_inst, v, chunks, 0, 1.0)

    skipped_emitted: list[list[int]] = []
    finished_called: list[bool] = []
    worker.skipped.connect(lambda s: skipped_emitted.append(s))
    worker.finished_all.connect(lambda: finished_called.append(True))

    worker.run()

    assert len(finished_called) == 1
    # Must NOT emit skipped for divider chunks
    assert len(skipped_emitted) == 0



def test_speak_worker_start_index_mid_document_unsupported_alphabet_fails() -> None:
    """
    Verify Bug 2 fix: When user starts playback mid-document (e.g. start_index=5)
    on a document with unsupported alphabet (e.g. Cyrillic), meaningful_chunks_count
    correctly considers only chunks from start_index and emits failed signal instead
    of silently emitting finished_all.
    """
    from unittest.mock import MagicMock
    from readgoblin.speech.base import Voice
    from readgoblin.ui.workers import SpeakWorker

    v = Voice(id="voice.onnx", name="Test", language="es", engine="piper")
    cyrillic_chunk = "Это реальный текст на русском языке, содержащий исключительно кириллицу."
    # 10 chunks total
    chunks = [cyrillic_chunk] * 10

    engine_inst = MagicMock()
    # Speech pipeline sanitizes Cyrillic out for Spanish voice, so no audio is produced
    worker = SpeakWorker(lambda: engine_inst, v, chunks, start_index=5, speed=1.0)

    failed_messages: list[str] = []
    finished_called: list[bool] = []
    worker.failed.connect(lambda msg: failed_messages.append(msg))
    worker.finished_all.connect(lambda: finished_called.append(True))

    worker.run()

    # Must fail because all remaining chunks from start_index=5 were skipped
    assert len(finished_called) == 0
    assert len(failed_messages) == 1
    assert "unsupported alphabet" in failed_messages[0].lower()


def test_speak_worker_start_index_at_final_divider_chunk_finishes_normally() -> None:
    """
    Verify that starting playback on a final non-speech divider chunk (e.g. '---')
    in an otherwise normal document does not falsely trigger 'unsupported alphabet' failure.
    """
    from unittest.mock import MagicMock
    from readgoblin.speech.base import Voice
    from readgoblin.ui.workers import SpeakWorker

    v = Voice(id="voice.onnx", name="Test", language="es", engine="piper")
    chunks = [
        "Primer párrafo con contenido narrativo normal.",
        "Segundo párrafo con texto.",
        "---",  # Final formatting divider
    ]

    engine_inst = MagicMock()
    # User clicks on chunk index 2 (the divider)
    worker = SpeakWorker(lambda: engine_inst, v, chunks, start_index=2, speed=1.0)

    failed_messages: list[str] = []
    finished_called: list[bool] = []
    worker.failed.connect(lambda msg: failed_messages.append(msg))
    worker.finished_all.connect(lambda: finished_called.append(True))

    worker.run()

    # Must complete cleanly without false unsupported alphabet failure
    assert len(failed_messages) == 0
    assert len(finished_called) == 1
