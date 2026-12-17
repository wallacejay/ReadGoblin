"""
Markdown (.md) document reader.

Strips inline markdown formatting (bold, italics, links, code spans),
identifies ATX-style headings (`#` through `######`), and extracts readable paragraphs.
"""

from __future__ import annotations

import pathlib
import re
from collections.abc import Callable

from readgoblin.app.errors import DocumentReadError, NoTextExtractedError, OperationCancelledError
from readgoblin.document.base import Document, ExtractedDocument
from readgoblin.text.language import HeuristicDetector
from readgoblin.text.normalize import normalize_text

HTML_TAG_RE = re.compile(
    r"</?(?:br|p|div|span|b|i|em|strong|a|img|sup|sub|u|s|ul|ol|li|h[1-6]|table|tr|td|th|hr|kbd|mark|small|details|summary)(?:\s+[^>]*)?/?>",
    re.IGNORECASE,
)


def _clean_inline(text: str) -> str:
    """
    Remove inline Markdown syntax elements and HTML markup from a line of text.

    Purpose:
        Strips backticks, bold/italic asterisks, underscores, link URLs, and known HTML tags
        so the text reads cleanly without Markdown symbols being spoken by TTS, while
        preserving inequality operators ('x < y and y > z') and autolinks ('<https://...>').

    Usage:
        plain = _clean_inline("Check out [Google](https://google.com) and `code`.")

    Args:
        text: Raw Markdown text line.

    Returns:
        Clean plain text with inline syntax stripped.
    """
    text = HTML_TAG_RE.sub(" ", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"\*([^*]+)\*", r"\1", text)
    text = re.sub(r"__([^_]+)__", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return " ".join(text.split())


def markdown_to_text(md: str) -> str:
    """
    Convert a Markdown string to plain text using Python markdown or regex fallback.

    Purpose:
        Produces clean textual paragraphs stripped of HTML tags and Markdown markers.

    Usage:
        text = markdown_to_text("# Title\n\nSome **bold** text.")

    Args:
        md: Markdown formatted string.

    Returns:
        Flattened plain text string.
    """
    try:
        import markdown  # type: ignore

        html = markdown.markdown(md)
        html = re.sub(r"<[^>]+>", " ", html)
        html = re.sub(r"\s+", " ", html)
        return html.strip()
    except Exception:
        return _clean_inline(md)


class MarkdownReader:
    """
    Document reader for Markdown (.md) files.

    Purpose:
        Parses Markdown documents, isolating code blocks, recognizing heading levels,
        and extracting natural paragraph chunks for speech synthesis.

    Usage:
        reader = MarkdownReader()
        extracted = reader.read(Path("README.md"))
    """

    supported_extensions = {".md"}

    def can_read(self, path: pathlib.Path) -> bool:
        """
        Check if the file has a .md extension.

        Purpose:
            Validates format compatibility.

        Usage:
            if reader.can_read(path):
                ...

        Args:
            path: Target file path.

        Returns:
            True if path ends with .md, False otherwise.
        """
        return pathlib.Path(path).suffix.lower() == ".md"

    def read(
        self,
        path: str | pathlib.Path,
        progress_callback: Callable[[int, int], None] | None = None,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> ExtractedDocument:
        """
        Extract clean text and headings from a Markdown file.

        Purpose:
            Walks Markdown lines, extracts ATX headings, strips markdown markup,
            normalizes whitespace, and resolves heading-to-chunk indices.

        Usage:
            doc = reader.read("notes.md")

        Args:
            path: Path to the .md file.

        Returns:
            ExtractedDocument containing paragraphs, headings, and language.

        Raises:
            DocumentReadError: If file I/O or UTF-8 decoding fails.
            NoTextExtractedError: If the document is empty or contains no readable text.
        """
        path = pathlib.Path(path)
        doc = Document.from_path(path)
        try:
            raw_md = path.read_text(encoding="utf-8")
        except Exception as e:
            raise DocumentReadError(str(e)) from e
        if not raw_md.strip():
            raise NoTextExtractedError("Document is empty.")

        THEMATIC_BREAK = re.compile(r"^([-*_]\s*){3,}$")
        BULLET_RE = re.compile(r"^[-*+]\s+(.*)")
        NUMBERED_RE = re.compile(r"^(\d{1,3})\.\s+(.*)")

        lines = raw_md.splitlines()
        paragraphs: list[str] = []
        headings: list[str] = []
        in_code = False
        in_list = False
        code_lines: list[str] = []
        current_para_lines: list[str] = []

        def flush_current_para() -> None:
            if current_para_lines:
                text = _clean_inline(" ".join(current_para_lines))
                if text:
                    paragraphs.append(text)
                current_para_lines.clear()

        def flush_code() -> None:
            if code_lines:
                text = "\n".join(code_lines).strip()
                if text:
                    paragraphs.append(text)
                code_lines.clear()

        total_lines = len(lines)
        for idx, line in enumerate(lines):
            if is_cancelled and is_cancelled():
                raise OperationCancelledError("Document loading cancelled by user.")
            if progress_callback and (idx % 100 == 0 or idx == total_lines - 1):
                progress_callback(idx + 1, total_lines)
            stripped = line.strip()
            if stripped.startswith("```"):
                if in_code:
                    flush_code()
                    in_code = False
                else:
                    flush_current_para()
                    in_list = False
                    in_code = True
                continue

            if in_code:
                code_lines.append(line)
                continue

            if not stripped:
                flush_current_para()
                in_list = False
                continue

            # Thematic break (---, ***, ___ or * * *)
            if THEMATIC_BREAK.match(stripped):
                flush_current_para()
                in_list = False
                continue

            # Blockquote
            if stripped.startswith(">"):
                stripped = re.sub(r"^>\s*", "", stripped)
                if not stripped:
                    flush_current_para()
                    in_list = False
                    continue

            # Markdown Table row
            if stripped.startswith("|") and stripped.endswith("|"):
                cells = [c.strip() for c in stripped.strip("|").split("|")]
                if all(re.match(r"^:?-+:?$", c) for c in cells if c):
                    continue  # Table delimiter row e.g. |---|---|
                row_text = ", ".join(c for c in cells if c)
                if row_text:
                    flush_current_para()
                    paragraphs.append(_clean_inline(row_text))
                in_list = False
                continue

            # ATX Heading
            m = re.match(r"^(#{1,6})\s+(.*)", stripped)
            if m:
                flush_current_para()
                in_list = False
                title = _clean_inline(m.group(2))
                if title:
                    paragraphs.append(title)
                    headings.append(title)
                continue

            # Bullet list item
            bm = BULLET_RE.match(stripped)
            if bm:
                flush_current_para()
                in_list = True
                current_para_lines.append(bm.group(1))
                continue

            # Numbered list item
            nm = NUMBERED_RE.match(stripped)
            if nm:
                num = int(nm.group(1))
                if in_list or not current_para_lines or num == 1:
                    flush_current_para()
                    in_list = True
                    current_para_lines.append(nm.group(2))
                    continue
                else:
                    current_para_lines.append(stripped)
                    continue

            # Regular text line
            if in_list:
                if line.startswith("    ") or line.startswith("\t"):
                    current_para_lines.append(stripped)
                else:
                    flush_current_para()
                    in_list = False
                    current_para_lines.append(stripped)
            else:
                current_para_lines.append(stripped)

        flush_current_para()
        flush_code()

        plain = "\n\n".join(paragraphs)
        if not plain.strip():
            raise NoTextExtractedError("No readable text found.")
        cleaned, warnings = normalize_text(plain)
        paragraphs = [p for p in cleaned.split("\n\n") if p]

        heading_chunks: list[int] = []
        aligned_headings: list[str] = []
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
            original_text=raw_md,
            cleaned_text=cleaned,
            paragraphs=paragraphs,
            headings=aligned_headings,
            heading_chunks=heading_chunks,
            reading_order=list(range(len(paragraphs))),
            warnings=warnings,
            detected_language=lang,
            selected_language=lang or "en",
        )
