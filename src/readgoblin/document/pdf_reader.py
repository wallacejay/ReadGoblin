"""
PDF document parser using pypdf.

Extracts text across all pages, unrolls multi-column line breaks, restores
ligatures, reconstructs paragraphs split by floating figures, and extracts headings.
"""

from __future__ import annotations

import pathlib
import re
from collections.abc import Callable

from readgoblin.app.errors import DocumentReadError, NoTextExtractedError, OperationCancelledError
from readgoblin.document.base import Document, ExtractedDocument
from readgoblin.text.language import HeuristicDetector
from readgoblin.text.normalize import (
    detect_headings,
    normalize_text,
    split_paragraphs,
    unwrap_pdf_text,
)


def _is_publisher_download_cover(page_text: str) -> bool:
    """
    Detect whether a page is an injected automated publisher download sheet
    (such as IOPscience, ResearchGate cover pages) containing network metadata, IP addresses,
    and download disclaimers rather than the author's actual manuscript.
    """
    if not page_text or len(page_text) > 4000:
        return False
    lower = page_text.lower()
    has_download_notice = (
        ("this content has been downloaded from" in lower and "scroll down to see the full text" in lower)
        or ("download details: ip address:" in lower and "terms and conditions apply" in lower)
        or ("downloaded from" in lower and "ip address:" in lower and "please note that terms" in lower)
        or ("researchgate.net/publication" in lower and ("all content following this page was uploaded" in lower or "see profile" in lower or "publication stats" in lower))
    )
    if not has_download_notice:
        return False
    # Safety guard: Must NOT contain author's actual abstract or introduction
    has_academic_body = bool(re.search(r"\b(?:abstract|resumen|1\.\s+introduction|i\.\s+introduction)\b", lower))
    return not has_academic_body


def _extract_page_with_font_boundaries(page) -> str:
    """
    Extract text from a pypdf PageObject, detecting transitions from sustained
    italic blocks (like academic affiliations) to regular text starting with uppercase
    (like abstracts or new sections), inserting paragraph breaks.
    """
    parts: list[str] = []
    prev_was_italic = False
    italic_word_count = 0
    italic_buffer = ""

    def visitor(text: str, cm, tm, font_dict, font_size):
        nonlocal prev_was_italic, italic_word_count, italic_buffer
        if not text:
            return

        # Pure whitespace or newline chunks should not reset font state
        if not text.strip():
            parts.append(text)
            return

        font_name = ""
        flags = 0
        if font_dict:
            if hasattr(font_dict, "get_object"):
                font_dict = font_dict.get_object()
            if isinstance(font_dict, dict):
                base_font = font_dict.get("/BaseFont", "")
                if hasattr(base_font, "get_object"):
                    base_font = base_font.get_object()
                font_name = str(base_font).lower()
                font_desc = font_dict.get("/FontDescriptor")
                if hasattr(font_desc, "get_object"):
                    font_desc = font_desc.get_object()
                if isinstance(font_desc, dict):
                    flags_val = font_desc.get("/Flags", 0)
                    if hasattr(flags_val, "get_object"):
                        flags_val = flags_val.get_object()
                    try:
                        flags = int(flags_val)
                    except (ValueError, TypeError):
                        flags = 0

        # Detect italic font by name (Times-Italic, CMTI10, etc.) or PDF font flag bit 7 (value 64)
        is_italic = (
            any(term in font_name for term in ("italic", "ital", "oblique", "slanted", "cmti", "cmmi", "cmsl", "-it", "-i", "_it", "_i"))
            or bool(flags & 64)
        )

        stripped_curr = text.lstrip()
        # Transition: sustained italic block (>= 3 words) without terminal punctuation -> regular text with uppercase
        if prev_was_italic and not is_italic and italic_word_count >= 3:
            stripped_prev = italic_buffer.rstrip()
            if stripped_prev and not stripped_prev.endswith((".", "!", "?", ":", ";")):
                if stripped_curr and stripped_curr[0].isupper():
                    parts.append("\n\n")
                    italic_word_count = 0
                    italic_buffer = ""
                    prev_was_italic = False

        if is_italic:
            prev_was_italic = True
            words = text.split()
            italic_word_count += len(words)
            italic_buffer += text
        else:
            prev_was_italic = False
            italic_word_count = 0
            italic_buffer = ""

        parts.append(text)

    try:
        page.extract_text(visitor_text=visitor)
        extracted = "".join(parts).strip()
        if extracted:
            return extracted
    except Exception:
        pass

    return page.extract_text() or ""


class PdfReader:
    """
    Document reader for Adobe PDF (.pdf) files.

    Purpose:
        Extracts raw textual content from PDF pages using native C++ QPdfDocument
        (PDFium) for ultra-fast ingestion with fallback to pypdf, executes PDF text
        unwrapping to resolve multi-column formatting and floating figures, and normalizes
        mathematical equations and LaTeX artifacts for natural TTS reading.

    Usage:
        reader = PdfReader()
        extracted = reader.read(pathlib.Path("paper.pdf"))
    """

    supported_extensions = {".pdf"}

    def can_read(self, path: pathlib.Path) -> bool:
        """
        Check if the file path has a .pdf extension.

        Purpose:
            Validates format compatibility before attempting extraction.

        Usage:
            if reader.can_read(path):
                ...

        Args:
            path: Target file path to inspect.

        Returns:
            True if the path ends with .pdf (case-insensitive), False otherwise.
        """
        return path.suffix.lower() == ".pdf"

    def read(
        self,
        path: pathlib.Path,
        progress_callback: Callable[[int, int], None] | None = None,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> ExtractedDocument:
        """
        Extract text, unwrap layout, and detect structure from a PDF file.

        Purpose:
            Reads pages sequentially using high-performance native C++ QPdfDocument
            with fallback to pypdf, rejects encrypted files, applies
            advanced PDF text unwrapping to reconnect sentences across figures/columns,
            and detects headings and language.

        Usage:
            doc = reader.read(Path("academic_paper.pdf"))

        Args:
            path: Path to the target PDF file.
            progress_callback: Optional callback invoked with (current_page, total_pages).
            is_cancelled: Optional callback returning True if operation was cancelled.

        Returns:
            ExtractedDocument containing raw, unwrapped, cleaned text and detected sections.

        Raises:
            OperationCancelledError: If is_cancelled() returns True during extraction.
            DocumentReadError: If extraction fails or file is encrypted.
            NoTextExtractedError: If no extractable text is present (e.g. scanned image PDF).
        """
        doc = Document.from_path(path)
        parts: list[str] = []
        used_qtpdf = False

        # Attempt ultra-fast extraction via native C++ QPdfDocument (PDFium)
        # For page 0 (where title/authors/affiliation/abstract live), use font-aware
        # pypdf extraction if available to preserve italic->normal paragraph boundaries.
        page0_font_text = ""
        try:
            import logging
            logging.getLogger("pypdf").setLevel(logging.ERROR)
            import pypdf

            p_reader = pypdf.PdfReader(str(path))
            if not p_reader.is_encrypted and len(p_reader.pages) > 0:
                page0_font_text = _extract_page_with_font_boundaries(p_reader.pages[0])
        except Exception:
            page0_font_text = ""

        try:
            from PySide6.QtCore import QCoreApplication
            from PySide6.QtPdf import QPdfDocument
            from PySide6.QtWidgets import QApplication

            _ = QApplication.instance() or QCoreApplication.instance()
            if _ is None:
                import threading

                if threading.current_thread() is threading.main_thread():
                    try:
                        _ = QApplication([])
                    except Exception:
                        _ = QCoreApplication([])
                else:
                    raise RuntimeError("QPdfDocument requires a main thread QCoreApplication instance.")
            pdf_doc = QPdfDocument()
            pdf_doc.load(str(path))
            if pdf_doc.status() == QPdfDocument.Status.Ready and pdf_doc.pageCount() > 0:
                total_pages = pdf_doc.pageCount()
                virtual_total = total_pages + max(1, int(total_pages * 0.15))
                for i in range(total_pages):
                    if is_cancelled and is_cancelled():
                        pdf_doc.close()
                        raise OperationCancelledError("Document loading cancelled by user.")
                    sel = pdf_doc.getAllText(i)
                    t = sel.text() if sel else ""
                    if i == 0 and page0_font_text:
                        # Use pypdf font-aware text only if it has italic transitions and no null byte corruption
                        if "\x00" not in page0_font_text and "\n\n" in page0_font_text and len(page0_font_text) >= len(t) * 0.8:
                            t = page0_font_text
                    if i == 0 and total_pages > 1 and _is_publisher_download_cover(t):
                        continue
                    if t:
                        if "\x00" in t:
                            t = t.replace("\x00", " ")
                        parts.append(t)
                    if progress_callback is not None:
                        progress_callback(i + 1, virtual_total)
                pdf_doc.close()
                used_qtpdf = True
        except OperationCancelledError:
            raise
        except Exception:
            parts = []
            used_qtpdf = False

        # Fallback to pypdf if QPdfDocument is unavailable or failed
        if not used_qtpdf:
            try:
                try:
                    import logging
                    logging.getLogger("pypdf").setLevel(logging.ERROR)
                    import pypdf
                except (ImportError, ModuleNotFoundError) as e:
                    raise DocumentReadError(f"pypdf is required to read PDF documents: {e}") from e

                reader = pypdf.PdfReader(str(path))
                if reader.is_encrypted:
                    raise DocumentReadError("PDF is encrypted and cannot be read.")
                total_pages = len(reader.pages)
                virtual_total = total_pages + max(1, int(total_pages * 0.15))
                for i, page in enumerate(reader.pages):
                    if is_cancelled and is_cancelled():
                        raise OperationCancelledError("Document loading cancelled by user.")
                    try:
                        if i == 0:
                            t = page0_font_text or _extract_page_with_font_boundaries(page)
                        else:
                            t = page.extract_text() or ""
                    except Exception:
                        t = ""
                    if i == 0 and total_pages > 1 and _is_publisher_download_cover(t):
                        continue
                    if t:
                        if "\x00" in t:
                            t = t.replace("\x00", " ")
                        parts.append(t)
                    if progress_callback is not None:
                        progress_callback(i + 1, virtual_total)
            except OperationCancelledError:
                raise
            except DocumentReadError:
                raise
            except Exception as e:
                raise DocumentReadError(f"Failed to read PDF: {e}") from e

        raw = "\n\n".join(parts)

        if not raw or not raw.strip():
            raise NoTextExtractedError(
                "No readable text found in PDF. It may be a scanned document without a text layer (OCR is not supported)."
            )

        if is_cancelled and is_cancelled():
            raise OperationCancelledError("Document loading cancelled by user.")

        def _unwrap_progress(step: int, total_steps: int) -> None:
            if progress_callback is not None and total_steps > 0:
                base = total_pages
                span = max(1, virtual_total - total_pages)
                current = base + int((step / total_steps) * span * 0.85)
                progress_callback(min(current, virtual_total - 1), virtual_total)

        raw = unwrap_pdf_text(raw, is_cancelled=is_cancelled, progress_callback=_unwrap_progress)
        if progress_callback is not None:
            progress_callback(total_pages + max(1, int((virtual_total - total_pages) * 0.9)), virtual_total)

        cleaned, warnings = normalize_text(raw)
        if not cleaned.strip():
            raise NoTextExtractedError(
                "No readable text found in PDF. It may be a scanned document without a text layer (OCR is not supported)."
            )

        if is_cancelled and is_cancelled():
            raise OperationCancelledError("Document loading cancelled by user.")

        if progress_callback is not None:
            progress_callback(virtual_total, virtual_total)

        paragraphs = split_paragraphs(cleaned)
        detector = HeuristicDetector()
        lang = detector.detect(cleaned)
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
