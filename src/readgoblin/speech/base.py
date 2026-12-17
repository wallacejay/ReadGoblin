"""
Base speech abstractions and Text-To-Speech engine protocol definitions.

Defines the Voice dataclass and the TtsEngine protocol implemented by Piper,
Sherpa-ONNX, and pyttsx3 engines.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Voice:
    """
    Metadata representation of an installed or bundled voice model.

    Purpose:
        Unifies voice discovery and selection across diverse speech backends
        (Piper ONNX, Sherpa-ONNX VITS, and SAPI5/OS voices).

    Attributes:
        id: Unique engine-specific identifier or filesystem path to model.
        name: Human-friendly display label (e.g. 'Amy', 'Sharvard').
        language: Two-letter ISO language code (e.g. 'en', 'es').
        engine: Identifier of the driving engine ('piper', 'sherpa', 'pyttsx3').
        available: True if the model file and engine binaries are ready for use.
    """

    id: str
    name: str
    language: str
    engine: str
    available: bool = True


class TtsEngine(Protocol):
    """
    Protocol defining the unified interface for all speech synthesis engines.

    Purpose:
        Enables seamless swapping between neural models (Piper/Sherpa) and
        system fallbacks (pyttsx3) without changing client code.
    """

    def list_voices(self) -> list[Voice]:
        """
        Scan and return all voices compatible with this engine.

        Returns:
            List of Voice objects.
        """
        ...

    def is_voice_available(self, language: str) -> bool:
        """
        Check if any voice for the given language is available.

        Args:
            language: Target ISO language code.

        Returns:
            True if at least one compatible voice is ready, False otherwise.
        """
        ...

    def synthesize(self, text: str, voice: Voice, speed: float) -> Iterable[bytes]:
        """
        Synthesize text into raw audio byte chunks.

        Args:
            text: Text to speak.
            voice: Selected voice model.
            speed: Playback speed multiplier (0.5 to 2.0).

        Returns:
            Generator yielding PCM or WAV byte streams.
        """
        ...

    def start(self, text: str, voice: Voice, speed: float) -> None:
        """
        Synthesize and immediately play audio for the specified text.

        Args:
            text: Text to speak aloud.
            voice: Selected voice model.
            speed: Playback speed multiplier.
        """
        ...

    def pause(self) -> None:
        """Pause currently playing speech."""
        ...

    def resume(self) -> None:
        """Resume paused speech playback."""
        ...

    def stop(self) -> None:
        """Halt speech playback and cancel ongoing synthesis."""
        ...

    def set_speed(self, speed: float) -> None:
        """
        Update the speech rate.

        Args:
            speed: Float rate multiplier.
        """
        ...

    def set_voice(self, voice: Voice) -> None:
        """
        Set the active voice model.

        Args:
            voice: Target Voice instance.
        """
        ...
