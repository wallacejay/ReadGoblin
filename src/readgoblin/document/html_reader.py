"""
HTML (.html, .htm) document reader using Python's standard html.parser.

Strips scripts, styles, and navigational elements, preserving structural paragraphs,
headings, and decoded text entities for speech synthesis.
"""

from __future__ import annotations

import html
import pathlib
from collections.abc import Callable
from html.parser import HTMLParser

from readgoblin.app.errors import DocumentReadError, NoTextExtractedError, OperationCancelledError
from readgoblin.document.base import Document, ExtractedDocument
from readgoblin.text.language import HeuristicDetector
from readgoblin.text.normalize import normalize_text, split_paragraphs


class _HTMLContentExtractor(HTMLParser):
    """
    SAX-style HTML parser extracting headings and paragraph chunks.
    Ignores scripts, styling, navigation, and page chrome while preserving article/section headers.
    """

    ALWAYS_IGNORABLE_TAGS = {"head", "title", "script", "style", "noscript", "svg", "nav", "footer"}
    CONTAINER_TAGS = {"article", "main", "section"}
    IGNORABLE_TAGS = ALWAYS_IGNORABLE_TAGS | {"header"}

    BLOCK_TAGS = {
        "p",
        "div",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "li",
        "blockquote",
        "pre",
        "article",
        "section",
        "main",
        "br",
        "hr",
    }
    HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self, ignore_site_chrome: bool = True) -> None:
        super().__init__()
        self.ignore_site_chrome = ignore_site_chrome
        self._ignorable_stack: list[str] = []
        self._container_stack: list[str] = []
        self.current_chunk: list[str] = []
        self.chunks: list[str] = []
        self.headings: list[str] = []
        self.current_heading: list[str] | None = None

    @property
    def ignore_depth(self) -> int:
        return len(self._ignorable_stack)

    def _is_ignorable(self, tag_lower: str) -> bool:
        if tag_lower in self.ALWAYS_IGNORABLE_TAGS:
            return True
        if tag_lower == "header":
            if not self.ignore_site_chrome:
                return False  # In EPUB mode, header is always kept (chapter titles)
            # In HTML mode, header is ignored at site level and kept inside containers (article/section/main)
            return len(self._container_stack) == 0
        return False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_lower = tag.lower()
        if self._is_ignorable(tag_lower):
            self._ignorable_stack.append(tag_lower)
            return

        if self._ignorable_stack:
            return

        if tag_lower in self.CONTAINER_TAGS:
            self._container_stack.append(tag_lower)
            self._flush_chunk()
        elif tag_lower in self.HEADING_TAGS:
            self._flush_chunk()
            self.current_heading = []
        elif tag_lower in self.BLOCK_TAGS:
            self._flush_chunk()

    def handle_endtag(self, tag: str) -> None:
        tag_lower = tag.lower()
        if tag_lower in self._ignorable_stack:
            while self._ignorable_stack:
                popped = self._ignorable_stack.pop()
                if popped == tag_lower:
                    break
            return

        if tag_lower in self.CONTAINER_TAGS and tag_lower in self._container_stack or tag_lower == "body":
            self._ignorable_stack.clear()

        if self._ignorable_stack:
            return

        if tag_lower in self.CONTAINER_TAGS:
            if tag_lower in self._container_stack:
                idx = len(self._container_stack) - 1 - self._container_stack[::-1].index(tag_lower)
                self._container_stack = self._container_stack[:idx]
            self._flush_chunk()
        elif tag_lower in self.HEADING_TAGS:
            if self.current_heading is not None:
                heading_text = " ".join(self.current_heading).strip()
                if heading_text:
                    self.headings.append(heading_text)
                    self.chunks.append(heading_text)
                self.current_heading = None
        elif tag_lower in self.BLOCK_TAGS:
            self._flush_chunk()

    def handle_data(self, data: str) -> None:
        if self._ignorable_stack:
            return
        cleaned = data.strip()
        if not cleaned:
            return
        unescaped = html.unescape(data)
        if self.current_heading is not None:
            self.current_heading.append(unescaped)
        else:
            self.current_chunk.append(unescaped)

    def _flush_chunk(self) -> None:
        if self.current_chunk:
            text = " ".join(self.current_chunk).strip()
            if text:
                self.chunks.append(text)
            self.current_chunk = []

    def get_text(self) -> str:
        self._flush_chunk()
        return "\n\n".join(self.chunks)


class HtmlReader:
    """
    Document reader for HTML files (.html, .htm).

    Purpose:
        Extracts human-readable body text, strips markup/scripts, and preserves
        structural heading navigation without external dependencies.
    """

    supported_extensions = {".html", ".htm"}

    def can_read(self, path: str | pathlib.Path) -> bool:
        return pathlib.Path(path).suffix.lower() in self.supported_extensions

    def read(
        self,
        path: str | pathlib.Path,
        progress_callback: Callable[[int, int], None] | None = None,
        is_cancelled: Callable[[], bool] | None = None,
        ignore_site_chrome: bool = True,
    ) -> ExtractedDocument:
        path = pathlib.Path(path)
        doc = Document.from_path(path)

        raw_content = ""
        # Try common offline encodings
        for enc in ("utf-8", "utf-8-sig", "latin-1", "cp1252"):
            try:
                raw_content = path.read_text(encoding=enc)
                break
            except (UnicodeDecodeError, OSError):
                continue

        if not raw_content:
            try:
                raw_bytes = path.read_bytes()
                raw_content = raw_bytes.decode("utf-8", errors="replace")
            except Exception as e:
                raise DocumentReadError(f"Failed to read HTML file: {e}") from e

        if is_cancelled and is_cancelled():
            raise OperationCancelledError("Document loading cancelled by user.")
        if progress_callback:
            progress_callback(1, 2)

        try:
            parser = _HTMLContentExtractor(ignore_site_chrome=ignore_site_chrome)
            parser.feed(raw_content)
            raw_text = parser.get_text()
            extracted_headings = parser.headings
        except Exception as e:
            raise DocumentReadError(f"HTML parsing failed: {e}") from e

        if is_cancelled and is_cancelled():
            raise OperationCancelledError("Document loading cancelled by user.")
        if progress_callback:
            progress_callback(2, 2)

        if not raw_text.strip():
            raise NoTextExtractedError("No readable text found in HTML file.")

        cleaned, warnings = normalize_text(raw_text)
        paragraphs = split_paragraphs(cleaned)
        if not paragraphs:
            raise NoTextExtractedError("No readable paragraphs found in HTML file.")

        heading_chunks = []
        aligned_headings = []
        search_idx = 0
        for h in extracted_headings:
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
