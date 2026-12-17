"""
Audio tap: real-time spectrum of what the player is playing.

The player hands the WAV it is about to play to the tap (`begin`). The tap
keeps the samples and a monotonic start time, so `levels()` can analyze the
window of audio that is sounding *right now* (FFT, log-spaced bands) without
touching the output device. This works the same on every backend, including
Windows `winsound`, which exposes no playback position.

No Qt here: the tap is thread-safe plain Python + NumPy. The UI polls it.
"""

from __future__ import annotations

import io
import math
import threading
import time
import wave

import numpy as np

NUM_BANDS = 12
FFT_SIZE = 1024
LOW_HZ = 100.0
HIGH_HZ = 7000.0
DB_FLOOR = -62.0  # dBFS mapped to level 0
DB_CEIL = -14.0  # dBFS mapped to level 1
TILT_DB_PER_OCTAVE = 3.0  # speech falls with frequency; compensate for display
OUTPUT_LATENCY_S = 0.04  # approximate delay between start call and sound


def band_edges(rate: int, bands: int = NUM_BANDS) -> list[tuple[int, int]]:
    """FFT-bin ranges of `bands` log-spaced bands between LOW_HZ and HIGH_HZ."""
    high = min(HIGH_HZ, rate / 2 - 1)
    edges_hz = np.geomspace(LOW_HZ, high, bands + 1)
    bin_hz = rate / FFT_SIZE
    out: list[tuple[int, int]] = []
    prev = 1
    for i in range(bands):
        lo = max(prev, round(edges_hz[i] / bin_hz))
        hi = max(lo + 1, round(edges_hz[i + 1] / bin_hz))
        out.append((lo, hi))
        prev = hi
    return out


def analyze_window(samples: np.ndarray, rate: int, bands: int = NUM_BANDS) -> list[float]:
    """Return `bands` levels in 0..1 for one window of mono float samples (-1..1)."""
    if samples.size < FFT_SIZE:
        samples = np.pad(samples, (0, FFT_SIZE - samples.size))
    window = np.hanning(FFT_SIZE).astype(np.float32)
    spec = np.abs(np.fft.rfft(samples[:FFT_SIZE] * window)) / (FFT_SIZE / 4.0)  # ~amplitude
    levels: list[float] = []
    for i, (lo, hi) in enumerate(band_edges(rate, bands)):
        seg = spec[lo:hi]
        rms = float(np.sqrt(np.mean(seg * seg))) if seg.size else 0.0
        tilt_per_band = TILT_DB_PER_OCTAVE * math.log2(HIGH_HZ / LOW_HZ) / bands
        db = 20.0 * np.log10(rms + 1e-9) + tilt_per_band * i
        levels.append(float(np.clip((db - DB_FLOOR) / (DB_CEIL - DB_FLOOR), 0.0, 1.0)))
    return levels


class AudioTap:
    """Holds the audio being played and reports its current spectrum."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._samples: np.ndarray | None = None
        self._rate = 0
        self._start = 0.0
        self._paused_at: float | None = None
        self._paused_total = 0.0

    # ---- written by the player thread -------------------------------------
    def begin(self, wav_bytes: bytes) -> None:
        """Start tracking a WAV that begins playing now."""
        try:
            with wave.open(io.BytesIO(wav_bytes), "rb") as r:
                rate, ch, width = r.getframerate(), r.getnchannels(), r.getsampwidth()
                raw = r.readframes(r.getnframes())
            if width != 2:
                raise ValueError("only 16-bit PCM is analyzed")
            data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            if ch > 1:
                data = data[: data.size - data.size % ch].reshape(-1, ch).mean(axis=1)
        except (wave.Error, EOFError, ValueError):
            self.clear()
            return
        with self._lock:
            self._samples, self._rate = data, rate
            self._start = time.monotonic() + OUTPUT_LATENCY_S
            self._paused_at = None
            self._paused_total = 0.0

    def clear(self) -> None:
        """Playback ended or was cancelled."""
        with self._lock:
            self._samples = None
            self._paused_at = None

    def pause(self) -> None:
        with self._lock:
            if self._samples is not None and self._paused_at is None:
                self._paused_at = time.monotonic()

    def resume(self) -> None:
        with self._lock:
            if self._paused_at is not None:
                self._paused_total += time.monotonic() - self._paused_at
                self._paused_at = None

    # ---- read by the UI ---------------------------------------------------
    @property
    def active(self) -> bool:
        with self._lock:
            return self._samples is not None and self._paused_at is None

    def levels(self, now: float | None = None) -> list[float]:
        """Current band levels 0..1; all zeros when idle, paused or past the end."""
        with self._lock:
            samples, rate = self._samples, self._rate
            if samples is None or self._paused_at is not None:
                return [0.0] * NUM_BANDS
            t = (time.monotonic() if now is None else now) - self._start - self._paused_total
        pos = int(t * rate)
        if pos < 0 or pos >= samples.size:
            return [0.0] * NUM_BANDS
        start = max(0, pos - FFT_SIZE // 2)
        return analyze_window(samples[start : start + FFT_SIZE], rate)


class SpectrumSmoother:
    """Turns raw band levels into display cells: instant attack, steady fall."""

    def __init__(self, cells: int = 8, fall_cells_per_s: float = 16.0) -> None:
        self._cells = cells
        self._fall = fall_cells_per_s
        self.values: list[float] = [0.0] * NUM_BANDS

    def step(self, levels: list[float], dt: float) -> list[float]:
        drop = self._fall * max(0.0, dt)
        out = []
        for cur, lvl in zip(self.values, levels, strict=False):
            target = lvl * self._cells
            out.append(target if target >= cur else max(target, cur - drop))
        self.values = out
        return out

    @property
    def idle(self) -> bool:
        return all(v <= 0.0 for v in self.values)


_TAP = AudioTap()


def get_audio_tap() -> AudioTap:
    """Process-wide tap shared by the audio player (writer) and the LCD (reader)."""
    return _TAP
