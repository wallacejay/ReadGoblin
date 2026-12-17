import io
import sys
import threading
import time
import wave
import pytest

from readgoblin.speech.audio_player import AudioPlayer


def _generate_test_wav(duration: float = 0.2, rate: int = 16000) -> bytes:
    """Generate a minimal valid 16-bit PCM mono WAV byte stream."""
    import math
    import struct

    num_samples = int(rate * duration)
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        frames = bytearray()
        for i in range(num_samples):
            val = int(32767.0 * 0.1 * math.sin(2.0 * math.pi * 440.0 * i / rate))
            frames.extend(struct.pack("<h", val))
        w.writeframes(frames)
    return out.getvalue()


def test_audio_player_initialization():
    player = AudioPlayer()
    assert player.get_volume() == 1.0
    player.set_volume(0.5)
    assert player.get_volume() == 0.5
    player.set_volume(2.0)
    assert player.get_volume() == 1.0
    player.set_volume(-0.5)
    assert player.get_volume() == 0.0


def test_audio_player_play_valid_wav():
    player = AudioPlayer()
    wav = _generate_test_wav(duration=0.1)

    started = []

    def callback(dur, raw_wav):
        started.append((dur, len(raw_wav)))

    player.play_wav(wav, on_playback_start=callback)
    assert len(started) == 1
    assert started[0][0] > 0.05
    assert started[0][1] == len(wav)


def test_audio_player_immediate_stop(monkeypatch):
    player = AudioPlayer()
    wav = _generate_test_wav(duration=1.0)
    stop_ev = threading.Event()
    stop_ev.set()  # Already stopped before start

    prepare_called = []
    monkeypatch.setattr(player, "_prepare_playback_wav", lambda *a, **k: prepare_called.append(True) or (b"", 0.0))

    started = []
    t0 = time.perf_counter()
    player.play_wav(wav, stop_event=stop_ev, on_playback_start=lambda dur, w: started.append(dur))
    elapsed = time.perf_counter() - t0
    # Should exit immediately without waiting 1.0 second and without firing playback start
    assert started == []
    assert prepare_called == []
    assert player.is_playing() is False
    assert elapsed < 1.0


def test_audio_player_windows_pause_resume_no_op(monkeypatch):
    """Verify that on Windows, pause() and resume() are safe no-ops that do not interrupt playback or alter state."""
    player = AudioPlayer()
    wav = _generate_test_wav(duration=0.1)

    # 1. Calling pause() and resume() directly on Windows must not raise
    player.pause()
    player.resume()
    assert player.is_playing() is False

    # 2. When sys.platform == "win32", pause() does not set _paused or alter playback state
    monkeypatch.setattr(sys, "platform", "win32")
    playback_started = []
    player.play_wav(wav, on_playback_start=lambda dur, w: playback_started.append(dur))
    assert len(playback_started) == 1
    assert player._paused is False

    # Calling pause() during/after playback on Windows is a logged no-op
    player.pause()
    assert player._paused is False  # Must remain False on Windows
    player.resume()
    assert player._paused is False

    # Verify subsequent playback runs normally without state contamination
    player.play_wav(wav, on_playback_start=lambda dur, w: playback_started.append(dur))
    assert len(playback_started) == 2
    assert player._paused is False


def test_audio_player_pause_resume_stop():
    player = AudioPlayer()
    # Call pause/resume/stop without playback — must not raise
    player.pause()
    player.resume()
    player.stop()
    assert player.is_playing() is False


def test_audio_player_invalid_wav():
    player = AudioPlayer()
    # Passing empty or corrupt bytes must not raise unhandled exception
    player.play_wav(b"not a valid wav header", duration=0.1)


def test_audio_player_prepare_lead_in_silence():
    """Verify that _prepare_playback_wav prepends silence to prevent DAC unmute syllable clipping."""
    import numpy as np

    player = AudioPlayer()
    wav = _generate_test_wav(duration=0.5, rate=16000)

    # Initial wav has non-zero sound from frame 0
    with wave.open(io.BytesIO(wav), "rb") as r:
        pcm_orig = np.frombuffer(r.readframes(r.getnframes()), dtype=np.int16)
    assert np.abs(pcm_orig[0:50]).max() > 100

    # Prepared wav must have ~140ms of initial silence
    prep_wav, prep_dur = player._prepare_playback_wav(wav, volume=1.0, target_lead_ms=140)
    assert prep_dur > 0.5

    with wave.open(io.BytesIO(prep_wav), "rb") as r:
        pcm_prep = np.frombuffer(r.readframes(r.getnframes()), dtype=np.int16)
        rate = r.getframerate()

    non_zero = np.where(np.abs(pcm_prep) > 400)[0]
    first_sound_sec = non_zero[0] / rate
    assert first_sound_sec >= 0.13  # At least 130ms lead-in silence


def test_audio_player_posix_cli_discovery(monkeypatch):
    """Verify that _get_posix_player_cmd checks paplay, pw-play, aplay in order."""
    from unittest.mock import patch

    # Case 1: paplay available
    with patch("shutil.which", side_effect=lambda x: "/usr/bin/paplay" if x == "paplay" else None), \
         patch("sys.platform", "linux"):
        cmd = AudioPlayer._get_posix_player_cmd()
        assert cmd == ["paplay"]

    # Case 2: only aplay available
    with patch("shutil.which", side_effect=lambda x: "/usr/bin/aplay" if x == "aplay" else None), \
         patch("sys.platform", "linux"):
        cmd = AudioPlayer._get_posix_player_cmd()
        assert cmd == ["aplay", "-q"]

    # Case 3: pw-play available
    with patch("shutil.which", side_effect=lambda x: "/usr/bin/pw-play" if x == "pw-play" else None), \
         patch("sys.platform", "linux"):
        cmd = AudioPlayer._get_posix_player_cmd()
        assert cmd == ["pw-play"]


def test_audio_player_posix_subprocess_execution():
    """Verify that _play_posix_subprocess executes CLI player and cleans up temporary files."""
    from unittest.mock import MagicMock, patch

    player = AudioPlayer()
    wav = _generate_test_wav(duration=0.1)

    mock_proc = MagicMock()
    mock_proc.poll.side_effect = [None, 0, 0]  # Running once, then done, plus finally check

    with patch("subprocess.Popen", return_value=mock_proc) as mock_popen, \
         patch("pathlib.Path.unlink") as mock_unlink:
        player._play_posix_subprocess(["paplay"], wav, dur=0.1, stop_event=None)
        assert mock_popen.called
        assert mock_popen.call_args[0][0][0] == "paplay"
        assert mock_unlink.called


def test_audio_player_play_wav_volume_1_does_not_apply_double_volume_scaling():
    """When engine pre-scales audio and calls play_wav(wav, volume=1.0), AudioPlayer must not scale again."""
    from unittest.mock import patch

    player = AudioPlayer()
    player.set_volume(0.5)
    wav = _generate_test_wav(duration=0.1)

    with patch.object(player, "_prepare_playback_wav", return_value=(wav, 0.1)) as mock_prep:
        with patch.object(player, "_play_windows"):
            player.play_wav(wav, volume=1.0)
            mock_prep.assert_called_once()
            _, kwargs = mock_prep.call_args
            assert kwargs.get("apply_volume_scaling") is False
            assert kwargs.get("volume") == 1.0


def test_audio_player_play_wav_explicit_volume_scales():
    """When caller explicitly calls play_wav(wav, volume=0.5), AudioPlayer must apply volume scaling."""
    from unittest.mock import patch

    player = AudioPlayer()
    wav = _generate_test_wav(duration=0.1)

    with patch.object(player, "_prepare_playback_wav", return_value=(wav, 0.1)) as mock_prep:
        with patch.object(player, "_play_windows"):
            player.play_wav(wav, volume=0.5)
            mock_prep.assert_called_once()
            _, kwargs = mock_prep.call_args
            assert kwargs.get("apply_volume_scaling") is True
            assert kwargs.get("volume") == 0.5


def test_audio_player_playback_start_synchronization():
    """Verify that on_playback_start is forwarded to OS playback dispatch without premature trigger."""
    from unittest.mock import patch

    player = AudioPlayer()
    wav = _generate_test_wav(duration=0.1)

    called_events = []

    def on_start(dur, raw_wav):
        called_events.append(("started", dur, len(raw_wav)))

    def fake_play_windows(prep_wav, prep_dur, stop_ev, on_playback_start=None, raw_dur=0.0, raw_wav_bytes=None):
        called_events.append(("play_dispatched", prep_dur))
        if on_playback_start:
            player._fire_playback_start(on_playback_start, raw_dur or prep_dur, raw_wav_bytes or prep_wav)

    with patch.object(player, "_play_windows", side_effect=fake_play_windows):
        player.play_wav(wav, on_playback_start=on_start)

    assert len(called_events) == 2
    assert called_events[0][0] == "play_dispatched"
    assert called_events[1][0] == "started"


def test_process_audio_volume_control():
    """Verify that set_process_audio_volume, get_process_audio_volume, and restore_playback_volume function cleanly."""
    from readgoblin.speech.audio import (
        get_process_audio_volume,
        is_process_volume_supported,
        restore_playback_volume,
        set_process_audio_volume,
    )

    supported = is_process_volume_supported()
    assert isinstance(supported, bool)

    success = set_process_audio_volume(0.65)
    if supported:
        assert success is True
        current_vol = get_process_audio_volume()
        assert abs(current_vol - 0.65) < 0.05

    restore_playback_volume()
    if supported:
        assert abs(get_process_audio_volume() - 1.0) < 0.05


def test_audio_player_set_volume_updates_process_volume():
    """Verify that AudioPlayer.set_volume calls set_process_audio_volume."""
    from unittest.mock import patch

    player = AudioPlayer()
    with patch("readgoblin.speech.audio.set_process_audio_volume") as mock_set:
        player.set_volume(0.4)
        mock_set.assert_called_with(0.4)
        assert player.get_volume() == 0.4


def test_audio_player_posix_proc_volume_adjustment():
    """Verify that _adjust_posix_proc_volume parses pactl output and sets sink-input volume."""
    from unittest.mock import MagicMock, patch

    mock_proc = MagicMock()
    mock_proc.poll.return_value = None
    mock_proc.pid = 9999

    sample_pactl_output = (
        "Sink Input #12\n"
        "    Driver: protocol-native.c\n"
        '    application.name = "readgoblin"\n'
        '    application.process.id = "9999"\n'
    )

    with patch("shutil.which", return_value="/usr/bin/pactl"), \
         patch("subprocess.check_output", return_value=sample_pactl_output) as mock_out, \
         patch("subprocess.run") as mock_run:
        AudioPlayer._adjust_posix_proc_volume(mock_proc, 0.45)
        assert mock_out.called
        assert mock_run.called
        cmd = mock_run.call_args[0][0]
        assert cmd == ["pactl", "set-sink-input-volume", "12", "45%"]




