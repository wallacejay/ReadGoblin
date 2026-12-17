"""Forge phase 7: AudioTap (real spectrum from the audio being played)."""

import io
import wave

import numpy as np
import pytest

from readgoblin.speech.audio_tap import (
    FFT_SIZE,
    NUM_BANDS,
    AudioTap,
    SpectrumSmoother,
    analyze_window,
    band_edges,
)

RATE = 22050


def _tone(freq: float, seconds: float = 1.0, amp: float = 0.5) -> np.ndarray:
    t = np.arange(int(RATE * seconds)) / RATE
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def _wav(samples: np.ndarray) -> bytes:
    pcm = (np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm)
    return buf.getvalue()


def test_band_edges_cover_spectrum_in_order():
    edges = band_edges(RATE)
    assert len(edges) == NUM_BANDS
    assert all(lo < hi for lo, hi in edges)
    assert all(edges[i][1] <= edges[i + 1][0] + 1 for i in range(NUM_BANDS - 1))


def test_silence_gives_zero_levels():
    assert analyze_window(np.zeros(1024, np.float32), RATE) == [0.0] * NUM_BANDS


def _band_of(freq):
    """Index of the analyzer band that contains `freq`, from the real band edges."""
    fft_bin = round(freq / (RATE / FFT_SIZE))
    for i, (lo, hi) in enumerate(band_edges(RATE)):
        if lo <= fft_bin < hi:
            return i
    return NUM_BANDS - 1


@pytest.mark.parametrize("freq", [160, 600, 1500, 5500])
def test_tone_peaks_in_its_band(freq):
    lv = analyze_window(_tone(freq, 0.2), RATE)
    assert abs(int(np.argmax(lv)) - _band_of(freq)) <= 1
    assert lv[int(np.argmax(lv))] > 0.4


def test_louder_signal_gives_higher_levels():
    quiet = max(analyze_window(_tone(800, 0.2, 0.01), RATE))
    loud = max(analyze_window(_tone(800, 0.2, 0.6), RATE))
    assert loud > quiet


def test_tap_idle_then_active_then_cleared():
    tap = AudioTap()
    assert not tap.active and tap.levels() == [0.0] * NUM_BANDS
    tap.begin(_wav(_tone(800, 1.0)))
    assert tap.active
    assert max(tap.levels(now=tap._start + 0.3)) > 0.3
    tap.clear()
    assert not tap.active and tap.levels() == [0.0] * NUM_BANDS


def test_tap_zero_before_start_and_after_end():
    tap = AudioTap()
    tap.begin(_wav(_tone(800, 0.5)))
    assert tap.levels(now=tap._start - 1.0) == [0.0] * NUM_BANDS
    assert tap.levels(now=tap._start + 5.0) == [0.0] * NUM_BANDS


def test_tap_pause_silences_and_resume_continues():
    tap = AudioTap()
    tap.begin(_wav(_tone(800, 2.0)))
    tap.pause()
    assert not tap.active
    assert tap.levels() == [0.0] * NUM_BANDS
    tap.resume()
    assert tap.active


def test_tap_ignores_non_16bit_wav():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(1)
        w.setframerate(RATE)
        w.writeframes(b"\x80" * 1000)
    tap = AudioTap()
    tap.begin(buf.getvalue())
    assert not tap.active


def test_smoother_attack_instant_and_fall_gradual():
    sm = SpectrumSmoother(cells=8, fall_cells_per_s=10.0)
    up = sm.step([1.0] * NUM_BANDS, 0.03)
    assert up == [8.0] * NUM_BANDS
    down = sm.step([0.0] * NUM_BANDS, 0.1)
    assert down == pytest.approx([7.0] * NUM_BANDS)
    for _ in range(20):
        sm.step([0.0] * NUM_BANDS, 0.1)
    assert sm.idle


def test_widget_follows_tap_and_falls_to_silence(qtbot):
    from readgoblin.ui.spectrum_widget import SpectrumWidget

    tap = AudioTap()
    sp = SpectrumWidget()
    qtbot.addWidget(sp)
    sp.set_source(tap)
    sp.show()
    tap.begin(_wav(_tone(800, 3.0)))
    qtbot.waitUntil(lambda: max(sp.levels) > 0, timeout=2000)
    tap.clear()
    qtbot.waitUntil(lambda: max(sp.levels) == 0, timeout=3000)


def test_player_feeds_and_clears_tap(monkeypatch):
    from readgoblin.speech.audio_player import AudioPlayer
    from readgoblin.speech.audio_tap import get_audio_tap

    tap = get_audio_tap()
    tap.clear()
    seen = {}

    def fake_play(self, wav, dur, stop_event, **kw):
        seen["active_during"] = tap.active

    monkeypatch.setattr(AudioPlayer, "_play_posix", fake_play)
    monkeypatch.setattr(AudioPlayer, "_play_windows", fake_play)
    AudioPlayer().play_wav(_wav(_tone(800, 0.3)))
    assert seen["active_during"] is True
    assert not tap.active


def test_player_stop_and_pause_drive_tap(monkeypatch):
    import sys

    from readgoblin.speech.audio_player import AudioPlayer
    from readgoblin.speech.audio_tap import get_audio_tap

    tap = get_audio_tap()
    tap.begin(_wav(_tone(800, 1.0)))
    p = AudioPlayer()
    if sys.platform != "win32":
        p.pause()
        assert not tap.active
        p.resume()
        assert tap.active
    p.stop()
    assert not tap.active
