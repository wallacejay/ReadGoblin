"""
Base document data models and reader protocol definitions for ReadGoblin.

Defines the core data structures representing raw documents, parsed contents,
and the common DocumentReader interface implemented across all format readers.
"""

from __future__ import annotations

import pathlib
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from typing import Protocol


class DocumentFormat(Enum):
    """
    Supported document format types.

    Purpose:
        Restricts supported file types to verified formats with offline parsers.

    Values:
        PDF: Adobe Portable Document Format (.pdf).
        TXT: Plain text format (.txt).
        MD: Markdown text format (.md).
        DOCX: Microsoft Word OpenXML document (.docx).
        EPUB: Electronic Publication e-book (.epub).
        ODT: OpenDocument Text (.odt).
        HTML: HyperText Markup Language (.html, .htm).
        RTF: Rich Text Format (.rtf).
    """

    PDF = "pdf"
    TXT = "txt"
    MD = "md"
    DOCX = "docx"
    EPUB = "epub"
    ODT = "odt"
    HTML = "html"
    RTF = "rtf"


class DocumentStatus(Enum):
    """
    Ingestion status of a document.

    Purpose:
        Tracks whether a document is currently queued, being parsed, or errored.

    Values:
        PENDING: Document metadata registered but not yet parsed.
        LOADING: Parsing actively in progress.
        ERROR: Parsing failed due to corrupt data or unsupported encoding.
    """

    PENDING = "pending"
    LOADING = "loading"
    ERROR = "error"


@dataclass(frozen=True)
class Document:
    """
    Immutable representation of a document file on disk.

    Purpose:
        Encapsulates file metadata including path, name, format enum, size,
        and current parsing status.

    Usage:
        doc = Document.from_path("example.pdf")
    """

    path: pathlib.Path
    name: str
    format: DocumentFormat
    size_bytes: int
    status: DocumentStatus = DocumentStatus.PENDING

    @staticmethod
    def from_path(path: str | pathlib.Path) -> Document:
        """
        Factory method to construct a Document instance from a file path.

        Purpose:
            Validates the file extension against supported formats and extracts file size.

        Usage:
            doc = Document.from_path("thesis.docx")

        Args:
            path: Path to the target file.

        Returns:
            Instantiated Document dataclass.

        Raises:
            UnsupportedFormatError: If the extension is unsupported or is legacy .doc.
        """
        from readgoblin.app.errors import UnsupportedFormatError

        path = pathlib.Path(path)
        ext = path.suffix.lower()
        mapping = {
            ".pdf": DocumentFormat.PDF,
            ".txt": DocumentFormat.TXT,
            ".md": DocumentFormat.MD,
            ".docx": DocumentFormat.DOCX,
            ".epub": DocumentFormat.EPUB,
            ".odt": DocumentFormat.ODT,
            ".html": DocumentFormat.HTML,
            ".htm": DocumentFormat.HTML,
            ".rtf": DocumentFormat.RTF,
        }
        if ext == ".doc":
            raise UnsupportedFormatError(
                "Legacy .doc is not supported in this version — please convert to .docx locally with Word/LibreOffice and reopen."
            )
        if ext not in mapping:
            raise UnsupportedFormatError(f"Unsupported format: {ext}")
        return Document(
            path=path,
            name=path.name,
            format=mapping[ext],
            size_bytes=path.stat().st_size if path.exists() else 0,
        )


@dataclass(frozen=True)
class ExtractedDocument:
    """
    Comprehensive extracted document model containing raw, cleaned, and structured content.

    Purpose:
        Acts as the primary data container passed from document readers to text normalization,
        translation, and user interface components.

    Attributes:
        document: Base file metadata reference.
        original_text: Unprocessed text directly extracted from pages/blocks.
        cleaned_text: Normalized text with ligatures, accents, and hyphenation fixed.
        paragraphs: List of discrete paragraph strings.
        headings: List of section and chapter title strings.
        heading_chunks: Chunk indices where headings appear.
        reading_order: Sequence of paragraph indices for linear traversal.
        warnings: List of extraction warnings (e.g. dropped corrupt tables).
        detected_language: ISO language code detected (e.g. 'en', 'es').
        selected_language: Active voice language code.
        translated_text: Optional Spanish translation string when translation is run.
    """

    document: Document
    original_text: str
    cleaned_text: str
    paragraphs: list[str] = field(default_factory=list)
    headings: list[str] = field(default_factory=list)
    heading_chunks: list[int] = field(default_factory=list)
    reading_order: list[int] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    detected_language: str | None = None
    selected_language: str = "en"
    translated_text: str | None = None


class DocumentReader(Protocol):
    """
    Protocol defining the interface for all file format readers.

    Purpose:
        Ensures interchangeable, decoupled reader implementations for PDF,
        DOCX, Markdown, and plain text.
    """

    supported_extensions: set[str]

    def can_read(self, path: pathlib.Path) -> bool:
        """
        Check whether this reader can handle the file at the given path.

        Args:
            path: Target file path.

        Returns:
            True if supported, False otherwise.
        """
        ...

    def read(
        self,
        path: pathlib.Path,
        progress_callback: Callable[[int, int], None] | None = None,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> ExtractedDocument:
        """
        Read and extract structured content from the file.

        Args:
            path: Target file path.

        Returns:
            ExtractedDocument instance containing text and metadata.
        """
        ...
