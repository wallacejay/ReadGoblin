"""
System fallback Text-To-Speech engine using Windows SAPI / pyttsx3.

Uses the operating system's built-in speech synthesizers (e.g. Windows SAPI5),
synthesizing to WAV via direct COM streaming or pyttsx3 to ensure thread-safe,
deadlock-free, non-blocking playback with accurate duration and karaoke synchronization.
"""

from __future__ import annotations

from collections.abc import Iterable

from readgoblin.speech.audio_player import AudioPlayer
from readgoblin.speech.base import Voice
from readgoblin.speech.system_voices import filter_system_voices, lcid_to_language


class Pyttsx3Engine:
    """
    Fallback TTS engine integrating OS-level speech synthesizers via Windows SAPI / pyttsx3.

    Purpose:
        Guarantees that speech playback works out of the box on any system
        even if neural voice models (Piper/Sherpa) are not downloaded.
        Synthesizes speech to WAV directly via COM / SAPI or pyttsx3 to avoid event loop deadlocks
        and plays through AudioPlayer with exact duration timing.

    Usage:
        engine = Pyttsx3Engine()
        engine.start("Hello world", voice, speed=1.0)
    """

    engine_name = "pyttsx3"

    @staticmethod
    def _infer_language(v) -> str:
        """
        Infer ISO language code ('en' or 'es') from a pyttsx3 system voice descriptor.

        Purpose:
            Extracts language codes or matches common names (e.g. 'David', 'Sabina', 'Helena').

        Args:
            v: pyttsx3 Voice object.

        Returns:
            'es' if Spanish indicators match, otherwise 'en'.
        """
        codes: list[str] = []
        for lang in getattr(v, "languages", []) or []:
            try:
                s = lang.decode("utf-8", errors="ignore") if isinstance(lang, bytes) else str(lang)
                codes.append(s.strip().lower())
            except Exception:
                pass
        for c in codes:
            if c.startswith("es") or c.endswith("-es"):
                return "es"
            if c.startswith("en") or c.endswith("-en"):
                return "en"
            if len(c) >= 2 and c[:2].isalpha():
                return c[:2]

        text = f"{getattr(v, 'id', '')} {getattr(v, 'name', '')}".lower()
        es_markers = ("es-es", "es-mx", "es_us", "es-mx", "spanish", "sabina", "elena", "helena")
        en_markers = ("en-us", "en-gb", "en_us", "en-gb", "english", "david", "zira")
        if any(m in text for m in es_markers):
            return "es"
        if any(m in text for m in en_markers):
            return "en"

        import re
        m = re.search(r"\b([a-z]{2})[-_][a-z]{2}\b", text)
        if m:
            return m.group(1)
        return "en"

    def __init__(self) -> None:
        """
        Initialize the engine and its thread synchronization events.

        Purpose:
            Initializes the pyttsx3 fallback driver safely.
        """
        import threading

        self._speed = 1.0
        self._volume = 1.0
        self._voice: Voice | None = None
        self._engine = None
        self._stop_event = threading.Event()
        self._player = AudioPlayer()
        try:
            import pyttsx3  # type: ignore

            self._engine = pyttsx3.init()
        except Exception:
            self._engine = None

    def _scale_volume(self, wav: bytes) -> bytes:
        """
        Scale volume of rendered WAV audio using vectorized NumPy processing.

        Purpose:
            Provides fast, clean sample scaling across all Python versions (including
            Python 3.13+ where audioop is removed).
        """
        from readgoblin.speech.audio import scale_pcm_volume

        return scale_pcm_volume(wav, self._volume)

    def set_volume(self, volume: float) -> None:
        """
        Update the audio output volume.

        Args:
            volume: Float gain from 0.0 to 1.0.
        """
        self._volume = max(0.0, min(1.0, float(volume)))
        self._player.set_volume(self._volume)
        if self._engine is not None:
            try:
                self._engine.setProperty("volume", 1.0)
            except Exception:
                pass

    def list_voices(self) -> list[Voice]:
        """
        Enumerate the installed OS voices that the user has not switched off.

        Purpose:
            Single choke point for system voices: the master switch and the per-language
            switches of the "System Voices" provider are applied here, so every consumer
            (voice combo, pick_voice, language checks) stays consistent.

        Returns:
            List of Voice descriptors.
        """
        return filter_system_voices(self.list_installed_voices())

    def list_installed_voices(self) -> list[Voice]:
        """Enumerate every installed OS voice, ignoring the user's provider switches."""
        return self.scan_installed_voices(self._engine)

    @staticmethod
    def scan_installed_voices(py_engine=None) -> list[Voice]:
        """
        Enumerate every installed OS voice registered in the Windows registry / SAPI,
        ignoring the user's provider switches (used by the Voice Manager).

        Args:
            py_engine: Optional initialised pyttsx3 engine used when SAPI is unavailable
                (non-Windows systems). Without it, placeholder entries are returned.

        Returns:
            List of Voice descriptors.
        """
        import sys

        if sys.platform == "win32":
            try:
                import win32com.client

                v = win32com.client.Dispatch("SAPI.SpVoice")
                out: list[Voice] = []
                for t in v.GetVoices():
                    desc = t.GetDescription()
                    try:
                        token_lang = lcid_to_language(t.GetAttribute("Language"))
                    except Exception:
                        token_lang = None
                    text = f"{desc} {t.Id}".lower()
                    es = any(
                        m in text
                        for m in (
                            "spanish",
                            "es-es",
                            "es-mx",
                            "es_es",
                            "es_mx",
                            "sabina",
                            "helena",
                            "elena",
                        )
                    )
                    # The token's real language wins; name markers are only a fallback.
                    lang = token_lang or ("es" if es else "en")
                    out.append(
                        Voice(
                            id=t.Id,
                            name=desc,
                            language=lang,
                            engine="pyttsx3",
                            available=True,
                        )
                    )
                if out:
                    return out
            except Exception:
                pass

        if py_engine is None:
            return [
                Voice(
                    id="en",
                    name="English (fallback)",
                    language="en",
                    engine="pyttsx3",
                    available=False,
                ),
                Voice(
                    id="es",
                    name="Spanish (fallback)",
                    language="es",
                    engine="pyttsx3",
                    available=False,
                ),
            ]
        try:
            voices = py_engine.getProperty("voices") or []
            out = []
            for v in voices:
                lang = Pyttsx3Engine._infer_language(v)
                out.append(
                    Voice(
                        id=getattr(v, "id", ""),
                        name=getattr(v, "name", ""),
                        language=lang,
                        engine="pyttsx3",
                        available=True,
                    )
                )
            if not out:
                out = [
                    Voice(
                        id="default",
                        name="Default",
                        language="en",
                        engine="pyttsx3",
                        available=True,
                    )
                ]
            return out
        except Exception:
            return [
                Voice(
                    id="default",
                    name="Default",
                    language="en",
                    engine="pyttsx3",
                    available=True,
                )
            ]

    def is_voice_available(self, language: str) -> bool:
        """
        Check if any installed system voice supports the target language.

        Args:
            language: ISO language code.

        Returns:
            True if available, False otherwise.
        """
        return any(v.language == language and v.available for v in self.list_voices())

    @staticmethod
    def _wav_duration(wav_path: str) -> float:
        """Calculate WAV file duration in seconds."""
        import wave

        try:
            with wave.open(wav_path, "rb") as w:
                frames = w.getnframes()
                rate = w.getframerate()
                return max(0.2, frames / float(rate))
        except Exception:
            return 3.0

    @staticmethod
    def _wav_duration_from_bytes(wav_bytes: bytes) -> float:
        """Calculate WAV duration from in-memory byte buffer."""
        import io
        import wave

        try:
            with wave.open(io.BytesIO(wav_bytes), "rb") as w:
                frames = w.getnframes()
                rate = w.getframerate()
                return max(0.2, frames / float(rate))
        except Exception:
            return 3.0

    def synthesize_wav(self, text: str, voice: Voice, speed: float) -> bytes:
        """
        Synthesize text to a WAV byte string using direct SAPI COM on Windows or pyttsx3 fallback.

        Purpose:
            Enables high-performance speech synthesis without pyttsx3 event loop deadlocks,
            and allows WAV audio export for Windows system voices.

        Args:
            text: Text to synthesize.
            voice: Target voice descriptor.
            speed: Playback speed multiplier (0.5 to 2.0).

        Returns:
            WAV audio bytes.
        """
        if not text or not text.strip():
            return b""
        import pathlib
        import sys
        import tempfile

        if sys.platform == "win32":
            try:
                import win32com.client

                v = win32com.client.Dispatch("SAPI.SpVoice")
                if voice and voice.id:
                    for t in v.GetVoices():
                        if t.Id == voice.id or (
                            voice.name and voice.name.lower() in t.GetDescription().lower()
                        ):
                            v.Voice = t
                            break
                # Map speed (0.5 - 2.0) to SAPI Rate (-10 to 10)
                rate = int(round((max(0.5, min(2.0, speed)) - 1.0) * 10))
                v.Rate = max(-10, min(10, rate))
                v.Volume = 100  # Neutral 100% gain; volume scaled by AudioPlayer or ExportWorker

                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                    tmp_wav = tmp.name

                try:
                    stream = win32com.client.Dispatch("SAPI.SpFileStream")
                    stream.Open(tmp_wav, 3)  # SSFMCreateForWrite
                    try:
                        v.AudioOutputStream = stream
                        v.Speak(text)
                    finally:
                        try:
                            v.AudioOutputStream = None
                        except Exception:
                            pass
                        try:
                            stream.Close()
                        except Exception:
                            pass

                    raw_bytes = pathlib.Path(tmp_wav).read_bytes()
                    from readgoblin.speech.audio import normalize_speech_audio

                    norm_bytes = normalize_speech_audio(raw_bytes)
                    return norm_bytes
                finally:
                    pathlib.Path(tmp_wav).unlink(missing_ok=True)
            except Exception:
                pass

        # Fallback to pyttsx3 save_to_file if SAPI direct is unavailable
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_wav = tmp.name
        try:
            if self._engine is not None:
                self._engine.setProperty("rate", int(200 * speed))
                self._engine.setProperty("volume", 1.0)
                if voice and voice.id:
                    try:
                        self._engine.setProperty("voice", voice.id)
                    except Exception:
                        pass
                self._engine.save_to_file(text, tmp_wav)
                self._engine.runAndWait()
            if pathlib.Path(tmp_wav).exists():
                data = pathlib.Path(tmp_wav).read_bytes()
                pathlib.Path(tmp_wav).unlink(missing_ok=True)
                from readgoblin.speech.audio import normalize_speech_audio

                norm_bytes = normalize_speech_audio(data)
                return norm_bytes
        except Exception:
            pass
        finally:
            pathlib.Path(tmp_wav).unlink(missing_ok=True)
        return b""

    def synthesize(self, text: str, voice: Voice, speed: float) -> Iterable[bytes]:
        """Synthesize placeholder generator yielding WAV audio bytes."""
        wav = self.synthesize_wav(text, voice, speed)
        if wav:
            yield wav

    def start(self, text: str, voice: Voice, speed: float, on_playback_start=None, lead_in_ms: int | None = None) -> None:
        """
        Synthesize text to WAV and stream playback via cross-platform AudioPlayer.

        Purpose:
            Plays synthesized speech cleanly without temp files and supports
            cross-platform audio output.

        Args:
            text: Text to speak.
            voice: Target voice.
            speed: Speed multiplier.
            on_playback_start: Optional callback(duration_sec).
            lead_in_ms: Optional lead-in silence in ms.
        """
        if not text or not text.strip():
            return

        self._stop_event.clear()
        self._speed = max(0.5, min(2.0, speed))
        self._voice = voice

        raw_wav = self.synthesize_wav(text, voice, self._speed)
        if not raw_wav or self._stop_event.is_set():
            return

        duration = self._wav_duration_from_bytes(raw_wav)
        self.play_wav(raw_wav, on_playback_start=on_playback_start, duration=duration, lead_in_ms=lead_in_ms)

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
        from readgoblin.speech.audio import is_process_volume_supported

        if not is_process_volume_supported():
            scaled_wav = self._scale_volume(wav)
        else:
            scaled_wav = wav
        dur = duration if duration > 0.05 else self._wav_duration_from_bytes(scaled_wav)
        self._player.set_volume(self._volume)
        self._player.play_wav(
            scaled_wav,
            volume=1.0,
            duration=dur,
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
        """
        Halt audio output immediately and cancel pending speech.

        Purpose:
            Cancels audio playback cleanly.
        """
        self._stop_event.set()
        self._player.stop()

    def set_speed(self, speed: float) -> None:
        """
        Set speech rate.

        Args:
            speed: Float rate multiplier.
        """
        self._speed = float(speed)

    def set_voice(self, voice: Voice) -> None:
        """
        Set active voice model.

        Args:
            voice: Voice instance.
        """
        self._voice = voice
