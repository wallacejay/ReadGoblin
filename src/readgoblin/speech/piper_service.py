"""
Piper TTS background process manager and synthesis service.

Coordinates process lifecycle, request streaming, stdout synchronization,
timeout recovery, and thread-safe cancellation across ephemeral SpeakWorker threads.
"""

from __future__ import annotations

import contextlib
import json
import logging
import pathlib
import queue
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from typing import TYPE_CHECKING, Any

import readgoblin.speech.piper_engine as pe
from readgoblin.app.errors import TtsError
from readgoblin.speech.audio import normalize_speech_audio
from readgoblin.speech.audio_cache import AudioCache

if TYPE_CHECKING:
    from readgoblin.speech.base import Voice

logger = logging.getLogger(__name__)


def speed_to_length_scale(speed: float) -> float:
    """
    Convert playback speed multiplier into Piper's inverted length_scale parameter.

    Piper length_scale: higher values speak slower (duration = normal * length_scale).
    Bounded between 0.5 and 2.0.
    """
    s = max(0.5, min(2.0, float(speed)))
    return round(1.0 / s, 4)


class PiperProcessManager:
    """
    Manages process execution, persistent streaming, concurrency locks,
    and resilience for Piper TTS.

    Purpose:
        Decouples the Piper binary execution and lifecycle from ephemeral
        SpeakWorker threads, preserving hot neural model weights in RAM and
        reducing chunk-to-chunk latency from ~1.7s to ~150ms.
    """

    def __init__(
        self,
        piper_bin: pathlib.Path | None = None,
        espeak_data: pathlib.Path | None = None,
        timeout_seconds: float = 5.0,
        max_cache_bytes: int = AudioCache.DEFAULT_MAX_BYTES,
    ) -> None:
        self._lock = threading.Lock()
        self._synthesis_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._proc: subprocess.Popen | None = None
        self._cli_proc: subprocess.Popen | None = None
        self._stdout_reader_thread: threading.Thread | None = None
        self._stdout_queue: queue.Queue[str | None] = queue.Queue()
        self._current_model_path: str | None = None
        self._current_length_scale: float | None = None
        self._piper_bin = piper_bin
        self._espeak_data = espeak_data
        self._persistent_enabled = True
        self._generation_token = 0
        self._cancelled_token = 0
        self._consecutive_failures = 0
        self._max_consecutive_failures = 3
        self._timeout_seconds = float(timeout_seconds)
        self._cache = AudioCache(max_bytes=max_cache_bytes)
        self._disabled_timestamp: float | None = None
        self._is_cold_start = True
        self._cancel_epoch: int = 0
        # Serialized by _synthesis_lock; boolean is thread-safe
        self._in_flight: bool = False
        self._cleanup_orphan_temp_files()

    @staticmethod
    def _get_tts_temp_dir() -> pathlib.Path:
        from readgoblin.app.paths import private_temp_dir

        return private_temp_dir("tts")

    @classmethod
    def _cleanup_orphan_temp_files(cls, max_age_seconds: float = 300.0) -> None:
        """Sweep and remove orphaned TTS temporary WAV files from previous sessions."""
        try:
            d = cls._get_tts_temp_dir()
            now = time.time()
            for p in d.glob("rg_piper_*.wav"):
                with contextlib.suppress(OSError):
                    if now - p.stat().st_mtime > max_age_seconds:
                        p.unlink(missing_ok=True)
        except OSError:
            pass

    @property
    def cache(self) -> AudioCache:
        """Underlying in-memory LRU audio synthesis cache."""
        return self._cache

    def clear_cache(self) -> None:
        """Purge all audio items in the synthesis cache."""
        self._cache.clear()

    def get_cache_stats(self) -> dict[str, Any]:
        """Return diagnostic hit/miss and byte metrics from the audio cache."""
        return self._cache.stats()

    @property
    def persistent_enabled(self) -> bool:
        return self._persistent_enabled

    @persistent_enabled.setter
    def persistent_enabled(self, val: bool) -> None:
        with self._lock:
            self._persistent_enabled = bool(val)

    def _get_bin(self) -> pathlib.Path:
        return self._piper_bin if self._piper_bin is not None else pe.get_piper_bin()

    def _get_espeak_data(self) -> pathlib.Path:
        return self._espeak_data if self._espeak_data is not None else pe.get_espeak_data()

    def _check(self) -> None:
        if not pe.piper_available():
            raise TtsError("Piper binary is not available on this system.")

    def _build_cmd(
        self,
        model: str,
        persistent: bool = False,
        out_path: str | None = None,
        speed: float = 1.0,
        **kwargs: Any,
    ) -> list[str]:
        bin_path = self._get_bin()
        cmd: list[str] = [sys.executable, str(bin_path)] if str(bin_path).endswith(".py") else [str(bin_path)]
        cmd.extend(["-m", str(model)])
        if persistent:
            cmd.append("--json-input")
        elif out_path:
            cmd.extend(["-f", out_path])
        cmd.extend([
            "--noise_w", "0.6",
            "--length_scale", str(speed_to_length_scale(speed)),
            "--espeak_data", str(self._get_espeak_data()),
            "-q",
        ])
        return cmd

    def _ensure_process(self, model: str, speed: float = 1.0) -> subprocess.Popen:
        """
        Ensure the persistent piper subprocess is running with the requested model and speed.

        Caller must hold self._lock.
        """
        target_scale = speed_to_length_scale(speed)
        if (
            self._proc is not None
            and self._proc.poll() is None
            and self._current_model_path == model
            and self._current_length_scale == target_scale
        ):
            return self._proc

        self._reap_process_async(self._kill_process_locked())

        pe._ensure_piper_config_compatible(model)
        try:
            cmd = self._build_cmd(model, persistent=True, speed=speed)
        except TypeError:
            cmd = self._build_cmd(model, persistent=True)
        popen_kwargs: dict[str, Any] = {}
        if sys.platform == "win32":
            popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = getattr(subprocess, "SW_HIDE", 0)
            popen_kwargs["startupinfo"] = startupinfo

        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            **popen_kwargs,
        )

        q: queue.Queue[str | None] = queue.Queue()

        def _reader_loop(out_stream: Any, queue_ref: queue.Queue[str | None]) -> None:
            try:
                for line in iter(out_stream.readline, ""):
                    queue_ref.put(line)
            except OSError:
                pass
            finally:
                queue_ref.put(None)

        t = threading.Thread(
            target=_reader_loop,
            args=(proc.stdout, q),
            daemon=True,
            name="PiperStdoutReader",
        )
        t.start()

        self._proc = proc
        self._stdout_reader_thread = t
        self._stdout_queue = q
        self._current_model_path = model
        self._current_length_scale = target_scale
        self._is_cold_start = True

        if sys.platform == "win32" and hasattr(proc, "_handle"):
            from readgoblin.speech.win32_job import assign_process_to_job
            assign_process_to_job(proc._handle)

        return proc

    @staticmethod
    def _reap_process_async(proc: subprocess.Popen | None) -> None:
        """Asynchronously wait for a killed subprocess in a daemon thread to prevent zombies."""
        if proc is not None:
            threading.Thread(target=proc.wait, daemon=True).start()

    def _kill_process_locked(self) -> subprocess.Popen | None:
        """Terminate and clean up active persistent process while holding self._lock.

        Returns the terminated Popen instance for reaping outside the lock.
        """
        self._in_flight = False
        proc = self._proc
        self._proc = None
        self._current_model_path = None
        self._current_length_scale = None
        if proc is not None:
            if proc.stdin is not None:
                with contextlib.suppress(Exception):
                    proc.stdin.close()
            with contextlib.suppress(Exception):
                proc.kill()
        return proc

    def cancel_current(self, token: int | None = None) -> None:
        """
        Signal cancellation of in-flight synthesis without permanently destroying persistent daemon.
        """
        proc_to_reap = None
        with self._lock:
            if token is not None and token != self._generation_token:
                return
            self._cancelled_token = max(self._cancelled_token, self._generation_token)
            self._cancel_epoch += 1
            self._stop_event.set()
            if self._cli_proc is not None:
                with contextlib.suppress(Exception):
                    self._cli_proc.kill()
            if self._proc is not None:
                # Kill if persistent is disabled OR if a synthesis was actively in-flight on stdin,
                # preventing dead backlog accumulation and subsequent 5.0s timeouts.
                if not self._persistent_enabled or self._in_flight:
                    proc_to_reap = self._kill_process_locked()
        self._reap_process_async(proc_to_reap)

    def shutdown(self) -> None:
        """
        Terminate all subprocesses and reset manager state cleanly.
        """
        proc_to_wait = None
        with self._lock:
            self._stop_event.set()
            self._cancelled_token = max(self._cancelled_token, self._generation_token)
            self._cancel_epoch += 1
            if self._cli_proc is not None:
                with contextlib.suppress(Exception):
                    self._cli_proc.kill()
                self._cli_proc = None
            proc_to_wait = self._kill_process_locked()
            self._cleanup_orphan_temp_files()
        if proc_to_wait is not None:
            with contextlib.suppress(Exception):
                proc_to_wait.wait(timeout=0.5)

    def reset(self) -> None:
        """
        Reset cancellation, state handles, and healing timers.
        Cancels any active in-flight synthesis first so _synthesis_lock unblocks immediately.
        """
        self.cancel_current()
        proc_to_wait = None
        with self._synthesis_lock:
            with self._lock:
                self._stop_event.clear()
                self._cancelled_token = self._generation_token
                if self._cli_proc is not None:
                    with contextlib.suppress(Exception):
                        self._cli_proc.kill()
                    self._cli_proc = None
                proc_to_wait = self._kill_process_locked()
                self._persistent_enabled = True
                self._consecutive_failures = 0
                self._disabled_timestamp = None
                self._is_cold_start = True
                self._cleanup_orphan_temp_files()
            if proc_to_wait is not None:
                with contextlib.suppress(Exception):
                    proc_to_wait.wait(timeout=0.5)

    def synthesize_wav(
        self,
        text: str,
        voice: Voice,
        speed: float = 1.0,
        use_cache: bool = True,
    ) -> bytes:
        """
        Synthesize text into WAV audio bytes.

        Uses in-memory bounded LRU cache (50MB / ~190 phrases) to eliminate latency
        on backward navigation (PREV) or repeated phrases.
        Uses persistent streaming protocol (--json-input) with automatic fallback
        to single-sentence CLI execution upon error or timeout.
        """
        self._check()
        model = voice.id if voice.id.endswith(".onnx") else None
        cache_key = None
        if use_cache and model:
            spk_id = getattr(voice, "speaker_id", None)
            cache_key = self._cache.make_key(text, model, speed=speed, speaker_id=spk_id)
            cached_wav = self._cache.get(cache_key)
            if cached_wav is not None:
                return cached_wav

        # Circuit breaker auto-heal: retry persistent mode after 60s cooldown or voice switch
        voice_changed = bool(
            model
            and self._current_model_path
            and model != self._current_model_path
        )
        if (
            not self._persistent_enabled
            and (
                voice_changed
                or (
                    self._disabled_timestamp is not None
                    and (time.time() - self._disabled_timestamp > 60.0)
                )
            )
        ):
            logger.info("Piper circuit breaker reset; re-enabling persistent mode")
            self._persistent_enabled = True
            self._consecutive_failures = 0
            self._disabled_timestamp = None

        with self._lock:
            req_epoch = self._cancel_epoch

        if self._persistent_enabled:
            try:
                wav = self._synthesize_streaming(text, voice, speed, req_epoch=req_epoch)
                self._consecutive_failures = 0
                self._is_cold_start = False
                if use_cache and cache_key is not None and wav:
                    self._cache.put(cache_key, wav)
                return wav
            except pe._Stopped:
                raise
            except (TtsError, OSError, RuntimeError) as e:
                with self._lock:
                    if self._stop_event.is_set():
                        raise pe._Stopped() from e
                logger.warning(f"Persistent Piper synthesis error: {e}, falling back to CLI")
                self._consecutive_failures += 1
                if self._consecutive_failures >= self._max_consecutive_failures:
                    logger.error("Multiple persistent Piper failures; disabling persistent mode for 60s cooldown")
                    self._persistent_enabled = False
                    self._disabled_timestamp = time.time()

        try:
            wav = self._synthesize_cli(text, voice, speed, req_epoch=req_epoch)
        except TypeError:
            wav = self._synthesize_cli(text, voice, speed)
        if use_cache and cache_key is not None and wav:
            self._cache.put(cache_key, wav)
        return wav

    def _synthesize_streaming(self, text: str, voice: Voice, speed: float, req_epoch: int | None = None) -> bytes:
        """
        Execute streaming synthesis via persistent Piper subprocess pipe.
        """
        model = voice.id if voice.id.endswith(".onnx") else None
        if not model:
            raise TtsError("No Piper voice model selected.")

        with self._synthesis_lock:
            out_dir = self._get_tts_temp_dir()
            with self._lock:
                # Abort immediately if request was cancelled before acquiring synthesis lock
                if req_epoch is not None and self._cancel_epoch != req_epoch:
                    raise pe._Stopped()
                self._generation_token += 1
                cur_token = self._generation_token
                if cur_token > self._cancelled_token:
                    self._stop_event.clear()
                try:
                    proc = self._ensure_process(model, speed=speed)
                except TypeError:
                    proc = self._ensure_process(model)
                q = self._stdout_queue
                out_file = out_dir / f"rg_piper_{cur_token}_{uuid.uuid4().hex[:6]}.wav"

            payload = json.dumps({
                "text": text,
                "output_file": str(out_file),
                "length_scale": speed_to_length_scale(speed),
                "noise_w": 0.6,
            }) + "\n"

            # Dynamic timeout: 15s for cold start / model init, scaled for word count otherwise
            word_count = len(text.split())
            effective_timeout = (
                max(15.0, self._timeout_seconds)
                if self._is_cold_start
                else max(self._timeout_seconds, 3.0 + word_count * 0.1)
            )

            try:
                with self._lock:
                    if cur_token <= self._cancelled_token or self._stop_event.is_set():
                        raise pe._Stopped()
                    if self._proc is not proc or proc.poll() is not None:
                        raise pe._Stopped()
                    # Safely drain lingering queue items, unlinking orphaned .wav files and preserving sentinel
                    while not q.empty():
                        try:
                            item = q.get_nowait()
                        except queue.Empty:
                            break
                        if item is None:
                            q.put(None)
                            break
                        line_clean = item.strip()
                        if line_clean:
                            with contextlib.suppress(OSError):
                                pathlib.Path(line_clean).unlink(missing_ok=True)
                    try:
                        self._in_flight = True
                        proc.stdin.write(payload)
                        proc.stdin.flush()
                    except (BrokenPipeError, OSError) as err:
                        self._in_flight = False
                        if self._proc is proc:
                            self._reap_process_async(self._kill_process_locked())
                        if cur_token <= self._cancelled_token or self._stop_event.is_set():
                            raise pe._Stopped() from err
                        raise TtsError(f"Piper persistent stdin broken: {err}") from err

                # Wait for completion ack on stdout queue with responsive stop polling and drain handling
                expected_resolved = out_file.resolve()
                deadline = time.time() + effective_timeout
                while True:
                    if cur_token <= self._cancelled_token or self._stop_event.is_set():
                        raise pe._Stopped()
                    with self._lock:
                        if self._proc is not proc:
                            raise pe._Stopped()
                    remaining = deadline - time.time()
                    if remaining <= 0:
                        with self._lock:
                            killed = self._kill_process_locked() if self._proc is proc else None
                        self._reap_process_async(killed)
                        raise TtsError(f"Piper synthesis timed out after {effective_timeout:.1f}s") from None

                    chunk_timeout = min(0.05, remaining)
                    try:
                        line = q.get(timeout=chunk_timeout)
                    except queue.Empty:
                        continue

                    if line is None:
                        with self._lock:
                            is_current = (self._proc is proc)
                            was_cancelled = (cur_token <= self._cancelled_token or self._stop_event.is_set())
                            killed = self._kill_process_locked() if is_current else None
                        self._reap_process_async(killed)
                        if was_cancelled or not is_current:
                            raise pe._Stopped()
                        raise TtsError("Piper process stdout closed unexpectedly")

                    line_clean = line.strip()
                    if not line_clean:
                        continue

                    ack_path = pathlib.Path(line_clean)
                    try:
                        is_match = (ack_path.resolve() == expected_resolved)
                    except (OSError, RuntimeError):
                        is_match = (str(ack_path).lower() == str(out_file).lower())

                    if is_match:
                        with self._lock:
                            self._in_flight = False
                        break

                    # Discard stale ack from previously cancelled request
                    logger.debug(f"Discarding obsolete Piper ack: {ack_path}")
                    with contextlib.suppress(OSError):
                        ack_path.unlink(missing_ok=True)

                if not out_file.exists() or out_file.stat().st_size == 0:
                    raise TtsError("Piper produced missing or empty output audio file")

                raw_wav = out_file.read_bytes()
                if len(raw_wav) < 44 or not raw_wav.startswith(b"RIFF"):
                    raise TtsError("Piper produced invalid WAV output")

                return normalize_speech_audio(raw_wav)
            finally:
                with self._lock:
                    self._in_flight = False
                with contextlib.suppress(OSError):
                    out_file.unlink(missing_ok=True)

    def _synthesize_cli(self, text: str, voice: Voice, speed: float, req_epoch: int | None = None) -> bytes:
        """
        Execute individual piper subprocess call per phrase (fallback baseline).
        """
        with self._synthesis_lock:
            with self._lock:
                if req_epoch is not None and self._cancel_epoch != req_epoch:
                    raise pe._Stopped()
                self._generation_token += 1
                cur_token = self._generation_token
                if cur_token > self._cancelled_token:
                    self._stop_event.clear()

            model = voice.id if voice.id.endswith(".onnx") else None
            if not model:
                raise TtsError("No Piper voice model selected.")
            pe._ensure_piper_config_compatible(model)

            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                out = tmp.name

            try:
                try:
                    cmd = self._build_cmd(model, persistent=False, out_path=out, speed=speed)
                except TypeError:
                    cmd = self._build_cmd(model, persistent=False, out_path=out)
                    cmd.extend(["--length_scale", str(speed_to_length_scale(speed))])

                popen_kwargs: dict[str, Any] = {}
                if sys.platform == "win32":
                    popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                    startupinfo = subprocess.STARTUPINFO()
                    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                    startupinfo.wShowWindow = getattr(subprocess, "SW_HIDE", 0)
                    popen_kwargs["startupinfo"] = startupinfo

                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    **popen_kwargs,
                )

                with self._lock:
                    if cur_token <= self._cancelled_token or self._stop_event.is_set():
                        with contextlib.suppress(Exception):
                            proc.kill()
                        raise pe._Stopped()
                    self._cli_proc = proc

                try:
                    _, stderr = proc.communicate(text.encode("utf-8"), timeout=60)
                    returncode = proc.returncode
                except subprocess.TimeoutExpired as e:
                    with self._lock:
                        if self._cli_proc is proc:
                            with contextlib.suppress(Exception):
                                proc.kill()
                    raise TtsError(f"Piper timed out: {e}") from e
                finally:
                    with self._lock:
                        if self._cli_proc is proc:
                            self._cli_proc = None

                if cur_token <= self._cancelled_token or self._stop_event.is_set():
                    raise pe._Stopped()

                err_detail = stderr.decode("utf-8", "ignore")[-300:].strip() if stderr else ""
                if returncode != 0:
                    with self._lock:
                        if cur_token <= self._cancelled_token or self._stop_event.is_set():
                            raise pe._Stopped()
                    msg = f"Piper failed (code {returncode})"
                    if err_detail:
                        msg += f": {err_detail}"
                    raise TtsError(msg)

                out_path = pathlib.Path(out)
                if not out_path.exists() or out_path.stat().st_size == 0:
                    with self._lock:
                        if cur_token <= self._cancelled_token or self._stop_event.is_set():
                            raise pe._Stopped()
                    msg = "Piper failed: output audio is missing or empty"
                    if err_detail:
                        msg += f": {err_detail}"
                    raise TtsError(msg)

                raw_wav = out_path.read_bytes()
                if len(raw_wav) < 44 or not raw_wav.startswith(b"RIFF"):
                    with self._lock:
                        if cur_token <= self._cancelled_token or self._stop_event.is_set():
                            raise pe._Stopped()
                    msg = "Piper failed: generated output is not a valid WAV file"
                    if err_detail:
                        msg += f": {err_detail}"
                    raise TtsError(msg)

                return normalize_speech_audio(raw_wav)
            finally:
                with contextlib.suppress(OSError):
                    pathlib.Path(out).unlink(missing_ok=True)


_GLOBAL_PIPER_MANAGER: PiperProcessManager | None = None
_GLOBAL_MANAGER_LOCK = threading.Lock()


def get_piper_process_manager() -> PiperProcessManager:
    """Get or instantiate the global PiperProcessManager singleton."""
    global _GLOBAL_PIPER_MANAGER
    with _GLOBAL_MANAGER_LOCK:
        if _GLOBAL_PIPER_MANAGER is None:
            _GLOBAL_PIPER_MANAGER = PiperProcessManager()
        return _GLOBAL_PIPER_MANAGER


def set_piper_process_manager(manager: PiperProcessManager | None) -> None:
    """Set or reset the global PiperProcessManager (useful for unit testing)."""
    global _GLOBAL_PIPER_MANAGER
    with _GLOBAL_MANAGER_LOCK:
        _GLOBAL_PIPER_MANAGER = manager
