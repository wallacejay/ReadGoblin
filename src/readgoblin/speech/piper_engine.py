"""
Piper neural Text-To-Speech engine.

Executes local offline speech synthesis via the Piper executable,
using lightweight, fast neural VITS ONNX models and espeak-ng phonemization.
"""

from __future__ import annotations

import logging
import pathlib
import shutil
import subprocess
import sys
import threading
import uuid
from collections.abc import Iterable
from typing import Any

from readgoblin.app.errors import TtsError
from readgoblin.speech.base import Voice

logger = logging.getLogger(__name__)


def find_project_root() -> pathlib.Path:
    """
    Locate the project root directory containing piper_bin or pyproject.toml.

    Purpose:
        Delegates to readgoblin.app.paths.project_root() for centralized root resolution.

    Usage:
        root = find_project_root()

    Returns:
        Path to project root.
    """
    from readgoblin.app import paths
    return paths.project_root()


PROJECT_ROOT = find_project_root()


def get_piper_bin() -> pathlib.Path:
    """
    Resolve the path to the Piper executable (piper.exe on Windows, piper on Linux/macOS).

    Purpose:
        Checks project directory, current working directory, python environment, and system PATH.

    Usage:
        bin_path = get_piper_bin()

    Returns:
        Path object pointing to the piper executable.
    """
    import shutil

    bin_name = "piper.exe" if sys.platform == "win32" else "piper"

    # 0. PyInstaller frozen locations
    if getattr(sys, "frozen", False):
        exe_dir = pathlib.Path(sys.executable).resolve().parent
        for candidate in (
            exe_dir / "piper_bin" / bin_name,
            exe_dir / "_internal" / "piper_bin" / bin_name,
            exe_dir / bin_name,
        ):
            if candidate.is_file():
                return candidate
        if hasattr(sys, "_MEIPASS"):
            meipass_bin = pathlib.Path(sys._MEIPASS) / "piper_bin" / bin_name
            if meipass_bin.is_file():
                return meipass_bin

    # 1. Project piper_bin directory
    p = PROJECT_ROOT / "piper_bin" / bin_name
    if p.is_file():
        return p

    # 2. Current working directory piper_bin
    cwd_p = pathlib.Path.cwd() / "piper_bin" / bin_name
    if cwd_p.is_file():
        return cwd_p

    # 3. Python environment bin/Scripts directory (e.g. Conda env, venv where piper-tts is installed)
    py_dir = pathlib.Path(sys.executable).parent
    py_bin = py_dir / bin_name
    if py_bin.is_file():
        return py_bin
    scripts_bin = py_dir / "bin" / bin_name
    if scripts_bin.is_file():
        return scripts_bin
    scripts_win = py_dir / "Scripts" / bin_name
    if scripts_win.is_file():
        return scripts_win

    # 4. System PATH fallback (installed via package manager / pip / homebrew)
    which_p = shutil.which("piper")
    if which_p:
        return pathlib.Path(which_p)

    return p


def get_espeak_data() -> pathlib.Path:
    """
    Resolve the path to the espeak-ng-data directory required by Piper and Sherpa.

    Purpose:
        Provides phonemization data for multi-language pronunciation across Windows and Linux.

    Usage:
        data_dir = get_espeak_data()

    Returns:
        Path object pointing to espeak-ng-data.
    """

    # 0. PyInstaller frozen locations
    if getattr(sys, "frozen", False):
        exe_dir = pathlib.Path(sys.executable).resolve().parent
        for candidate in (
            exe_dir / "piper_bin" / "espeak-ng-data",
            exe_dir / "_internal" / "piper_bin" / "espeak-ng-data",
            exe_dir / "espeak-ng-data",
            exe_dir / "_internal" / "espeak-ng-data",
        ):
            if candidate.is_dir():
                return candidate
        if hasattr(sys, "_MEIPASS"):
            for candidate in (
                pathlib.Path(sys._MEIPASS) / "piper_bin" / "espeak-ng-data",
                pathlib.Path(sys._MEIPASS) / "espeak-ng-data",
            ):
                if candidate.is_dir():
                    return candidate

    # 1. Project bundled espeak-ng-data
    p_data = PROJECT_ROOT / "piper_bin" / "espeak-ng-data"
    if p_data.is_dir():
        return p_data

    # 2. Current working directory piper_bin/espeak-ng-data
    cwd_data = pathlib.Path.cwd() / "piper_bin" / "espeak-ng-data"
    if cwd_data.is_dir():
        return cwd_data

    # 3. Sibling to resolved piper binary
    bin_path = get_piper_bin()
    bin_data = bin_path.parent / "espeak-ng-data"
    if bin_data.is_dir():
        return bin_data

    # 4. Standard Linux / Unix system locations
    system_paths = [
        pathlib.Path("/usr/lib/x86_64-linux-gnu/espeak-ng-data"),
        pathlib.Path("/usr/share/espeak-ng-data"),
        pathlib.Path("/usr/lib/espeak-ng-data"),
        pathlib.Path("/usr/local/share/espeak-ng-data"),
    ]
    for sp in system_paths:
        if sp.is_dir():
            return sp

    return p_data


PIPER_BIN = get_piper_bin()
PIPER_ESPEAK_DATA = get_espeak_data()


_CONFIG_LOCK = threading.Lock()


class _CheckedPiperConfigs(dict):
    """Path-to-mtime cache supporting both set-style membership and mtime validation."""

    def __contains__(self, key: Any) -> bool:
        k = str(key)
        if not super().__contains__(k):
            return False
        try:
            p = pathlib.Path(k)
            json_path = p.with_suffix(".onnx.json") if p.suffix == ".onnx" else p.parent / f"{p.name}.json"
            if json_path.is_file():
                return super().__getitem__(k) == json_path.stat().st_mtime
        except Exception:
            pass
        return True

    def discard(self, key: Any) -> None:
        with _CONFIG_LOCK:
            self.pop(str(key), None)

    def add(self, item: Any) -> None:
        with _CONFIG_LOCK:
            if isinstance(item, tuple) and len(item) == 2:
                self[str(item[0])] = item[1]
            else:
                self[str(item)] = 0.0


_CHECKED_PIPER_CONFIGS: _CheckedPiperConfigs = _CheckedPiperConfigs()


def _ensure_piper_config_compatible(model_path: pathlib.Path | str) -> None:
    """
    Ensure the .onnx.json config file for a Piper model is compatible with the Piper binary.

    Purpose:
        Piper CLI binaries (1.2.0) reject multi-character keys in phoneme_id_map
        (raising: '"{key}" is not a single codepoint'). This strips multi-character
        keys automatically so every downloaded model synthesizes reliably.
    """
    p = pathlib.Path(model_path)
    json_path = p.with_suffix(".onnx.json") if p.suffix == ".onnx" else p.parent / f"{p.name}.json"
    if not json_path.is_file():
        return
    try:
        mtime = json_path.stat().st_mtime
    except OSError:
        mtime = 0.0
    key = str(model_path)
    with _CONFIG_LOCK:
        if key in _CHECKED_PIPER_CONFIGS and _CHECKED_PIPER_CONFIGS[key] == mtime:
            return
        _CHECKED_PIPER_CONFIGS[key] = mtime
    try:
        import json

        with open(json_path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        pmap = cfg.get("phoneme_id_map", {})
        multi = [k for k in pmap if len(k) > 1]
        changed = False
        if multi:
            for k in multi:
                pmap.pop(k, None)
            changed = True
        if cfg.get("piper_version") == "1.5.0":
            cfg["piper_version"] = "1.0.0"
            changed = True
        if changed:
            bak_path = json_path.with_name(json_path.name + ".bak")
            if not bak_path.exists():
                try:
                    shutil.copy2(json_path, bak_path)
                except OSError as exc:
                    logger.warning("Failed to create backup config %s: %s", bak_path, exc)
            import os
            tmp_path = json_path.with_name(f"{json_path.name}.{uuid.uuid4().hex[:6]}.tmp")
            try:
                with open(tmp_path, "w", encoding="utf-8") as f:
                    json.dump(cfg, f, indent=2)
                os.replace(tmp_path, json_path)
                try:
                    new_mtime = json_path.stat().st_mtime
                    with _CONFIG_LOCK:
                        _CHECKED_PIPER_CONFIGS[key] = new_mtime
                except OSError:
                    pass
            except OSError as err:
                logger.warning(f"Could not update Piper config at {json_path} (read-only?): {err}")
                if tmp_path.exists():
                    tmp_path.unlink(missing_ok=True)
    except Exception as e:
        logger.debug(f"Error inspecting Piper config {model_path}: {e}")


class _Stopped(Exception):
    """Internal exception raised when speech synthesis is stopped mid-flight."""


def piper_available() -> bool:
    """
    Check if the Piper executable is installed and accessible.

    Purpose:
        Quick capability check for UI and engine selection.

    Usage:
        if piper_available():
            print("Piper ready")

    Returns:
        True if piper.exe exists, False otherwise.
    """
    return get_piper_bin().is_file()


class PiperEngine:
    """
    Text-to-speech engine powered by Piper neural TTS models.

    Purpose:
        Produces high-quality offline neural speech with low latency and memory usage.
        Supports live volume scaling and cross-platform async audio playback via AudioPlayer.

    Usage:
        engine = PiperEngine()
        engine.start("Hello world", voice, speed=1.0)
    """

    engine_name = "piper"

    def __init__(
        self,
        model_path: str | pathlib.Path | None = None,
        process_manager: Any = None,
    ) -> None:
        """
        Initialize the Piper engine instance.

        Purpose:
            Prepares internal speed, volume, and process management handles.

        Usage:
            engine = PiperEngine()

        Args:
            model_path: Optional default .onnx model file path.
            process_manager: Optional PiperProcessManager instance.
        """
        import threading

        from readgoblin.speech.audio_player import AudioPlayer

        self._model_path = str(model_path) if model_path else None
        self._speed = 1.0
        self._volume = 1.0
        self._voice: Voice | None = None
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._proc: subprocess.Popen | None = None
        self._player = AudioPlayer()
        if process_manager is not None:
            self._process_manager = process_manager
        else:
            from readgoblin.speech.piper_service import PiperProcessManager
            mgr = PiperProcessManager()
            mgr.persistent_enabled = False
            self._process_manager = mgr

    def set_volume(self, volume: float) -> None:
        """
        Update the audio playback volume.

        Purpose:
            Applies system-level volume scaling immediately and stores gain for WAV scaling.

        Usage:
            engine.set_volume(0.8)

        Args:
            volume: Float gain from 0.0 to 1.0.
        """
        self._volume = max(0.0, min(1.0, float(volume)))
        self._player.set_volume(self._volume)

    def _scale_volume(self, wav: bytes) -> bytes:
        """
        Scale volume of rendered WAV audio using vectorized NumPy processing.

        Purpose:
            Provides fast, clean sample scaling across all Python versions (including
            Python 3.13+ where audioop is removed).
        """
        from readgoblin.speech.audio import scale_pcm_volume

        return scale_pcm_volume(wav, self._volume)

    def _check(self) -> None:
        """
        Verify that the Piper binary exists before starting synthesis.

        Raises:
            TtsError: If piper.exe is missing.
        """
        if not piper_available():
            raise TtsError("Piper binary not found in piper_bin/. Download piper_windows_amd64.zip first.")

    def list_voices(self) -> list[Voice]:
        """
        Scan and return all Piper ONNX voice models located in the voices directory.

        Returns:
            List of Voice descriptors.
        """
        from readgoblin.speech.voices import scan_piper_dir

        return scan_piper_dir()

    def is_voice_available(self, language: str) -> bool:
        """
        Check if any Piper voice model is available for the given language.

        Args:
            language: ISO language code (e.g. 'en', 'es').

        Returns:
            True if an available voice exists, False otherwise.
        """
        return any(v.language == language and v.available for v in self.list_voices())

    def _length_scale(self, speed: float) -> float:
        """
        Convert playback speed multiplier into Piper's inverted length_scale parameter.

        Purpose:
            Piper uses length_scale where higher values speak slower (duration = normal * length_scale).

        Args:
            speed: Speed multiplier (0.5 to 2.0).

        Returns:
            Inverted float scale factor.
        """
        speed = max(0.5, min(2.0, speed))
        return 1.0 / speed

    def synthesize(self, text: str, voice: Voice, speed: float) -> Iterable[bytes]:
        """
        Synthesize text into WAV audio bytes generator.

        Args:
            text: Input text string.
            voice: Target voice model.
            speed: Playback speed multiplier.

        Yields:
            WAV audio bytes.
        """
        wav = self.synthesize_wav(text, voice, speed)
        yield wav

    def synthesize_wav(
        self,
        text: str,
        voice: Voice,
        speed: float,
        use_cache: bool = True,
    ) -> bytes:
        """
        Invoke Piper synthesis via the shared PiperProcessManager.

        Purpose:
            Delegates execution to the process manager to preserve daemon state
            and enable audio caching across worker restarts.

        Usage:
            wav_bytes = engine.synthesize_wav("Hello", voice, 1.0)

        Args:
            text: Text to synthesize.
            voice: Selected Voice descriptor.
            speed: Playback speed.

        Returns:
            WAV byte content.

        Raises:
            TtsError: If synthesis fails or times out.
            _Stopped: If synthesis was aborted by stop().
        """
        self._check()
        with self._lock:
            self._stop_event.clear()
        model = voice.id if voice.id.endswith(".onnx") else self._model_path
        if not model:
            raise TtsError("No Piper voice model selected.")
        resolved_voice = voice if voice.id.endswith(".onnx") else Voice(
            id=model,
            name=voice.name,
            language=voice.language,
            engine="piper",
        )
        return self._process_manager.synthesize_wav(
            text, resolved_voice, speed, use_cache=use_cache
        )

    def start(self, text: str, voice: Voice, speed: float, on_playback_start=None, lead_in_ms: int | None = None) -> None:
        """
        Synthesize and immediately play audio aloud for the specified text.

        Purpose:
            Generates the WAV audio, calculates duration, notifies the karaoke UI callback,
            and plays the sound asynchronously.

        Usage:
            engine.start("Sentence to read", voice, speed=1.0)

        Args:
            text: Text string to speak.
            voice: Chosen voice.
            speed: Speed multiplier.
            on_playback_start: Optional callback(duration_sec: float) called when audio begins.
            lead_in_ms: Optional lead-in silence in ms.
        """
        self._stop_event.clear()
        self._speed = speed
        self._voice = voice
        try:
            wav = self.synthesize_wav(text, voice, speed)
        except _Stopped:
            return
        duration = self._wav_duration(wav)
        self._play_wav(wav, on_playback_start=on_playback_start, duration=duration, lead_in_ms=lead_in_ms)

    @staticmethod
    def _wav_duration(wav: bytes) -> float:
        """
        Extract the duration in seconds from the header of a 16-bit PCM WAV.

        Args:
            wav: WAV byte buffer.

        Returns:
            Duration in seconds as a float.
        """
        import struct

        try:
            rate, = struct.unpack("<I", wav[24:28])
            data_len = len(wav) - 44
            return max(0.2, data_len / 2 / rate)
        except Exception:
            return 5.0

    def play_wav(
        self,
        wav: bytes,
        on_playback_start=None,
        duration: float = 0.0,
        lead_in_ms: int | None = None,
    ) -> None:
        """
        Play pre-synthesized WAV audio bytes with stop monitoring.

        Args:
            wav: WAV data bytes.
            on_playback_start: Callback fired when audio starts.
            duration: Pre-calculated duration in seconds.
            lead_in_ms: Optional lead-in silence in ms.
        """
        self._stop_event.clear()
        self._play_wav(wav, on_playback_start=on_playback_start, duration=duration, lead_in_ms=lead_in_ms)

    def _play_wav(
        self,
        wav: bytes,
        on_playback_start=None,
        duration: float = 0.0,
        lead_in_ms: int | None = None,
    ) -> None:
        """
        Play WAV bytes using cross-platform AudioPlayer with asynchronous monitoring.

        Purpose:
            Provides responsive playback that checks for interruption requests.

        Args:
            wav: WAV data bytes.
            on_playback_start: Callback fired when audio starts.
            duration: Pre-calculated duration in seconds.
            lead_in_ms: Optional lead-in silence in ms.
        """
        from readgoblin.speech.audio import is_process_volume_supported

        if not is_process_volume_supported():
            wav = self._scale_volume(wav)
        dur = duration if duration > 0.1 else self._wav_duration(wav)
        self._player.set_volume(self._volume)
        self._player.play_wav(
            wav,
            volume=1.0,
            stop_event=self._stop_event,
            on_playback_start=on_playback_start,
            duration=dur,
            lead_in_ms=lead_in_ms,
        )

    def pause(self) -> None:
        """Pause audio playback (no-op on Windows; orchestrated at worker level)."""
        self._player.pause()

    def resume(self) -> None:
        """Resume audio playback (no-op on Windows; orchestrated at worker level)."""
        self._player.resume()

    def stop(self) -> None:
        """
        Immediately cancel any ongoing synthesis subprocess and purge playing audio.

        Purpose:
            Thread-safe cancellation called when the user hits pause, stop, or seeks.

        Usage:
            engine.stop()
        """
        self._player.stop()
        with self._lock:
            self._stop_event.set()
            if self._proc is not None:
                try:
                    self._proc.kill()
                except Exception:
                    pass
        if hasattr(self, "_process_manager") and self._process_manager is not None:
            self._process_manager.cancel_current()

    def set_speed(self, speed: float) -> None:
        """
        Set playback speed multiplier.

        Args:
            speed: Float rate (0.5 to 2.0).
        """
        self._speed = max(0.5, min(2.0, speed))

    def set_voice(self, voice: Voice) -> None:
        """
        Assign active voice.

        Args:
            voice: Voice instance.
        """
        self._voice = voice
