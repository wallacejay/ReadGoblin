"""Detect paragraphs that narration may skip on request (reference lists, author affiliations).

Detection works on the structured paragraph list and never edits it: the document stays intact and
complete on screen, and the playback layer simply stays silent over the returned indices.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

_REFERENCES_WORDS = (
    r"references?(?:\s+and\s+notes)?|bibliography|literature\s+cited|works\s+cited"
    r"|referencias(?:\s+bibliogr[aá]ficas)?|bibliograf[ií]a|obras\s+citadas"
    # fr / de / it / pt (bibliografia is covered above)
    r"|r[ée]f[ée]rences(?:\s+bibliographiques)?|bibliographie|literatur(?:verzeichnis|angaben)?|quellen(?:verzeichnis)?"
    r"|riferimenti(?:\s+bibliografici)?|refer[êe]ncias(?:\s+bibliogr[áa]ficas)?"
)
_REFERENCES_HEADING = re.compile(rf"(?i)^\W*(?:\d+\.?\s*|[ivx]+\.\s*)?({_REFERENCES_WORDS})\W*$")
# The same heading glued to the first entry of the list: "Literatur Muster, A.: Grundlagen ..., Berlin 1979"
_REFERENCES_HEADING_PREFIX = re.compile(rf"(?i)^\W*(?:{_REFERENCES_WORDS})\s+(?=\S)")
_YEAR = re.compile(r"\b(?:1[6-9]|20)\d\d\b")
_JOURNAL_MARK = re.compile(
    r"\b(?:Phys\.|Rev\.|Lett\.|J\.|Proc\.|Ann\.|Opt\.|Chem\.|Commun\.|Nature|Science|arXiv|et al\.|Trans\.|"
    r"Mod\.|Appl\.|Math\.|Theor\.|Europhys|EPL|Eur\.|Nucl\.|Mol\.)"
)
_NUMBERED_ENTRY = re.compile(r"^\s*(?:\[\d{1,3}\]|\d{1,3}\.\s+[A-Z])")
# Humanities-style entries: "Surname, R.M.: Title, City 1979" (author first, then a colon) and "City: Publisher, 1985".
# (", City 1979" alone is not used: it cannot be told apart from an author-year citation such as ", Nida 1963".)
_BOOK_AUTHOR = re.compile(r"^\s*[A-ZÀ-ÖØ-Þ][a-zß-öø-ÿ'\-]+,\s*(?:[A-ZÀ-ÖØ-Þ]\.\s*){1,3}(?:\([^)]{1,20}\))?:")
_BOOK_MARK = re.compile(
    r"\b[A-ZÀ-ÖØ-Þ][a-zß-öø-ÿ]+(?:/[A-ZÀ-ÖØ-Þ][a-zß-öø-ÿ]+(?:\s[A-ZÀ-ÖØ-Þ][a-zß-öø-ÿ]+)?)?:\s+[A-ZÀ-ÖØ-Þ][\w&.'\- ]{2,40}?,\s*(?:1[6-9]|20)\d\d\b"
)
# A line that is only a journal reference, with no authors and no prose: "Opt. Lett. 26, 1891 (2001)."
# (Margin notes in some books; an isolated citation with authors is still read.)
_BARE_JOURNAL_REF = re.compile(
    r"^\s*(?:[A-Z][A-Za-z]{0,12}\.?\s+){1,5}\d{1,4},\s*[A-Z]?\d{1,7}(?:[-–]\d{1,7})?\s*\((?:1[6-9]|20)\d\d\)\.?\s*$"
)

_AFFILIATION_WORDS = re.compile(
    r"(?i)\b(?:department|dept\.|departamento|university|universidad|universit[äéa]t?|université|università|"
    r"institute|instituto|institut|laborator(?:y|io|ies)|school of|faculty|facultad|college|centre|center for|"
    r"centro de|cnrs|max[- ]planck|academy of sciences|national laboratory|hospital)\b"
)
_CONTACT_LINE = re.compile(
    r"(?i)^\s*(?:\*|†|‡)?\s*(?:(?:corresponding author|correspondence|e-?mail|email|contact)\s*[:.,;\-–]|\(received\b)"
)


def looks_like_reference_entry(paragraph: str) -> bool:
    """True when a paragraph reads as bibliography (numbered entry, or several years + journal markers)."""
    if (_NUMBERED_ENTRY.match(paragraph) or _BOOK_AUTHOR.match(paragraph)) and _YEAR.search(paragraph):
        return True
    years = len(_YEAR.findall(paragraph))
    marks = len(_JOURNAL_MARK.findall(paragraph)) + len(_BOOK_MARK.findall(paragraph))
    return (years >= 1 and marks >= 2) or (years >= 3 and marks >= 1)


def find_reference_paragraphs(
    paragraphs: Sequence[str], headings: Sequence[str] = (), heading_chunks: Sequence[int] = ()
) -> set[int]:
    """Indices of paragraphs belonging to the bibliography.

    A 'References'-style heading starts the section, which runs to the next heading (or the end).
    Dense clusters of bibliographic paragraphs (at least three, 35% density) are also skipped, heading or not,
    as are a reference heading glued to its first entry and lines that are only a journal reference.
    """
    skipped: set[int] = set()
    for i, text in enumerate(paragraphs):
        prefix = _REFERENCES_HEADING_PREFIX.match(text)
        if prefix and looks_like_reference_entry(text[prefix.end():]):
            skipped.add(i)
        elif len(text) <= 120 and _BARE_JOURNAL_REF.match(text):
            skipped.add(i)
    heading_positions = sorted(set(heading_chunks))
    for title, start in zip(headings, heading_chunks, strict=False):
        if not (0 <= start < len(paragraphs)) or not _REFERENCES_HEADING.match(title):
            continue
        # Never let a mid-document 'References' heading swallow a long tail of non-bibliographic text
        end = next((h for h in heading_positions if h > start), len(paragraphs))
        skipped.update(range(start + 1, end))
    # Bibliographies with or without a heading: dense clusters of bibliographic paragraphs
    hits = [i for i, text in enumerate(paragraphs) if looks_like_reference_entry(text)]
    cluster: list[int] = []
    for i in [*hits, None]:
        if cluster and (i is None or i - cluster[-1] > 4):
            span = cluster[-1] - cluster[0] + 1
            if len(cluster) >= 3 and len(cluster) / span >= 0.35:
                skipped.update(range(cluster[0], cluster[-1] + 1))
            cluster = []
        if i is not None:
            cluster.append(i)
    return skipped


_AUTHOR_NAME = re.compile(r"(?:[A-Z]\.[\s-]*){1,3}[^\W\d_]+(?:[- ][A-Z][^\W\d_]+)?,?\*?\d{0,3}(?:,\d{1,3})*")


def looks_like_author_list(paragraph: str) -> bool:
    """Long run of 'M. G. Surname,16' names, typical of collaboration author lists."""
    text = paragraph.strip()
    if len(text) < 200:
        return False
    matches = _AUTHOR_NAME.findall(text)
    return len(matches) >= 8 and sum(len(m) for m in matches) >= 0.5 * len(text)


def _capitalised_ratio(text: str) -> float:
    words = text.split()
    return sum(1 for w in words if w[:1].isupper() or w[:1].isdigit()) / len(words) if words else 0.0


def _looks_like_affiliation(paragraph: str) -> bool:
    text = paragraph.strip()
    if _CONTACT_LINE.match(text) and len(text) < 300:
        return True
    if looks_like_author_list(text):
        return True
    if _capitalised_ratio(text) >= 0.5 and len(text) > 150 and len(_AFFILIATION_WORDS.findall(text)) >= 3:
        return True  # merged multi-affiliation block ('1 Department of ..., 2 Institute of ...')
    words = text.split()
    if not (3 <= len(words) <= 60) or len(text) > 500 or not _AFFILIATION_WORDS.search(text):
        return False
    capitalised = sum(1 for w in words if w[:1].isupper() or w[:1].isdigit())
    return capitalised / len(words) >= 0.5 and not text.endswith(". ")


def find_affiliation_paragraphs(
    paragraphs: Sequence[str], headings: Sequence[str] = (), heading_chunks: Sequence[int] = ()
) -> set[int]:
    """Indices of author-affiliation and contact paragraphs in the front matter (before the first heading)."""
    first_heading = min((h for h in heading_chunks if h > 0), default=None)
    limit = min(first_heading if first_heading is not None else 12, 200, len(paragraphs))
    found = {i for i in range(limit) if _looks_like_affiliation(paragraphs[i])}
    # Wrapped blocks leave short fragments between detected paragraphs: fill small gaps of capitalised text
    ordered = sorted(found)
    for a, b in zip(ordered, ordered[1:], strict=False):
        gap = range(a + 1, b)
        if 0 < len(gap) <= 2 and all(
            len(paragraphs[i]) < 900 and _capitalised_ratio(paragraphs[i]) >= 0.4 for i in gap
        ):
            found.update(gap)
    return found


_CAPTION_START = re.compile(
    r"(?i)^\s*(?:fig(?:ure|ura)?s?|table|tabla|cuadro|scheme|esquema|gr[aá]fico|chart|plate|lámina)\.?\s*"
    r"(?:[A-Z]?\d+(?:\.\d+)?[A-Za-z]?|[IVX]+)\s*[.:|\-–—]"
)
_NUMERIC_TOKEN = re.compile(r"^[\d.,±+\-−–()%/eE:×·]+$")


def find_caption_paragraphs(paragraphs: Sequence[str]) -> set[int]:
    """Indices of figure/table caption paragraphs ('Figure 3. …', 'Tabla 2: …')."""
    return {i for i, text in enumerate(paragraphs) if _CAPTION_START.match(text)}


def looks_like_data_block(paragraph: str) -> bool:
    """True for tabular or numeric-dominated blocks whose cells would be read as loose numbers."""
    lines = [l for l in paragraph.split("\n") if l.strip()]
    tokens = paragraph.split()
    if len(tokens) < 8:
        return False
    numeric = sum(1 for t in tokens if _NUMERIC_TOKEN.match(t) and any(c.isdigit() for c in t))
    if numeric / len(tokens) >= 0.6:
        return True
    # Several short rows that each hold numbers (a table printed row by row)
    rows = [l for l in lines if len(l.split()) >= 3 and sum(c.isdigit() for c in l) >= 3]
    return len(lines) >= 4 and len(rows) / len(lines) >= 0.7 and max(len(l) for l in lines) < 90


def find_data_table_paragraphs(paragraphs: Sequence[str]) -> set[int]:
    """Indices of paragraphs that hold table data or long runs of numbers."""
    return {i for i, text in enumerate(paragraphs) if looks_like_data_block(text)}
