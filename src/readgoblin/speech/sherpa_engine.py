"""
Sherpa-ONNX neural speech synthesis engine.

Integrates sherpa-onnx for offline neural VITS TTS models with direct
QtMultimedia / QAudioSink audio streaming.
"""

from __future__ import annotations

import pathlib
from collections.abc import Iterable

from readgoblin.app.errors import TtsError
from readgoblin.speech.audio_player import AudioPlayer
from readgoblin.speech.base import Voice
from readgoblin.speech.voices import get_voices_dir, has_sherpa_metadata, scan_onnx_dir


def _require_audio(samples, text: str, voice: Voice) -> None:
    """Raise TtsError when the model returns no audio for speakable text (BUG-067: sherpa-onnx 2.x)."""
    if len(samples) == 0 and any(ch.isalnum() for ch in text):
        name = getattr(voice, "name", "") or getattr(voice, "id", "")
        raise TtsError(
            f'The voice "{name}" produced no audio. It may not work with the installed speech engine; '
            "choose another voice."
        )

VOICES_DIR = get_voices_dir()  # Deprecated alias for test compatibility


def sanitize_tokens_file(tokens_path: pathlib.Path) -> pathlib.Path:
    """
    Ensure the tokens file uses UNIX LF (\\n) line endings.

    sherpa-onnx's C++ ReadTokens function fails with 'Duplicated token'
    and terminates the process with exit(-1) on Linux if tokens.txt contains
    Windows CRLF (\\r\\n) line endings.
    """
    try:
        with open(tokens_path, "rb") as f:
            raw = f.read()
        if b"\r" not in raw:
            return tokens_path
        clean = raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        try:
            with open(tokens_path, "wb") as f:
                f.write(clean)
            return tokens_path
        except (OSError, PermissionError):
            cache_dir = _tokens_cache_dir()
            cache_path = cache_dir / tokens_path.name
            with open(cache_path, "wb") as f:
                f.write(clean)
            return cache_path
    except Exception:
        return tokens_path


def generate_tokens_from_json(json_path: pathlib.Path, target_stem: str, target_dir: pathlib.Path) -> pathlib.Path | None:
    """
    Generate a sherpa-onnx compatible tokens.txt file from the phoneme_id_map
    in the companion .onnx.json file, formatted with LF line endings.
    """
    try:
        import json

        with open(json_path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        pmap = cfg.get("phoneme_id_map")
        if not pmap or not isinstance(pmap, dict):
            return None

        lines = []
        for token, ids in pmap.items():
            tid = ids[0] if isinstance(ids, list) and ids else ids
            if token == " ":
                lines.append(f"  {tid}")
            else:
                lines.append(f"{token} {tid}")
        content = "\n".join(lines) + "\n"

        target_path = target_dir / f"{target_stem}.tokens.txt"
        try:
            with open(target_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(content)
            return target_path
        except (OSError, PermissionError):
            cache_dir = _tokens_cache_dir()
            cache_path = cache_dir / f"{target_stem}.tokens.txt"
            with open(cache_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(content)
            return cache_path
    except Exception:
        return None


def _tokens_cache_dir() -> pathlib.Path:
    """Return the temp directory where generated tokens files are written."""
    from readgoblin.app.paths import private_temp_dir

    return private_temp_dir("tokens")


def get_or_create_model_tokens(model_path: str | pathlib.Path) -> pathlib.Path | None:
    """
    Resolve or dynamically generate the appropriate tokens file for a Sherpa model.
    Guarantees UNIX LF line endings to prevent C++ crash on Linux.
    """
    p = pathlib.Path(model_path).resolve()

    # 1. Existing .tokens.txt files next to model
    candidates = [
        p.with_suffix(".tokens.txt"),
        p.parent / f"{p.stem}.tokens.txt",
    ]
    for c in candidates:
        if c.is_file():
            return sanitize_tokens_file(c)

    # 2. Companion JSON file phoneme_id_map
    json_candidates = [
        p.with_suffix(".onnx.json"),
        p.parent / f"{p.stem}.onnx.json",
        p.parent / f"{p.name}.json",
    ]
    for jc in json_candidates:
        if jc.is_file():
            # Write generated tokens to a temp cache, never into the voices
            # folder: a sibling .tokens.txt must not alter voice classification.
            res = generate_tokens_from_json(jc, target_stem=p.stem, target_dir=_tokens_cache_dir())
            if res and res.is_file():
                return res

    # 3. Fallback generic tokens.txt in model dir or VOICES_DIR
    fallback_candidates = [
        p.parent / "tokens.txt",
        get_voices_dir() / "tokens.txt",
    ]
    for fc in fallback_candidates:
        if fc.is_file():
            return sanitize_tokens_file(fc)

    return None


class SherpaEngine:
    """
    Text-to-speech engine using Sherpa-ONNX models.

    Purpose:
        Supports Sherpa-ONNX VITS neural voices with in-memory inference
        and low-latency audio generation.

    Usage:
        engine = SherpaEngine()
        engine.load("voices/model.onnx")
        engine.start("Hello", voice, 1.0)
    """

    engine_name = "sherpa"

    def __init__(self, model_path: str | None = None) -> None:
        """
        Initialize the Sherpa engine, optionally loading a model immediately.

        Args:
            model_path: Optional path to .onnx model.
        """
        import threading

        self._model_path = model_path
        self._speed = 1.0
        self._volume = 1.0
        self._stop_event = threading.Event()
        self._voice: Voice | None = None
        self._tts = None
        self._player = AudioPlayer()
        if model_path:
            self.load(model_path)

    def load(self, model_path: str | pathlib.Path) -> bool:
        """
        Load a Sherpa-ONNX model configuration into memory.

        Args:
            model_path: Path to the .onnx model file.

        Returns:
            True on successful load.

        Raises:
            TtsError: If the model cannot be initialized.
        """
        target_path = str(model_path)
        if self._tts is not None and str(self._model_path) == target_path:
            return True

        if not pathlib.Path(model_path).is_file():
            raise TtsError(f"Sherpa model file not found: {model_path}")

        # sherpa-onnx calls exit(-1) natively (uncatchable from Python) when the
        # VITS metadata is missing, so reject such models before touching it.
        if not has_sherpa_metadata(model_path):
            raise TtsError(
                f"Model {model_path} has no sherpa-onnx VITS metadata (sample_rate); "
                "it looks like a Piper model — using fallback engine."
            )

        try:
            import importlib.util
            import os
            import sys

            if sys.platform == "win32" and hasattr(os, "add_dll_directory"):
                if hasattr(sys, "_MEIPASS"):
                    _capi = (pathlib.Path(sys._MEIPASS) / "onnxruntime" / "capi").resolve()
                    if _capi.is_dir():
                        try:
                            os.add_dll_directory(str(_capi))
                        except Exception:
                            pass
                if getattr(sys, "frozen", False):
                    _capi = (pathlib.Path(sys.executable).resolve().parent / "_internal" / "onnxruntime" / "capi").resolve()
                    if _capi.is_dir():
                        try:
                            os.add_dll_directory(str(_capi))
                        except Exception:
                            pass
                spec = importlib.util.find_spec("onnxruntime")
                if spec and spec.origin:
                    capi_dir = pathlib.Path(spec.origin).parent / "capi"
                    if capi_dir.is_dir():
                        try:
                            os.add_dll_directory(str(capi_dir))
                        except Exception:
                            pass

            import sherpa_onnx  # type: ignore

            tokens_path = get_or_create_model_tokens(model_path)
            tokens_str = str(tokens_path) if tokens_path and tokens_path.is_file() else ""

            from readgoblin.speech.piper_engine import get_espeak_data

            espeak_data = get_espeak_data()
            data_dir_str = str(espeak_data) if espeak_data.is_dir() else ""

            vits = sherpa_onnx.OfflineTtsVitsModelConfig(
                model=str(model_path),
                tokens=tokens_str,
                data_dir=data_dir_str,
            )
            model = sherpa_onnx.OfflineTtsModelConfig(vits=vits, num_threads=2, debug=False)
            config = sherpa_onnx.OfflineTtsConfig(model=model)
            self._tts = sherpa_onnx.OfflineTts(config)
            self._model_path = str(model_path)
            return True
        except Exception as e:
            self._tts = None
            raise TtsError(
                f"Could not load sherpa voice {model_path}: {e}. "
                "Piper ONNX voices need espeak-ng data — using fallback engine."
            ) from e

    def list_voices(self) -> list[Voice]:
        """
        Scan and return all Sherpa ONNX models found in the voices directory.

        Returns:
            List of Voice descriptors.
        """
        return scan_onnx_dir()

    def is_voice_available(self, language: str) -> bool:
        """
        Check if any Sherpa voice is available for the given language.

        Args:
            language: Target ISO language code.

        Returns:
            True if available, False otherwise.
        """
        return any(v.language == language and v.available for v in self.list_voices())

    def _ensure_loaded(self, voice: Voice) -> None:
        """Ensure the requested voice model is active in memory."""
        if self._tts is None or self._model_path != voice.id:
            self.load(voice.id)

    def synthesize(self, text: str, voice: Voice, speed: float) -> Iterable[bytes]:
        """
        Generate raw float32 audio samples from input text.

        Args:
            text: Text to synthesize.
            voice: Voice model.
            speed: Speed multiplier.

        Yields:
            Raw audio byte buffer.
        """
        self._ensure_loaded(voice)
        assert self._tts is not None
        audio = self._tts.generate(text, speed=speed)
        import numpy as np  # type: ignore

        from readgoblin.speech.audio import normalize_speech_samples

        samples = np.asarray(audio.samples, dtype=np.float32)
        _require_audio(samples, text, voice)
        norm_samples = normalize_speech_samples(samples)
        yield norm_samples.tobytes()

    def synthesize_wav(self, text: str, voice: Voice, speed: float) -> bytes:
        """
        Synthesize text into raw 16-bit PCM WAV bytes for audio export.

        Args:
            text: Text to speak.
            voice: Selected voice.
            speed: Speed multiplier.

        Returns:
            Bytes representing a valid WAV file.
        """
        import io
        import wave

        import numpy as np  # type: ignore

        from readgoblin.speech.audio import normalize_speech_samples

        self._ensure_loaded(voice)
        assert self._tts is not None
        audio = self._tts.generate(text, speed=speed)
        samples = np.asarray(audio.samples, dtype=np.float32)
        _require_audio(samples, text, voice)
        norm_samples = normalize_speech_samples(samples)
        int16_samples = np.clip(norm_samples * 32767.0, -32768.0, 32767.0).astype(np.int16)
        out_io = io.BytesIO()
        with wave.open(out_io, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(audio.sample_rate or 22050)
            w.writeframes(int16_samples.tobytes())
        return out_io.getvalue()

    def _scale_volume(self, wav: bytes) -> bytes:
        """
        Scale volume of rendered WAV audio using centralized vectorized NumPy processing.
        """
        from readgoblin.speech.audio import scale_pcm_volume

        return scale_pcm_volume(wav, self._volume)

    @staticmethod
    def _wav_duration(wav: bytes) -> float:
        """Extract duration in seconds from 16-bit PCM WAV."""
        import struct

        try:
            rate, = struct.unpack("<I", wav[24:28])
            data_len = len(wav) - 44
            return max(0.2, data_len / 2 / rate)
        except Exception:
            return 3.0

    def start(self, text: str, voice: Voice, speed: float, on_playback_start=None, lead_in_ms: int | None = None) -> None:
        """
        Synthesize text and play audio asynchronously.

        Args:
            text: Text to speak.
            voice: Selected voice.
            speed: Speed multiplier.
            on_playback_start: Optional callback(duration_sec).
            lead_in_ms: Optional lead-in silence in ms.
        """
        self._stop_event.clear()
        self._speed = speed
        self._voice = voice
        wav = self.synthesize_wav(text, voice, speed)
        if self._stop_event.is_set():
            return
        duration = self._wav_duration(wav)
        self._play_wav(wav, on_playback_start=on_playback_start, duration=duration, lead_in_ms=lead_in_ms)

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
        """Play WAV audio with stop monitoring via cross-platform AudioPlayer."""
        from readgoblin.speech.audio import is_process_volume_supported

        if not is_process_volume_supported():
            wav = self._scale_volume(wav)
        self._player.set_volume(self._volume)
        self._player.play_wav(
            wav,
            volume=1.0,
            duration=duration,
            stop_event=self._stop_event,
            on_playback_start=on_playback_start,
            lead_in_ms=lead_in_ms,
        )

    def pause(self) -> None:
        """Pause audio playback (no-op on Windows; orchestrated at worker level)."""
        self._player.pause()

    def resume(self) -> None:
        """Resume audio playback (no-op on Windows; orchestrated at worker level)."""
        self._player.resume()

    def stop(self) -> None:
        """Stop audio playback immediately."""
        self._stop_event.set()
        self._player.stop()

    def set_volume(self, volume: float) -> None:
        """
        Set playback volume (0.0 to 1.0).

        Args:
            volume: Float volume between 0.0 and 1.0.
        """
        self._volume = max(0.0, min(1.0, volume))
        self._player.set_volume(self._volume)

    def set_speed(self, speed: float) -> None:
        """
        Set playback speed multiplier.

        Args:
            speed: Float rate multiplier.
        """
        self._speed = max(0.5, min(2.0, speed))

    def set_voice(self, voice: Voice) -> None:
        """
        Set active voice model.

        Args:
            voice: Voice instance.
        """
        self._voice = voice
