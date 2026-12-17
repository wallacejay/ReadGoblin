import pathlib
import subprocess

import pytest

from readgoblin.app.errors import TtsError
from readgoblin.speech.base import Voice
from readgoblin.speech.piper_engine import PiperEngine, piper_available


@pytest.mark.needs_voices
def test_piper_binary_present():
    if not piper_available():
        pytest.skip("Integration check: Piper binary not bundled in this checkout (e.g. CI)")
    assert piper_available() is True


def test_list_voices_from_dir(tmp_path, monkeypatch):
    """Hermetic test scanning mock Piper voices in an isolated directory."""
    v_dir = tmp_path / "voices"
    v_dir.mkdir(parents=True, exist_ok=True)
    (v_dir / "en_US-test-medium.onnx").write_text("dummy", encoding="utf-8")
    (v_dir / "en_US-test-medium.onnx.json").write_text("{}", encoding="utf-8")
    (v_dir / "es_MX-test-high.onnx").write_text("dummy", encoding="utf-8")
    (v_dir / "es_MX-test-high.onnx.json").write_text("{}", encoding="utf-8")

    monkeypatch.setenv("READGOBLIN_VOICES_DIR", str(v_dir))
    monkeypatch.setattr("readgoblin.speech.piper_engine.piper_available", lambda: True)

    e = PiperEngine()
    voices = e.list_voices()
    by_lang: dict[str, list[str]] = {}
    for v in voices:
        by_lang.setdefault(v.language, []).append(v.name)
    assert "en" in by_lang
    assert "es" in by_lang


@pytest.mark.needs_voices
def test_list_voices_real_installed_if_present():
    """Optional non-hermetic check for real installed voices if present."""
    e = PiperEngine()
    voices = e.list_voices()
    if not voices:
        pytest.skip("No installed voices found")
    for v in voices:
        assert v.language, f"Voice {v.id} has empty language" 


def test_speed_to_length_scale():
    e = PiperEngine()
    assert e._length_scale(1.0) == 1.0
    assert e._length_scale(2.0) == 0.5
    assert e._length_scale(0.5) == 2.0


def test_synthesize_missing_binary(monkeypatch):
    import readgoblin.speech.piper_engine as pe

    monkeypatch.setattr(pe, "get_piper_bin", lambda: pathlib.Path("nonexistent/piper.exe"))
    monkeypatch.setattr(pe, "piper_available", lambda: False)
    e = PiperEngine()
    v = Voice(id="x.onnx", name="x", language="en", engine="piper")
    with pytest.raises(TtsError):
        list(e.synthesize("hi", v, 1.0))


@pytest.mark.needs_voices
def test_synthesize_real_voice_if_present():
    e = PiperEngine()
    voices = [v for v in e.list_voices() if v.available]
    if not voices:
        pytest.skip("no piper voices")
    wav = e.synthesize_wav("Hello.", voices[0], 1.0)
    assert wav[:4] == b"RIFF"
    assert len(wav) > 1000


@pytest.mark.needs_voices
def test_piper_engine_stop_and_restart():
    e = PiperEngine()
    e.stop()
    assert e._stop_event.is_set()
    voices = [v for v in e.list_voices() if v.available]
    if not voices:
        pytest.skip("no piper voices")
    wav = e.synthesize_wav("Hi again.", voices[0], 1.0)
    assert not e._stop_event.is_set()


def test_piper_engine_passes_noise_w_argument(monkeypatch):
    """Verify that --noise_w is passed to piper subprocess for phoneme duration stability,
    and that command arguments, piped text stdin, and audio output are correctly coordinated."""
    import subprocess
    import pathlib
    import wave
    import io
    captured_cmd = []
    captured_stdin = []
    captured_kwargs = {}

    monkeypatch.setattr("readgoblin.speech.piper_engine.piper_available", lambda: True)
    monkeypatch.setattr("readgoblin.speech.piper_engine.get_piper_bin", lambda: pathlib.Path("piper.exe"))

    wav_buf = io.BytesIO()
    with wave.open(wav_buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(b"\x00\x00" * 50)
    valid_wav = wav_buf.getvalue()

    def mock_popen(cmd, **kwargs):
        captured_cmd.extend(cmd)
        captured_kwargs.update(kwargs)
        out_file = cmd[cmd.index("-f") + 1]
        pathlib.Path(out_file).write_bytes(valid_wav)

        class MockProc:
            def __init__(self):
                self.returncode = 0

            def communicate(self, input=None, timeout=None):
                captured_stdin.append(input)
                return b"", b""

            def poll(self):
                return self.returncode

            def kill(self):
                pass
        return MockProc()

    monkeypatch.setattr(subprocess, "Popen", mock_popen)
    e = PiperEngine()
    v = Voice(id="voices/test.onnx", name="test", language="en", engine="piper")
    wav = e.synthesize_wav("Hello", v, 1.0)

    # 1. Output verification
    assert len(wav) > 44
    assert wav[:4] == b"RIFF"
    with wave.open(io.BytesIO(wav), "rb") as r:
        assert r.getnchannels() == 1
        assert r.getframerate() == 22050
        assert r.getnframes() == 50

    # 2. Command construction assertions
    assert captured_cmd[0] == str(pathlib.Path("piper.exe"))
    assert "--noise_w" in captured_cmd
    assert captured_cmd[captured_cmd.index("--noise_w") + 1] == "0.6"
    assert "-m" in captured_cmd
    assert captured_cmd[captured_cmd.index("-m") + 1] == "voices/test.onnx"
    assert "-f" in captured_cmd
    assert "--length_scale" in captured_cmd
    assert captured_cmd[captured_cmd.index("--length_scale") + 1] == "1.0"
    assert "--espeak_data" in captured_cmd
    assert captured_cmd[captured_cmd.index("--espeak_data") + 1] != ""
    assert "-q" in captured_cmd

    # 3. Process execution parameters
    assert captured_stdin == [b"Hello"]
    assert captured_kwargs.get("stdin") == subprocess.PIPE
    assert captured_kwargs.get("stdout") == subprocess.PIPE
    assert captured_kwargs.get("stderr") == subprocess.PIPE


def test_piper_engine_missing_output_file_raises_tts_error(monkeypatch):
    """Verify that when Piper fails to produce an output file, PiperEngine raises TtsError with stderr."""
    from readgoblin.app.errors import TtsError
    import readgoblin.speech.piper_engine as pe

    monkeypatch.setattr(pe, "piper_available", lambda: True)
    monkeypatch.setattr(pe, "get_piper_bin", lambda: pathlib.Path("piper.exe"))

    def mock_failing_popen(cmd, **kwargs):
        # Simulate Piper terminating without producing the output file
        out_idx = cmd.index("-f") + 1
        pathlib.Path(cmd[out_idx]).unlink(missing_ok=True)

        class FailingProc:
            def __init__(self):
                self.returncode = 1

            def communicate(self, input=None, timeout=None):
                return b"", b"Model initialization failed"

            def kill(self):
                pass

        return FailingProc()

    monkeypatch.setattr(subprocess, "Popen", mock_failing_popen)
    e = PiperEngine()
    v = Voice(id="voices/test.onnx", name="test", language="en", engine="piper")
    with pytest.raises(TtsError) as exc_info:
        e.synthesize_wav("Hello", v, 1.0)
    assert "Piper failed" in str(exc_info.value)
    assert "Model initialization failed" in str(exc_info.value)


def test_piper_engine_non_zero_exit_raises_tts_error(monkeypatch):
    """Verify that a non-zero exit code from Piper raises TtsError with code and stderr."""
    from readgoblin.app.errors import TtsError
    import readgoblin.speech.piper_engine as pe

    monkeypatch.setattr(pe, "piper_available", lambda: True)
    monkeypatch.setattr(pe, "get_piper_bin", lambda: pathlib.Path("piper.exe"))

    def mock_failing_popen(cmd, **kwargs):
        class FailingProc:
            def __init__(self):
                self.returncode = 2

            def communicate(self, input=None, timeout=None):
                return b"", b"Phonemization error: unknown character"

            def kill(self):
                pass

        return FailingProc()

    monkeypatch.setattr(subprocess, "Popen", mock_failing_popen)
    e = PiperEngine()
    v = Voice(id="voices/test.onnx", name="test", language="en", engine="piper")
    with pytest.raises(TtsError) as exc_info:
        e.synthesize_wav("Hello", v, 1.0)
    assert "Piper failed (code 2): Phonemization error" in str(exc_info.value)


def test_piper_engine_empty_output_file_raises_tts_error(monkeypatch):
    """Verify that an empty (0 bytes) output file from Piper raises TtsError."""
    from readgoblin.app.errors import TtsError
    import readgoblin.speech.piper_engine as pe

    monkeypatch.setattr(pe, "piper_available", lambda: True)
    monkeypatch.setattr(pe, "get_piper_bin", lambda: pathlib.Path("piper.exe"))

    def mock_empty_popen(cmd, **kwargs):
        class EmptyProc:
            def __init__(self):
                self.returncode = 0

            def communicate(self, input=None, timeout=None):
                return b"", b""

            def kill(self):
                pass

        return EmptyProc()

    monkeypatch.setattr(subprocess, "Popen", mock_empty_popen)
    e = PiperEngine()
    v = Voice(id="voices/test.onnx", name="test", language="en", engine="piper")
    with pytest.raises(TtsError) as exc_info:
        e.synthesize_wav("Hello", v, 1.0)
    assert "output audio is missing or empty" in str(exc_info.value)


@pytest.mark.needs_voices
def test_piper_mike_voice_synthesis_if_present():
    """Verify that en_US-mike-medium synthesizes cleanly without multi-codepoint errors."""
    e = PiperEngine()
    mikes = [v for v in e.list_voices() if "mike" in v.name.lower() and v.available]
    if not mikes:
        pytest.skip("en_US-mike-medium voice not installed")
    wav = e.synthesize_wav("Testing Mike voice playback.", mikes[0], 1.0)
    assert wav[:4] == b"RIFF"
    assert len(wav) > 1000


def test_piper_engine_concurrency_lock_and_safe_stop(monkeypatch):
    """Verify that PiperEngine protects _proc and _stop_event with threading.Lock."""
    import threading
    from unittest.mock import MagicMock

    e = PiperEngine()
    assert hasattr(e, "_lock")
    assert type(e._lock) is type(threading.Lock())

    # Simulate active process
    mock_proc = MagicMock()
    with e._lock:
        e._proc = mock_proc

    e.stop()
    assert e._stop_event.is_set()
    mock_proc.kill.assert_called_once()
    assert e._player._stop_event.is_set()


def test_ensure_piper_config_compatible_thread_safety(tmp_path):
    """Verify concurrent calls to _ensure_piper_config_compatible are thread-safe and avoid collisions."""
    import concurrent.futures
    import json
    from readgoblin.speech.piper_engine import _CHECKED_PIPER_CONFIGS, _ensure_piper_config_compatible

    model_file = tmp_path / "model.onnx"
    model_file.write_bytes(b"dummy onnx")
    json_file = tmp_path / "model.onnx.json"
    json_file.write_text(json.dumps({"phoneme_id_map": {"a": [1], "invalid_multi": [2]}}), encoding="utf-8")

    # Clear cache for this model path to test concurrent execution
    _CHECKED_PIPER_CONFIGS.clear()

    def run_check():
        _ensure_piper_config_compatible(model_file)

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(run_check) for _ in range(8)]
        for f in concurrent.futures.as_completed(futures):
            f.result()

    data = json.loads(json_file.read_text(encoding="utf-8"))
    assert "a" in data["phoneme_id_map"]
    assert "invalid_multi" not in data["phoneme_id_map"]




def test_ensure_piper_config_creates_backup_and_handles_mtime_recheck(tmp_path):
    """Verify that patching creates .bak only on first change and re-patches if mtime changes."""
    import json
    import time
    from readgoblin.speech.piper_engine import _CHECKED_PIPER_CONFIGS, _ensure_piper_config_compatible
    from readgoblin.speech.voice_catalog import uninstall_voice

    _CHECKED_PIPER_CONFIGS.clear()
    voice_dir = tmp_path / "voices"
    voice_dir.mkdir(parents=True, exist_ok=True)
    model_file = voice_dir / "test_voice.onnx"
    model_file.write_bytes(b"dummy")
    json_file = voice_dir / "test_voice.onnx.json"
    initial_data = {"piper_version": "1.5.0", "phoneme_id_map": {"a": [1], "bad_key": [2]}}
    json_file.write_text(json.dumps(initial_data), encoding="utf-8")

    # First check: patches config and creates .bak
    _ensure_piper_config_compatible(model_file)
    bak_file = voice_dir / "test_voice.onnx.json.bak"
    assert bak_file.is_file(), "Backup file was not created"
    bak_data = json.loads(bak_file.read_text(encoding="utf-8"))
    assert bak_data["piper_version"] == "1.5.0"
    assert "bad_key" in bak_data["phoneme_id_map"]

    patched_data = json.loads(json_file.read_text(encoding="utf-8"))
    assert patched_data["piper_version"] == "1.0.0"
    assert "bad_key" not in patched_data["phoneme_id_map"]

    # Overwrite .bak content with a marker to verify it is NOT overwritten if already exists
    bak_file.write_text("DO_NOT_OVERWRITE", encoding="utf-8")

    # Simulate re-downloading/overwriting the config with new multi-key data in the same session
    time.sleep(0.05)  # Ensure distinct mtime
    new_raw_data = {"piper_version": "1.5.0", "phoneme_id_map": {"b": [1], "another_bad": [3]}}
    json_file.write_text(json.dumps(new_raw_data), encoding="utf-8")

    # Re-check must trigger because mtime changed!
    _ensure_piper_config_compatible(model_file)
    new_patched = json.loads(json_file.read_text(encoding="utf-8"))
    assert "another_bad" not in new_patched["phoneme_id_map"]
    # Existing .bak was preserved
    assert bak_file.read_text(encoding="utf-8") == "DO_NOT_OVERWRITE"

    # Uninstall voice deletes model, json, and .bak
    uninstall_voice("test_voice", voices_dir=voice_dir)
    assert not model_file.exists()
    assert not json_file.exists()
    assert not bak_file.exists()


def test_checked_piper_configs_contains_validates_mtime(tmp_path):
    """Verify that __contains__ in _CheckedPiperConfigs evaluates True only when cached mtime matches disk mtime."""
    import time
    from readgoblin.speech.piper_engine import _CHECKED_PIPER_CONFIGS

    _CHECKED_PIPER_CONFIGS.clear()
    model = tmp_path / "voice.onnx"
    model.write_bytes(b"dummy")
    cfg = tmp_path / "voice.onnx.json"
    cfg.write_text('{"piper_version": "1.0.0"}', encoding="utf-8")

    mtime = cfg.stat().st_mtime
    _CHECKED_PIPER_CONFIGS.add((str(model), mtime))

    # Current mtime matches -> in cache returns True
    assert str(model) in _CHECKED_PIPER_CONFIGS

    # Modify file mtime -> in cache immediately returns False!
    time.sleep(0.05)
    cfg.write_text('{"piper_version": "1.0.0", "updated": true}', encoding="utf-8")
    assert str(model) not in _CHECKED_PIPER_CONFIGS

    # Discard removes key cleanly
    _CHECKED_PIPER_CONFIGS.discard(str(model))
    assert str(model) not in _CHECKED_PIPER_CONFIGS
