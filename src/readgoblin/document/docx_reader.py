"""
Microsoft Word (.docx) document parser using python-docx.

Extracts text paragraphs, detects heading styles, and aligns headings with paragraph chunks.
"""

from __future__ import annotations

import pathlib
from collections.abc import Callable

from readgoblin.app.errors import DocumentReadError, NoTextExtractedError, OperationCancelledError
from readgoblin.document.base import Document, ExtractedDocument
from readgoblin.document.limits import ensure_archive_safe
from readgoblin.text.language import HeuristicDetector
from readgoblin.text.normalize import normalize_text, split_paragraphs


def _table_rows_text(table, depth: int = 0) -> list[str]:
    """One ' | '-joined line per table row; tables nested inside cells are included as further lines."""
    rows: list[str] = []
    for row in table.rows:
        row_texts: list[str] = []
        nested: list[str] = []
        seen_cells = set()
        for cell in row.cells:
            cell_id = id(getattr(cell, "_tc", cell))
            if cell_id in seen_cells:
                continue
            seen_cells.add(cell_id)
            cell_txt = cell.text.strip()
            if cell_txt:
                row_texts.append(cell_txt)
            if depth < 5:  # guard against pathological nesting
                for inner in getattr(cell, "tables", []):
                    nested.extend(_table_rows_text(inner, depth + 1))
        if row_texts:
            rows.append(" | ".join(row_texts))
        rows.extend(nested)
    return rows


class DocxReader:
    """
    Document reader for Microsoft Word OpenXML (.docx) files.

    Purpose:
        Extracts paragraphs and headings directly from .docx structures,
        preserving heading hierarchy and section boundaries for navigation.

    Usage:
        reader = DocxReader()
        extracted = reader.read(pathlib.Path("report.docx"))
    """

    supported_extensions = {".docx"}

    def can_read(self, path: str | pathlib.Path) -> bool:
        """
        Check if the file has a .docx extension.

        Purpose:
            Validates file compatibility before invoking python-docx.

        Usage:
            if reader.can_read(path):
                ...

        Args:
            path: Target file path.

        Returns:
            True if path ends with .docx, False otherwise.
        """
        return pathlib.Path(path).suffix.lower() == ".docx"

    def read(
        self,
        path: str | pathlib.Path,
        progress_callback: Callable[[int, int], None] | None = None,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> ExtractedDocument:
        """
        Parse and extract text and heading structures from a .docx file.

        Purpose:
            Iterates over document paragraphs, identifies heading paragraph styles,
            normalizes whitespace and Unicode formatting, and detects language.

        Usage:
            doc = reader.read("report.docx")

        Args:
            path: Path to the .docx file.

        Returns:
            ExtractedDocument containing paragraphs, headings, and language metadata.

        Raises:
            DocumentReadError: If python-docx fails to parse the document archive.
            NoTextExtractedError: If the document has no extractable text.
        """
        path = pathlib.Path(path)
        ensure_archive_safe(path)
        doc = Document.from_path(path)
        try:
            import docx  # type: ignore
            from docx.table import Table  # type: ignore
            from docx.text.paragraph import Paragraph  # type: ignore

            d = docx.Document(str(path))
            parts: list[str] = []
            headings: list[str] = []
            heading_chunks: list[int] = []

            body_elements = getattr(getattr(d, "element", None), "body", None)
            if body_elements is not None:
                total_elements = len(body_elements)
                for idx, child in enumerate(body_elements):
                    if is_cancelled and is_cancelled():
                        raise OperationCancelledError("Document loading cancelled by user.")
                    if progress_callback and (idx % 25 == 0 or idx == total_elements - 1):
                        progress_callback(idx + 1, total_elements)
                    tag = child.tag.lower()
                    if tag.endswith("p"):
                        p = Paragraph(child, d)
                        text = (p.text or "").strip()
                        if not text:
                            continue
                        style = ""
                        try:
                            style = p.style.name or ""
                        except Exception:
                            pass
                        parts.append(text)
                        if style.lower().startswith("heading"):
                            headings.append(text)
                            heading_chunks.append(len(parts) - 1)
                    elif tag.endswith("tbl"):
                        parts.extend(_table_rows_text(Table(child, d)))
            else:
                for p in d.paragraphs:
                    text = (p.text or "").strip()
                    if not text:
                        continue
                    style = ""
                    try:
                        style = p.style.name or ""
                    except Exception:
                        pass
                    parts.append(text)
                    if style.lower().startswith("heading"):
                        headings.append(text)
                        heading_chunks.append(len(parts) - 1)
                for tbl in d.tables:
                    parts.extend(_table_rows_text(tbl))
            raw = "\n\n".join(parts)
        except OperationCancelledError:
            raise
        except Exception as e:
            raise DocumentReadError(f"Failed to read DOCX: {e}") from e
        if not raw.strip():
            raise NoTextExtractedError("No readable text found in DOCX.")
        cleaned, warnings = normalize_text(raw)
        paragraphs = split_paragraphs(cleaned)

        heading_chunks = []
        aligned_headings = []
        search_idx = 0
        for h in headings:
            for i in range(search_idx, len(paragraphs)):
                if paragraphs[i] == h or paragraphs[i].startswith(h):
                    heading_chunks.append(i)
                    aligned_headings.append(paragraphs[i])
                    search_idx = i + 1
                    break

        lang = HeuristicDetector().detect(cleaned)
        return ExtractedDocument(
            document=doc,
            original_text=raw,
            cleaned_text=cleaned,
            paragraphs=paragraphs,
            headings=aligned_headings,
            heading_chunks=heading_chunks,
            reading_order=list(range(len(paragraphs))),
            warnings=warnings,
            detected_language=lang,
            selected_language=lang or "en",
        )
