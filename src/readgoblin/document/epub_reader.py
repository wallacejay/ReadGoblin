"""
EPUB (.epub) document reader using Python standard library zipfile, xml.etree, and html.parser.

Reads META-INF/container.xml and content.opf to respect the true reading order (spine)
across XHTML/HTML document chapters, extracting headings and paragraph sections.
"""

from __future__ import annotations

import logging
import pathlib
import posixpath
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Callable

from readgoblin.app.errors import DocumentReadError, NoTextExtractedError, OperationCancelledError
from readgoblin.document.base import Document, ExtractedDocument
from readgoblin.document.html_reader import _HTMLContentExtractor
from readgoblin.document.limits import read_zip_member
from readgoblin.text.language import HeuristicDetector
from readgoblin.text.normalize import normalize_text, split_paragraphs

logger = logging.getLogger(__name__)


def get_epub_file_sequence(z: zipfile.ZipFile) -> list[str]:
    """
    Extract ordered list of chapter file paths from an EPUB archive.
    Agnostic to XML namespaces and handles missing spine fallbacks.
    """

    if "META-INF/container.xml" not in z.namelist():
        return []

    container_xml = read_zip_member(z, "META-INF/container.xml")
    container_root = ET.fromstring(container_xml)
    rootfile_elem = container_root.find(".//{urn:oasis:names:tc:opendocument:xmlns:container}rootfile")
    if rootfile_elem is None or not rootfile_elem.attrib.get("full-path"):
        opf_candidates = [n for n in z.namelist() if n.endswith(".opf")]
        if not opf_candidates:
            return []
        opf_path = opf_candidates[0]
    else:
        opf_path = rootfile_elem.attrib["full-path"]

    opf_dir = posixpath.dirname(opf_path)
    opf_data = read_zip_member(z, opf_path)
    opf_root = ET.fromstring(opf_data)

    # Map manifest id -> href
    manifest_items: dict[str, str] = {}
    for elem in opf_root.iter():
        tag = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
        if tag == "item":
            item_id = elem.attrib.get("id")
            href = elem.attrib.get("href")
            if item_id and href:
                manifest_items[item_id] = href

    # Read spine order
    spine_idrefs: list[str] = []
    for elem in opf_root.iter():
        tag = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
        if tag == "itemref":
            idref = elem.attrib.get("idref")
            if idref:
                spine_idrefs.append(idref)

    file_sequence: list[str] = []
    for idref in spine_idrefs:
        href = manifest_items.get(idref)
        if href:
            full_item_path = posixpath.normpath(posixpath.join(opf_dir, href)) if opf_dir else href
            if full_item_path in z.namelist() and full_item_path not in file_sequence:
                file_sequence.append(full_item_path)

    if not file_sequence:
        file_sequence = sorted(
            [n for n in z.namelist() if n.lower().endswith((".xhtml", ".html", ".htm"))]
        )

    return file_sequence

class EpubReader:
    """
    Document reader for Electronic Publication (.epub) e-books.

    Purpose:
        Extracts chapters in structural reading order according to the EPUB manifest/spine,
        preserving chapter titles and heading landmarks for navigation.
    """

    supported_extensions = {".epub"}

    def can_read(self, path: str | pathlib.Path) -> bool:
        return pathlib.Path(path).suffix.lower() == ".epub"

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
                file_sequence = get_epub_file_sequence(z)
                if not file_sequence:
                    raise NoTextExtractedError("No readable chapters found in EPUB archive.")

                all_parts: list[str] = []
                headings: list[str] = []
                skipped_chapters = 0

                total_chapters = len(file_sequence)
                for idx, chapter_path in enumerate(file_sequence):
                    if is_cancelled and is_cancelled():
                        raise OperationCancelledError("Document loading cancelled by user.")
                    if progress_callback:
                        progress_callback(idx + 1, total_chapters)
                    try:
                        raw_bytes = read_zip_member(z, chapter_path)
                        # Decode HTML chapter
                        chapter_html = ""
                        for enc in ("utf-8", "utf-8-sig", "latin-1", "cp1252"):
                            try:
                                chapter_html = raw_bytes.decode(enc)
                                break
                            except UnicodeDecodeError:
                                pass
                        if not chapter_html:
                            chapter_html = raw_bytes.decode("utf-8", errors="replace")

                        extractor = _HTMLContentExtractor(ignore_site_chrome=False)
                        extractor.feed(chapter_html)
                        chap_text = extractor.get_text()
                        if chap_text.strip():
                            all_parts.append(chap_text)
                            headings.extend(extractor.headings)
                    except Exception as exc:
                        logger.debug("EPUB chapter %s skipped: %s", chapter_path, exc)
                        skipped_chapters += 1
                        continue

        except zipfile.BadZipFile as e:
            raise DocumentReadError(f"Corrupt EPUB file: {e}") from e
        except (DocumentReadError, OperationCancelledError):
            raise
        except Exception as e:
            raise DocumentReadError(f"Failed to process EPUB: {e}") from e

        raw_text = "\n\n".join(all_parts)
        if not raw_text.strip():
            raise NoTextExtractedError("No readable text found in EPUB e-book.")

        cleaned, warnings = normalize_text(raw_text)
        if skipped_chapters:
            warnings = [*warnings, f"{skipped_chapters} EPUB chapter(s) could not be read and were skipped."]
        paragraphs = split_paragraphs(cleaned)
        if not paragraphs:
            raise NoTextExtractedError("No readable paragraphs found in EPUB e-book.")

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
