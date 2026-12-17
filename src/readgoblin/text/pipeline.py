"""
Modular Text Processing Pipeline & Heading Classifier by Scoring.

Purpose:
    Provides a decoupled, 4-stage pipeline for document ingestion, text normalization,
    typographical healing, paragraph reconstruction, and weighted heading classification:
    1. LayoutStage:      Strips publisher watermarks, isolated pagination folios, asterisms,
                         and repairs broken line-level citations, brackets, and equation tags.
    2. ParagraphStage:   Reconstructs natural paragraphs from disjointed lines and multi-column
                         page blocks while preserving poetic stanzas and aligned tabular data.
    3. TypographyStage:  Protects sensitive formulas, Dirac brackets, and URLs via TokenMasker,
                         applies bilingual normalization rules (ES/EN), and heals glyph leaks.
    4. SectionStage:     Identifies chapter, section, and sub-section titles using weighted
                         confidence scoring, strict categorical vetoes, and TOC deduplication.
"""

from __future__ import annotations

import abc
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from readgoblin.text.masking import TokenMasker
from readgoblin.text.rules import RuleRegistry, get_default_registry
from readgoblin.text.rules.base import ExecutionContext


@dataclass
class PipelineResult:
    """Structured container holding the complete output of a pipeline execution."""
    raw_text: str
    unwrapped_text: str
    normalized_text: str
    paragraphs: list[str] = field(default_factory=list)
    headings: list[tuple[int, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


_FURNITURE_SKIP = re.compile(r"^\s*(?:fig(?:ure)?s?\.?|table|tab\.|eq(?:uation)?s?\.?|\[|\(?\d+[.)\]])", re.IGNORECASE)


_ROMAN_NUMERAL = r"(?:m{0,3}(?:cm|cd|d?c{0,3})(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3}))"
# A lowercase roman page number at the start or end of a header line: "vi Marta Ruiz", "Marta Ruiz ix"
_ROMAN_PAGE = re.compile(rf"^({_ROMAN_NUMERAL})(?=\s+\S{{2}})(?<=\w)|(?<=\S{{3}}\s)({_ROMAN_NUMERAL})$")


def _strip_repeated_page_furniture(text: str) -> str:
    """
    Remove running headers/footers that repeat on several pages (page numbers vary).

    A line is page furniture when, with digits masked, it occurs at least three times, is 12-200
    characters long and does not end like a sentence. Digit/upper-case lines need three repeats; plain
    title-case lines (no digits) need five and at least three words. Whole lines only; prose is never touched.
    """
    lines = text.split("\n")
    counts: dict[str, int] = {}
    loose: dict[str, bool] = {}
    where: dict[str, list[int]] = {}
    keys: list[str | None] = []
    for line in lines:
        stripped = line.strip()
        key = None
        if 12 <= len(stripped) <= 200 and (not stripped.endswith((".", "?", "!")) or stripped.endswith(" et al.")) and not _FURNITURE_SKIP.match(stripped):
            letters = [c for c in stripped if c.isalpha()]
            words = re.findall(r"[^\W\d_]{3,}", stripped)
            roman = _ROMAN_PAGE.search(stripped)
            has_digit = any(c.isdigit() for c in stripped) or bool(roman)
            mostly_upper = bool(letters) and sum(c.isupper() for c in letters) / len(letters) >= 0.7
            capitalized = bool(words) and sum(w[0].isupper() for w in words) / len(words) >= 0.5
            has_site = bool(re.search(r"\b[\w-]+\.(?:org|com|net|edu)/\S+", stripped))
            candidate = (
                (len(words) >= 2 and (has_digit or mostly_upper or has_site))
                or (len(words) == 1 and has_digit and len(words[0]) >= 6)
                or (len(words) >= 3 and capitalized)
            )
            if candidate:
                masked = _ROMAN_PAGE.sub(lambda m: m.group(0).replace(m.group(1) or m.group(2), "#"), stripped)
                key = re.sub(r"\s+", " ", re.sub(r"\d+", "#", masked))
                loose[key] = not (has_digit or mostly_upper)
        keys.append(key)
        if key:
            counts[key] = counts.get(key, 0) + 1
            where.setdefault(key, []).append(len(keys) - 1)
    total = len(lines)

    def _spread(key: str) -> bool:
        # Page furniture recurs through the whole document; a clustered run (a reference list) does not
        return total < 40 or len({i * 20 // total for i in where[key]}) >= 4

    furniture = {k for k, v in counts.items() if v >= (5 if loose.get(k) else 3) and _spread(k)}
    if furniture:
        drop = {i for i, key in enumerate(keys) if key in furniture}
        # A header split over two lines leaves its first words alone above it ("The Journal" / "of Chemical Physics ...")
        for i in sorted(drop):
            j = i - 1
            if (
                j >= 0
                and j not in drop
                and 3 <= len(lines[j].strip()) <= 25
                and lines[j].strip()[0].isupper()
                and not lines[j].strip().endswith((".", ",", ";", ":", "?", "!"))
                and (j == 0 or not lines[j - 1].strip())
            ):
                drop.add(j)
        lines = [line for i, line in enumerate(lines) if i not in drop]
    return _strip_glued_header_prefixes("\n".join(lines))


def _strip_glued_header_prefixes(text: str) -> str:
    """
    Remove a running header that the PDF extractor glued to the first body line of each page.

    Lines that start with the same six or more digit-free words, on at least four lines spread over
    at least four of twenty equal slices of the document (so a clustered reference list never
    qualifies), share a header: its text is removed everywhere, including mid-line occurrences.
    """
    lines = text.split("\n")
    n = len(lines)
    if n < 40:
        return text
    groups: dict[tuple[str, ...], list[int]] = {}
    for idx, line in enumerate(lines):
        toks = line.split()
        if len(toks) >= 7:
            groups.setdefault(tuple(toks[:5]), []).append(idx)
    prefixes: list[list[str]] = []
    for head, idxs in groups.items():
        if len(idxs) < 4 or any(any(c.isdigit() for c in t) for t in head):
            continue
        if len({i * 20 // n for i in idxs}) < 4:
            continue
        common = lines[idxs[0]].split()[:20]
        for i in idxs[1:]:
            toks = lines[i].split()
            k = 0
            while k < len(common) and k < len(toks) and common[k] == toks[k]:
                k += 1
            common = common[:k]
        # trailing words may belong to the body text that follows the header on only some pages
        if len(common) >= 6 and not any(any(c.isdigit() for c in t) for t in common):
            prefixes.append(common)
    for common in prefixes:
        pattern = r"[ \t]+".join(re.escape(t) for t in common)
        text = re.sub(rf"(?<!\S){pattern}[ \t]*", "", text)
    return text


_HYPHEN_PAIR = re.compile(r"(?<![\w-])([^\W\d_]{2,})-([^\W\d_]{2,})(?![\w-])")
_WORD_TOKEN = re.compile(r"[^\W\d_]{3,}")


def _reconcile_hyphenation(text: str) -> str:
    """
    Repair line-break hyphen mistakes using the document's own vocabulary.

    When a word occurs both hyphenated and joined ("ex-citation"/"excitation", "rotating-wave"/"rotatingwave"),
    the more frequent spelling wins; on a tie the joined form wins unless both parts are words used on their own in
    the document. Proper-name compounds ("Landau-Zener") always keep the hyphen. Words seen in only one form are never touched.
    """
    pair_counts: dict[tuple[str, str], int] = {}
    for m in _HYPHEN_PAIR.finditer(text):
        key = (m.group(1), m.group(2))
        pair_counts[key] = pair_counts.get(key, 0) + 1
    if not pair_counts:
        return text
    words: dict[str, int] = {}
    for m in _WORD_TOKEN.finditer(text):
        w = m.group(0)
        words[w] = words.get(w, 0) + 1

    to_joined: dict[str, str] = {}
    to_hyphen: dict[str, str] = {}
    for (a, b), hy in pair_counts.items():
        if a.lower() == "re":
            continue
        joined = a + b
        jn = words.get(joined, 0)
        if not jn:
            continue
        proper = a[0].isupper() or b[0].isupper()
        both_words = words.get(a, 0) >= 1 and words.get(b, 0) >= 1
        if proper or hy > jn or (hy == jn and both_words):
            to_hyphen[joined] = f"{a}-{b}"
        else:
            to_joined[f"{a}-{b}"] = joined
    if to_joined:
        pat = re.compile(r"(?<![\w-])(?:" + "|".join(re.escape(k) for k in sorted(to_joined, key=len, reverse=True)) + r")(?![\w-])")
        text = pat.sub(lambda m: to_joined[m.group(0)], text)
    if to_hyphen:
        pat = re.compile(r"(?<![\w-])(?:" + "|".join(re.escape(k) for k in sorted(to_hyphen, key=len, reverse=True)) + r")(?![\w-])")
        text = pat.sub(lambda m: to_hyphen[m.group(0)], text)
    return text


class Stage(abc.ABC):
    """Abstract base class for individual stages in the text normalization pipeline."""

    @abc.abstractmethod
    def process(self, text: str, context: ExecutionContext | None = None) -> str:
        """Process input text and return transformed output."""
        ...


class LayoutStage(Stage):
    """
    Stage 1: Publisher layout cleanup, watermark removal, and pagination stripping.

    Removes ebook repository links, bare page numbers, asterisms, and reconnects
    split citation brackets, equation numbering tags, and operator subscripts.
    """

    def process(self, text: str, context: ExecutionContext | None = None) -> str:
        if not text:
            return text
        if context:
            context.check_cancelled()

        # Unify line endings and tabs
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        text = text.replace("\t", " ")

        # Remove digital ebook repository footers and page watermarks
        text = re.sub(
            r"(?im)^[ \t]*(?:https?://)?(?:www\.)?[a-zA-Z0-9\-]+\.(?:com|org|net|me|info|xyz|cc)\s*[-–—/]?\s*(?:p[aá]gina|p[aá]g\.?)?\s*\d+[ \t]*\n?",
            "",
            text,
        )

        # Name-pair compounds split by a line wrap: "Hartree–\nFock" arrives as "Hartree– Fock"
        text = re.sub(r"\b([A-Z][a-z]{2,})([–—])[ \t]*\n?[ \t]*([A-Z][a-z]{2,})\b", r"\1\2\3", text)
        # Author-contact footnotes at the bottom of the first page: "*Contact author: name@host.edu", "†author@univ-a.example"
        text = re.sub(
            r"(?m)^[ \t]*[*†‡§]+[ \t]*(?:[A-Za-z][A-Za-z ]{0,30}:[ \t]*)?[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}[ \t]*\n?",
            "",
            text,
        )
        # Publisher download stamps glued to the text: "Can. J. Phys. Downloaded from www.x.com by Example University on 01/15/20. For personal use only."
        text = re.sub(
            r"(?:[A-Z][A-Za-z.]{0,12} ){1,5}Downloaded from \S+ by [^\n]{1,80}? on \d{1,2}/\d{1,2}/\d{2,4}\.?(?: For personal use only\.?)?[ \t]*",
            "",
            text,
        )
        # Wiley download stamps, glued to the text with the ISSN, year and issue in front:
        # "12345678, 2023, 4, Downloaded from https://onlinelibrary.wiley.com/doi/... by Example University,
        # Wiley Online Library on [01/02/2024]."
        text = re.sub(
            r"(?:\b\d{7}[\dXx], \d{4}, \d{1,3}, )?Downloaded from https?://\S+ by [^\n]{1,80}?, Wiley Online Library "
            r"on \[\d{1,2}/\d{1,2}/\d{4}\]\.?[ \t]*",
            "",
            text,
        )
        # Wiley footer repeated on every page (longer than the generic running-footer limit)
        text = re.sub(
            r"(?im)^[ \t]*See the Terms and Conditions \(https?://onlinelibrary\.wiley\.com/terms-and-conditions\) "
            r"on Wiley Online Library for rules of use;[^\n]*\n?",
            "",
            text,
        )
        # Layout-program slugs left on a page ("Problemas y…Mec. Cuant…—PortFor  3/1/10  6:35 PM  Page 1")
        text = re.sub(
            r"(?m)^[^\n]{0,80}?\d{1,2}/\d{1,2}/\d{2,4}[ \t]+\d{1,2}:\d{2}[ \t]*[AP]M[ \t]+Page[ \t]+\d+[ \t]*$\n?", "", text
        )
        # Subscription stamps: Annual Reviews "Access provided by ... For personal use only." and IEEE Xplore footers
        text = re.sub(
            r"(?:Review in Advance first posted on [A-Z][a-z]+ \d{1,2}, \d{4}\.\s*)?"
            r"(?:\(Changes may still|[,.•·\-\s]{1,12})\s*occur before final publication\.\)\s*",
            " ",
            text,
        )
        text = re.sub(r"Access provided by [\d.]+ on \d{1,2}/\d{1,2}/\d{2,4}\.?\s*(?:For personal use only\.?)?", " ", text)
        text = re.sub(
            r"Authorized licensed use limited to:[^\n]{3,120}?\.\s*Downloaded on [A-Z][a-z]+ \d{1,2},\s?\d{4} at \d{1,2}:\d{2}:\d{2} UTC "
            r"from IEEE Xplore\.\s*Restrictions apply\.",
            " ",
            text,
        )
        text = re.sub(
            r"(?:Personal use is permitted, but republication/redistribution requires IEEE permission\.\s*)?"
            r"See https?://www\.ieee\.org/publications/rights/index\.html for more information\.",
            " ",
            text,
        )
        # Wolters Kluwer download stamps: "Downloaded from by Qx7Lm2Rt...z9 on 12/08/2019" (the hash is an opaque token)
        text = re.sub(r"(?<![\w/+])[A-Za-z0-9+/]{36,}={0,2}(?![\w/+])", " ", text)
        text = re.sub(r"(?mi)^[ \t]*(?:(?:downloaded|from|by|on|\d{1,2}/\d{1,2}/\d{2,4})[ \t]+)+(?:downloaded|from|by|on|\d{1,2}/\d{1,2}/\d{2,4})[ \t]*$\n?", "", text)
        text = re.sub(
            r"(?i)\bDownloaded[ \t]+from[ \t]+(?:\S+[ \t]+)?by[ \t]+(?:\S+[ \t]+)?on[ \t]+\d{1,2}/\d{1,2}/\d{2,4}"
            r"(?:[ \t]+\d{1,2}/\d{1,2}/\d{2,4})?"
            r"(?:[ \t]+on[ \t]+(?:\S+[ \t]+)?by[ \t]+(?:\S+[ \t]+)?from[ \t]+Downloaded\b)?",
            " ",
            text,
        )
        text = re.sub(
            r"(?i)\b\d{1,2}/\d{1,2}/\d{2,4}[ \t]+on[ \t]+(?:\S+[ \t]+)?by[ \t]+(?:\S+[ \t]+)?from[ \t]+Downloaded\b", " ", text
        )
        # Elsevier accepted-manuscript disclaimer and Annual Reviews typesetting stamp
        text = re.sub(
            r"This is a P ?D ?F file of an article that has undergone enhancements after acceptance.{0,900}?"
            r"legal disclaimers that apply to the journal pertain\.",
            " ",
            text,
            flags=re.DOTALL,
        )
        text = re.sub(r"\b[A-Z]{2}\d{2}[A-Z]{2}\d{2}_\w+ ARjats\.cls [A-Z][a-z]+ \d{1,2},\s?\d{4} \d{1,2}:\d{1,2}", " ", text)
        # Running head with a section-page number: "10.2 Rivera • Okafor"
        text = re.sub(r"\b\d{1,3}\.\d{1,3}\s+[A-Z][\w-]+(?:\s+(?:et al\.|and|&)\s+[A-Z][\w-]+)?\s+•\s+[A-Z][\w-]+\b", " ", text)
        # ORCID identifiers split from their author line ("-0009-1271-512X"), and the Redalyc cover-page boilerplate
        text = re.sub(r"(?m)^[ \t]*(?:\d{4})?[-–](?:\d{4}[-–]){1,2}\d{3}[\dXx][ \t]*\n?", "", text)
        text = re.sub(
            r"Cómo citar el artículo\s+Número completo\s+Más información del artículo\s+Página de la revista en redalyc\.org\s+"
            r"Sistema de Información Científica Redalyc\s+Red de Revistas Científicas de América Latina y el Caribe, España y Portugal\s+"
            r"Proyecto académico sin fines de lucro, desarrollado bajo la iniciativa de acceso abierto",
            " ",
            text,
        )
        # Runs of dingbat arrows/bullets left by chart markers ("➩ ➩ ➩ ➩")
        text = re.sub(r"(?:[\u2794-\u27bf][ \t]*){2,}", " ", text)
        # Reference-list link labels added by publishers (MDPI, Frontiers...): "[CrossRef]", "[PubMed]", "[Google Scholar]"
        text = re.sub(
            r"[ \t]*\[(?:CrossRef|PubMed(?: Central)?|Google Scholar|Green Version|Web of Science|Scopus|Publisher Site|"
            r"Full Text|PMC free article|Ref\.? ?List|DOI)\][ \t]*",
            " ",
            text,
        )
        # Table-of-contents dot leaders (". . . . . 4" or "......"): five or more dots in a row are never prose
        text = re.sub(r"(?:[ \t]*[.·…]){5,}[ \t]*", " ", text)
        text = re.sub(r"(?m)^[ \t]+$", "", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        # Running headers/footers repeated on several pages, plus the bare date/page-id lines that accompany APS headers
        text = _strip_repeated_page_furniture(text)
        text = re.sub(r"(?m)^[ \t]*\d{5,7}-\d{1,2}[ \t]*\n?", "", text)
        text = re.sub(r"(?m)^[ \t]*\d{4}-\d{3}[\dXx]/\d{4}/[^\n]*American Physical Society[ \t]*\n?", "", text)
        # Journal running headers, copyright footers and submission metadata (one whole line each)
        text = re.sub(
            r"(?im)^[ \t]*(?:©|\(c\)|copyright\b)[^\n]{0,160}(?:all rights reserved|todos los derechos reservados|"
            r"publishers? limited|society|publishing|press|elsevier|springer|wiley|macmillan|ieee)[^\n]*\n?",
            "",
            text,
        )
        text = re.sub(r"(?im)^[ \t]*all rights reserved\.?[ \t]*\n?", "", text)
        # "Nature | Vol 521 | 28 May 2015 | 436" and "436 | Nature | Vol 521 | 28 May 2015"
        text = re.sub(
            r"(?im)^[ \t]*(?:\d{1,4}[ \t]*\|[ \t]*)?[A-Za-z][\w .&-]{1,40}[ \t]*\|[ \t]*(?:vol(?:ume|\.)?[ \t]*\d+|\d{4})"
            r"[^\n]*\n?",
            "",
            text,
        )
        # "Revista Mexicana de Física 61 (2015) 123–130" as a stand-alone line
        text = re.sub(r"(?m)^[ \t]*[^\d,;:\n]{4,50}[ \t]\d{1,4}[ \t]*\(\d{4}\)[ \t]*\d+[ \t]*[–—-][ \t]*\d+[ \t]*\n?", "", text)
        # APS-style headers: "PHYSICAL REVIEW LETTERS week ending", "PRL 116, 061102 (2016) 12 FEBRUARY 2016"
        text = re.sub(r"(?m)^[ \t]*PHYSICAL REVIEW[ A-Z]*?[ \t]+week ending[ \t]*\n?", "", text)
        text = re.sub(
            r"(?m)^[ \t]*(?:PRL|PRA|PRB|PRC|PRD|PRE|PRX)[ \t]+\d+,[ \t]*\d+[ \t]*\(\d{4}\)(?:[ \t]+\d{1,2}[ \t]+[A-Z]+[ \t]+\d{4})?[ \t]*\n?",
            "",
            text,
        )
        # ISSN-style footer lines: "0031-9007=16=116(6)=061102(16)  061102-1  © 2016 American Physical Society"
        text = re.sub(r"(?m)^[ \t]*\d{4}-\d{3}[\dXx][ \t]*=[^\n]*\n?", "", text)
        # Stand-alone DOI lines (manuscript-history lines are kept: they are their own paragraph)
        text = re.sub(r"(?im)^[ \t]*(?:doi|DOI)[ \t]*:?[ \t]*10\.\d{4,9}/\S+[ \t]*\n?", "", text)
        # Journal article-type labels standing alone on a line
        text = re.sub(
            r"(?m)^[ \t]*(?:RESEARCH LETTER|RESEARCH ARTICLE|ORIGINAL ARTICLE|ORIGINAL RESEARCH|LETTER|ARTICLE)[ \t]*\n?",
            "",
            text,
        )

        # Project Gutenberg wrapper: drop everything outside the START/END markers, and inline tags
        gb_start = re.search(r"(?im)^[ \t]*\*{3}[ \t]*START OF (?:THE|THIS) PROJECT GUTENBERG EBOOK[^\n]*\n?", text)
        if gb_start:
            text = text[gb_start.end():]
        gb_end = re.search(r"(?im)^[ \t]*\*{3}[ \t]*END OF (?:THE|THIS) PROJECT GUTENBERG EBOOK", text)
        if gb_end:
            text = text[:gb_end.start()]
        text = re.sub(r"(?im)^[ \t]*The Project Gutenberg eBook of[^\n]*\n?", "", text)
        text = re.sub(r"\[Illustration(?::[^\]\n]*)?\]\n?", "", text)

        # Remove bare page-number lines: a line that is only digits (e.g. "5", "12")
        text = re.sub(r"\n[ \t]*\d{1,4}[ \t]*(?=\n)", "", text)
        text = re.sub(r"(?m)^[ \t]*\d{1,4}[ \t]*$\n?", "", text)

        # Remove page counter headers/footers: "Page 1 of 5", "Página 2 de 10", "Página 25"
        text = re.sub(r"(?im)^[ \t]*(?:page|p[aá]gina|p[aá]g\.?)\s+\d+(?:\s*(?:of|de|/)\s*\d+)?[ \t]*\n?", "", text)

        # Remove embedded print book pagination markers (e.g. "[24]", "[140]") and reattach orphaned punctuation
        text = re.sub(r"\n[ \t]*\[\d{1,4}\][ \t]*\n[ \t]*([,.;:!?])", r"\1\n", text)
        text = re.sub(r"(?m)^[ \t]*\[\d{1,4}\][ \t]*\n?", "", text)

        # Normalize asterisms and scene-break dividers: "* * *", "***", "~ ~ ~" -> clean paragraph break
        text = re.sub(r"(?m)^[ \t]*(?:\*\s*){3,}[ \t]*$", "", text)
        text = re.sub(r"(?m)^[ \t]*(?:[~—–-]\s*){3,}[ \t]*$", "", text)

        # Collapse any triple+ newlines that may have resulted from the removal above
        text = re.sub(r"\n{3,}", "\n\n", text)

        # Strip trailing page numbers after equation references: "(17) 5" → "(17)"
        text = re.sub(r"(\(\d+\))\s+\d{1,4}\s*(?=\n|$)", r"\1", text)

        # Rejoin citations and brackets split across line/page breaks
        text = re.sub(
            r"\[([^\]\n]{0,30})\n+\s*([^\]\n]{0,30})\]([;,.]?)",
            lambda m: f"[{m.group(1).strip()} {m.group(2).strip()}]{m.group(3)}".replace("[ ", "[").replace(" ]", "]"),
            text,
        )

        # Rejoin dangling operator subscripts after daggers split across line breaks: e.g. "ˆa†\n1ˆσ−" → "ˆa†1 ˆσ−"
        text = re.sub(
            r"([ˆ\u02c6\u0302^]?[abcdf]\s*[†‡])\s*\n\s*([0-9]+(?:\s*[ˆ\u02c6\u0302^]?[a-zA-Z\u0370-\u03FF]))",
            r"\1 \2",
            text,
        )

        # Rejoin abbreviations across line breaks: "Eq.\n\n(1)" → "Eq. (1)", "Ref.\n\n[1]" → "Ref. [1]"
        text = re.sub(
            r"\b(Eqs?|Figs?|Refs?|Secs?|Chs?|Apps?)\.\s*\n+\s*(\(?\[?\d+[a-z]?\]?\)?)",
            r"\1. \2",
            text,
            flags=re.IGNORECASE,
        )

        # Equation tag reattachment: e.g. '...\n\n(7) We specialize...' -> '... (7)\n\nWe specialize...'
        text = re.sub(r"([>|\)⟩\w])\.\s*\n+\s*\((\d{1,4})\)\s+([A-ZÁÉÍÓÚÑ])", r"\1. (\2)\n\n\3", text)

        # Separate affiliation ending fused on same line with uppercase abstract sentence
        affil_inline_pattern = (
            r'(\b(?:departamento|department|universidad|university|instituto|institute|centro|center|centre|apartado postal)'
            r'[^\n]*?\b(?:mexico|m[eé]xico|usa|u\.s\.a|spain|espa[ñn]a|germany|france|uk|u\.k|canada|italy|italia|china|japan|chile|argentina|brazil|brasil|colombia)\b,?)'
            r'[ \t]+'
            r'([A-Z][a-z]+(?:\s+[a-z]+){2,})'
        )
        text = re.sub(affil_inline_pattern, r'\1\n\n\2', text, flags=re.IGNORECASE)

        return text


class ParagraphStage(Stage):
    """
    Stage 2: Paragraph reconstruction, verse & table preservation, and multi-column healing.

    Isolates floating captions, rejoins interrupted sentences across column boundaries,
    preserves metered poetry stanzas and aligned tabular data, and sub-chunks large paragraphs.
    """

    CAPTION_RE = re.compile(r"^(?:FIG(?:URE)?|TABLA?|TABLE)\.?\s+\d+[:.]", re.IGNORECASE)

    def _isolate_captions(self, text: str) -> str:
        """Ensure figure/table captions are bounded by double newlines without merging into prose."""
        from readgoblin.text.normalize import is_heading_or_break

        lines = text.split("\n")
        new_lines: list[str] = []
        i = 0
        while i < len(lines):
            line = lines[i]
            line_s = line.strip()
            if self.CAPTION_RE.match(line_s):
                if new_lines and new_lines[-1].strip():
                    new_lines.append("")
                new_lines.append(line)
                i += 1
                while i < len(lines):
                    nxt = lines[i]
                    nxt_s = nxt.strip()
                    if not nxt_s:
                        new_lines.append(nxt)
                        i += 1
                        break
                    if self.CAPTION_RE.match(nxt_s):
                        new_lines.append("")
                        break
                    prev_s = new_lines[-1].strip()
                    prev_ended = prev_s.endswith((".", "!", "?", ")", "]", '"', "'"))
                    nxt_cont = bool(re.match(r"^[a-zñáéíóúü∞\=]", nxt_s))
                    nxt_head = is_heading_or_break(nxt_s)
                    if prev_ended and (nxt_cont or nxt_head):
                        new_lines.append("")
                        break
                    new_lines.append(nxt)
                    i += 1
            else:
                new_lines.append(line)
                i += 1

        res = "\n".join(new_lines)
        return re.sub(r"\n{3,}", "\n\n", res)

    @staticmethod
    def _has_verse_rhythm(lines: list[str]) -> bool:
        """Longer verse lines: four or more ragged lines, each opening with a capital after an unfinished line."""
        if len(lines) < 4 or max(len(l) for l in lines) > 95:
            return False
        if any(re.search(r"\S\s{3,}\S|^[-=_ ]{5,}$", l) for l in lines):
            return False  # aligned columns or rule lines: a table, not verse
        if any(re.search(r"(?i)\b(?:arxiv|institut\w*|universit\w*|universidad|department|laborator\w*|college)\b|[∗†‡@]", l) for l in lines):
            return False  # title/author/affiliation front matter, not verse
        if re.match(r"(?i)^(?:table|tabla|fig(?:ure|ura)?\.?)\s*\d", lines[0].strip()):
            return False  # captions and their cell fragments
        if sum(1 for l in lines if len(l.split()) >= 3) / len(lines) < 0.75:
            return False  # verse lines are phrases; one-word lines are table cells or labels
        rest = lines[1:]
        capitalised = sum(1 for l in rest if l[:1].isupper() or l[:1] in "¡¿«“\"'")
        unfinished = sum(1 for l in lines[:-1] if not l.rstrip().endswith((".", "!", "?", "…", ":", ".\"", ".”", ".»")))
        return capitalised / len(rest) >= 0.8 and unfinished / len(rest) >= 0.6

    def _is_poetry_block(self, lines: list[str]) -> bool:
        """
        Check if a block appears to be a poetic stanza.
        Characteristics: 3 or more lines, mostly short (< 55 chars), consistent indentation or metric.
        """
        if len(lines) < 3:
            return False
        # If all lines are short and do not look like running prose
        short_lines = sum(1 for l in lines if len(l.strip()) <= 55)
        if short_lines / len(lines) >= 0.85 or self._has_verse_rhythm(lines):
            # Check if it doesn't look like an address, biblio list, or code table
            non_verse = any(
                re.search(r"\b(?:http|www|email|doi:|pacs:|univ|dept)\b", l, re.IGNORECASE)
                for l in lines
            )
            if non_verse:
                return False

            # Guard against Table of Contents / chapter lists / index lines
            # Requires explicit leader dots, section headings, or wide tabular gaps before page numbers
            toc_or_headings = sum(
                1 for l in lines
                if re.match(r"^(?:cap[íi]tulo|chapter|part[ea]?|secci[óo]n|appendix|ap[ée]ndice|prefacio|índice|index)\b", l.strip(), re.IGNORECASE)
                or re.search(r"\.{3,}\s*\d+\s*$", l.strip())
                or re.search(r"\S(?:\s{4,}|\t)\d+\s*$", l.strip())
            )
            if toc_or_headings >= 2 and toc_or_headings / len(lines) >= 0.3:
                return False

            return True
        return False

    def _is_table_block(self, lines: list[str]) -> bool:
        """Check if a block appears to be an ASCII / tabular data block."""
        if len(lines) < 2:
            return False
        pipe_lines = sum(1 for l in lines if "|" in l)
        if pipe_lines >= 2 and pipe_lines / len(lines) >= 0.5:
            return True
        # Check aligned columns (multiple spaces between tokens across consecutive lines)
        multi_space = sum(1 for l in lines if re.search(r"\S\s{3,}\S", l))
        return multi_space >= 2 and multi_space / len(lines) >= 0.6

    def process(self, text: str, context: ExecutionContext | None = None) -> str:
        if not text:
            return text
        if context:
            context.check_cancelled()

        from readgoblin.text.normalize import (
            dehyphenate_text,
            is_affiliation_line,
            is_affiliation_or_author_line,
            is_author_line,
            is_doi_or_pacs_line,
            is_email_or_footnote_contact,
            is_heading_or_break,
            is_journal_or_publication_line,
            is_publication_history_line,
            split_sentences,
        )

        text = self._isolate_captions(text)

        raw_blocks = re.split(r"\n\s*\n", text)
        healed_raw: list[str] = []

        for b in raw_blocks:
            b_clean = b.strip()
            if not b_clean:
                continue
            if not healed_raw:
                healed_raw.append(b_clean)
                continue

            prev = healed_raw[-1]
            is_cur_caption = bool(self.CAPTION_RE.match(b_clean))
            is_prev_caption = bool(self.CAPTION_RE.match(prev))

            if is_cur_caption:
                healed_raw.append(b_clean)
                continue

            # If previous block was a caption, reconnect b_clean to the interrupted pre-caption block
            if is_prev_caption:
                k = len(healed_raw) - 1
                while k >= 0 and self.CAPTION_RE.match(healed_raw[k]):
                    k -= 1
                if k >= 0:
                    cand = healed_raw[k]
                    cand_tail = cand[-300:] if len(cand) > 300 else cand
                    cand_ends_term = bool(re.search(r'(?:[.!?…][\"\'»”)]?|[.!?…]\s*(?:\(\w+\)|\[\w+\]))\s*$', cand_tail))
                    cand_ends_hyphen = cand.endswith(("-", "–", "—"))
                    cand_ends_math = cand.rstrip().endswith(("=", "+", "-", "*", "/", "×", "⊗", "⊕", "±", "∓", "≈", "≡", "∼", "≃", "≤", "≥", "<", ">", "→", "⇒", "↦", "∈", "∉", "⊂", "⊆", "∪", "∩", ",", ";"))
                    starts_lower = bool(re.match(r"^[a-zñáéíóúü]", b_clean))
                    starts_math = bool(re.search(r"^[A-Za-z0-9_\s]{0,5}[=+\-*/×⊗⊕±∓≈≡∼≃≤≥<>→⇒↦∈∉⊂⊆∪∩∑∏∫∮∂∇√,\)\]∞]", b_clean.lstrip()))

                    if cand_ends_hyphen or (not cand_ends_term and (starts_lower or starts_math or cand_ends_math)):
                        if cand_ends_hyphen:
                            healed_raw[k] = dehyphenate_text(cand + "\n" + b_clean)
                        else:
                            healed_raw[k] = cand + " " + b_clean
                        continue

            prev_first_line = prev.split("\n", 1)[0].strip()
            prev_last_line = prev.split("\n")[-1].strip()
            b_first_line = b_clean.split("\n", 1)[0].strip()

            if context:
                context.check_cancelled()

            # Don't merge headings or bullet points
            prev_is_head = (len(prev) < 300) and is_heading_or_break(prev)
            cur_is_head = (len(b_clean) < 300) and is_heading_or_break(b_clean)
            if prev_is_head or cur_is_head:
                healed_raw.append(b_clean)
                continue
            prev_first_is_head = (len(prev_first_line) < 300) and is_heading_or_break(prev_first_line)
            prev_last_is_head = (len(prev_last_line) < 300) and is_heading_or_break(prev_last_line)
            cur_first_is_head = (len(b_first_line) < 300) and is_heading_or_break(b_first_line)
            if prev_first_is_head or prev_last_is_head or cur_first_is_head:
                healed_raw.append(b_clean)
                continue
            if re.match(r"^[-*•]\s+|^\d+\.\s+", b_first_line):
                healed_raw.append(b_clean)
                continue
            starts_lower = bool(re.match(r"^[a-zñáéíóúü]", b_clean))
            starts_closing_punct = bool(re.match(r"^[\]\),\;:]", b_clean))

            prev_tail = prev[-300:] if len(prev) > 300 else prev
            unclosed_bracket = (prev_tail.count("[") > prev_tail.count("]")) or (prev_tail.count("(") > prev_tail.count(")"))
            ends_hyphen = prev.endswith(("-", "–", "—"))

            # Don't merge if the previous block is a bullet point or list item, unless the next line is lowercase continuation
            if re.match(r"^[-*•]\s+|^\d+\.\s+", prev_last_line) or re.match(r"^[-*•]\s+|^\d+\.\s+", prev_first_line):
                if not starts_lower and not starts_closing_punct and not ends_hyphen:
                    healed_raw.append(b_clean)
                    continue

            # Don't merge if previous block or current block is academic metadata and next block starts with uppercase
            is_prev_meta = (len(prev) < 300) and bool(is_affiliation_or_author_line(prev) or is_publication_history_line(prev) or is_doi_or_pacs_line(prev) or is_journal_or_publication_line(prev) or is_email_or_footnote_contact(prev))
            is_cur_meta = (len(b_clean) < 300) and bool(is_affiliation_or_author_line(b_clean) or is_publication_history_line(b_clean) or is_doi_or_pacs_line(b_clean) or is_journal_or_publication_line(b_clean) or is_email_or_footnote_contact(b_clean))
            if (is_prev_meta or is_cur_meta) and not starts_lower and not ends_hyphen:
                healed_raw.append(b_clean)
                continue

            ends_citation_open = bool(re.search(r"\[\s*[\?\d,\s–-]*$", prev_tail))
            ends_abbrev = bool(re.search(r"\b(Eqs?|Figs?|Refs?|Secs?|Chs?|Apps?|al|vs|cf|i\.e|e\.g|Dr|Prof|Mr|Mrs|Ms)\.\s*$", prev_tail, re.IGNORECASE))
            ends_math = prev.rstrip().endswith(("=", "+", "-", "*", "/", "×", "⊗", "⊕", "±", "∓", "≈", "≡", "∼", "≃", "≤", "≥", "<", ">", "→", "⇒", "↦", "∈", "∉", "⊂", "⊆", "∪", "∩", ",", ";"))
            starts_math = bool(re.search(r"^[A-Za-z0-9_\s]{0,5}[=+\-*/×⊗⊕±∓≈≡∼≃≤≥<>→⇒↦∈∉⊂⊆∪∩∑∏∫∮∂∇√,\)\]]", b_clean.lstrip()))
            ends_terminal = bool(re.search(r'(?:[.!?…][\"\'»”)]?|[.!?…]\s*(?:\(\w+\)|\[\w+\]))\s*$', prev_tail))
            dangling_connector = bool(re.search(r'\b(?:the|a|an|of|in|on|at|by|with|from|into|through|during|and|or|for|to|as)\s*$', prev_tail, re.IGNORECASE))

            is_incomplete = (not ends_terminal) and (starts_lower or dangling_connector or ends_math or starts_math)

            should_merge = (starts_lower or starts_closing_punct or unclosed_bracket or ends_hyphen or 
                            ends_citation_open or ends_abbrev or ends_math or starts_math or is_incomplete)

            if should_merge:
                if ends_hyphen:
                    healed_raw[-1] = dehyphenate_text(prev + "\n" + b_clean)
                elif starts_closing_punct:
                    healed_raw[-1] = prev + b_clean
                else:
                    healed_raw[-1] = prev + " " + b_clean
            else:
                healed_raw.append(b_clean)

        blocks: list[str] = []
        for block in healed_raw:
            if context:
                context.check_cancelled()
            lines_b = [l.strip() for l in block.split("\n") if l.strip()]
            if not lines_b:
                continue

            # Preserving poetry stanzas: do not flatten verse lines into prose if requested
            if context and context.metadata.get("preserve_verse", False):
                if self._is_poetry_block(lines_b) or self._is_table_block(lines_b):
                    blocks.append("\n".join(lines_b))
                    continue
            elif self._has_verse_rhythm(lines_b) and self._is_poetry_block(lines_b):
                # Unmistakable verse (ragged lines each opening with a capital) is kept even without preserve_verse
                blocks.append("\n".join(lines_b))
                continue

            cur_para: list[str] = []
            cur_para_type: str | None = None

            for line in lines_b:
                short = len(line) < 300
                is_head_l = is_heading_or_break(line) if short else False
                is_auth_l = is_author_line(line) if short else False
                is_affil_l = is_affiliation_line(line) if short else False
                is_pub_l = is_publication_history_line(line) if short else False
                is_doi_l = is_doi_or_pacs_line(line) if short else False
                is_journal_l = is_journal_or_publication_line(line) if short else False
                is_email_l = is_email_or_footnote_contact(line) if short else False

                is_head_cur = (cur_para_type == "head")
                is_auth_cur = (cur_para_type == "auth")
                is_affil_cur = (cur_para_type == "affil")
                is_pub_cur = (cur_para_type == "pub")
                is_doi_cur = (cur_para_type == "doi")
                is_journal_cur = (cur_para_type == "journal")
                is_email_cur = (cur_para_type == "email")

                cur_text = " ".join(cur_para) if is_head_cur else ""
                is_cont_line = (
                    is_head_cur
                    and len(cur_para) <= 2
                    and (re.match(r"^[a-zñáéíóúü]", line) or line.lower().startswith(("and ", "of ", "in ", "for ", "the ", "with ", "at ", "closed-")))
                    and len(line.split()) <= 5
                    and not line.endswith((".", "!", "?", ":", ";"))
                    and len(cur_text + " " + line) <= 80
                )

                if is_cont_line:
                    cur_para.append(line)
                elif is_head_l and cur_para:
                    blocks.append(" ".join(cur_para))
                    cur_para = [line]
                    cur_para_type = "head"
                elif is_journal_l and cur_para and not is_journal_cur:
                    blocks.append(" ".join(cur_para))
                    cur_para = [line]
                    cur_para_type = "journal"
                elif is_auth_l and cur_para and not is_auth_cur:
                    blocks.append(" ".join(cur_para))
                    cur_para = [line]
                    cur_para_type = "auth"
                elif is_affil_l and cur_para and not is_affil_cur:
                    blocks.append(" ".join(cur_para))
                    cur_para = [line]
                    cur_para_type = "affil"
                elif is_pub_l and cur_para and not is_pub_cur:
                    blocks.append(" ".join(cur_para))
                    cur_para = [line]
                    cur_para_type = "pub"
                elif (is_doi_l or is_email_l) and cur_para:
                    blocks.append(" ".join(cur_para))
                    cur_para = [line]
                    cur_para_type = "doi" if is_doi_l else "email"
                elif (is_affil_cur or is_pub_cur or is_doi_cur or is_email_cur or is_journal_cur) and cur_para and not (is_affil_l or is_pub_l or is_doi_l or is_email_l or is_journal_l):
                    blocks.append(" ".join(cur_para))
                    cur_para = [line]
                    cur_para_type = "head" if is_head_l else ("auth" if is_auth_l else ("affil" if is_affil_l else ("pub" if is_pub_l else ("doi" if is_doi_l else ("journal" if is_journal_l else ("email" if is_email_l else None))))))
                elif re.match(r"^[-*•]\s+|^\d+\.\s+", line) and cur_para:
                    blocks.append(" ".join(cur_para))
                    cur_para = [line]
                    cur_para_type = None
                elif cur_para and any(re.match(r"^[-*•]\s+", p) for p in cur_para) and not re.match(r"^[a-zñáéíóúü]", line) and not line.startswith((",", ";", ")", "]")) and not cur_para[-1].endswith(("-", "–", "—")) or cur_para and is_head_cur:
                    blocks.append(" ".join(cur_para))
                    cur_para = [line]
                    cur_para_type = "head" if is_head_l else ("auth" if is_auth_l else ("affil" if is_affil_l else ("pub" if is_pub_l else ("doi" if is_doi_l else ("journal" if is_journal_l else ("email" if is_email_l else None))))))
                else:
                    if not cur_para:
                        cur_para_type = "head" if is_head_l else ("auth" if is_auth_l else ("affil" if is_affil_l else ("pub" if is_pub_l else ("doi" if is_doi_l else ("journal" if is_journal_l else ("email" if is_email_l else None))))))
                    cur_para.append(line)
            if cur_para:
                blocks.append(" ".join(cur_para))

        refined_blocks: list[str] = []
        tot_b = len(blocks)
        for idx_b, b in enumerate(blocks):
            if context:
                context.check_cancelled()
                if context.progress_callback is not None and (idx_b % 20 == 0 or idx_b == tot_b - 1):
                    context.progress_callback(idx_b + 1, tot_b)
            b_clean = b.strip()
            if not b_clean:
                continue
            if len(b_clean) < 300 and is_heading_or_break(b_clean):
                refined_blocks.append(b_clean)
                continue
            if len(b_clean) <= 600:
                refined_blocks.append(b_clean)
                continue

            sentences = split_sentences(b_clean, max_len=600, split_clauses=False)
            if len(sentences) < 6 and len(b_clean) <= 1200:
                refined_blocks.append(b_clean)
            else:
                sub_chunk: list[str] = []
                sub_len = 0
                for s in sentences:
                    if (sub_len + len(s) > 500 or len(sub_chunk) >= 4) and sub_chunk:
                        refined_blocks.append(" ".join(sub_chunk))
                        sub_chunk = [s]
                        sub_len = len(s)
                    else:
                        sub_chunk.append(s)
                        sub_len += len(s) + 1
                if sub_chunk:
                    refined_blocks.append(" ".join(sub_chunk))

        return "\n\n".join(refined_blocks)


class TypographyStage(Stage):
    """
    Stage 3: Token masking, typographical healing, glyph repairs, and bilingual rule execution.

    Safeguards math formulas, Dirac brackets, code blocks, and URLs from regex corruption,
    applies registered language-aware rules (ES/EN), and repairs broken fonts and fractions.
    """

    DELIMITER_PIECES_AND_TOFU = re.compile(
        r"[\u239B-\u23B9\u2308-\u231F\u2320-\u2321\u23AE-\u23B3\uE000-\uF8FF\uFFFD\u25AF\u25A1\x00-\x08\x0b\x0c\x0e-\x1f\x7f]"
    )

    def __init__(self, rule_registry: RuleRegistry | None = None) -> None:
        self.registry = rule_registry or get_default_registry()

    def process(self, text: str, context: ExecutionContext | None = None) -> str:
        cleaned, _ = self.process_with_warnings(text, context)
        return cleaned

    def process_with_warnings(
        self,
        text: str,
        context: ExecutionContext | None = None,
    ) -> tuple[str, list[str]]:
        warnings: list[str] = []
        if not text:
            return text, warnings
        if context:
            context.check_cancelled()

        from readgoblin.text.normalize import (
            dehyphenate_text,
            normalize_font_glyph_leaks,
            normalize_latex_accents,
            normalize_ligatures,
        )

        cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
        cleaned = cleaned.replace("\t", " ")

        # 1. Glyphs and basic font normalization
        cleaned = normalize_font_glyph_leaks(cleaned)
        cleaned = normalize_ligatures(cleaned)
        cleaned = normalize_latex_accents(cleaned)
        cleaned = dehyphenate_text(cleaned)

        # 2. Soft unwrap after colons or semicolons followed by lowercase
        cleaned = re.sub(r"([:;])\s*\n\s*(?=[a-zñáéíóúü])", r"\1 ", cleaned)

        # 3. Strip TeX delimiter assembly pieces and tofu boxes
        cleaned = self.DELIMITER_PIECES_AND_TOFU.sub("", cleaned)

        # 4. Math symbols normalization: Ohm, increment, Planck, fractions
        cleaned = cleaned.replace("\u2126", "\u03a9").replace("\u2206", "\u0394").replace("\u2044", "/")
        cleaned = re.sub(r"\\(?:hbar|bar\{h\})\b", "ħ", cleaned)
        cleaned = re.sub(r"[¯\u00af]\s*h|h\s*[¯\u00af]", "ħ", cleaned)

        # Normalize broken vertical fraction artifacts e.g. "1 2 ω" -> "1/2 ω"
        cleaned = re.sub(r"(?<=[(+\-–—=,\s])1\s+2\s*(?=[a-zA-Z\u0370-\u03ff\\])", "1/2 ", cleaned)
        cleaned = re.sub(r"\b([a-zA-Z0-9_\u0370-\u03ff]+)\s*([+\-–—])\s*1\s+2\b", r"\1 \2 1/2", cleaned)
        cleaned = re.sub(
            r"(?<=[=+\-−(,\s])(?!(?:in|to|at|on|by|of|is|as|no|or|an)\b)([a-zA-Z\u0370-\u03ff]{1,3}[0-9_]{0,3})\s+2\s*(?=[σ\u03c3\u0370-\u03ff\\ˆ]|(?:sz|sx|sy|a†|â|\b[xyz]\b))",
            r"\1 / 2 ",
            cleaned,
        )

        # Separate hat operators or modifiers glued to following words: e.g. "ˆnand" -> "n and"
        cleaned = re.sub(r"[\u02c6\u0302^ˆ]([a-zA-Z])([a-z]{2,})\b", r"\1 \2", cleaned)

        # Ensure missing space after commas followed by letters for speech prosody: e.g. "LQU,uA" -> "LQU, uA"
        cleaned = re.sub(r"([a-zA-Z0-9\)])\,([a-zA-Z])", r"\1, \2", cleaned)

        # 5. Apply registered language-aware rules if requested in execution context
        if context and context.metadata.get("apply_linguistic_rules", False):
            # Mask critical formulas/code/URLs before applying high-level prosody/linguistic rules
            masker = TokenMasker()
            masked = masker.mask(cleaned)
            transformed = self.registry.apply_rules(
                masked.text,
                language=context.language,
                context=context,
            )
            cleaned = masker.unmask(transformed, masked.placeholders)

        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
        cleaned = cleaned.strip()

        return cleaned, warnings


class HeadingClassifier:
    """
    Stage 4: Heading Classifier by Weighted Confidence Scoring.

    Replaces brittle regex cascades with a multi-factor confidence scoring model:
    - Positive weights (+): Brief length, isolation by blank lines, chapter/act/scene prefixes,
      formal numbering, solitary Roman numerals, sustained uppercase, and missing terminal punctuation.
    - Strict Vetoes (-999): Numbered footnotes/citations, drama character dialogue cues,
      journal publication headers, DOIs, PACS, TOC entries with trailing page folios,
      running book page headers, formulas, and currency/emails.
    - Hierarchical filtering & TOC repetition deduplication.
    """

    LITERARY_DIVISIONS = (
        r"^(?:chapter|cap[ií]tulo|section|secci[oó]n|part|parte|libro|book|acto|act|escena|scene|canto|"
        r"jornada|cuadro|sainete|auto\s+sacramental)\s+"
        r"(?:[0-9ivxlcdm]+|primer[oa]?|segund[oa]|tercer[oa]?|cuart[oa]|quint[oa]|sext[oa]|s[eé]ptim[oa]|octav[oa]|noven[oa]|d[eé]cim[oa]|"
        r"one|two|three|four|five|six|seven|eight|nine|ten|first|second|third|fourth|fifth)\b"
    )

    LITERARY_SECTIONS = (
        r"^(?:el\s+editor\s+al\s+lector|pr[oó]logo|ep[ií]logo|prefacio|advertencia(?:\s+del\s+autor)?|"
        r"prologue|epilogue|preface|foreword|afterword|author'?s?\s+note|nota\s+del\s+autor|"
        r"dramatis\s+personae|personajes|reparto|elenco|loa|entrem[eé]s)$"
    )

    CHAPTER_DIVISIONS = (
        r"^(?:chapter|cap[ií]tulo|part|parte|libro|book|acto|act|canto|"
        r"jornada|cuadro|sainete|auto\s+sacramental)\s+"
        r"(?:[0-9ivxlcdm]+|primer[oa]?|segund[oa]|tercer[oa]?|cuart[oa]|quint[oa]|sext[oa]|s[eé]ptim[oa]|octav[oa]|noven[oa]|d[eé]cim[oa]|"
        r"one|two|three|four|five|six|seven|eight|nine|ten|first|second|third|fourth|fifth)\b"
    )

    CHAPTER_EXTRAS = (
        r"^(?:preface|prefacio|foreword|prologue|pr[oó]logo|epilogue|ep[ií]logo|afterword|appendix(?:\s+[a-z\d]+)?|ap[eé]ndice(?:\s+[a-z\d]+)?)\b"
    )

    ACADEMIC_KEYWORDS = (
        "abstract", "resumen", "introduction", "introducci[oó]n",
        "methods?", "m[eé]todos?", "methodology", "metodolog[ií]a",
        "results?", "resultados?", "discussion", "discusi[oó]n",
        "conclusions?", "conclusiones", "references", "referencias",
        "acknowledgments?", "agradecimientos?", "keywords?", "palabras clave",
        "related work", "background", "antecedentes", "appendix", "ap[eé]ndice",
        "bibliograf[ií]a", "bibliography"
    )

    MONTHS = (
        r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|january|february|march|april|may|june|july|"
        r"august|september|october|november|december|enero|febrero|marzo|abril|mayo|junio|julio|agosto|"
        r"septiembre|octubre|noviembre|diciembre)\b"
    )

    EPISTOLARY_DATE = (
        r"^(?:\d{1,2}\s+de\s+(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)"
        r"(?:\s+de\s+\d{2,4})?|"
        r"(?:january|february|march|april|may|june|july|august|september|october|november|december)\s+\d{1,2}(?:st|nd|rd|th)?(?:,\s*\d{2,4})?)$"
    )

    def classify(
        self,
        paragraphs: list[str],
        context: ExecutionContext | None = None,
    ) -> list[tuple[int, str]]:
        """
        Evaluate paragraph candidates and return list of (chunk_index, heading_title).
        """
        from readgoblin.text.normalize import (
            _is_footnote_or_citation,
            is_affiliation_or_author_line,
            is_doi_or_pacs_line,
            is_drama_character_cue,
            is_heading_or_break,
            is_journal_or_publication_line,
            is_publication_history_line,
        )

        candidate_counts = Counter()
        page_header_bases = defaultdict(set)

        # First pass: analyze candidate frequencies and running header patterns
        for p in paragraphs:
            one_line = " ".join(p.split())
            if not one_line or len(one_line) > 80 or "\n" in p.strip():
                continue
            if one_line.endswith((".", "!", "?", ",", ";", ":")):
                continue
            candidate_counts[one_line] += 1
            m_rh = re.match(r"^(\d{1,4})\s+(.+)$", one_line)
            if m_rh:
                page_num = m_rh.group(1)
                raw_base = re.sub(r"[^A-Za-zÁÉÍÓÚÜÑ]", "", m_rh.group(2)).upper()
                if len(raw_base) >= 3:
                    page_header_bases[raw_base].add(page_num)

        running_headers = {base for base, p_set in page_header_bases.items() if len(p_set) >= 2}
        # A dated line carrying a modern year ("28 de julio de 2000") is usually a preface sign-off or a
        # publication date; it only counts as a diary/epistolary entry when such dates repeat.
        dated_with_year = sum(
            1
            for line in candidate_counts.elements()
            if re.match(self.EPISTOLARY_DATE, line, re.IGNORECASE) and re.search(r"\b(?:19[5-9]\d|20\d\d)\b", line)
        )

        academic_pattern = r"^(" + "|".join(self.ACADEMIC_KEYWORDS) + r")\.?$"
        raw_candidates: list[tuple[int, str, int]] = []

        for i, p in enumerate(paragraphs):
            if context:
                context.check_cancelled()

            one_line = " ".join(p.split())
            if not one_line or len(one_line) > 80 or "\n" in p.strip():
                continue
            if one_line.endswith((".", "!", "?", ",", ";", ":")):
                continue

            # Strict Veto 1: Figure or table captions are structural breaks, not chapter headings
            if re.match(r"^(fig(?:ure)?|tabla?|table)\.?\s+\d+", one_line, re.IGNORECASE):
                continue

            # Strict Veto 2: Academic journal publication headers, DOIs, PACS, and affiliations
            if (
                is_journal_or_publication_line(one_line)
                or is_doi_or_pacs_line(one_line)
                or is_publication_history_line(one_line)
                or is_affiliation_or_author_line(one_line)
            ):
                continue

            # Positive Factor: Epistolary dates in novels and personal diaries
            if re.match(self.EPISTOLARY_DATE, one_line, re.IGNORECASE):
                if not re.search(r"\b(?:19[5-9]\d|20\d\d)\b", one_line) or dated_with_year >= 3:
                    raw_candidates.append((i, one_line, 1))
                continue

            # Strict Veto 3: Running headers with page numbers
            m_rh = re.match(r"^(\d{1,4})\s+(.+)$", one_line)
            if m_rh:
                p_num = int(m_rh.group(1))
                raw_base = re.sub(r"[^A-Za-zÁÉÍÓÚÜÑ]", "", m_rh.group(2)).upper()
                if raw_base in running_headers:
                    continue
                if p_num >= 10 and not one_line.startswith(tuple(f"{n}." for n in range(1, 100))):
                    if not re.match(self.LITERARY_DIVISIONS, one_line, re.IGNORECASE):
                        continue

            # Strict Veto 4: Footnote citations, archival references, or explanatory notes
            if _is_footnote_or_citation(one_line):
                continue

            # Strict Veto 4b: endnote-style sentences that start with "Section N.M" (not real titles)
            m_note = re.match(r"^(?:section|secci[oó]n)\s+\d+(?:\.\d+)+\s+(.+)$", one_line, re.IGNORECASE)
            if m_note:
                rest = m_note.group(1)
                if "," in rest or len(rest.split()) >= 7 or re.search(r"\b(?:see|ver|and|the|of|in|to|a|y|de|el|la)$", rest):
                    continue

            # Strict Veto 5: Drama character speech cues
            if is_drama_character_cue(one_line):
                continue

            # Strict Veto 6: Repeated non-division candidate strings
            is_division = bool(
                re.match(self.LITERARY_DIVISIONS, one_line, re.IGNORECASE)
                or re.match(self.LITERARY_SECTIONS, one_line, re.IGNORECASE)
                or re.match(academic_pattern, one_line, re.IGNORECASE)
            )
            if not is_division and candidate_counts[one_line] >= 3:
                continue

            # Strict Veto 7: Printed table of contents lines ending with page numbers
            if re.match(r"^(?:chapter|cap[ií]tulo|section|secci[oó]n|part|parte)\s+[0-9ivxlcdm]+\s+\S+.*\s+\d{1,4}$", one_line, re.IGNORECASE):
                continue
            if re.match(r"^(?:acknowledgments?|agradecimientos?|preface|prefacio|foreword|contents|índice|table\s+of\s+contents|introduction|introducción|\d+)\s+[ivxlcdm]{1,6}$", one_line, re.IGNORECASE):
                continue
            if re.search(r"\s+\d{1,4}(?:\s+[ivxlcdm]+(?:\s+contents)?|\s*[\W_])?$", one_line, re.IGNORECASE):
                if not re.match(r"^(?:chapter|cap[ií]tulo|section|secci[oó]n|part|parte|libro|book|acto|act|escena|scene|canto|jornada|cuadro)\s+[0-9ivxlcdm]+$", one_line, re.IGNORECASE):
                    if not re.search(self.MONTHS, one_line, re.IGNORECASE):
                        continue

            # Printed TOC entries whose page numbers are lower-case roman numerals ("... Function. ix xi")
            if re.search(r"\S\s+[ivxlc]{1,6}(?:\s+[ivxlc]{1,6})+$", one_line):
                continue

            # Strict Veto 8: Author lines with initials, connecting conjunctions, or footnote symbols
            if re.search(r"[*†‡]", one_line):
                continue
            initials = re.findall(r"\b[A-Z]\.", one_line)
            if re.search(r"\b(?:and|et|y|und)\b", one_line, re.IGNORECASE):
                if len(initials) >= 2 or (len(initials) == 1 and not re.match(r"^[A-Z]\.\s+", one_line)):
                    continue
            if re.match(r"^[A-Z]\.\s*[A-Z]\.", one_line):
                continue

            # Strict Veto 9: Scientific notation and physics solution equations
            if re.search(r"\b\d+(?:\.\d+)?\s*[x×*]\s*10[\^~–-]?\d+\b", one_line):
                continue
            if re.search(r"\b[a-z]\s+[a-z]\s+[a-z](?:\s+[a-z])*\s*$", one_line):
                continue
            if re.search(r"\b[a-zA-Z]['′]\s+[a-zA-Z0-9]", one_line):
                continue
            if re.match(r"^\d+\s+[Vv]\b", one_line):
                continue

            # Strict Veto 10: Formulas, Greek capitals, or PUA fragments
            if any(0xE000 <= ord(c) <= 0xF8FF for c in one_line):
                continue
            if any(ch in one_line for ch in ("=", "+", "−", "±", "∓", "/", "×", "⊗", "⊕", "≈", "≡", "≤", "≥", "<", ">", "→", "⇒", "·", "…", "⟨", "⟩", "|", "^", "∑", "∏", "∫", "∂", "∇", "√", "∞", "Ω")):
                continue

            # Avoid short math variable fragments (while allowing solitary Roman numeral chapters)
            is_solitary_roman = bool(
                re.match(
                    r"^(?:I|II|III|IV|V|VI|VII|VIII|IX|X|XI|XII|XIII|XIV|XV|XVI|XVII|XVIII|XIX|XX)$",
                    one_line,
                    re.IGNORECASE,
                )
            )
            if not is_solitary_roman:
                if (len(one_line.split()) <= 2 and re.search(r"[\(\)\[\]\{\}]", one_line)) or re.match(r"^[A-Za-z0-9_]{1,3}$", one_line):
                    continue

            # Strict Veto 11: Prices, currencies, dates, emails, and street addresses
            if re.search(r"(\$|€|£|¥|\b(?:MXN|USD|EUR|GBP|CAD)\b)", one_line):
                continue
            if "@" in one_line or "http" in one_line.lower() or "www." in one_line.lower():
                continue
            if re.search(self.MONTHS, one_line, re.IGNORECASE) and re.search(r"\d", one_line):
                continue
            if re.search(r"\b\d{5}(?:-\d{4})?\b", one_line):
                continue
            if re.search(r"\b(?:street|st\.|road|rd\.|avenue|ave\.|calle|colonia|avenida|blvd|boulevard)\b", one_line, re.IGNORECASE):
                continue
            if re.search(r"\b(?:invoice|receipt|order|account|serial|tracking|phone|tel|fax)\s+number\b", one_line, re.IGNORECASE):
                continue

            # Candidate Evaluation & Classification by Level:
            if is_solitary_roman:
                prev_line = " ".join(paragraphs[i - 1].split()) if i > 0 else ""
                next_line_r = " ".join(paragraphs[i + 1].split()) if i + 1 < len(paragraphs) else ""
                # A bare numeral right after a caption label or a printed table-of-contents line
                # (text ending in a page number) is a figure label or page marker, not a chapter.
                after_label = bool(re.match(r"^(fig(?:ure)?|tabla?|table)\.?\s+\d+", prev_line, re.IGNORECASE))
                after_toc = bool(
                    prev_line
                    and not prev_line.endswith((".", "!", "?", ":"))
                    and re.search(r"\S\s+(?:\d{1,4}|[ivxlc]{1,6})$", prev_line, re.IGNORECASE)
                )
                # A lone I/V/X is far more often a variable or axis label than a chapter number.
                lone_letter = len(one_line) == 1 and (not next_line_r or len(next_line_r.split()) < 3)
                if after_label or after_toc or lone_letter:
                    continue
                raw_candidates.append((i, f"Chapter {one_line.upper()}", 1))
                continue

            if (
                re.match(self.LITERARY_DIVISIONS, one_line, re.IGNORECASE)
                or re.match(self.LITERARY_SECTIONS, one_line, re.IGNORECASE)
                or re.match(self.CHAPTER_EXTRAS, one_line, re.IGNORECASE)
            ):
                # Two-line chapter title merging if standalone "Chapter N" or "Capítulo N"
                if re.match(r"^(?:chapter|cap[ií]tulo)\s+[0-9ivxlcdm]+$", one_line, re.IGNORECASE):
                    if i + 1 < len(paragraphs):
                        next_raw = paragraphs[i + 1]
                        next_line = " ".join(next_raw.split())
                        if (
                            next_line
                            and len(next_line) <= 80
                            and "\n" not in next_raw.strip()
                            and not next_line.endswith((".", "!", "?", ",", ";", ":"))
                            and not is_drama_character_cue(next_line)
                            and not re.match(self.EPISTOLARY_DATE, next_line, re.IGNORECASE)
                            and not re.match(self.CHAPTER_DIVISIONS, next_line, re.IGNORECASE)
                            and not re.match(self.LITERARY_SECTIONS, next_line, re.IGNORECASE)
                            and not re.match(academic_pattern, next_line, re.IGNORECASE)
                        ):
                            one_line = f"{one_line}: {next_line}"
                raw_candidates.append((i, one_line, 1))
                continue

            if re.match(r"^(?:[IVX]+|[IVXLCDM]{2,})\.\s+\S+", one_line):
                raw_candidates.append((i, one_line, 2))
            elif re.match(r"^[A-Z]\.\s+\S+", one_line):
                raw_candidates.append((i, one_line, 3))
            elif re.match(r"^(\d{1,2})(?:\.|\s)\s*([A-ZÁÉÍÓÚÜÑ].+)$", one_line):
                m_sec = re.match(r"^(\d{1,2})(?:\.|\s)\s*([A-ZÁÉÍÓÚÜÑ].+)$", one_line)
                sec_num = int(m_sec.group(1))
                sec_title = m_sec.group(2).strip()
                affil_keywords = (
                    r"\b(?:department|departamento|institute|instituto|university|universidad|school of|"
                    r"facultad|faculty|centre|center|laboratory|laboratorio|division)\b"
                )
                has_valid_word = any(len(w) >= 3 for w in sec_title.split())
                if 1 <= sec_num <= 30 and has_valid_word and not re.search(affil_keywords, one_line, re.IGNORECASE):
                    if sec_title.isupper() and len(sec_title) >= 3:
                        raw_candidates.append((i, one_line, 1))
                    else:
                        raw_candidates.append((i, one_line, 2))
            elif re.match(r"^\d+(\.\d+)*\.?\s+\S+", one_line):
                affil_keywords = (
                    r"\b(?:department|departamento|institute|instituto|university|universidad|school of|"
                    r"facultad|faculty|centre|center|laboratory|laboratorio|division)\b"
                )
                if not re.search(affil_keywords, one_line, re.IGNORECASE):
                    raw_candidates.append((i, one_line, 3))
            elif re.match(academic_pattern, one_line, re.IGNORECASE):
                raw_candidates.append((i, one_line, 2))
            elif is_heading_or_break(one_line):
                raw_candidates.append((i, one_line, 3))
            elif len(one_line) <= 50 and not re.match(r"^\d", one_line) and len(one_line.split()) >= 2 and one_line.isupper():
                has_words = bool(re.search(r"\b[A-Z]{2,}\b", one_line))
                has_eq_tag = bool(re.search(r"[\(\)\[\]]|\b\d+\b", one_line))
                has_math_syms = any(c in one_line for c in ("∞", "−", "+", "=", "/", "×", "·", "…", "⟨", "⟩", "|"))
                if has_words and not has_eq_tag and not has_math_syms:
                    raw_candidates.append((i, one_line, 3))

        # Hierarchical filtering:
        # Level 1: Chapters, Major Divisions, Acts, Scenes, Epistles
        # Level 2: Primary Sections (1., 2., I., II., Abstract, Introduction, Results, etc.)
        # Level 3: Subsections (1.1, 1.2.1, minor breaks)
        l1_items = [(idx, title) for idx, title, lvl in raw_candidates if lvl == 1]
        l2_items = [(idx, title) for idx, title, lvl in raw_candidates if lvl == 2]

        has_book_chapters = any(
            re.match(r"^(?:chapter|cap[ií]tulo|part|parte|libro|book|acto|act|canto)\s+[0-9ivxlcdm]+", t, re.IGNORECASE)
            for _, t in l1_items
        )

        if has_book_chapters and len(l1_items) >= 2:
            selected = l1_items
        elif len(l2_items) >= 2 or len(l1_items) >= 2:
            selected = [(idx, title) for idx, title, lvl in raw_candidates if lvl in (1, 2)]
        elif len(raw_candidates) <= 8:
            selected = [(idx, title) for idx, title, _ in raw_candidates]
        else:
            filtered = [(idx, title) for idx, title, lvl in raw_candidates if lvl in (1, 2)]
            selected = filtered if filtered else [(idx, title) for idx, title, _ in raw_candidates[:8]]

        # TOC repetition deduplication:
        # Keep later body occurrence if separated by > 3 chunks
        deduped: list[tuple[int, str]] = []
        seen: dict[str, int] = {}
        for idx, title in selected:
            m_chap = re.match(r"^(chapter\s+\d+|cap[ií]tulo\s+\d+|part\s+[0-9ivxlcdm]+|parte\s+[0-9ivxlcdm]+)", title, re.IGNORECASE)
            norm_key = m_chap.group(1).lower() if m_chap else re.sub(r"[^a-zA-Z0-9]", "", title).lower()
            if norm_key in seen:
                prev_idx = seen[norm_key]
                if idx - prev_idx > 3:
                    deduped = [(i, t) for i, t in deduped if i != prev_idx]
                    deduped.append((idx, title))
                    seen[norm_key] = idx
            else:
                seen[norm_key] = idx
                deduped.append((idx, title))

        return deduped


class TextPipeline:
    """
    Main Text Normalization Pipeline orchestrating the 4 processing stages.
    """

    def __init__(
        self,
        layout_stage: LayoutStage | None = None,
        paragraph_stage: ParagraphStage | None = None,
        typography_stage: TypographyStage | None = None,
        heading_classifier: HeadingClassifier | None = None,
    ) -> None:
        self.layout_stage = layout_stage or LayoutStage()
        self.paragraph_stage = paragraph_stage or ParagraphStage()
        self.typography_stage = typography_stage or TypographyStage()
        self.heading_classifier = heading_classifier or HeadingClassifier()

    def unwrap_pdf(
        self,
        text: str,
        context: ExecutionContext | None = None,
    ) -> str:
        """
        Execute PDF unwrap pipeline: Typography glyph normalization -> Layout cleanup -> Paragraph reconstruction.
        """
        if not text:
            return text
        if context:
            context.check_cancelled()

        from readgoblin.text.normalize import (
            dehyphenate_text,
            normalize_font_glyph_leaks,
            normalize_latex_accents,
            normalize_ligatures,
        )

        # Baseline typographical pre-healing
        step1 = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
        step1 = normalize_font_glyph_leaks(step1)
        step1 = normalize_ligatures(step1)
        step1 = normalize_latex_accents(step1)
        step1 = dehyphenate_text(step1)

        # Layout cleanup
        step2 = self.layout_stage.process(step1, context=context)

        # Paragraph healing
        step3 = self.paragraph_stage.process(step2, context=context)
        return _reconcile_hyphenation(step3)

    def normalize(
        self,
        text: str,
        context: ExecutionContext | None = None,
    ) -> tuple[str, list[str]]:
        """Execute Typography stage text sanitization."""
        return self.typography_stage.process_with_warnings(text, context=context)

    def detect_headings(
        self,
        paragraphs: list[str],
        context: ExecutionContext | None = None,
    ) -> list[tuple[int, str]]:
        """Classify headings across paragraph chunks."""
        return self.heading_classifier.classify(paragraphs, context=context)

    def process_document(
        self,
        raw_text: str,
        context: ExecutionContext | None = None,
    ) -> PipelineResult:
        """
        Execute end-to-end processing pipeline on a raw document.
        """
        from readgoblin.text.language import HeuristicDetector
        from readgoblin.text.normalize import split_paragraphs

        if context is None:
            detected_lang = HeuristicDetector().detect(raw_text[:2000]) or "en"
            ctx = ExecutionContext(
                language=detected_lang,
                metadata={
                    "apply_linguistic_rules": True,
                    "preserve_verse": True,
                },
            )
        else:
            ctx = context
            if ctx.metadata is None:
                ctx.metadata = {}
            ctx.metadata.setdefault("apply_linguistic_rules", True)
            ctx.metadata.setdefault("preserve_verse", True)
            if not ctx.language or ctx.language == "auto":
                ctx.language = HeuristicDetector().detect(raw_text[:2000]) or "en"

        ctx.check_cancelled()

        unwrapped = self.unwrap_pdf(raw_text, context=ctx)
        normalized, warnings = self.normalize(unwrapped, context=ctx)
        paragraphs = split_paragraphs(normalized)
        headings = self.detect_headings(paragraphs, context=ctx)

        return PipelineResult(
            raw_text=raw_text,
            unwrapped_text=unwrapped,
            normalized_text=normalized,
            paragraphs=paragraphs,
            headings=headings,
            warnings=warnings,
        )


# Global singleton instance for facade delegation
_DEFAULT_PIPELINE = TextPipeline()


def get_default_pipeline() -> TextPipeline:
    """Return the global default TextPipeline instance."""
    return _DEFAULT_PIPELINE
