"""
Unit tests for PiperProcessManager and shared TTS process service.
"""

from __future__ import annotations

import contextlib
import io
import os
import pathlib
import subprocess
import sys
import time
import wave
from unittest.mock import MagicMock

import pytest

from readgoblin.speech.base import Voice
from readgoblin.speech.piper_engine import PiperEngine, _Stopped, piper_available
from readgoblin.speech.piper_service import (
    PiperProcessManager,
    get_piper_process_manager,
    set_piper_process_manager,
    speed_to_length_scale,
)


def _make_dummy_wav() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(b"\x00\x00" * 100)
    return buf.getvalue()


def test_speed_to_length_scale_bounds():
    """Verify length_scale conversion and boundary clamping."""
    assert speed_to_length_scale(1.0) == 1.0
    assert speed_to_length_scale(0.5) == 2.0
    assert speed_to_length_scale(2.0) == 0.5
    # Beyond limits clamped
    assert speed_to_length_scale(0.1) == 2.0
    assert speed_to_length_scale(5.0) == 0.5


def test_piper_process_manager_singleton():
    """Verify singleton accessor and setter behavior."""
    mgr1 = get_piper_process_manager()
    mgr2 = get_piper_process_manager()
    assert mgr1 is mgr2

    custom = PiperProcessManager()
    set_piper_process_manager(custom)
    assert get_piper_process_manager() is custom

    # Restore default
    set_piper_process_manager(None)
    mgr_restored = get_piper_process_manager()
    assert mgr_restored is not custom


def test_piper_process_manager_shutdown_and_reset():
    """Verify shutdown kills process and reset clears flags."""
    mgr = PiperProcessManager()
    mock_proc = MagicMock()
    with mgr._lock:
        mgr._proc = mock_proc

    mgr.shutdown()
    assert mgr._stop_event.is_set()
    mock_proc.kill.assert_called_once()
    assert mgr._proc is None

    mgr.reset()
    assert not mgr._stop_event.is_set()


def test_piper_process_manager_cancel_current_with_token():
    """Verify cancellation token check in both CLI and persistent modes."""
    # 1. Persistent mode: sets stop_event but preserves persistent process alive
    mgr = PiperProcessManager()
    assert mgr.persistent_enabled is True
    mock_proc = MagicMock()
    with mgr._lock:
        mgr._proc = mock_proc
        mgr._generation_token = 5

    mgr.cancel_current(token=4)  # Obsolete token
    assert not mgr._stop_event.is_set()
    mock_proc.kill.assert_not_called()

    mgr.cancel_current(token=5)  # Matching token
    assert mgr._stop_event.is_set()
    mock_proc.kill.assert_not_called()  # Preserved in persistent mode!

    # 2. CLI mode: kills process immediately
    mgr.persistent_enabled = False
    mgr._stop_event.clear()
    mgr.cancel_current(token=5)
    assert mgr._stop_event.is_set()
    mock_proc.kill.assert_called_once()


def test_piper_process_manager_cli_synthesis_flow(monkeypatch, tmp_path):
    """Verify CLI baseline synthesis flow passes flags, writes file, and normalizes audio."""
    dummy_wav = _make_dummy_wav()
    captured_cmd = []

    def mock_popen(cmd, **kwargs):
        captured_cmd.extend(cmd)
        out_file = cmd[cmd.index("-f") + 1]
        pathlib.Path(out_file).write_bytes(dummy_wav)

        class MockProc:
            returncode = 0

            def communicate(self, input=None, timeout=None):
                return b"", b""

            def kill(self):
                pass

        return MockProc()

    monkeypatch.setattr(subprocess, "Popen", mock_popen)
    monkeypatch.setattr("readgoblin.speech.piper_engine.piper_available", lambda: True)

    mgr = PiperProcessManager(piper_bin=pathlib.Path("mock_piper.exe"))
    mgr.persistent_enabled = False
    v = Voice(id="voices/test.onnx", name="TestVoice", language="es", engine="piper")
    wav = mgr.synthesize_wav("Hola mundo", v, speed=1.2)

    assert wav[:4] == b"RIFF"
    assert "--length_scale" in captured_cmd
    assert "-m" in captured_cmd
    assert captured_cmd[captured_cmd.index("-m") + 1] == "voices/test.onnx"
    assert captured_cmd[0] == "mock_piper.exe"


def test_piper_engine_delegates_to_injected_manager(monkeypatch):
    """Verify PiperEngine delegates synthesize_wav and stop to the shared manager."""
    monkeypatch.setattr("readgoblin.speech.piper_engine.piper_available", lambda: True)
    dummy_wav = _make_dummy_wav()
    mock_mgr = MagicMock(spec=PiperProcessManager)
    mock_mgr.synthesize_wav.return_value = dummy_wav

    engine = PiperEngine(model_path="voices/test.onnx", process_manager=mock_mgr)
    v = Voice(id="voices/test.onnx", name="TestVoice", language="es", engine="piper")

    wav = engine.synthesize_wav("Testing delegation", v, 1.0)
    assert wav == dummy_wav
    mock_mgr.synthesize_wav.assert_called_once_with("Testing delegation", v, 1.0, use_cache=True)

    engine.stop()
    mock_mgr.cancel_current.assert_called_once()


def test_shared_manager_decouples_multiple_engine_lifecycles(monkeypatch):
    """Verify multiple worker engine instances share one manager without destroying it on stop."""
    monkeypatch.setattr("readgoblin.speech.piper_engine.piper_available", lambda: True)
    dummy_wav = _make_dummy_wav()
    mgr = PiperProcessManager()

    # Monkeypatch synthesize_wav on manager
    monkeypatch.setattr(mgr, "synthesize_wav", lambda text, v, speed, **kwargs: dummy_wav)

    # Worker 1 runs and stops
    w1_engine = PiperEngine(process_manager=mgr)
    v = Voice(id="voices/test.onnx", name="TestVoice", language="es", engine="piper")
    assert w1_engine.synthesize_wav("Phrase 1", v, 1.0) == dummy_wav
    w1_engine.stop()

    # Manager is still intact and ready for Worker 2
    w2_engine = PiperEngine(process_manager=mgr)
    assert w2_engine.synthesize_wav("Phrase 2", v, 1.2) == dummy_wav


def test_persistent_streaming_normal_flow_with_mock(monkeypatch):
    """Verify persistent streaming starts process, reuses same PID, and receives audio."""
    mock_script = pathlib.Path(__file__).parent / "mock_piper.py"
    monkeypatch.setattr("readgoblin.speech.piper_engine.piper_available", lambda: True)

    mgr = PiperProcessManager(piper_bin=mock_script)
    v = Voice(id="voices/test.onnx", name="TestVoice", language="es", engine="piper")

    wav1 = mgr.synthesize_wav("Hello line 1", v, 1.0)
    assert wav1[:4] == b"RIFF"
    pid1 = mgr._proc.pid if mgr._proc else None
    assert pid1 is not None

    wav2 = mgr.synthesize_wav("Hello line 2", v, 1.0)
    assert wav2[:4] == b"RIFF"
    pid2 = mgr._proc.pid if mgr._proc else None
    assert pid1 == pid2  # Same hot process reused!

    wav3 = mgr.synthesize_wav("Hello line 3 with new speed", v, 1.2)
    assert wav3[:4] == b"RIFF"
    pid3 = mgr._proc.pid if mgr._proc else None
    assert pid3 is not None
    assert pid3 != pid1  # Process restarted to apply new length_scale!

    mgr.shutdown()
    assert mgr._proc is None


def test_persistent_streaming_stale_ack_drain(monkeypatch):
    """Verify that obsolete acks from previous requests are drained without breaking synchronization."""
    mock_script = pathlib.Path(__file__).parent / "mock_piper.py"
    monkeypatch.setattr("readgoblin.speech.piper_engine.piper_available", lambda: True)

    # Force mock to emit a fake stale line first
    mgr = PiperProcessManager(piper_bin=mock_script)
    monkeypatch.setattr(mgr, "_build_cmd", lambda model, persistent, out_path=None: [
        __import__("sys").executable, str(mock_script), "-m", model, "--json-input", "--simulate-stale-ack"
    ])

    v = Voice(id="voices/test.onnx", name="TestVoice", language="es", engine="piper")
    wav = mgr.synthesize_wav("Testing stale ack drain", v, 1.0)
    assert wav[:4] == b"RIFF"
    mgr.shutdown()


def test_persistent_streaming_timeout_and_fallback(monkeypatch):
    """Verify that process timeout kills hung process and falls back to CLI."""
    mock_script = pathlib.Path(__file__).parent / "mock_piper.py"
    monkeypatch.setattr("readgoblin.speech.piper_engine.piper_available", lambda: True)

    # Set very short timeout (0.3s) and trigger hang on line 2
    mgr = PiperProcessManager(piper_bin=mock_script, timeout_seconds=0.3)
    monkeypatch.setattr(mgr, "_build_cmd", lambda model, persistent, out_path=None: [
        __import__("sys").executable, str(mock_script), "-m", model] + (
            ["--json-input", "--simulate-hang-line2"] if persistent else ["-f", out_path]
    ))

    v = Voice(id="voices/test.onnx", name="TestVoice", language="es", engine="piper")
    wav1 = mgr.synthesize_wav("Line 1 fast", v, 1.0)
    assert wav1[:4] == b"RIFF"

    # Line 2 hangs in mock, triggers timeout, kills process, and falls back to CLI seamlessly
    wav2 = mgr.synthesize_wav("Line 2 will hang", v, 1.0)
    assert wav2[:4] == b"RIFF"
    mgr.shutdown()


def test_persistent_streaming_crash_recovery(monkeypatch):
    """Verify sudden process crash is caught and next request restarts or falls back."""
    mock_script = pathlib.Path(__file__).parent / "mock_piper.py"
    monkeypatch.setattr("readgoblin.speech.piper_engine.piper_available", lambda: True)

    mgr = PiperProcessManager(piper_bin=mock_script)
    monkeypatch.setattr(mgr, "_build_cmd", lambda model, persistent, out_path=None: [
        __import__("sys").executable, str(mock_script), "-m", model] + (
            ["--json-input", "--simulate-crash-line2"] if persistent else ["-f", out_path]
    ))

    v = Voice(id="voices/test.onnx", name="TestVoice", language="es", engine="piper")
    wav1 = mgr.synthesize_wav("Line 1 ok", v, 1.0)
    assert wav1[:4] == b"RIFF"

    # Line 2 crashes, falls back to CLI
    wav2 = mgr.synthesize_wav("Line 2 crashes", v, 1.0)
    assert wav2[:4] == b"RIFF"
    mgr.shutdown()


@pytest.mark.needs_voices
def test_persistent_streaming_real_voice_if_available():
    """Verify persistent streaming against real piper.exe and bundled models if present."""
    if not piper_available():
        pytest.skip("Piper executable not available")

    from readgoblin.speech.piper_engine import PiperEngine

    e = PiperEngine()
    voices = [v for v in e.list_voices() if v.available]
    if not voices:
        pytest.skip("No available Piper voices found")

    mgr = get_piper_process_manager()
    v = voices[0]

    # Synthesize two lines with speed change to verify warm persistent performance
    wav1 = mgr.synthesize_wav("Primera frase de prueba en streaming persistente.", v, 1.0)
    assert wav1[:4] == b"RIFF"
    assert len(wav1) > 1000

    wav2 = mgr.synthesize_wav("Segunda frase con aceleración sin recargar el modelo.", v, 1.2)
    assert wav2[:4] == b"RIFF"
    assert len(wav2) > 1000


@pytest.mark.needs_voices
def test_persistent_streaming_speed_changes_audio_duration():
    """Verify that changing speed in persistent streaming produces measurably different audio durations."""
    if not piper_available():
        pytest.skip("Piper executable not available")

    from readgoblin.speech.piper_engine import PiperEngine

    e = PiperEngine()
    voices = [v for v in e.list_voices() if v.available]
    if not voices:
        pytest.skip("No available Piper voices found")

    mgr = PiperProcessManager()
    # The sentence is Spanish: use a Spanish voice when one is installed. Taking whichever voice
    # sorts first made this test depend on the installed voices (a German x_low voice reading
    # Spanish stretched only 1.17x at half speed).
    v = next((voice for voice in voices if voice.language == "es"), voices[0])
    text = "Probando la variacion dinamica de velocidad en el motor de voz neuronal."

    wav_slow = mgr.synthesize_wav(text, v, speed=0.5, use_cache=False)
    wav_normal = mgr.synthesize_wav(text, v, speed=1.0, use_cache=False)
    wav_fast = mgr.synthesize_wav(text, v, speed=2.0, use_cache=False)

    def get_duration(wav_bytes: bytes) -> float:
        with wave.open(io.BytesIO(wav_bytes), "rb") as w:
            return w.getnframes() / float(w.getframerate())

    dur_slow = get_duration(wav_slow)
    dur_normal = get_duration(wav_normal)
    dur_fast = get_duration(wav_fast)

    mgr.shutdown()

    assert dur_slow > dur_normal > dur_fast, (
        f"Durations unexpected: slow={dur_slow:.2f}s, normal={dur_normal:.2f}s, fast={dur_fast:.2f}s"
    )
    assert dur_slow >= dur_normal * 1.3, (
        f"0.5x not significantly slower than 1.0x: {dur_slow} vs {dur_normal}"
    )
    assert dur_normal >= dur_fast * 1.3, (
        f"1.0x not significantly slower than 2.0x: {dur_normal} vs {dur_fast}"
    )


def test_stop_does_not_kill_persistent_process(monkeypatch):
    """Verify that calling stop() preserves the persistent process and avoids cold restarts."""
    mock_script = pathlib.Path(__file__).parent / "mock_piper.py"
    monkeypatch.setattr("readgoblin.speech.piper_engine.piper_available", lambda: True)

    mgr = PiperProcessManager(piper_bin=mock_script)
    engine = PiperEngine(process_manager=mgr)
    v = Voice(id="voices/test.onnx", name="TestVoice", language="es", engine="piper")

    # 1. First synthesis starts persistent process
    wav1 = engine.synthesize_wav("Sentence one", v, 1.0)
    assert wav1[:4] == b"RIFF"
    pid1 = mgr._proc.pid if mgr._proc else None
    assert pid1 is not None

    # 2. User stops playback (or NEXT/PREV pause)
    engine.stop()

    # 3. Assert persistent process is still alive and has same PID
    assert mgr._proc is not None
    assert mgr._proc.poll() is None
    assert mgr._proc.pid == pid1

    # 4. Next synthesis continues using warm process without restarting
    wav2 = engine.synthesize_wav("Sentence two", v, 1.0)
    assert wav2[:4] == b"RIFF"
    assert mgr._proc.pid == pid1

    mgr.shutdown()
    assert mgr._proc is None


def test_gui_stop_never_blocks_during_synthesis(monkeypatch):
    """Verify cancel_current / stop returns in < 50ms even when synthesis is in-flight."""
    import threading

    mock_script = pathlib.Path(__file__).parent / "mock_piper.py"
    monkeypatch.setattr("readgoblin.speech.piper_engine.piper_available", lambda: True)

    mgr = PiperProcessManager(piper_bin=mock_script)
    monkeypatch.setattr(mgr, "_build_cmd", lambda model, persistent, out_path=None: [
        sys.executable, str(mock_script), "-m", model, "--json-input", "--simulate-delay"
    ])
    v = Voice(id="voices/test.onnx", name="TestVoice", language="es", engine="piper")

    synthesis_done = threading.Event()

    def worker_thread():
        with contextlib.suppress(Exception):
            mgr.synthesize_wav("Slow synthesis", v, 1.0)
        synthesis_done.set()

    t = threading.Thread(target=worker_thread, daemon=True)
    t.start()

    # Wait briefly for worker to send payload and begin waiting on queue
    time.sleep(0.08)

    # UI thread calls cancel_current() - must not be blocked by synthesis or lock!
    t0 = time.perf_counter()
    mgr.cancel_current()
    elapsed = time.perf_counter() - t0

    assert elapsed < 0.05, f"cancel_current took too long: {elapsed * 1000:.2f}ms"
    # Worker aborts promptly within ~200ms instead of waiting full 500ms
    assert synthesis_done.wait(timeout=0.35)
    mgr.shutdown()


def test_circuit_breaker_auto_heal(monkeypatch):
    """Verify circuit breaker degrades to CLI on 3 failures and auto-heals via cooldown or voice switch."""
    mock_script = pathlib.Path(__file__).parent / "mock_piper.py"
    monkeypatch.setattr("readgoblin.speech.piper_engine.piper_available", lambda: True)

    mgr = PiperProcessManager(piper_bin=mock_script)
    v1 = Voice(id="voices/voice1.onnx", name="Voice1", language="es", engine="piper")
    v2 = Voice(id="voices/voice2.onnx", name="Voice2", language="en", engine="piper")

    # Simulate 3 consecutive failures
    mgr._consecutive_failures = 3
    mgr._persistent_enabled = False
    mgr._disabled_timestamp = time.time()
    mgr._current_model_path = "voices/voice1.onnx"

    assert mgr.persistent_enabled is False

    # 1. Before cooldown: remains in CLI fallback for same voice
    dummy_wav = _make_dummy_wav()
    monkeypatch.setattr(mgr, "_synthesize_cli", lambda text, v, speed: dummy_wav)

    res = mgr.synthesize_wav("Testing disabled", v1, 1.0)
    assert res == dummy_wav
    assert mgr.persistent_enabled is False

    # 2. Voice switch triggers immediate auto-heal without waiting 60s
    mgr.synthesize_wav("Testing voice switch", v2, 1.0)
    assert mgr.persistent_enabled is True
    assert mgr._consecutive_failures == 0
    assert mgr._disabled_timestamp is None

    # 3. Simulate tripping again and testing 60s cooldown heal
    mgr._consecutive_failures = 3
    mgr._persistent_enabled = False
    mgr._disabled_timestamp = time.time() - 65.0  # 65s ago
    mgr._current_model_path = "voices/voice2.onnx"

    mgr.synthesize_wav("Testing cooldown heal", v2, 1.0)
    assert mgr.persistent_enabled is True
    assert mgr._consecutive_failures == 0
    assert mgr._disabled_timestamp is None

    mgr.shutdown()


def test_orphan_temp_cleanup(tmp_path, monkeypatch):
    """Verify orphan temp files older than max_age_seconds are pruned while new files remain."""
    temp_dir = tmp_path / "readgoblin_tts"
    temp_dir.mkdir(parents=True)
    monkeypatch.setattr(PiperProcessManager, "_get_tts_temp_dir", lambda: temp_dir)

    old_file = temp_dir / "rg_piper_1_old.wav"
    old_file.write_bytes(b"old_data")
    ten_min_ago = time.time() - 600.0
    os.utime(old_file, (ten_min_ago, ten_min_ago))

    new_file = temp_dir / "rg_piper_2_new.wav"
    new_file.write_bytes(b"new_data")

    other_file = temp_dir / "something_else.txt"
    other_file.write_bytes(b"text")

    PiperProcessManager._cleanup_orphan_temp_files(max_age_seconds=300.0)

    assert not old_file.exists(), "Old orphan temp file should have been unlinked"
    assert new_file.exists(), "Fresh temp file should be preserved"
    assert other_file.exists(), "Non-matching file should not be touched"


@pytest.mark.needs_voices
def test_audio_parity_cli_vs_persistent():
    """Verify audio output equivalence between CLI mode and persistent streaming mode."""
    if not piper_available():
        pytest.skip("Piper executable not available")

    from readgoblin.speech.piper_engine import PiperEngine

    e = PiperEngine()
    voices = [v for v in e.list_voices() if v.available]
    if not voices:
        pytest.skip("No available Piper voices found")

    v = voices[0]
    mgr = PiperProcessManager()

    text = "Prueba de paridad acústica entre modo CLI y modo persistente."

    # 1. Synthesize via CLI mode (disable cache for test)
    mgr.persistent_enabled = False
    wav_cli = mgr.synthesize_wav(text, v, speed=1.0, use_cache=False)

    # 2. Synthesize via Persistent mode
    mgr.persistent_enabled = True
    wav_persistent = mgr.synthesize_wav(text, v, speed=1.0, use_cache=False)

    assert wav_cli[:4] == b"RIFF"
    assert wav_persistent[:4] == b"RIFF"

    # Verify both produce valid WAVs of identical audio parameters
    with wave.open(io.BytesIO(wav_cli), "rb") as w_cli, wave.open(io.BytesIO(wav_persistent), "rb") as w_p:
        assert w_cli.getnchannels() == w_p.getnchannels()
        assert w_cli.getsampwidth() == w_p.getsampwidth()
        assert w_cli.getframerate() == w_p.getframerate()
        frames_diff = abs(w_cli.getnframes() - w_p.getnframes())
        max_allowed_frame_diff = int(w_cli.getframerate() * 0.25)  # 250ms tolerance for VITS duration variation
        assert frames_diff <= max_allowed_frame_diff

    mgr.shutdown()



def test_concurrent_voice_switch_isolation(monkeypatch):
    """Verify that when a voice switch happens while a synthesis is in-flight,
    the old worker is cleanly stopped (raises _Stopped), persistent mode is NOT tripped,
    and the new worker succeeds without Piper failed errors."""
    import threading
    mock_script = pathlib.Path(__file__).parent / "mock_piper.py"
    monkeypatch.setattr("readgoblin.speech.piper_engine.piper_available", lambda: True)

    mgr = PiperProcessManager(piper_bin=mock_script)
    monkeypatch.setattr(mgr, "_build_cmd", lambda model, persistent, out_path=None: [
        sys.executable, str(mock_script), "-m", model, "--json-input"
    ])

    v1 = Voice(id="voices/v1.onnx", name="Voice1", language="es", engine="piper")
    v2 = Voice(id="voices/v2.onnx", name="Voice2", language="en", engine="piper")

    worker1_result = {"stopped": False, "error": None}

    def worker1_task():
        try:
            mgr.synthesize_wav("Slow voice 1 text", v1, 1.0, use_cache=False)
        except _Stopped:
            worker1_result["stopped"] = True
        except Exception as e:
            worker1_result["error"] = e

    # 1. Warm up with v1
    wav1 = mgr.synthesize_wav("Warmup 1", v1, 1.0, use_cache=False)
    assert wav1[:4] == b"RIFF"

    # 2. Worker 1 starts synthesizing v1 in background
    t1 = threading.Thread(target=worker1_task, daemon=True)
    t1.start()
    time.sleep(0.05)

    # 3. Simulate user switching voice live to v2:
    # cancel_current() is called and Worker 2 immediately requests v2
    mgr.cancel_current()
    wav2 = mgr.synthesize_wav("Voice 2 prompt text", v2, 1.0, use_cache=False)
    assert wav2[:4] == b"RIFF"

    t1.join(timeout=1.0)
    assert not t1.is_alive()
    # Worker 1 was cleanly stopped and did not throw a crash or CLI error
    assert worker1_result["error"] is None
    # Circuit breaker remained intact
    assert mgr.persistent_enabled is True
    assert mgr._consecutive_failures == 0

    mgr.shutdown()


def test_concurrent_synthesis_serialization_between_worker_and_prefetch(monkeypatch):
    """Verify that concurrent synthesis requests (e.g. from SpeakWorker and prefetch executor)
    are safely serialized by _synthesis_lock without colliding on stdout or triggering timeouts."""
    import concurrent.futures

    mock_script = pathlib.Path(__file__).parent / "mock_piper.py"
    monkeypatch.setattr("readgoblin.speech.piper_engine.piper_available", lambda: True)

    mgr = PiperProcessManager(piper_bin=mock_script)
    monkeypatch.setattr(mgr, "_build_cmd", lambda model, persistent, out_path=None: [
        sys.executable, str(mock_script), "-m", model, "--json-input"
    ])

    v = Voice(id="voices/test.onnx", name="TestVoice", language="es", engine="piper")

    results = []
    errors = []

    def run_synth(idx: int):
        try:
            wav = mgr.synthesize_wav(f"Concurrent sentence number {idx}", v, 2.0, use_cache=False)
            results.append((idx, wav))
        except Exception as e:
            errors.append((idx, e))

    # Submit 8 concurrent requests across multiple threads
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(run_synth, i) for i in range(8)]
        concurrent.futures.wait(futures)

    assert errors == [], f"Concurrent synthesis encountered errors: {errors}"
    assert len(results) == 8
    for idx, wav in results:
        assert wav[:4] == b"RIFF"

    assert mgr.persistent_enabled is True
    assert mgr._consecutive_failures == 0
    mgr.shutdown()


def test_mock_piper_length_scale_proportional_duration(monkeypatch):
    """Verify mock piper simulates proportional duration based on --length_scale CLI flag."""
    import io
    import wave
    from readgoblin.speech.base import Voice

    mock_script = pathlib.Path(__file__).parent / "mock_piper.py"
    monkeypatch.setattr("readgoblin.speech.piper_engine.piper_available", lambda: True)

    mgr = PiperProcessManager(piper_bin=mock_script)
    v = Voice(id="voices/test.onnx", name="TestVoice", language="es", engine="piper")

    # 1.0x speed -> length_scale = 1.0 -> 100 frames
    wav_1x = mgr.synthesize_wav("Sentence one", v, 1.0, use_cache=False)
    # 2.0x speed -> length_scale = 0.5 -> 50 frames
    wav_2x = mgr.synthesize_wav("Sentence one", v, 2.0, use_cache=False)

    with wave.open(io.BytesIO(wav_1x), "rb") as r1:
        frames_1x = r1.getnframes()
    with wave.open(io.BytesIO(wav_2x), "rb") as r2:
        frames_2x = r2.getnframes()

    assert frames_1x == 100
    assert frames_2x == 50
    assert frames_1x > frames_2x

    mgr.shutdown()

def test_cancel_epoch_aborts_blocked_synthesis_deterministically(monkeypatch):
    """Verify that a synthesis request enqueued while _synthesis_lock is busy is aborted
    immediately upon acquiring the lock if cancel_current() was called in between,
    without writing anything to Piper's stdin."""
    import threading
    from unittest.mock import MagicMock
    from readgoblin.speech.piper_engine import _Stopped

    mock_script = pathlib.Path(__file__).parent / "mock_piper.py"
    monkeypatch.setattr("readgoblin.speech.piper_engine.piper_available", lambda: True)

    mgr = PiperProcessManager(piper_bin=mock_script)
    v = Voice(id="voices/test.onnx", name="TestVoice", language="es", engine="piper")

    # Warm up persistent process
    mgr.synthesize_wav("Warmup sentence", v, 1.0, use_cache=False)
    assert mgr._proc is not None
    real_stdin = mgr._proc.stdin
    mock_stdin = MagicMock(wraps=real_stdin)
    mgr._proc.stdin = mock_stdin

    worker_result = {"stopped": False, "error": None}
    thread_started = threading.Event()

    def blocked_worker():
        thread_started.set()
        try:
            mgr.synthesize_wav("Blocked sentence that must not write to stdin", v, 1.0, use_cache=False)
        except _Stopped:
            worker_result["stopped"] = True
        except Exception as e:
            worker_result["error"] = e

    # Acquire synthesis lock from main test thread to block the worker
    with mgr._synthesis_lock:
        t = threading.Thread(target=blocked_worker, daemon=True)
        t.start()
        assert thread_started.wait(timeout=1.0)
        time.sleep(0.05)

        # Cancel while worker is blocked waiting for lock
        mgr.cancel_current()

    # Lock is now released; thread wakes up, checks _cancel_epoch, and must abort without writing
    t.join(timeout=1.0)
    assert not t.is_alive()
    assert worker_result["stopped"] is True
    assert worker_result["error"] is None
    # Verify mock_stdin.write was not called for the blocked sentence
    mock_stdin.write.assert_not_called()

    mgr.shutdown()


def test_cancel_current_kills_in_flight_and_reaps(monkeypatch):
    """Verify that cancel_current() kills process when _in_flight is True,
    does not block UI thread, and reaps the dead process."""
    mgr = PiperProcessManager()
    mock_proc = MagicMock()
    mock_proc.poll.return_value = None
    mock_proc.stdin = MagicMock()

    with mgr._lock:
        mgr._proc = mock_proc
        mgr._in_flight = True

    t0 = time.perf_counter()
    mgr.cancel_current()
    elapsed = time.perf_counter() - t0

    assert elapsed < 0.25, f"cancel_current took too long: {elapsed * 1000:.2f}ms"
    mock_proc.kill.assert_called_once()
    assert mgr._proc is None
    for _ in range(50):
        if mock_proc.wait.called:
            break
        time.sleep(0.01)
    mock_proc.wait.assert_called_once()

