"""
OpenDocument Text (.odt) parser using Python's standard zipfile and xml.etree.ElementTree.

Extracts text paragraphs and heading tags from content.xml, preserving structure and
document hierarchy for navigation without external dependencies.
"""

from __future__ import annotations

import pathlib
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Callable

from readgoblin.app.errors import DocumentReadError, NoTextExtractedError, OperationCancelledError
from readgoblin.document.base import Document, ExtractedDocument
from readgoblin.document.limits import read_zip_member
from readgoblin.text.language import HeuristicDetector
from readgoblin.text.normalize import normalize_text, split_paragraphs

# OpenDocument XML Namespaces
TEXT_NS = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
TAG_P = f"{{{TEXT_NS}}}p"
TAG_H = f"{{{TEXT_NS}}}h"
TAG_S = f"{{{TEXT_NS}}}s"
TAG_TAB = f"{{{TEXT_NS}}}tab"
TAG_LINE_BREAK = f"{{{TEXT_NS}}}line-break"

# A <text:s text:c="N"/> run longer than this is clamped (a crafted count could expand to gigabytes).
MAX_SPACE_RUN = 1000


def _extract_node_text(elem: ET.Element) -> str:
    """Recursively extract text from an XML element, accounting for spaces and line breaks.

    Paragraphs and headings nested inside the element (frames, text boxes, notes) are left out:
    the document-order walk in ``OdtReader.read`` reaches them and reads them as paragraphs of
    their own, so their text is not repeated inside the enclosing one.
    """
    parts: list[str] = []
    if elem.text:
        parts.append(elem.text)
    for child in elem:
        if child.tag == TAG_S:
            c = child.attrib.get(f"{{{TEXT_NS}}}c")
            count = min(int(c), MAX_SPACE_RUN) if c and c.isdigit() else 1
            parts.append(" " * count)
        elif child.tag == TAG_TAB:
            parts.append("\t")
        elif child.tag == TAG_LINE_BREAK:
            parts.append("\n")
        elif child.tag not in (TAG_P, TAG_H):
            parts.append(_extract_node_text(child))
        if child.tail:
            parts.append(child.tail)
    return "".join(parts)


class OdtReader:
    """
    Document reader for OpenDocument Text (.odt) files.

    Purpose:
        Extracts paragraphs and headings directly from content.xml within the .odt
        archive, supporting LibreOffice and Apache OpenOffice documents.
    """

    supported_extensions = {".odt"}

    def can_read(self, path: str | pathlib.Path) -> bool:
        return pathlib.Path(path).suffix.lower() == ".odt"

    def read(
        self,
        path: str | pathlib.Path,
        progress_callback: Callable[[int, int], None] | None = None,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> ExtractedDocument:
        path = pathlib.Path(path)
        doc = Document.from_path(path)

        try:
            with zipfile.ZipFile(str(path), "r") as z:
                if "content.xml" not in z.namelist():
                    raise DocumentReadError("Invalid ODT archive: missing content.xml")
                xml_data = read_zip_member(z, "content.xml")
        except zipfile.BadZipFile as e:
            raise DocumentReadError(f"Corrupt ODT file: {e}") from e
        except Exception as e:
            raise DocumentReadError(f"Failed to open ODT file: {e}") from e

        try:
            root = ET.fromstring(xml_data)
        except ET.ParseError as e:
            raise DocumentReadError(f"Malformed XML in ODT: {e}") from e

        parts: list[str] = []
        headings: list[str] = []

        # Iterate over all elements in document order
        elements = list(root.iter())
        total_elements = len(elements)
        for idx, elem in enumerate(elements):
            if is_cancelled and is_cancelled():
                raise OperationCancelledError("Document loading cancelled by user.")
            if progress_callback and (idx % 50 == 0 or idx == total_elements - 1):
                progress_callback(idx + 1, total_elements)
            if elem.tag == TAG_H:
                txt = _extract_node_text(elem).strip()
                if txt:
                    parts.append(txt)
                    headings.append(txt)
            elif elem.tag == TAG_P:
                # Avoid re-processing paragraphs nested inside headings
                txt = _extract_node_text(elem).strip()
                if txt:
                    parts.append(txt)

        raw_text = "\n\n".join(parts)
        if not raw_text.strip():
            raise NoTextExtractedError("No readable text found in ODT file.")

        cleaned, warnings = normalize_text(raw_text)
        paragraphs = split_paragraphs(cleaned)
        if not paragraphs:
            raise NoTextExtractedError("No readable paragraphs found in ODT file.")

        heading_chunks = []
        aligned_headings = []
        search_idx = 0
        for h in headings:
            h_norm = " ".join(h.split())
            for i in range(search_idx, len(paragraphs)):
                p_norm = " ".join(paragraphs[i].split())
                if p_norm == h_norm or p_norm.startswith(h_norm):
                    heading_chunks.append(i)
                    aligned_headings.append(paragraphs[i])
                    search_idx = i + 1
                    break

        lang = HeuristicDetector().detect(cleaned)
        return ExtractedDocument(
            document=doc,
            original_text=raw_text,
            cleaned_text=cleaned,
            paragraphs=paragraphs,
            headings=aligned_headings,
            heading_chunks=heading_chunks,
            reading_order=list(range(len(paragraphs))),
            warnings=warnings,
            detected_language=lang,
            selected_language=lang or "en",
        )
