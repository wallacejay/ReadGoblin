"""What the speech sanitizer knows about the whole document, beyond the sentence it is reading.

Purpose:
    ``sanitize_for_tts`` reads one sentence at a time, but some decisions need the whole document. A
    superscript citation that lost its formatting in extraction ('tissue32') looks like an identifier
    ('log10', 'base64') in a single sentence; across a document, citations stand out because their
    numbers first appear in increasing order. ``profile_text`` computes that once per document and the
    sanitizer reads it like the active reading options.

Data:
    ``glued_note_numbers``: the document has superscript citations glued to words, so a single
    number glued to a word is dropped too. ``keep_tokens``: word+number tokens that appear more than
    once in the document (identifiers and formulas such as 'cosh2' or 'tadp20'), never dropped.

This module must stay free of Qt.
"""

from __future__ import annotations

import itertools
import re
import threading
from dataclasses import dataclass

# A number of one to three digits glued after a word of three or more lower-case letters.
_GLUED = re.compile(r"(?<![\w-])([A-ZÀ-ÖØ-Þ]?[a-zß-öø-ÿ]{3,})(\d{1,3})(?=[\s.,;:)]|$)")
# Function names followed by an exponent or a base ('cos2', 'log10') and common technical identifiers are
# notation, never citations.
MATH_FUNCTIONS = frozenset({
    "sin", "cos", "tan", "cot", "sec", "csc", "sinh", "cosh", "tanh", "coth", "sech", "csch",
    "arcsin", "arccos", "arctan", "log", "exp", "det", "max", "min", "lim", "arg",
    # Common technical identifiers: 'python3', 'sha256', 'base64', 'utf8', 'html5', 'ipv6', 'win32'.
    "python", "sha", "base", "utf", "html", "ipv", "win",
})
_MIN_NOTES = 8  # distinct glued numbers needed before a document counts as citing this way
_MIN_INCREASING = 0.6  # share of first appearances that increase, as citation numbers do


@dataclass(frozen=True)
class DocumentProfile:
    """Document-wide facts the sanitizer uses (hashable: it is part of the sanitize cache key)."""

    glued_note_numbers: bool = False
    keep_tokens: frozenset[str] = frozenset()


NEUTRAL = DocumentProfile()


def profile_text(text: str) -> DocumentProfile:
    """Return the profile of a document from its full text."""
    counts: dict[str, int] = {}
    first_seen: list[int] = []
    seen: set[int] = set()
    for m in _GLUED.finditer(text or ""):
        word, number = m.group(1), m.group(2)
        if word.lower() in MATH_FUNCTIONS:
            continue
        token = m.group(0)
        counts[token] = counts.get(token, 0) + 1
        value = int(number)
        if value not in seen:
            seen.add(value)
            first_seen.append(value)
    keep = frozenset(t for t, n in counts.items() if n > 1)
    if len(first_seen) < _MIN_NOTES:
        return DocumentProfile(False, keep)
    increasing = sum(1 for a, b in itertools.pairwise(first_seen) if b > a) / (len(first_seen) - 1)
    return DocumentProfile(increasing >= _MIN_INCREASING, keep)


_lock = threading.Lock()
_active = NEUTRAL


def set_document_profile(profile: DocumentProfile) -> None:
    """Make ``profile`` the one used when ``sanitize_for_tts`` is not given one (the open document's)."""
    global _active
    with _lock:
        _active = profile


def get_document_profile() -> DocumentProfile:
    """Return the open document's profile (``NEUTRAL`` when no document is open)."""
    with _lock:
        return _active
