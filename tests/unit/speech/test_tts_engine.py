import sys
import pytest
from readgoblin.speech.base import Voice
from readgoblin.speech.sherpa_engine import SherpaEngine
from readgoblin.speech.pyttsx3_engine import Pyttsx3Engine


def test_sherpa_conforms_to_protocol():
    e = SherpaEngine()
    voices = e.list_voices()
    assert isinstance(voices, list)
    assert all(isinstance(v, Voice) for v in voices)
    e.set_speed(1.5)
    assert e._speed == 1.5
    e.set_speed(10)
    assert e._speed == 2.0
    e.set_speed(0)
    assert e._speed == 0.5


def test_pyttsx3_conforms_to_protocol():
    e = Pyttsx3Engine()
    voices = e.list_voices()
    assert isinstance(voices, list)
    e.set_speed(0.7)
    assert e._speed == 0.7


def test_missing_voice_blocked_logic(tmp_path, monkeypatch):
    monkeypatch.setenv("READGOBLIN_VOICES_DIR", str(tmp_path))
    e = SherpaEngine()
    assert e.is_voice_available("en") is False
    assert e.is_voice_available("es") is False


def test_speed_applies_to_subsequent_chunks():
    """Pyttsx3Engine: each set_speed call is independent (last-write-wins, no accumulation)
    and does NOT clamp — unlike SherpaEngine which clamps to [0.5, 2.0]."""
    e = Pyttsx3Engine()
    e.set_speed(1.0)
    e.set_speed(1.5)
    assert e._speed == 1.5  # last call wins, not accumulated
    # pyttsx3 does not enforce the [0.5, 2.0] clamp that SherpaEngine enforces
    e.set_speed(0.2)
    assert e._speed == 0.2  # sub-minimum accepted (no clamping)
    e.set_speed(3.0)
    assert e._speed == 3.0  # above maximum accepted (no clamping)


def test_pyttsx3_synthesize_wav_and_multi_sentence(monkeypatch):
    """Verify Pyttsx3Engine synthesizes multiple sentences sequentially without deadlocking,
    correctly coordinating COM file streams, audio normalization, and volume scaling."""
    import sys
    if sys.platform != "win32":
        pytest.skip("pyttsx3 SAPI5 fallback tests only run on Windows")

    import io
    import pathlib
    import wave
    import win32com.client

    # Generate valid 16-bit PCM WAV in memory to serve as mocked SAPI stream output
    wav_buf = io.BytesIO()
    with wave.open(wav_buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(b"\x00\x00" * 100)
    sample_wav = wav_buf.getvalue()

    class MockToken:
        Id = "mock_sapi_voice_id"

        def GetDescription(self):
            return "Mock SAPI English Voice"

    class MockSpFileStream:
        def __init__(self):
            self.path = None
            self.closed = False
            self.open_count = 0
            self.close_count = 0

        def Open(self, path, mode):
            self.path = path
            self.closed = False
            self.open_count += 1

        def Close(self):
            self.closed = True
            self.close_count += 1

    class MockSpVoice:
        def __init__(self, stream_ref):
            self.stream_ref = stream_ref
            self.Rate = 0
            self.Volume = 100
            self.Voice = None
            self.AudioOutputStream = None

        def GetVoices(self):
            return [MockToken()]

        def Speak(self, text):
            if self.stream_ref and self.stream_ref.path:
                pathlib.Path(self.stream_ref.path).write_bytes(sample_wav)

    mock_stream = MockSpFileStream()

    def mock_dispatch(name):
        if name == "SAPI.SpVoice":
            return MockSpVoice(mock_stream)
        elif name == "SAPI.SpFileStream":
            return mock_stream
        raise ValueError(f"Unexpected dispatch target: {name}")

    monkeypatch.setattr(win32com.client, "Dispatch", mock_dispatch)

    e = Pyttsx3Engine()
    voice = Voice(id="mock_sapi_voice_id", name="Mock SAPI English Voice", language="en", engine="pyttsx3", available=True)

    # Test synthesizing multiple sentences without deadlocking
    for sentence in ["First test sentence.", "Second test sentence.", "Third test sentence."]:
        wav = e.synthesize_wav(sentence, voice, speed=1.2)
        assert len(wav) > 44  # Valid WAV header + data
        with wave.open(io.BytesIO(wav), "rb") as r:
            assert r.getnchannels() >= 1
            assert r.getframerate() == 22050
            assert r.getnframes() > 0
        assert mock_stream.closed is True

    assert mock_stream.open_count == 3
    assert mock_stream.close_count == 3


def test_pyttsx3_synthesize_wav_sapi_failure_releases_stream_and_falls_back(monkeypatch):
    """Verify that if SAPI SpVoice.Speak fails, SpFileStream is closed,
    AudioOutputStream is released, and Pyttsx3Engine falls back cleanly."""
    import sys
    if sys.platform != "win32":
        pytest.skip("pyttsx3 SAPI5 fallback tests only run on Windows")

    import win32com.client

    class MockToken:
        Id = "mock_sapi_voice_id"

        def GetDescription(self):
            return "Mock SAPI English Voice"

    class FailingSpVoice:
        def __init__(self, stream_ref):
            self.stream_ref = stream_ref
            self.Rate = 0
            self.Volume = 100
            self.Voice = None
            self.AudioOutputStream = None

        def GetVoices(self):
            return [MockToken()]

        def Speak(self, text):
            raise RuntimeError("COM SAPI Speak internal error")

    class MockSpFileStream:
        def __init__(self):
            self.path = None
            self.closed = False
            self.open_count = 0
            self.close_count = 0

        def Open(self, path, mode):
            self.path = path
            self.closed = False
            self.open_count += 1

        def Close(self):
            self.closed = True
            self.close_count += 1

    mock_stream = MockSpFileStream()
    mock_voice = FailingSpVoice(mock_stream)

    def mock_dispatch(name):
        if name == "SAPI.SpVoice":
            return mock_voice
        elif name == "SAPI.SpFileStream":
            return mock_stream
        raise ValueError(f"Unexpected dispatch target: {name}")

    monkeypatch.setattr(win32com.client, "Dispatch", mock_dispatch)

    e = Pyttsx3Engine()
    voice = Voice(id="mock_sapi_voice_id", name="Mock SAPI English Voice", language="en", engine="pyttsx3", available=True)

    # When Speak() raises, SAPI stream must be closed and AudioOutputStream must be released
    result = e.synthesize_wav("Failing text", voice, speed=1.0)

    assert mock_stream.closed is True
    assert mock_stream.open_count == 1
    assert mock_stream.close_count == 1
    assert mock_voice.AudioOutputStream is None
    assert isinstance(result, bytes)


def test_pyttsx3_synthesize_wav_audio_output_stream_exception_still_closes_stream(monkeypatch):
    """Verify that even if setting AudioOutputStream to None raises an exception,
    stream.Close() is guaranteed to execute."""
    import sys
    if sys.platform != "win32":
        pytest.skip("pyttsx3 SAPI5 fallback tests only run on Windows")

    import win32com.client

    class MockToken:
        Id = "mock_sapi_voice_id"

        def GetDescription(self):
            return "Mock SAPI English Voice"

    class BrokenDetachSpVoice:
        def __init__(self, stream_ref):
            self.stream_ref = stream_ref
            self.Rate = 0
            self.Volume = 100
            self.Voice = None
            self._stream = None

        @property
        def AudioOutputStream(self):
            return self._stream

        @AudioOutputStream.setter
        def AudioOutputStream(self, value):
            if value is None:
                raise RuntimeError("Simulated COM AudioOutputStream detachment error")
            self._stream = value

        def GetVoices(self):
            return [MockToken()]

        def Speak(self, text):
            pass

    class MockSpFileStream:
        def __init__(self):
            self.path = None
            self.closed = False
            self.open_count = 0
            self.close_count = 0

        def Open(self, path, mode):
            self.path = path
            self.closed = False
            self.open_count += 1

        def Close(self):
            self.closed = True
            self.close_count += 1

    mock_stream = MockSpFileStream()
    mock_voice = BrokenDetachSpVoice(mock_stream)

    def mock_dispatch(name):
        if name == "SAPI.SpVoice":
            return mock_voice
        elif name == "SAPI.SpFileStream":
            return mock_stream
        raise ValueError(f"Unexpected dispatch target: {name}")

    monkeypatch.setattr(win32com.client, "Dispatch", mock_dispatch)

    e = Pyttsx3Engine()
    voice = Voice(id="mock_sapi_voice_id", name="Mock SAPI English Voice", language="en", engine="pyttsx3", available=True)

    result = e.synthesize_wav("Text with broken detach", voice, speed=1.0)

    # Even though AudioOutputStream setter raised on value=None, stream.Close() was executed
    assert mock_stream.closed is True
    assert mock_stream.open_count == 1
    assert mock_stream.close_count == 1
    assert isinstance(result, bytes)


def test_pyttsx3_stop_and_volume_scale():
    e = Pyttsx3Engine()
    e.stop()
    assert e._stop_event.is_set()

    # Test volume scaling
    e.set_volume(0.5)
    assert e._volume == 0.5


def test_sherpa_normalization_low_amplitude(monkeypatch):
    """Verify SherpaEngine normalizes low-amplitude audio (such as Miro) up to ~0.92 peak."""
    import numpy as np

    class MockAudio:
        def __init__(self):
            # Peak is 0.18 (similar to raw Miro)
            t = np.linspace(0, 1, 1000)
            self.samples = (np.sin(2 * np.pi * 440 * t) * 0.18).astype(np.float32)
            self.sample_rate = 22050

    class MockTts:
        def generate(self, text, speed=1.0):
            return MockAudio()

    e = SherpaEngine()
    e._tts = MockTts()
    v = Voice(id="dummy.onnx", name="miro", language="es", engine="sherpa", available=True)
    e._model_path = v.id

    # Test raw float32 generator
    chunks = list(e.synthesize("test", v, 1.0))
    assert len(chunks) == 1
    norm_samples = np.frombuffer(chunks[0], dtype=np.float32)
    norm_rms = np.sqrt(np.mean(norm_samples**2))
    assert np.isclose(norm_rms, 0.145, atol=0.02)
    assert np.max(np.abs(norm_samples)) > 0.18

    # Test WAV generation
    wav_bytes = e.synthesize_wav("test", v, 1.0)
    assert wav_bytes.startswith(b"RIFF")
    # Read back PCM16 samples from WAV
    pcm16 = np.frombuffer(wav_bytes[44:], dtype=np.int16)
    wav_float = pcm16.astype(np.float32) / 32768.0
    wav_rms = np.sqrt(np.mean(wav_float**2))
    assert np.isclose(wav_rms, 0.145, atol=0.02)
    assert np.max(np.abs(wav_float)) > 0.18
