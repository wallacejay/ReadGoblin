"""Markdown, citations, links, ranges, superscripts and arrows for speech."""

from __future__ import annotations

import re
import unicodedata
from readgoblin.speech.sanitize.tables import (
    _MATH_DENSITY_THRESHOLD,
    _MATH_EXTRA_CHARS,
    _MATH_UNICODE_CATEGORIES,
)



def _is_math_heavy(text: str) -> bool:
    """
    Check if a string clause is dominated by mathematical characters.

    Purpose:
        Heuristically calculates the ratio of mathematical and Greek characters to determine
        if an equation block should be replaced with a placeholder instead of reading out raw math.

    Usage:
        if _is_math_heavy(clause):
            ...

    Args:
        text: Sentence fragment to evaluate.

    Returns:
        True if math density exceeds threshold, False otherwise.
    """
    chars = [c for c in text if not c.isspace()]
    if len(chars) < 18:
        return False
    # Equations with 2+ nested sums or products are excessively long/unreadable for TTS
    sum_count = len(re.findall(r"\\sum|∑|\\prod|∏|\bsuma\s+(?:desde|sobre)\b|\bsum\s+(?:from|over)\b", text, re.IGNORECASE))
    if sum_count >= 2:
        return True
    math_chars = sum(
        1 for c in chars
        if unicodedata.category(c) in _MATH_UNICODE_CATEGORIES
        or c in _MATH_EXTRA_CHARS
        or unicodedata.category(c) == "Ll" and unicodedata.name(c, "").startswith("GREEK")
    )
    return math_chars / len(chars) >= _MATH_DENSITY_THRESHOLD


def sanitize_markdown_for_tts(text: str, lang: str = "es") -> str:
    """
    Remove Markdown formatting syntax so TTS speaks plain human prose instead of formatting symbols.

    Purpose:
        Converts headings (#), bold/italic asterisks (**, *), code fences (```),
        blockquotes (>), and task lists into clean, naturally spoken phrases.
    """
    if not text:
        return text

    is_en = bool(lang and lang.lower().startswith("en"))

    # 1. Fenced code blocks: ```python ... ``` -> [bloque de código] / [code block]
    code_placeholder = " [code block] " if is_en else " [bloque de código] "
    text = re.sub(r"```[a-zA-Z0-9_-]*\s*\n.*?\n```", code_placeholder, text, flags=re.DOTALL)
    # Inline code: `foo` -> foo
    text = re.sub(r"`([^`\n]+)`", r"\1", text)

    # 2. Markdown headers: # Heading -> Heading,
    text = re.sub(r"(?m)^#{1,6}\s+(.+)$", r"\1, ", text)
    # Blockquotes: > Quote -> Quote
    text = re.sub(r"(?m)^>\s*(.+)$", r"\1", text)
    # Task list checkboxes: - [x] Done -> - Done
    text = re.sub(r"(?m)^(\s*[-*+]\s+)\[[ xX]\]\s+", r"\1", text)

    # Anonymized / censored names in classical literature (e.g. "conde de M***", "ciudad de W***")
    text = re.sub(r"\b([A-ZÁÉÍÓÚÜÑ])\*{2,}", r"\1", text)
    # Hyperlink return arrows in endnotes / digital editions: "<<" or ">>"
    text = re.sub(r"\s*[<]{2,}\s*", " ", text)
    text = re.sub(r"\s*[>]{2,}\s*", " ", text)
    # Spanish dialogue dashes: "-Han querido engañarle" -> "Han querido engañarle"
    text = re.sub(r"(?m)^[ \t]*[-–—]\s*(?=[A-ZÁÉÍÓÚÜÑ«“\"'¡¿])", "", text)
    # Dialogue dash opening speech in the middle of a line, after a sentence end: 'lejos. -Felipe, eres' -> 'lejos. Felipe, eres'
    text = re.sub(r"(?<=[.!?…»])[ \t]+[-–—](?=[A-ZÁÉÍÓÚÜÑ¡¿«])", " ", text)
    # Dialogue incises and parenthetical dashes in narrative: " -me dijo-, y" -> ", me dijo, y", " - which is... - requires" -> ", which is..., requires"
    _dialogue_verbs = frozenset({
        "dijo", "respondió", "respondio", "contestó", "contesto", "añadió", "anadio",
        "pensó", "penso", "murmuró", "murmuro", "exclamó", "exclamo", "gritó", "grito",
        "preguntó", "pregunto", "susurró", "susurro", "repuso", "indicó", "indico",
        "señaló", "senalo", "agregó", "agrego", "comentó", "comento", "prosiguió", "prosiguio",
        "exclamaba", "decía", "decia", "respondía", "respondia", "pensaba", "gritaba",
        "said", "replied", "answered", "asked", "added", "thought", "whispered",
        "shouted", "remarked", "noted", "explained", "sighed", "yelled", "murmured",
        "gasped", "muttered", "stammered", "repeated", "continued", "admitted", "cried",
    })

    def _replace_incise(m: re.Match) -> str:
        inside = m.group(1).strip()
        trail = m.group(2)
        words = inside.split()
        # Guard: single-letter variable or lone word that is not a dialogue reporting verb (e.g. math subtraction 'x - y - z = 0')
        if len(words) < 2 and (not words or words[0].lower() not in _dialogue_verbs):
            return m.group(0)
        if trail in ",.;:!?":
            return f", {inside}{trail}"
        return f", {inside}, "

    text = re.sub(r"\s+[-–—]\s*([a-záéíóúüA-ZÁÉÍÓÚÜÑ\s]+?)\s*[-–—]([,.;:!?]|\s+)", _replace_incise, text)

    # Unspaced em-dashes and double-hyphens in dialogue and literary narrative (e.g. "door—slowly" or "door--slowly")
    # Preserves single hyphens in compound words like state-of-the-art or self-consistent
    text = re.sub(r"([a-zA-Z0-9áéíóúüñÁÉÍÓÚÜÑ])(?:—|--)([a-zA-Z0-9áéíóúüñÁÉÍÓÚÜÑ])", r"\1, \2", text)

    # 3. Bold / Italic / Strikethrough (strictly without leading/trailing whitespace inside)
    # **bold**
    text = re.sub(r"\*\*(\S(?:.*?\S)?)\*\*", r"\1", text)
    # *italic* (guarding so numbers or words on both sides like 3 * 5 are not matched)
    text = re.sub(r"(?<![\*\w\d])\*([^\s\*](?:.*?[^\s\*])?)\*(?![\*\w\d])", r"\1", text)
    # __bold__
    text = re.sub(r"__(\S(?:.*?\S)?)\_\_", r"\1", text)
    # _italic_ (guarding so variable_names are not matched)
    text = re.sub(r"(?<![_\w])_([^\s_](?:.*?[^\s_])?)_(?![_\w])", r"\1", text)
    # ~~strikethrough~~
    text = re.sub(r"~~(\S(?:.*?\S)?)\~\~", r"\1", text)

    # 4. Horizontal rules and scene break dividers (---, ===, ***, * * *, • • •)
    text = re.sub(r"(?m)^[ \t]*[*•#\-—_~]{1,3}(?:[ \t]+[*•#\-—_~]){2,}[ \t]*$", "", text)
    text = re.sub(r"(?m)^[=\-_*~]{3,}\s*$", "", text)

    return text


# A DOI without its 'doi:' label, as left when a line break splits 'DOI:' from the number:
# '10.5555/abc123.', '10.5555/ x0000-1111(20)12345-6.' (a space after the slash only before a digit).
_BARE_DOI = re.compile(r"(?<![\w/.])10\.\d{4,9}/(?:[ ](?=\S*\d))?\S{3,}?(?=[.,;:]?(?:\s|$))")
# A 'DOI:' label whose number went to the next sentence.
_ORPHAN_DOI_LABEL = re.compile(r"(?i)[,;]?[ \t]*\bdoi[ \t]*:[ \t]*(?=[.,;]?[ \t]*$)")


def _strip_bare_dois(text: str) -> str:
    """Drop bare DOIs and a trailing 'DOI:' label (only called when links are skipped)."""
    text, dois = _BARE_DOI.subn(" ", text)
    text, labels = _ORPHAN_DOI_LABEL.subn("", text)
    if not dois and not labels:
        return text
    text = re.sub(r"[ \t]+([,.;:])", r"\1", text).strip()
    # A sentence that was only a DOI is silent, like one that was only a link.
    return text if any(c.isalnum() for c in text) else ""


_RANGE_NUM = r"\d+(?:[.,]\d+)*"
_RANGE_CONTEXT_WORDS = (
    r"pp?\.|págs?\.|pages?|páginas?|chapters?|caps?\.|capítulos?|figs?\.|figures?|figuras?|"
    r"tables?|tablas?|vol\.|volumes?|volúmenes?|sec\.|sections?|secciones?|lines?|líneas?"
)


def _verbalize_numeric_ranges(text: str, interval_to: str) -> str:
    """
    Read numeric ranges as "A to B" ("A a B") instead of a subtraction.

    En/em dashes between two plain numbers are always ranges (math minus is U+2212 or a hyphen).
    A plain hyphen is treated as a range only in unambiguous contexts: after page/chapter/figure
    words, between two years, and between page numbers of a journal reference.
    A number glued to a preceding letter (e.g. a superscript citation "word3–5") is left untouched.
    """
    n = _RANGE_NUM

    def _short_years(m: re.Match) -> str:
        a, b = m.group(1), m.group(2)
        return f"{a}-{a[:2]}{b}" if int(b) > int(a[2:]) else m.group(0)

    # "1936-37" / "2015–18": expand the abbreviated second year so it is read as a year
    text = re.sub(r"(?<![\w.,/-])((?:1[5-9]|20)\d{2})\s*[-–—]\s*(\d{2})(?![\w/-]|\.\d)", _short_years, text)
    text = re.sub(rf"(?<![A-Za-z\d.,])({n})\s*[–—]\s*({n})(?!\d)", rf"\1{interval_to}\2", text)
    text = re.sub(
        rf"(?i)\b({_RANGE_CONTEXT_WORDS})(\s*)({n})\s*-\s*({n})(?!\d)",
        rf"\1\2\3{interval_to}\4",
        text,
    )

    def _years(m: re.Match) -> str:
        a, b = m.group(1), m.group(2)
        return f"{a}{interval_to}{b}" if int(b) >= int(a) else m.group(0)

    text = re.sub(r"(?<![\w.,/-])((?:1[0-9]|20)\d{2})-((?:1[0-9]|20)\d{2})(?![\w/-])", _years, text)
    text = re.sub(r"(?<=\d, )(\d+)-(\d+)(?= \((?:1[0-9]|20)\d{2}\))", rf"\1{interval_to}\2", text)
    text = re.sub(r"(?<=\)[:,] )(\d+)-(\d+)(?!\d)", rf"\1{interval_to}\2", text)
    text = re.sub(r"(?<=\)\:)(\d+)-(\d+)(?!\d)", rf"\1{interval_to}\2", text)
    return text


def _keep_numeric_dash(text: str) -> str:
    """
    Turn en/em dashes between word characters into hyphens (compound terms), except between two
    plain numbers: those stay so numeric ranges can be verbalized later.
    """
    def _sub(m: re.Match) -> str:
        left, right = m.group(1), m.group(2)
        if left.isdigit() and right.isdigit():
            i = m.start(1)
            while i > 0 and (text[i - 1].isdigit() or text[i - 1] in ".,"):
                i -= 1
            if i == 0 or not text[i - 1].isalpha():
                return m.group(0)
        return f"{left}-{right}"

    return re.sub(r"([a-zA-Z0-9áéíóúüñÁÉÍÓÚÜÑ])[–—]([a-zA-Z0-9áéíóúüñÁÉÍÓÚÜÑ])", _sub, text)


def _verbalize_reference_labels(text: str, lang: str = "es") -> str:
    """
    "Ref. [3]" -> "reference 3", "Refs. [4, 5]" -> "references 4, 5", "refs 25–27" -> "references 25 to 27".

    Runs before bracketed citations are dropped, so the sentence keeps its object ("see Ref. [3]").
    """
    is_en = bool(lang and lang.lower().startswith("en"))
    singular, plural = ("reference", "references") if is_en else ("referencia", "referencias")
    to_w = "to" if is_en else "a"

    def _sub(m: re.Match) -> str:
        word = plural if m.group(1).lower() == "refs" else singular
        body = m.group(2) or m.group(3)
        body = re.sub(r"\s*[–—-]\s*", f" {to_w} ", body)
        body = re.sub(r"\s*[,;]\s*", ", ", body)
        return f"{word} {body}"

    return re.sub(
        r"(?i)\b(refs?)\.?\s*(?:\[\s*(\d+(?:\s*[,;–—-]\s*\d+)*)\s*\]|(\d+(?:\s*[,;–—-]\s*\d+)*))",
        _sub,
        text,
    )


def sanitize_citations_and_urls(
    text: str, lang: str = "es", speak_links: bool = False, speak_emails: bool = True
) -> str:
    """
    Clean citations, intervals, URLs, and abbreviations for smooth speech synthesis.

    Purpose:
        1. Verbalizes common slash abbreviations ('y/o', 'and/or', 'km/h').
        2. Skips web links and DOIs, or (speak_links=True) replaces them with a spoken domain ('enlace a openai punto com').
        3. Preserves mathematical intervals ('[0, 1]' -> '0 a 1').
        4. Silences bracketed citation numbers ('Einstein [1, 2]' -> 'Einstein').
    """
    if not text:
        return text

    is_en = bool(lang and lang.lower().startswith("en"))

    # 1. Common slash abbreviations
    text = re.sub(r"\by/o\b", "y o", text)
    text = re.sub(r"\band/or\b", "and or", text, flags=re.IGNORECASE)
    text = re.sub(r"\bc/u\b", "cada uno", text)
    text = re.sub(r"\bkm/h\b", "kilometers per hour" if is_en else "kilómetros por hora", text)
    text = re.sub(r"\bm/s\b", "meters per second" if is_en else "metros por segundo", text)

    # 2. URLs: skipped by default; with speak_links they become a spoken domain summary
    def _url_sub(m: re.Match) -> str:
        if not speak_links:
            return " "
        domain = m.group(1)
        dot = " dot " if is_en else " punto "
        spoken = domain.replace(".", dot)
        prefix = "link to " if is_en else "enlace a "
        return f" {prefix}{spoken} "

    text = re.sub(r"https?://(?:www\.)?([a-zA-Z0-9.-]+\.[a-zA-Z]{2,})(?:/[^\s)\],;]*)?", _url_sub, text)

    # 2b. URLs without http(s) (e.g. www.nature.com or github.com/user/repo)
    text = re.sub(r"(?i)\bwww\.([a-zA-Z0-9.-]+\.[a-zA-Z]{2,})(?:/[^\s)\],;]*)?", _url_sub, text)
    _WEB_TLDS = r"(?:com|org|net|edu|gov|io|ai|co|info|biz|me)"
    text = re.sub(
        rf"(?i)(?<![\w@/])([a-zA-Z0-9-]+\.{_WEB_TLDS})(?:/[a-zA-Z0-9._~:/?#\[\]@!$&'()*+,;=-]*)?",
        _url_sub,
        text,
    )

    # 2c. Email addresses: user@example.com -> user at example dot com
    def _email_sub(m: re.Match) -> str:
        user = m.group(1)
        domain = m.group(2)
        at_word = " at " if is_en else " arroba "
        dot_word = " dot " if is_en else " punto "
        spoken_domain = domain.replace(".", dot_word)
        if not speak_emails:
            return " "
        return f" {user}{at_word}{spoken_domain} "

    text = re.sub(r"\b([a-zA-Z0-9._%+-]+)@([a-zA-Z0-9.-]+\.[a-zA-Z]{2,})\b", _email_sub, text)

    # 2d. DOIs: doi: 10.xxxx/... or https://doi.org/10.xxxx/...
    doi_sub = (" DOI reference " if is_en else " referencia DOI ") if speak_links else " "
    text = re.sub(
        r"(?i)\b(?:https?://(?:dx\.)?doi\.org/|doi:\s*)(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)",
        doi_sub,
        text,
    )

    if not speak_links:
        text = _strip_bare_dois(text)
        # Tidy what a removed link leaves behind: empty brackets and a space before punctuation
        text = re.sub(r"[(\[]\s*[)\]]", "", text)
        text = re.sub(r"[ \t]+([,.;:])", r"\1", text)

    # 3. Mathematical intervals: e.g. "en el intervalo [0, 1]" or "[0, 10]"
    interval_to = " to " if is_en else " a "
    text = re.sub(
        r"(?i)(\b(?:intervalo|interval|rango|range|en|in|de|from|between|entre|∈)\s*)\[\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\]",
        rf"\1 \2{interval_to}\3 ",
        text,
    )
    text = re.sub(
        r"\[\s*0\s*,\s*(-?\d+(?:\.\d+)?)\s*\]",
        rf" 0{interval_to}\1 ",
        text,
    )

    text = _verbalize_reference_labels(text, lang=lang)

    # 4. Bibliographical citations: [1], [2, 3], [4-7] following word or punctuation
    text = re.sub(
        r"(?<=[a-zA-Z\u00C0-\u024F.,;:!?”\")])\]?\s*\[\s*[1-9]\d{0,3}(?:\s*[-–—,;]\s*[1-9]\d{0,3})*\s*\]",
        "",
        text,
    )

    # 4b. Numeric ranges: "1990–2000", "3.9–4.5", "pp. 45-47", "1547-1616", "Nature 521, 436-444 (2015)".
    # Runs after bracketed citations are removed so that "[12, 15–18]" is dropped, not verbalized.
    text = _verbalize_numeric_ranges(text, interval_to)

    # 5. Technical classification codes (PACS, MSC)
    pacs_sub = " PACS code " if is_en else " código PACS "
    text = re.sub(r"(?i)\bPACS\s*(?:numbers?|indices|codes?)?[:\s]+[0-9\.\+,;\sA-Za-z-]{6,}\b", pacs_sub, text)

    # 6. arXiv preprint lines (e.g. arXiv:2101.00001v6 [quant-ph] 18 Aug 2021)
    arxiv_sub = " arXiv preprint " if is_en else " prepublicación arXiv "
    text = re.sub(
        r"(?i)\barXiv:\s*\d{4}\.\d{4,5}(?:v\d+)?(?:\s*\[[a-zA-Z\.\-]+\])?(?:\s+\d{1,2}\s+[A-Za-z]{3}\s+\d{4})?",
        arxiv_sub,
        text,
    )

    # 7. Copyright year notation: © 2001 or °c 2001 (TeX OCR degree artifact)
    text = re.sub(r"(?:©|°[cC])\s*(\d{4})\b", r" copyright \1 ", text)

    # 8. LaTeX citations and cross-references: ~\cite{...}, \cite{...}, \ref{...}, \label{...}
    text = re.sub(r"~?\\?\s*cite\s*\{[^}]*\}", "", text)
    text = re.sub(r"\\label\{[^}]*\}", "", text)

    def _ref_sub(m: re.Match) -> str:
        ref_id = m.group(1).strip()
        if re.match(r"^[0-9]+(?:\.[0-9]+)?$", ref_id):
            return f" {ref_id} "
        if ":" in ref_id:
            tail = ref_id.split(":")[-1]
            if tail.isdigit():
                return f" {tail} "
        return " "

    text = re.sub(r"~?\\?\s*(?:eq)?ref\s*\{([^}]*)\}", _ref_sub, text)

    # 9. Tokenization and OCR table artifacts (@-@, 124;, (124s))
    text = text.replace("@-@", "-")
    text = re.sub(r"(?:^|(?<=\s))(?:[-—–]\s*)?124\s*;\s*", " ", text)
    text = re.sub(r"(?:^|(?<=\s))(?:\"|\')?124s?[;,]?(?:\"|\')?\s*", " ", text)
    text = re.sub(r"\(\s*124s?\s*\)[;,]?", " ", text)
    text = re.sub(r"(?:\b124?s?[;,]\s*){3,}", " ", text)

    return text


_COMMON_EXTENSIONS = frozenset({
    "tex", "pdf", "doc", "docx", "ppt", "pptx", "xls", "xlsx",
    "txt", "csv", "json", "bib", "py", "cpp", "hpp", "java",
    "html", "htm", "css", "js", "ts", "xml", "yaml", "yml",
    "toml", "log", "zip", "tar", "gz", "md", "sh", "bat", "ini", "cfg",
})


_SUPERSCRIPT_DIGITS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")


def _superscript_body(sup: str) -> str:
    sign = "-" if sup.startswith("⁻") else ("+" if sup.startswith("⁺") else "")
    digits = sup.lstrip("⁺⁻").translate(_SUPERSCRIPT_DIGITS)
    if not sign and digits not in ("2", "3"):
        return sup
    return f"^{{{sign}{digits}}}" if sign or len(digits) > 1 else f"^{digits}"


def _superscripts_to_caret(text: str) -> str:
    """
    Rewrite unambiguous Unicode superscripts as caret exponents before NFKC flattens them.

    "m²" -> "m^2", "s⁻¹" -> "s^{-1}". A lone ¹ or ⁴-⁹ after a word is left alone: it is
    usually a footnote marker, not an exponent.
    """
    return re.sub(
        r"(?<=[A-Za-z0-9\)\]µμ])([⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)(?![⁺⁻])",
        lambda m: _superscript_body(m.group(1)),
        text,
    )


def _spoken_subscripts(text: str) -> str:
    """Plain subscripts on a single-letter variable: a_i, b_{ij}, m_H -> "a i", "b ij", "m H"."""
    text = re.sub(r"(?<![A-Za-z0-9_])([A-Za-z\u0370-\u03ff])_\{([^{}\s]{1,12})\}", r"\1 \2", text)
    return re.sub(r"(?<![A-Za-z0-9_])([A-Za-z\u0370-\u03ff])_([A-Za-z0-9]{1,3})(?![A-Za-z0-9_])", r"\1 \2", text)


def _spoken_arrows_and_comparisons(text: str, lang: str = "es") -> str:
    """
    Verbalize arrows and comparison signs that mean "to" / "less than" rather than "implies".

    "f: X → Y" -> "f from X to Y"; "x → 0" -> "x tends to 0"; any other "→" -> "to";
    "P < 0.001" -> "P less than 0.001"; "n > 5" -> "n greater than 5". Double arrows keep
    "implies", and angle brackets that frame kets, bras or tags are not touched.
    """
    is_en = bool(lang and lang.lower().startswith("en"))
    var = r"[A-Za-zͰ-Ͽ]"
    from_w, to_w, tends_w, maps_w = (
        ("from", "to", "tends to", "maps to") if is_en else ("de", "en", "tiende a", "se aplica en")
    )
    text = re.sub(rf"(?<![A-Za-z0-9])({var})\s*:\s*([^\s→:,;]{{1,12}})\s*→\s*", rf"\1 {from_w} \2 {to_w} ", text)
    text = re.sub(rf"(?<![A-Za-z0-9])({var})\s*→\s*(?=[-−]?(?:0\b|\d|∞|infinity))", rf"\1 {tends_w} ", text)
    text = re.sub(r"\s*→\s*", f" {to_w if is_en else 'a'} ", text)
    text = re.sub(r"\s*↦\s*", f" {maps_w} ", text)

    lt, gt = ("less than", "greater than") if is_en else ("menor que", "mayor que")
    le, ge = ("less than or equal to", "greater than or equal to") if is_en else ("menor o igual que", "mayor o igual que")
    operand_l = r"(?<=[\w\)\]%])"
    operand_r = r"(?=[\w\(\[\-−±])"
    text = re.sub(rf"{operand_l}\s*<=\s*{operand_r}", f" {le} ", text)
    text = re.sub(rf"{operand_l}\s*>=\s*{operand_r}", f" {ge} ", text)
    text = re.sub(rf"{operand_l}\s+<\s+{operand_r}", f" {lt} ", text)
    text = re.sub(rf"{operand_l}\s+(?<![\-=>|])>\s+{operand_r}", f" {gt} ", text)
    text = re.sub(r"(?<=[A-Za-z\)])<(?=\d)", f" {lt} ", text)
    text = re.sub(r"(?<=[A-Za-z\)])(?<![\-=>|])>(?=\d)", f" {gt} ", text)
    text = re.sub(r"(?<![\w<>|])(?<!\|\s)<\s*(?=\d)", f"{lt} ", text)
    text = re.sub(r"(?<![\w<>|\-=])(?<!\|\s)>\s*(?=\d)", f"{gt} ", text)
    return text


def _spoken_true_minus(text: str, lang: str = "es") -> str:
    """
    A spaced U+2212 (or a hyphen between a closing and an opening bracket) is a subtraction,
    not a narrative dash: "f(x) − f(y)" -> "f(x) minus f(y)".
    """
    minus = "minus" if lang and lang.lower().startswith("en") else "menos"
    text = re.sub(r"(?<=\S)[ \t]+−[ \t]+(?=\S)", f" {minus} ", text)
    text = re.sub(r"(?<=[\)\]])−(?=[\(\[A-Za-z0-9])", f" {minus} ", text)
    return re.sub(r"(?<=[\)\]])[ \t]+-[ \t]+(?=[A-Za-zͰ-Ͽ]?\()", f" {minus} ", text)


_CITATION_LIKE = re.compile(
    r"\b(?:1[5-9]\d\d|20\d\d)\b|\bet\s+al\b|\bpp?\.|\b(?:Figs?|Tables?|Tab|Eqs?|Secs?|Chaps?|Refs?)\b|[A-ZÁÉÍÓÚÑ][a-záéíóúñ]{4,}"
)


def _is_citation_like(content: str) -> bool:
    """True for bracket contents such as "Burnside 1911, p. 45" or "Fig. 2, Table 1" (not an operator pair)."""
    return bool(_CITATION_LIKE.search(content))


_EQ_NUM = r"\d+(?:\.\d+)*[a-z]?"


def _verbalize_equation_refs(text: str, lang: str = "es") -> str:
    """
    "Eq. (3.2)" -> "equation 3.2", "Eqs. (3.2)–(3.4)" -> "equations 3.2 to 3.4" (Spanish: Ec., Ecs.).

    Parentheses are consumed only when they belong to the number, so "(Eq. 3)" keeps its closing one.
    """
    is_en = bool(lang and lang.lower().startswith("en"))
    to_w = "to" if is_en else "a"
    words = (
        {"eq": "equation", "eqs": "equations"} if is_en else {"ec": "ecuación", "ecs": "ecuaciones"}
    )
    head = "eqs?" if is_en else "ecs?"

    def _sub(m: re.Match) -> str:
        word = words[m.group(1).lower()]
        first = m.group(2) or m.group(3)
        second = m.group(4) or m.group(5)
        return f"{word} {first}" + (f" {to_w} {second}" if second else "")

    pattern = (
        rf"(?i)\b({head})\.?\s*(?:\(\s*({_EQ_NUM})\s*\)|({_EQ_NUM}))"
        rf"(?:\s*[–—-]\s*(?:\(\s*({_EQ_NUM})\s*\)|({_EQ_NUM})))?"
    )
    return re.sub(pattern, _sub, text)
