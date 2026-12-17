"""
Rich Text Format (.rtf) shared parsing, tokenization, and decoding utilities.

Provides a unified stack-based state machine for extracting plain text and styled HTML
without external dependencies, correctly handling unicode code points (\\uN), CP1252 hex escapes (\\'xx),
ignorable destination groups, and formatting runs.
"""

from __future__ import annotations

import html
import pathlib
import re
from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum, auto

# Destination groups that should be discarded entirely (they don't contain document body text)
IGNORABLE_DESTINATIONS = {
    "fonttbl",
    "colortbl",
    "stylesheet",
    "info",
    "pict",
    "header",
    "footer",
    "headerl",
    "headerr",
    "footerl",
    "footerr",
    "pntext",
    "xmlopen",
    "latentstyles",
    "generator",
    "annotation",
    "author",
    "operator",
}

_RTF_PATTERN = re.compile(
    r"\\([*a-zA-Z]+)(-?\d+)? ?|\\\'([0-9a-fA-F]{2})|\\([{}\\\n\r])|([{}])|([^\\{}]+)"
)


class RtfTokenType(Enum):
    TEXT = auto()
    LINE_BREAK = auto()
    PARAGRAPH_BREAK = auto()
    TAB = auto()


@dataclass(slots=True)
class RtfToken:
    type: RtfTokenType
    text: str = ""
    is_bold: bool = False
    is_italic: bool = False


def read_rtf_content(path: str | pathlib.Path) -> str:
    """
    Read RTF file content attempting standard encodings with ASCII fallback.

    Args:
        path: Path to the target RTF document.

    Returns:
        String content of the document.
    """
    p = pathlib.Path(path)
    for enc in ("ascii", "cp1252", "latin-1", "utf-8"):
        try:
            return p.read_text(encoding=enc)
        except (UnicodeDecodeError, OSError):
            continue
    return p.read_bytes().decode("ascii", errors="replace")


def tokenize_rtf(raw_rtf: str) -> Iterator[RtfToken]:
    """
    Tokenize an RTF string into semantic text and layout tokens.

    Maintains group scoping with a state stack and automatically suppresses
    ignorable destinations (fonts, styles, generator info, headers, etc.).
    """
    stack: list[dict] = []
    current_state = {"ignorable": False, "b": False, "i": False, "uc": 1}

    pos = 0
    length = len(raw_rtf)

    while pos < length:
        match = _RTF_PATTERN.match(raw_rtf, pos)
        if not match:
            pos += 1
            continue

        pos = match.end()
        word, param, hex_byte, escaped_char, group_char, plain_text = match.groups()

        if group_char == "{":
            stack.append(dict(current_state))
        elif group_char == "}":
            if stack:
                current_state = stack.pop()
        elif escaped_char:
            if not current_state["ignorable"]:
                if escaped_char in ("\n", "\r"):
                    yield RtfToken(RtfTokenType.LINE_BREAK)
                else:
                    yield RtfToken(
                        RtfTokenType.TEXT,
                        text=escaped_char,
                        is_bold=current_state["b"],
                        is_italic=current_state["i"],
                    )
        elif hex_byte:
            if not current_state["ignorable"]:
                try:
                    char = bytes.fromhex(hex_byte).decode("cp1252", errors="replace")
                    yield RtfToken(
                        RtfTokenType.TEXT,
                        text=char,
                        is_bold=current_state["b"],
                        is_italic=current_state["i"],
                    )
                except Exception:
                    pass
        elif plain_text:
            if not current_state["ignorable"]:
                yield RtfToken(
                    RtfTokenType.TEXT,
                    text=plain_text,
                    is_bold=current_state["b"],
                    is_italic=current_state["i"],
                )
        elif word:
            word_lower = word.lower()
            if word_lower == "*":
                # Special destination marker, e.g. {\*\generator ...}
                current_state["ignorable"] = True
            elif word_lower in IGNORABLE_DESTINATIONS:
                current_state["ignorable"] = True
            elif word_lower == "b":
                current_state["b"] = (param != "0")
            elif word_lower == "i":
                current_state["i"] = (param != "0")
            elif word_lower in ("par", "sect"):
                if not current_state["ignorable"]:
                    yield RtfToken(RtfTokenType.PARAGRAPH_BREAK)
            elif word_lower == "line":
                if not current_state["ignorable"]:
                    yield RtfToken(RtfTokenType.LINE_BREAK)
            elif word_lower == "tab":
                if not current_state["ignorable"]:
                    yield RtfToken(RtfTokenType.TAB)
            elif word_lower == "uc":
                try:
                    current_state["uc"] = int(param) if param is not None else 1
                except ValueError:
                    pass
            elif word_lower == "u":
                if not current_state["ignorable"]:
                    try:
                        code = int(param) if param is not None else 0
                        if code < 0:
                            code += 65536
                        yield RtfToken(
                            RtfTokenType.TEXT,
                            text=chr(code),
                            is_bold=current_state["b"],
                            is_italic=current_state["i"],
                        )
                    except Exception:
                        pass
                    # Skip uc fallback characters per RTF 1.5+ specification
                    skip_count = current_state.get("uc", 1)
                    while skip_count > 0 and pos < length:
                        if raw_rtf[pos : pos + 2] == "\\'" and pos + 4 <= length and all(
                            c in "0123456789abcdefABCDEF" for c in raw_rtf[pos + 2 : pos + 4]
                        ):
                            pos += 4
                            skip_count -= 1
                        elif raw_rtf[pos] == "\\" and pos + 1 < length and raw_rtf[pos + 1] in r"{}\\":
                            pos += 2
                            skip_count -= 1
                        elif raw_rtf[pos] in "{}":
                            break
                        elif raw_rtf[pos] in ("\r", "\n"):
                            pos += 1
                        else:
                            pos += 1
                            skip_count -= 1


def parse_rtf_to_text(raw_rtf: str) -> str:
    """
    Extract clean plain text from raw RTF markup.

    Reconstructs line breaks, paragraph structure, and decodes unicode code points
    and CP1252 escapes while omitting ignorable formatting and font definitions.
    """
    out: list[str] = []
    for token in tokenize_rtf(raw_rtf):
        if token.type == RtfTokenType.TEXT:
            out.append(token.text)
        elif token.type in (RtfTokenType.LINE_BREAK, RtfTokenType.PARAGRAPH_BREAK):
            out.append("\n")
        elif token.type == RtfTokenType.TAB:
            out.append("\t")
    return "".join(out)


def parse_rtf_to_html(raw_rtf: str) -> str:
    """
    Convert RTF markup into styled semantic HTML elements for preview display.

    Encodes text with HTML escaping, preserves bold and italic spans, and maps
    RTF line and paragraph breaks into semantic <br> and <br><br> tags.
    """
    out: list[str] = []
    text_buf: list[str] = []
    buf_bold = False
    buf_italic = False

    def flush_buf() -> None:
        if not text_buf:
            return
        joined = "".join(text_buf)
        escaped = html.escape(joined)
        if buf_bold and buf_italic:
            escaped = f"<b><i>{escaped}</i></b>"
        elif buf_bold:
            escaped = f"<b>{escaped}</b>"
        elif buf_italic:
            escaped = f"<i>{escaped}</i>"
        out.append(escaped)
        text_buf.clear()

    for token in tokenize_rtf(raw_rtf):
        if token.type == RtfTokenType.TEXT:
            if text_buf and (token.is_bold != buf_bold or token.is_italic != buf_italic):
                flush_buf()
            buf_bold = token.is_bold
            buf_italic = token.is_italic
            text_buf.append(token.text)
        else:
            flush_buf()
            if token.type == RtfTokenType.LINE_BREAK:
                out.append("<br>")
            elif token.type == RtfTokenType.PARAGRAPH_BREAK:
                out.append("<br><br>")
            elif token.type == RtfTokenType.TAB:
                out.append("&nbsp;&nbsp;&nbsp;&nbsp;")

    flush_buf()
    return "".join(out)
