"""
Reader registry and factory for document parsers.

Maps incoming file extensions to the appropriate format reader implementation.
"""

from __future__ import annotations

import pathlib

from readgoblin.app.errors import UnsupportedFormatError
from readgoblin.document.base import DocumentReader
from readgoblin.document.limits import ensure_document_size

_KNOWN_EXTENSIONS = frozenset({".pdf", ".txt", ".md", ".docx", ".epub", ".odt", ".html", ".htm", ".rtf"})


def get_reader(path: str | pathlib.Path) -> DocumentReader:
    """
    Factory function returning the appropriate DocumentReader instance for a file.

    Purpose:
        Inspects the file extension and lazily imports and instantiates the matching
        format parser (PDF, TXT, MD, DOCX).

    Usage:
        reader = get_reader("document.pdf")
        extracted = reader.read(Path("document.pdf"))

    Args:
        path: File path or string with a valid extension.

    Returns:
        An instance of a class implementing DocumentReader (e.g. PdfReader, DocxReader).

    Raises:
        UnsupportedFormatError: If the format is unknown or is legacy .doc.
    """
    path = pathlib.Path(path)
    ext = path.suffix.lower()
    if ext in _KNOWN_EXTENSIONS:
        ensure_document_size(path)
    if ext == ".doc":
        raise UnsupportedFormatError(
            "Legacy .doc is not supported in this version — please convert to .docx locally with Word/LibreOffice and reopen."
        )
    if ext == ".pdf":
        from readgoblin.document.pdf_reader import PdfReader

        return PdfReader()
    if ext == ".txt":
        from readgoblin.document.txt_reader import TxtReader

        return TxtReader()
    if ext == ".md":
        from readgoblin.document.markdown_reader import MarkdownReader

        return MarkdownReader()
    if ext == ".docx":
        from readgoblin.document.docx_reader import DocxReader

        return DocxReader()
    if ext == ".epub":
        from readgoblin.document.epub_reader import EpubReader

        return EpubReader()
    if ext == ".odt":
        from readgoblin.document.odt_reader import OdtReader

        return OdtReader()
    if ext in (".html", ".htm"):
        from readgoblin.document.html_reader import HtmlReader

        return HtmlReader()
    if ext == ".rtf":
        from readgoblin.document.rtf_reader import RtfReader

        return RtfReader()
    raise UnsupportedFormatError(f"Unsupported format: {ext}")
