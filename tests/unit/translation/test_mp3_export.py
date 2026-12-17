import io
import pathlib
import sys
import types
import wave
import pytest

from readgoblin.speech.base import Voice
from readgoblin.ui.workers import ExportAudioWorker


def _generate_dummy_wav(duration_secs: float = 0.2, rate: int = 22050) -> bytes:
    bio = io.BytesIO()
    with wave.open(bio, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        samples = (5000).to_bytes(2, "little", signed=True) * int(rate * duration_secs)
        w.writeframes(samples)
    return bio.getvalue()


class DummyTtsEngine:
    def __init__(self):
        self._speed = 1.0
        self._volume = 1.0

    def set_speed(self, speed):
        self._speed = speed

    def set_volume(self, volume):
        self._volume = volume

    def synthesize_wav(self, text, voice, speed):
        return _generate_dummy_wav(0.1)


def test_export_audio_worker_path_default(tmp_path):
    out = tmp_path / "test_book"
    worker = ExportAudioWorker(
        DummyTtsEngine,
        Voice("v1", "Voice 1", "en", "dummy", True),
        ["Chunk one"],
        out,
    )
    assert worker.output_path.suffix == ".mp3"


def test_export_audio_worker_mp3_streaming(tmp_path, monkeypatch):
    # Mock lameenc encoder to verify streaming encoding without intermediate WAV
    mock_lameenc = types.ModuleType("lameenc")
    encoded_chunks = []
    flushed = []

    class MockEncoder:
        def __init__(self):
            self.bit_rate = None
            self.sample_rate = None
            self.channels = None
            self.quality = None

        def set_bit_rate(self, br):
            self.bit_rate = br

        def set_in_sample_rate(self, sr):
            self.sample_rate = sr

        def set_channels(self, ch):
            self.channels = ch

        def set_quality(self, q):
            self.quality = q

        def encode(self, pcm_bytes):
            assert isinstance(pcm_bytes, bytes)
            assert len(pcm_bytes) > 0
            # Return fake MP3 frame
            chunk = b"MP3_FRAME_" + pcm_bytes[:8]
            encoded_chunks.append(chunk)
            return chunk

        def flush(self):
            tail = b"MP3_TAIL"
            flushed.append(tail)
            return tail

    mock_lameenc.Encoder = MockEncoder
    monkeypatch.setitem(sys.modules, "lameenc", mock_lameenc)

    out_file = tmp_path / "chapter.mp3"
    worker = ExportAudioWorker(
        DummyTtsEngine,
        Voice("v1", "Voice 1", "en", "dummy", True),
        ["Paragraph one text.", "Paragraph two text."],
        out_file,
    )

    completed_paths = []
    progress_updates = []
    worker.export_finished.connect(completed_paths.append)
    worker.progress.connect(lambda cur, tot: progress_updates.append((cur, tot)))

    worker.run()

    assert completed_paths == [str(out_file)]
    assert out_file.exists()
    assert out_file.stat().st_size > 0

    # Verify stream had frames and flush
    assert len(encoded_chunks) >= 2
    assert len(flushed) == 1
    file_content = out_file.read_bytes()
    assert b"MP3_FRAME_" in file_content
    assert b"MP3_TAIL" in file_content

    # Verify progress reported
    assert progress_updates == [(1, 2), (2, 2)]


def test_export_audio_worker_missing_lameenc(tmp_path, monkeypatch):
    # Simulate missing lameenc
    monkeypatch.setitem(sys.modules, "lameenc", None)

    out_file = tmp_path / "test.mp3"
    worker = ExportAudioWorker(
        DummyTtsEngine,
        Voice("v1", "Voice 1", "en", "dummy", True),
        ["Text to read"],
        out_file,
    )

    errors = []
    worker.failed.connect(errors.append)
    worker.run()

    assert len(errors) == 1
    assert "lameenc" in errors[0]
    assert not out_file.exists()


def test_export_audio_worker_cancellation(tmp_path, monkeypatch):
    mock_lameenc = types.ModuleType("lameenc")

    class MockEncoder:
        def set_bit_rate(self, br): pass
        def set_in_sample_rate(self, sr): pass
        def set_channels(self, ch): pass
        def set_quality(self, q): pass
        def encode(self, pcm_bytes): return b"MOCK_MP3"
        def flush(self): return b""

    mock_lameenc.Encoder = MockEncoder
    monkeypatch.setitem(sys.modules, "lameenc", mock_lameenc)

    out_file = tmp_path / "cancelled.mp3"
    worker = ExportAudioWorker(
        DummyTtsEngine,
        Voice("v1", "Voice 1", "en", "dummy", True),
        ["Chunk 1", "Chunk 2", "Chunk 3"],
        out_file,
    )

    def on_prog(cur, tot):
        if cur == 1:
            worker.request_stop()

    worker.progress.connect(on_prog)
    worker.run()

    # Cancelled export must unlink incomplete file
    assert not out_file.exists()


def test_export_audio_worker_batch_sentences_logic():
    # Empty
    assert ExportAudioWorker._batch_sentences([]) == []

    # Short sentences grouped into 1 block
    pieces = ["Sentence one.", "Sentence two.", "Sentence three."]
    batched = ExportAudioWorker._batch_sentences(pieces, max_words=120)
    assert len(batched) == 1
    assert batched[0] == "Sentence one. Sentence two. Sentence three."

    # Piece without punctuation gets period appended when joined
    no_punct = ["Heading one", "Followed by text."]
    batched = ExportAudioWorker._batch_sentences(no_punct, max_words=120)
    assert len(batched) == 1
    assert batched[0] == "Heading one. Followed by text."

    # Exceeding max_words splits into separate batches
    s1 = "word " * 70  # 70 words
    s2 = "word " * 60  # 60 words -> total 130 > 120
    batched = ExportAudioWorker._batch_sentences([s1.strip(), s2.strip()], max_words=120)
    assert len(batched) == 2


def test_export_audio_worker_multi_sentence_batching(tmp_path, monkeypatch):
    mock_lameenc = types.ModuleType("lameenc")

    class MockEncoder:
        def __init__(self): pass
        def set_bit_rate(self, br): pass
        def set_in_sample_rate(self, sr): pass
        def set_channels(self, ch): pass
        def set_quality(self, q): pass
        def encode(self, pcm_bytes): return b"MOCK_MP3_DATA"
        def flush(self): return b""

    mock_lameenc.Encoder = MockEncoder
    monkeypatch.setitem(sys.modules, "lameenc", mock_lameenc)

    synth_calls = []

    class CountingEngine:
        def __init__(self):
            self.speed = 1.0
            self.volume = 1.0
        def set_speed(self, speed): self.speed = speed
        def set_volume(self, volume): self.volume = volume
        def synthesize_wav(self, text, voice, speed):
            synth_calls.append(text)
            return _generate_dummy_wav(0.1)

    out_file = tmp_path / "batched_chapter.mp3"
    paragraph = "First sentence here. Second sentence follows. Third sentence concludes."
    worker = ExportAudioWorker(
        CountingEngine,
        Voice("v1", "Voice 1", "en", "dummy", True),
        [paragraph],
        out_file,
    )
    worker.run()

    # Batching collapses sentences in a paragraph into 1 coherent synthesis call
    assert len(synth_calls) == 1
    assert "First sentence here." in synth_calls[0]
    assert "Third sentence concludes." in synth_calls[0]
    assert out_file.exists()


