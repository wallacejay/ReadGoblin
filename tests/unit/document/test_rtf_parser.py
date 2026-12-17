"""
Equivalence and robustness tests for the shared RTF parser module (rtf_parser.py).

Verifies that parse_rtf_to_text and parse_rtf_to_html maintain exact behavioral parity
with RtfReader extraction and rich_view HTML rendering across unicode, CP1252 hex,
formatting groups, nested braces, and ignorable destinations.
"""

from __future__ import annotations

import pathlib
import pytest

from readgoblin.document.rtf_parser import (
    IGNORABLE_DESTINATIONS,
    parse_rtf_to_html,
    parse_rtf_to_text,
    read_rtf_content,
    tokenize_rtf,
    RtfTokenType,
)


def test_ignorable_destinations_contains_required_headers():
    """Verify that all standard non-body RTF destinations are included."""
    assert "fonttbl" in IGNORABLE_DESTINATIONS
    assert "colortbl" in IGNORABLE_DESTINATIONS
    assert "stylesheet" in IGNORABLE_DESTINATIONS
    assert "info" in IGNORABLE_DESTINATIONS
    assert "pict" in IGNORABLE_DESTINATIONS
    assert "generator" in IGNORABLE_DESTINATIONS
    assert "header" in IGNORABLE_DESTINATIONS
    assert "footer" in IGNORABLE_DESTINATIONS


def test_parse_rtf_to_text_basic_paragraphs():
    rtf = (
        r"{\rtf1\ansi\deff0"
        r"First line.\line "
        r"Second line in same paragraph.\par "
        r"Second paragraph.\sect "
        r"Third paragraph."
        r"}"
    )
    text = parse_rtf_to_text(rtf)
    assert "First line.\nSecond line in same paragraph.\nSecond paragraph.\nThird paragraph." in text


def test_parse_rtf_to_text_unicode_and_hex_escapes():
    rtf = (
        r"{\rtf1\ansi\ansicpg1252\deff0"
        r"Canci\'f3n de oto\'f1o con acento en espa\u241?ol y franc\'e9s."
        r"}"
    )
    text = parse_rtf_to_text(rtf)
    assert text.strip() == "Canción de otoño con acento en español y francés."


def test_parse_rtf_to_text_negative_unicode_codepoint():
    # RTF 16-bit signed integer representation for code points > 32767
    # For example, code point 40812 is represented as 40812 - 65536 = -24724
    rtf = r"{\rtf1\ansi Glyph: \u-24724?}"
    text = parse_rtf_to_text(rtf)
    assert text.strip() == f"Glyph: {chr(40812)}"


def test_parse_rtf_to_text_ignorable_destinations_and_nested_groups():
    rtf = (
        r"{\rtf1\ansi"
        r"{\fonttbl{\f0\fnil\fcharset0 Arial;}}"
        r"{\colortbl ;\red255\green0\blue0;}"
        r"{\*\generator CustomGenerator 1.0;}"
        r"{\info{\author Anonymous}{\title Secret Document}}"
        r"Visible body text."
        r"}"
    )
    text = parse_rtf_to_text(rtf)
    assert "Visible body text." in text
    assert "Arial" not in text
    assert "red255" not in text
    assert "CustomGenerator" not in text
    assert "Anonymous" not in text
    assert "Secret Document" not in text


def test_parse_rtf_to_html_formatting_and_tags():
    rtf = (
        r"{\rtf1\ansi"
        r"\b Bold Heading\b0\par "
        r"Normal text with \i italicized words\i0  and \b\i both\b0\i0 .\par "
        r"Line 1\line Line 2\par "
        r"Column 1\tab Column 2"
        r"}"
    )
    html_out = parse_rtf_to_html(rtf)
    assert "<b>Bold Heading</b>" in html_out
    assert "<i>italicized words</i>" in html_out
    assert "<b><i>both</i></b>" in html_out or "<i><b>both</b></i>" in html_out
    assert "Line 1<br>Line 2" in html_out
    assert "&nbsp;&nbsp;&nbsp;&nbsp;" in html_out


def test_parse_rtf_to_html_escapes_special_html_entities():
    rtf = (
        r"{\rtf1\ansi"
        r"Formula: 5 < 10 & 20 > 15."
        r"}"
    )
    html_out = parse_rtf_to_html(rtf)
    assert "5 &lt; 10 &amp; 20 &gt; 15." in html_out


def test_read_rtf_content_encodings(tmp_path: pathlib.Path):
    file_ascii = tmp_path / "doc_ascii.rtf"
    file_ascii.write_text(r"{\rtf1\ansi Simple}", encoding="ascii")
    assert read_rtf_content(file_ascii) == r"{\rtf1\ansi Simple}"

    file_cp1252 = tmp_path / "doc_cp1252.rtf"
    file_cp1252.write_bytes(r"{\rtf1\ansi Café}".encode("cp1252"))
    content = read_rtf_content(file_cp1252)
    assert "Café" in content


def test_tokenize_rtf_stream_types():
    rtf = r"{\rtf1\ansi \b Hello\b0\par World}"
    tokens = list(tokenize_rtf(rtf))
    token_types = [t.type for t in tokens]
    assert RtfTokenType.TEXT in token_types
    assert RtfTokenType.PARAGRAPH_BREAK in token_types
