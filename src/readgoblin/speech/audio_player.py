"""
Cross-platform audio player for speech synthesis.

Provides smooth, reliable audio playback across Windows, Linux, and macOS:
- Windows: Uses high-performance native Win32 multimedia (winsound) with async purge
  and non-blocking polling, completely free of Qt event loop underruns.
- Linux & macOS: Uses PySide6.QtMultimedia (QAudioSink) streaming directly from RAM.
"""

from __future__ import annotations

import inspect
import io
import logging
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from collections.abc import Callable

import numpy as np
from PySide6.QtCore import QBuffer, QByteArray, QCoreApplication, QIODevice
from PySide6.QtMultimedia import QAudio, QAudioFormat, QAudioSink, QMediaDevices

from readgoblin.speech.audio_tap import get_audio_tap

logger = logging.getLogger(__name__)


class AudioPlayer:
    """
    Thread-safe, cross-platform audio player for speech synthesis.

    Purpose:
        Plays speech synthesis WAV byte arrays reliably across all operating systems.
        Guarantees stutter-free, fluid speech on Windows while providing full native
        execution on Linux and macOS without throwing platform exceptions.
    """

    def __init__(self) -> None:
        self._sink: QAudioSink | None = None
        self._buf: QBuffer | None = None
        self._proc: subprocess.Popen | None = None
        self._stop_event = threading.Event()
        self._paused = False
        self._volume: float = 1.0

    def set_volume(self, volume: float) -> None:
        """
        Adjust playback volume immediately (0.0 to 1.0).

        Args:
            volume: Float audio gain from 0.0 (mute) to 1.0 (full scale).
        """
        self._volume = max(0.0, min(1.0, float(volume)))
        try:
            from readgoblin.speech.audio import set_process_audio_volume

            set_process_audio_volume(self._volume)
        except Exception:
            pass

        if self._sink is not None:
            try:
                self._sink.setVolume(self._volume)
            except Exception:
                pass

        if sys.platform != "win32" and self._proc is not None:
            self._adjust_posix_proc_volume(self._proc, self._volume)

    def get_volume(self) -> float:
        """Get current playback volume (0.0 to 1.0)."""
        return self._volume

    def is_playing(self) -> bool:
        """Check if audio sink is actively playing or streaming."""
        if self._sink is None:
            return False
        try:
            return self._sink.state() in (QAudio.State.ActiveState, QAudio.State.SuspendedState)
        except Exception:
            return False

    def stop(self) -> None:
        """Halt audio playback immediately and cancel active buffers."""
        self._stop_event.set()
        self._paused = False
        get_audio_tap().clear()
        if sys.platform == "win32":
            try:
                import winsound

                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass

        if self._proc is not None:
            self._terminate_proc(self._proc)
            self._proc = None

        if self._sink is not None:
            try:
                self._sink.stop()
            except Exception:
                pass
        if self._buf is not None:
            try:
                self._buf.close()
            except Exception:
                pass

    def pause(self) -> None:
        """
        Suspend active playback.

        Note:
            On Windows (winsound backend), intra-chunk pause is not supported by the Win32
            multimedia subsystem; this call is a safe no-op. Full word-level pause/resume is
            managed at the application coordinator and worker level.
        """
        if sys.platform == "win32":
            logger.debug(
                "AudioPlayer.pause() is a no-op on Windows (winsound backend does not support intra-chunk pause)."
            )
            return

        self._paused = True
        get_audio_tap().pause()
        if self._sink is not None:
            try:
                self._sink.suspend()
            except Exception:
                pass

    def resume(self) -> None:
        """
        Resume suspended playback.

        Note:
            On Windows (winsound backend), intra-chunk pause/resume is not supported;
            this call is a safe no-op.
        """
        if sys.platform == "win32":
            logger.debug(
                "AudioPlayer.resume() is a no-op on Windows (winsound backend does not support intra-chunk resume)."
            )
            return

        self._paused = False
        get_audio_tap().resume()
        if self._sink is not None:
            try:
                self._sink.resume()
            except Exception:
                pass

    def _prepare_playback_wav(
        self,
        wav_bytes: bytes,
        volume: float = 1.0,
        apply_volume_scaling: bool = True,
        target_lead_ms: int = 140,
    ) -> tuple[bytes, float]:
        """
        Prepend lead-in silence padding and optionally scale 16-bit PCM amplitude for playback.

        Purpose:
            Prevents hardware DACs, Bluetooth A2DP codecs, and Realtek power-management
            unmute attack delays on Windows from clipping the first syllable or phoneme
            of spoken phrases (e.g. 'Unconditional' -> '...conditional').
        """
        try:
            with wave.open(io.BytesIO(wav_bytes), "rb") as r:
                params = r.getparams()
                frames = r.readframes(r.getnframes())

            rate = params.framerate
            channels = params.nchannels
            sampwidth = params.sampwidth

            # Silence lead-in padding (minimum 0ms, default 220ms for cold starts)
            # Never deduct based on initial audio amplitude, as quiet unvoiced plosives (/p/, /t/, /k/)
            # and soft vowel onsets have low initial energy that would otherwise be misclassified as silence
            # and clipped by sound card unmute latency.
            lead_ms = max(0, int(target_lead_ms)) if target_lead_ms is not None else 220
            lead_frames = int(rate * lead_ms / 1000.0) if lead_ms > 0 else 0
            silence_bytes = b"\x00" * (lead_frames * channels * sampwidth)

            # Tail silence padding (80ms) to prevent buffer cutoff on final phonemes
            tail_frames = int(rate * 0.080)
            tail_silence = b"\x00" * (tail_frames * channels * sampwidth)

            # Volume scaling for 16-bit PCM — NumPy vectorized (10-50x faster than Python loop)
            if apply_volume_scaling and volume < 0.99 and sampwidth == 2:
                _arr = np.frombuffer(frames, dtype=np.int16).astype(np.float32)
                speech_frames = np.clip(_arr * volume, -32768, 32767).astype(np.int16).tobytes()
            else:
                speech_frames = frames

            final_frames = silence_bytes + speech_frames + tail_silence
            total_dur = len(final_frames) / float(rate * channels * sampwidth) if rate > 0 else 0.0

            out = io.BytesIO()
            with wave.open(out, "wb") as w:
                w.setparams(params)
                w.writeframes(final_frames)

            return out.getvalue(), total_dur
        except Exception:
            dur = max(0.2, len(wav_bytes) / 32000.0)
            return wav_bytes, dur

    def play_wav(
        self,
        wav_bytes: bytes,
        volume: float = 1.0,
        stop_event: threading.Event | None = None,
        on_playback_start: Callable[..., None] | None = None,
        duration: float = 0.0,
        lead_in_ms: int | None = None,
    ) -> None:
        """
        Play WAV audio bytes with stop monitoring and duration synchronization.

        Args:
            wav_bytes: Complete WAV file data in bytes.
            volume: Audio playback gain (0.0 to 1.0).
            stop_event: Optional external cancellation Event from calling TTS engine.
            on_playback_start: Optional callback fired as soon as playback starts.
            duration: Optional pre-calculated audio duration in seconds.
            lead_in_ms: Optional lead-in silence in ms (default 220ms, or 0ms for continuous).
        """
        if not wav_bytes:
            return

        self._stop_event.clear()
        self._paused = False
        if volume != 1.0:
            self._volume = max(0.0, min(1.0, float(volume)))

        # 1. Parse WAV duration and metadata
        dur = duration
        if dur <= 0.05:
            try:
                with wave.open(io.BytesIO(wav_bytes), "rb") as r:
                    dur = r.getnframes() / float(r.getframerate())
            except Exception:
                dur = max(0.2, len(wav_bytes) / 32000.0)

        # 2. Early cancellation check
        if self._stop_event.is_set() or (stop_event is not None and stop_event.is_set()):
            return

        is_windows = sys.platform == "win32"
        target_lead = 220 if lead_in_ms is None else lead_in_ms
        should_scale = (volume != 1.0)
        target_vol = max(0.0, min(1.0, float(volume))) if should_scale else 1.0
        if should_scale:
            self._volume = target_vol

        playback_wav, playback_dur = self._prepare_playback_wav(
            wav_bytes,
            volume=target_vol,
            apply_volume_scaling=should_scale,
            target_lead_ms=target_lead,
        )

        # 4. Dispatch by operating system with synchronized start callback.
        # The tap follows exactly the audio being played (spectrum display).
        tap = get_audio_tap()
        tap.begin(playback_wav)
        try:
            if is_windows:
                self._play_windows(
                    playback_wav,
                    playback_dur,
                    stop_event,
                    on_playback_start=on_playback_start,
                    raw_dur=dur,
                    raw_wav_bytes=wav_bytes,
                )
            else:
                self._play_posix(
                    playback_wav,
                    playback_dur,
                    stop_event,
                    on_playback_start=on_playback_start,
                    raw_dur=dur,
                    raw_wav_bytes=wav_bytes,
                )
        finally:
            tap.clear()

    @staticmethod
    def _fire_playback_start(
        callback: Callable[..., None] | None,
        dur: float,
        wav_bytes: bytes,
    ) -> None:
        """Trigger on_playback_start safely."""
        if callback is None:
            return
        try:
            sig = inspect.signature(callback)
            if len(sig.parameters) >= 2:
                callback(dur, wav_bytes)
            else:
                callback(dur)
        except Exception:
            try:
                callback(dur)
            except Exception:
                pass

    def _play_windows(
        self,
        wav_bytes: bytes,
        dur: float,
        stop_event: threading.Event | None,
        on_playback_start: Callable[..., None] | None = None,
        raw_dur: float = 0.0,
        raw_wav_bytes: bytes | None = None,
    ) -> None:
        """Play WAV audio on Windows using native winsound with zero stutters."""
        import winsound

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp.write(wav_bytes)
            path = tmp.name

        try:
            winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
            if on_playback_start is not None:
                self._fire_playback_start(
                    on_playback_start,
                    raw_dur or dur,
                    raw_wav_bytes if raw_wav_bytes is not None else wav_bytes,
                )
            waited = 0.0
            budget = dur + 0.05

            while waited < budget:
                if self._stop_event.is_set() or (stop_event is not None and stop_event.is_set()):
                    winsound.PlaySound(None, winsound.SND_PURGE)
                    return
                time.sleep(0.03)
                waited += 0.03
        finally:
            try:
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass
            p = pathlib.Path(path)
            for _ in range(3):
                try:
                    p.unlink(missing_ok=True)
                    break
                except Exception:
                    time.sleep(0.05)

    @staticmethod
    def _adjust_posix_proc_volume(proc: subprocess.Popen, volume: float) -> None:
        """Adjust Linux PulseAudio stream volume for active subprocess."""
        try:
            if proc.poll() is not None or not proc.pid:
                return
            if shutil.which("pactl"):
                out = subprocess.check_output(
                    ["pactl", "list", "sink-inputs"],
                    text=True,
                    stderr=subprocess.DEVNULL,
                    timeout=0.2,
                )
                curr_sink = None
                for line in out.splitlines():
                    line = line.strip()
                    if line.startswith("Sink Input #"):
                        curr_sink = line.split("#")[1].strip()
                    elif f'application.process.id = "{proc.pid}"' in line and curr_sink:
                        pct = int(volume * 100)
                        subprocess.run(
                            ["pactl", "set-sink-input-volume", curr_sink, f"{pct}%"],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            timeout=0.2,
                        )
                        break
        except Exception:
            pass

    @staticmethod
    def _terminate_proc(proc: subprocess.Popen) -> None:
        """Safely terminate a background audio subprocess."""
        try:
            proc.terminate()
            try:
                proc.wait(timeout=0.15)
            except subprocess.TimeoutExpired:
                proc.kill()
        except Exception:
            pass

    @staticmethod
    def _get_posix_player_cmd() -> list[str] | None:
        """
        Locate standard command-line audio player on Linux/macOS.
        Checked in order of reliability:
        - macOS: afplay
        - Linux: paplay (PulseAudio/PipeWire, standard on Linux Mint/Ubuntu/Debian),
                 pw-play (PipeWire),
                 aplay (ALSA, alsa-utils)
        """
        if sys.platform == "darwin":
            if shutil.which("afplay"):
                return ["afplay"]
            return None

        for bin_name, args in [
            ("paplay", ["paplay"]),
            ("pw-play", ["pw-play"]),
            ("aplay", ["aplay", "-q"]),
        ]:
            if shutil.which(bin_name):
                return args
        return None

    def _play_posix(
        self,
        wav_bytes: bytes,
        dur: float,
        stop_event: threading.Event | None,
        on_playback_start: Callable[..., None] | None = None,
        raw_dur: float = 0.0,
        raw_wav_bytes: bytes | None = None,
    ) -> None:
        """
        Play WAV audio on Linux/macOS.
        Prefers native OS audio players (paplay, pw-play, aplay, afplay) which connect
        directly to sound servers without requiring Qt event loops in worker threads.
        Falls back to QAudioSink if no CLI players are present.
        """
        cmd = self._get_posix_player_cmd()
        if cmd is not None:
            self._play_posix_subprocess(
                cmd,
                wav_bytes,
                dur,
                stop_event,
                on_playback_start=on_playback_start,
                raw_dur=raw_dur,
                raw_wav_bytes=raw_wav_bytes,
            )
        else:
            self._play_qaudio_sink(
                wav_bytes,
                dur,
                stop_event,
                on_playback_start=on_playback_start,
                raw_dur=raw_dur,
                raw_wav_bytes=raw_wav_bytes,
            )

    def _play_posix_subprocess(
        self,
        cmd: list[str],
        wav_bytes: bytes,
        dur: float,
        stop_event: threading.Event | None,
        on_playback_start: Callable[..., None] | None = None,
        raw_dur: float = 0.0,
        raw_wav_bytes: bytes | None = None,
    ) -> None:
        """Play WAV audio via native command-line player with cancellation and pause."""
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp.write(wav_bytes)
            path = tmp.name

        launch_cmd = list(cmd)
        if launch_cmd and launch_cmd[0] == "paplay" and self._volume < 0.99:
            pa_vol = int(max(0.0, min(1.0, self._volume)) * 65536)
            launch_cmd.append(f"--volume={pa_vol}")
        elif launch_cmd and launch_cmd[0] == "pw-play" and self._volume < 0.99:
            launch_cmd.append(f"--volume={self._volume:.2f}")

        proc = None
        try:
            proc = subprocess.Popen(
                [*launch_cmd, path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self._proc = proc
            if on_playback_start is not None:
                self._fire_playback_start(
                    on_playback_start,
                    raw_dur or dur,
                    raw_wav_bytes if raw_wav_bytes is not None else wav_bytes,
                )

            start_t = time.time()
            budget = dur + 1.5

            while proc.poll() is None:
                if self._stop_event.is_set() or (stop_event is not None and stop_event.is_set()):
                    self._terminate_proc(proc)
                    return
                if time.time() - start_t > budget:
                    break

                if self._paused:
                    import signal
                    pause_start = time.time()

                    try:
                        proc.send_signal(signal.SIGSTOP)
                    except Exception:
                        pass
                    while self._paused:
                        if self._stop_event.is_set() or (stop_event is not None and stop_event.is_set()):
                            self._terminate_proc(proc)
                            return
                        time.sleep(0.04)
                    try:
                        proc.send_signal(signal.SIGCONT)
                    except Exception:
                        pass
                    # Compensate budget for elapsed pause duration so audio is not cut off prematurely
                    start_t += (time.time() - pause_start)

                time.sleep(0.02)
        finally:
            if proc is not None and proc.poll() is None:
                self._terminate_proc(proc)
            self._proc = None
            try:
                pathlib.Path(path).unlink(missing_ok=True)
            except Exception:
                pass

    def _play_qaudio_sink(
        self,
        wav_bytes: bytes,
        dur: float,
        stop_event: threading.Event | None,
        on_playback_start: Callable[..., None] | None = None,
        raw_dur: float = 0.0,
        raw_wav_bytes: bytes | None = None,
    ) -> None:
        """Fallback QAudioSink streaming directly from RAM with event processing."""
        try:
            with wave.open(io.BytesIO(wav_bytes), "rb") as r:
                rate = r.getframerate()
                channels = r.getnchannels()
                sampwidth = r.getsampwidth()
                pcm = r.readframes(r.getnframes())
        except Exception:
            rate, channels, sampwidth = 22050, 1, 2
            pcm = wav_bytes[44:] if len(wav_bytes) > 44 else wav_bytes

        audio_fmt = QAudioFormat()
        audio_fmt.setSampleRate(rate)
        audio_fmt.setChannelCount(channels)
        if sampwidth == 2:
            audio_fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        elif sampwidth == 4:
            audio_fmt.setSampleFormat(QAudioFormat.SampleFormat.Int32)
        else:
            audio_fmt.setSampleFormat(QAudioFormat.SampleFormat.UInt8)

        device = QMediaDevices.defaultAudioOutput()
        if device.isNull() or not QMediaDevices.audioOutputs():
            # Headless environment (e.g. CI testing without sound card)
            if on_playback_start is not None:
                self._fire_playback_start(
                    on_playback_start,
                    raw_dur or dur,
                    raw_wav_bytes if raw_wav_bytes is not None else wav_bytes,
                )
            waited = 0.0
            while waited < dur:
                if self._stop_event.is_set() or (stop_event is not None and stop_event.is_set()):
                    return
                time.sleep(0.03)
                waited += 0.03
            return

        qbyte_arr = QByteArray(pcm)
        self._buf = QBuffer(qbyte_arr)
        self._buf.open(QIODevice.OpenModeFlag.ReadOnly)

        try:
            self._sink = QAudioSink(device, audio_fmt)
            self._sink.setVolume(self._volume)
            self._sink.start(self._buf)
            if on_playback_start is not None:
                self._fire_playback_start(
                    on_playback_start,
                    raw_dur or dur,
                    raw_wav_bytes if raw_wav_bytes is not None else wav_bytes,
                )

            start_t = time.time()
            budget = dur + 0.15

            while time.time() - start_t < budget:
                if self._stop_event.is_set() or (stop_event is not None and stop_event.is_set()):
                    self._sink.stop()
                    return

                if self._paused:
                    time.sleep(0.05)
                    start_t += 0.05
                    continue

                state = self._sink.state()
                if state in (QAudio.State.IdleState, QAudio.State.StoppedState):
                    if (time.time() - start_t) >= max(0.05, dur * 0.85):
                        break

                QCoreApplication.processEvents()
                time.sleep(0.03)

            self._sink.stop()
        except Exception:
            pass
        finally:
            if self._buf is not None:
                try:
                    self._buf.close()
                except Exception:
                    pass
            self._buf = None
            self._sink = None
