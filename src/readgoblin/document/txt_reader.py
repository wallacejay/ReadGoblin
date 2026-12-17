"""
Plain text (.txt) document reader.

Supports multiple character encodings (UTF-8, Windows-1252, Latin-1),
splits text into paragraph chunks, and heuristically detects section headings.
"""

from __future__ import annotations

import pathlib
from collections.abc import Callable

from readgoblin.app.errors import DocumentReadError, NoTextExtractedError, OperationCancelledError
from readgoblin.document.base import Document, ExtractedDocument
from readgoblin.text.language import HeuristicDetector
from readgoblin.text.normalize import detect_headings, normalize_text, split_paragraphs


class TxtReader:
    """
    Document reader for plain text (.txt) files.

    Purpose:
        Reads plain text documents using resilient encoding fallbacks,
        normalizes whitespace and Unicode ligatures, and splits content
        into discrete paragraphs for TTS reading.

    Usage:
        reader = TxtReader()
        extracted = reader.read(Path("notes.txt"))
    """

    supported_extensions = {".txt"}

    def can_read(self, path: pathlib.Path) -> bool:
        """
        Check if the file has a .txt extension.

        Purpose:
            Validates format compatibility.

        Usage:
            if reader.can_read(path):
                ...

        Args:
            path: Target file path.

        Returns:
            True if path ends with .txt, False otherwise.
        """
        return path.suffix.lower() == ".txt"

    def read(
        self,
        path: str | pathlib.Path,
        progress_callback: Callable[[int, int], None] | None = None,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> ExtractedDocument:
        """
        Read and parse a plain text file, trying multiple character encodings.

        Purpose:
            Attempts UTF-8, Windows-1252, and Latin-1 encodings sequentially,
            normalizes the text, extracts paragraphs and headings, and detects language.

        Usage:
            doc = reader.read(Path("input.txt"))

        Args:
            path: Path to the .txt file.

        Returns:
            ExtractedDocument containing paragraphs, headings, and language.

        Raises:
            DocumentReadError: If all encoding attempts fail or I/O errors occur.
            NoTextExtractedError: If the file is empty.
        """
        if is_cancelled and is_cancelled():
            raise OperationCancelledError("Document loading cancelled by user.")
        if progress_callback:
            progress_callback(1, 1)

        doc = Document.from_path(path)
        raw = None
        for enc in ("utf-8", "windows-1252", "latin-1"):
            try:
                raw = pathlib.Path(path).read_text(encoding=enc)
                break
            except UnicodeDecodeError:
                continue
            except Exception as e:
                raise DocumentReadError(str(e)) from e
        if raw is None:
            raise DocumentReadError("Failed to decode TXT file.")
        if not raw.strip():
            raise NoTextExtractedError("Document is empty.")
        cleaned, warnings = normalize_text(raw)
        paragraphs = split_paragraphs(cleaned)
        lang = HeuristicDetector().detect(cleaned)
        found = detect_headings(paragraphs)
        return ExtractedDocument(
            document=doc,
            original_text=raw,
            cleaned_text=cleaned,
            paragraphs=paragraphs,
            headings=[t for _, t in found],
            heading_chunks=[i for i, _ in found],
            reading_order=list(range(len(paragraphs))),
            warnings=warnings,
            detected_language=lang,
            selected_language=lang or "en",
        )
