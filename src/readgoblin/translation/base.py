"""
Translation protocol definitions for ReadGoblin.

Specifies the common interface implemented by local offline machine translation backends.
"""

from __future__ import annotations

from typing import Protocol


class Translator(Protocol):
    """
    Protocol for offline machine translation engines.

    Purpose:
        Defines an interchangeable translation contract for translating document text
        from source language to target language without remote network requests.
    """

    source_lang: str
    target_lang: str

    def is_available(self) -> bool:
        """
        Check if the required translation model is downloaded and ready locally.

        Returns:
            True if available, False otherwise.
        """
        ...

    def translate(self, text: str) -> str:
        """
        Translate the input text into the target language.

        Args:
            text: Source text string.

        Returns:
            Translated text string.
        """
        ...
