"""
Rich Text Format (.rtf) document parser implemented in pure Python.

Tokenizes RTF control words, handles destinations/groups, extracts unicode \\uN and
hex escapes \\'xx, and reconstructs paragraph structure without external dependencies.
"""

from __future__ import annotations

import pathlib
from collections.abc import Callable

from readgoblin.app.errors import DocumentReadError, NoTextExtractedError, OperationCancelledError
from readgoblin.document.base import Document, ExtractedDocument
from readgoblin.document.rtf_parser import (
    parse_rtf_to_text,
    read_rtf_content,
)
from readgoblin.text.language import HeuristicDetector
from readgoblin.text.normalize import normalize_text, split_paragraphs


def _strip_rtf(raw_rtf: str) -> str:
    """
    Parse and strip RTF markup to clean plain text.

    Purpose:
        A robust stack-based state machine for tokenizing control words, hex escapes,
        unicode characters, and paragraphs. Delegates to shared rtf_parser engine.
    """
    return parse_rtf_to_text(raw_rtf)


class RtfReader:
    """
    Document reader for Rich Text Format (.rtf) files.

    Purpose:
        Extracts plain text and paragraphs from .rtf files using a pure Python parser,
        decoding Unicode code points and CP1252 accents without external dependencies.
    """

    supported_extensions = {".rtf"}

    def can_read(self, path: str | pathlib.Path) -> bool:
        return pathlib.Path(path).suffix.lower() == ".rtf"

    def read(
        self,
        path: str | pathlib.Path,
        progress_callback: Callable[[int, int], None] | None = None,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> ExtractedDocument:
        path = pathlib.Path(path)
        doc = Document.from_path(path)

        try:
            raw_rtf = read_rtf_content(path)
        except Exception as e:
            raise DocumentReadError(f"Failed to read RTF file: {e}") from e

        if not raw_rtf.strip().startswith("{\\rtf"):
            # Header check
            raise DocumentReadError("Invalid RTF file: missing {\\rtf signature.")

        if is_cancelled and is_cancelled():
            raise OperationCancelledError("Document loading cancelled by user.")
        if progress_callback:
            progress_callback(1, 2)

        try:
            extracted_text = _strip_rtf(raw_rtf)
        except Exception as e:
            raise DocumentReadError(f"RTF parsing failed: {e}") from e

        if is_cancelled and is_cancelled():
            raise OperationCancelledError("Document loading cancelled by user.")
        if progress_callback:
            progress_callback(2, 2)

        if not extracted_text.strip():
            raise NoTextExtractedError("No readable text found in RTF file.")

        cleaned, warnings = normalize_text(extracted_text)
        paragraphs = split_paragraphs(cleaned)
        if not paragraphs:
            raise NoTextExtractedError("No readable paragraphs found in RTF file.")

        # Detect potential headings (short lines in title-case or uppercase)
        headings: list[str] = []
        heading_chunks: list[int] = []
        for i, p in enumerate(paragraphs):
            lines = p.split("\n")
            first_line = lines[0].strip()
            if len(first_line) <= 80 and (first_line.isupper() or (first_line.istitle() and len(lines) == 1)):
                headings.append(first_line)
                heading_chunks.append(i)

        lang = HeuristicDetector().detect(cleaned)
        return ExtractedDocument(
            document=doc,
            original_text=extracted_text,
            cleaned_text=cleaned,
            paragraphs=paragraphs,
            headings=headings,
            heading_chunks=heading_chunks,
            reading_order=list(range(len(paragraphs))),
            warnings=warnings,
            detected_language=lang,
            selected_language=lang or "en",
        )
