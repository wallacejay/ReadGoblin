"""
Playback stopwatch for the LCD.

The clock is *derived*, not accumulated: elapsed = progress_fraction * total
estimated duration. Because the reading progress already follows NEXT/PREV,
STOP, PAUSE and seek (drag or click), the clock follows them for free, and a
speed change simply rescales the estimated total.

The total is estimated from the document's character count and a speaking
rate (characters per second at 1.0x). The rate starts from a default and is
calibrated with the real audio duration of each phrase the speech worker
reports: the cumulative average of everything heard (characters / seconds),
so it settles instead of following the last phrase and the same position
keeps showing the same time.
"""

from __future__ import annotations

DEFAULT_CPS = 15.0  # characters per second at 1.0x (about 170 words/min)
PRIOR_SECONDS = 3.0  # the default rate counts as this much audio until real phrases are heard
MIN_SAMPLE_CHARS = 8
MIN_SAMPLE_SEC = 0.3
CPS_BOUNDS = (4.0, 60.0)


def format_clock(seconds: float) -> str:
    """Format seconds as MM:SS, or H:MM:SS from one hour on."""
    total = max(0, int(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


class PlaybackClock:
    """Estimates elapsed and total reading time from progress and speed."""

    def __init__(self, default_cps: float = DEFAULT_CPS) -> None:
        self._default_cps = default_cps
        self._cps = default_cps  # characters/second at speed 1.0x
        self._chars = 0.0  # characters heard, converted to speed 1.0x
        self._seconds = 0.0  # audio seconds heard

    @property
    def cps(self) -> float:
        return self._cps

    def reset(self) -> None:
        """Forget calibration (new voice or new document)."""
        self._cps = self._default_cps
        self._chars = 0.0
        self._seconds = 0.0

    def observe(self, text_len: int, duration_sec: float, speed: float) -> None:
        """Calibrate with one phrase: `text_len` chars took `duration_sec` at `speed`."""
        if text_len < MIN_SAMPLE_CHARS or duration_sec < MIN_SAMPLE_SEC or speed <= 0:
            return
        sample = text_len * speed / duration_sec
        sample = min(max(sample, CPS_BOUNDS[0]), CPS_BOUNDS[1])  # an odd phrase cannot drag the rate away
        self._chars += sample * duration_sec
        self._seconds += duration_sec
        prior_chars = self._default_cps * PRIOR_SECONDS
        self._cps = (prior_chars + self._chars) / (PRIOR_SECONDS + self._seconds)

    def total_seconds(self, total_chars: int, speed: float) -> float:
        if total_chars <= 0 or speed <= 0:
            return 0.0
        return total_chars / (self._cps * speed)

    def elapsed_seconds(self, fraction: float, total_chars: int, speed: float) -> float:
        fraction = min(max(fraction, 0.0), 1.0)
        return fraction * self.total_seconds(total_chars, speed)


# Continuous display ---------------------------------------------------------------------------------
JUMP_SECONDS = 5.0  # a correction larger than this (NEXT/PREV, seek) is shown at once instead of blended
CATCH_UP_GAIN = 0.25  # blending speed: share of the remaining difference recovered per second
MAX_RATE = 2.0  # the shown time never runs more than twice as fast as real time, and never backwards


class SmoothElapsed:
    """Turn the step-wise elapsed estimate into a stopwatch that runs continuously while reading.

    ``PlaybackClock`` derives the elapsed time from the reading position, which only moves when a new
    paragraph or sentence starts, so on its own the clock stands still and then jumps. While playing,
    the shown time advances with real time from the last estimate (``set_target``); small differences
    with a newer estimate are blended in (faster or slower, never backwards), large ones are shown at
    once. Times are plain seconds from any monotonic clock, so this class has no Qt dependency.
    """

    def __init__(self) -> None:
        self._shown = 0.0
        self._target = 0.0
        self._last: float | None = None
        self._running = False
        self._limit = float("inf")

    @property
    def running(self) -> bool:
        return self._running

    def set_target(self, seconds: float, now: float, jump: bool = False, limit: float | None = None) -> None:
        """A new estimate of the elapsed time at ``now``; ``jump`` shows it at once."""
        self._advance(now)
        if limit is not None:
            self._limit = max(0.0, limit)
        self._target = max(0.0, seconds)
        if jump or not self._running or abs(self._target - self._shown) > JUMP_SECONDS:
            self._shown = min(self._target, self._limit)

    def start(self, now: float) -> None:
        if not self._running:
            self._running = True
            self._last = now

    def stop(self, now: float) -> None:
        self._advance(now)
        self._running = False
        self._last = None

    def value(self, now: float) -> float:
        """The time to show at ``now``."""
        self._advance(now)
        return self._shown

    def _advance(self, now: float) -> None:
        if not self._running or self._last is None:
            self._last = now
            return
        dt = max(0.0, now - self._last)
        self._last = now
        # Real time: 1 s per second, plus a share of the difference left by the last estimate.
        rate = 1.0 + CATCH_UP_GAIN * (self._target - self._shown)
        rate = min(max(rate, 0.0), MAX_RATE)
        self._target += dt  # reading went on since the last estimate
        self._shown = min(self._shown + rate * dt, self._limit)
