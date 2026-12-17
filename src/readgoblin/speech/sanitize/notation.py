"""Dates, footnote markers, formula condensing and verse pauses."""

from __future__ import annotations

import itertools
import re



_ISO_DATE = re.compile(r"(?<![\d.\-/])((?:1[5-9]|20)\d{2})-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])(?![\d\-/])")

_FOOTNOTE_SUFFIX = (
    r"(?:ed|ing|ion|ions|ly|es|s|ous|ity|ies|ence|ance|ment|ness|ure|"
    r"ado|ada|ados|adas|ido|ida|idos|idas|ción|ciones|mente|dad|dades|ente|ante|ismo|ura)"
)
_FOOTNOTE_GLUED = re.compile(
    rf"\b([a-záéíóúüñ]{{2,}}{_FOOTNOTE_SUFFIX})\d{{1,2}}(?:[,–-]\d{{1,2}})*(?=[\s.,;:)]|$)"
)
# Lower-case Latin letters (ASCII and Latin-1), so the rules below also cover fr/de/it/pt words.
_LOWER = "a-zß-öø-ÿ"
# A note number or a list/range of them: '7', '25,26', '11–16'.
_NOTE_NUMBERS = r"\d{1,3}(?:[,–-]\d{1,3})*"
_FOOTNOTE_AFTER_STOP = re.compile(rf"(?m)\b([{_LOWER}]{{4,}}[.!?]){_NOTE_NUMBERS}(?=\s+[A-ZÀ-ÖØ-Þ]|[ \t]*$)")
# Note numbers glued after a comma, semicolon or colon and followed by a word: 'dyes,25,26 and', 'studies;7 later'.
# (A capital first letter is allowed here because punctuation already separates the number: German nouns.)
_FOOTNOTE_AFTER_PUNCT = re.compile(
    rf"(?m)\b([A-ZÀ-ÖØ-Þ]?[{_LOWER}]{{3,}}[,;:]){_NOTE_NUMBERS}(?=\s+[^\W\d_]|[ \t]*$)"
)
# Note numbers glued to 'et al.': 'Smith et al.83 measured'.
_FOOTNOTE_ET_AL = re.compile(rf"\b(et al\.){_NOTE_NUMBERS}(?=[\s,;:]|$)")
# A list or range of note numbers glued directly to any word: 'cortex143-147', 'Chan81,82', 'spin11,12'.
# A single glued number stays ('log10', 'base64'): only two or more numbers mark a note.
_FOOTNOTE_GLUED_LIST = re.compile(
    rf"(?<![\w-])([A-ZÀ-ÖØ-Þ]?[{_LOWER}]{{3,}})(\d{{1,3}}(?:[,–-]\d{{1,3}})+)(?=[\s.,;:)]|$)"
)
_NOTE_NUMBER_SPLIT = re.compile(r"[,–-]")


def _drop_glued_note_list(match: re.Match[str]) -> str:
    """Drop the numbers only when they read as notes: strictly increasing, without leading zeros ('1,000')."""
    parts = _NOTE_NUMBER_SPLIT.split(match.group(2))
    if any(len(p) > 1 and p.startswith("0") for p in parts):
        return match.group(0)
    numbers = [int(p) for p in parts]
    if all(a < b for a, b in itertools.pairwise(numbers)):
        return match.group(1)
    return match.group(0)


# A single note number glued to a word ('tissue32'); dropped only in documents whose profile says they cite
# this way (see document_profile), because in one sentence it looks like an identifier ('log10').
_FOOTNOTE_GLUED_SINGLE = re.compile(rf"(?<![\w-])([A-ZÀ-ÖØ-Þ]?[{_LOWER}]{{3,}})(\d{{1,3}})(?=[\s.,;:)]|$)")


def _strip_single_glued_notes(text: str, keep_tokens: frozenset[str], math_functions: frozenset[str]) -> str:
    """Drop a single note number glued to a word, except function exponents and tokens the document repeats."""

    def _sub(m: re.Match[str]) -> str:
        if m.group(1).lower() in math_functions or m.group(0) in keep_tokens:
            return m.group(0)
        return m.group(1)

    return _FOOTNOTE_GLUED_SINGLE.sub(_sub, text)


def _strip_footnote_markers(text: str) -> str:
    """Drop note numbers glued to words ('regulated1,2', 'cortex143-147', 'editor.1 Next', 'dyes,25,26 and', 'et al.83').

    Identifiers and chemistry ('python3', 'base64', 'CO2') are untouched: a number glued directly to a word is
    only dropped after a typical word ending, and otherwise only when punctuation separates it from the word.
    """
    text = _FOOTNOTE_GLUED.sub(r"\1", text)
    text = _FOOTNOTE_GLUED_LIST.sub(_drop_glued_note_list, text)
    text = _FOOTNOTE_ET_AL.sub(r"\1", text)
    text = _FOOTNOTE_AFTER_PUNCT.sub(r"\1", text)
    return _FOOTNOTE_AFTER_STOP.sub(r"\1", text)


_MATH_CHARS = set("=+−*^∫∑∏∂∇√≈≠≤≥∞×·→⇒±<>|⟨⟩∈∉⊂⊆∪∩∝≡∼≃")
_FORMULA_PUNCT = re.compile(r"^[\[\](){}|,;:.]+$")
_WORD_TOKEN_RE = re.compile(r"^[^\W\d_]{2,}(?:[-'’][^\W\d_]+)*$")
_FORMULA_TRAILING = ".,;:"


_SHORT_WORDS_EN = frozenset(
    "the and for are was but not can has its one out who how now may use any new two see set let via per off our own put "
    "yes why way is of in to on at by an as or it we be if so no do he me my up us am go".split()
)
_SHORT_WORDS_ES = frozenset(
    "el la los las un una de del en y o u a al es se su no si lo le por con sin que qué más mas muy son fue ser han hay "
    "sus les nos mi me te ya ni tan".split()
)
_FUNCTION_NAMES = frozenset({"sin", "cos", "tan", "exp", "log", "ln", "lim", "det", "sinh", "cosh", "tanh", "arg", "max"})


def _formula_token_kind(token: str, article_letters: frozenset[str], short_words: frozenset[str] = frozenset()) -> str:
    """Classify a whitespace token as 'strong' math, 'weak' filler that may sit inside a formula, or 'word'."""
    core = token.rstrip(_FORMULA_TRAILING).strip("()[]{}")
    if not core:
        return "weak"
    if core.lower() in _FUNCTION_NAMES:
        return "weak"
    if _WORD_TOKEN_RE.match(core):
        # Short alphabetic tokens that are not function words ('dq', 'En', 'cn') are variable names
        if len(core) <= 3 and core.lower() not in short_words and not (core[0].isupper() and token.endswith(".")):
            return "weak"  # (a capitalised abbreviation such as 'Fig.' or 'Eq.' stays a word)
        return "word"
    if any(c in _MATH_CHARS or "\u0370" <= c <= "\u03ff" or "\u2200" <= c <= "\u22ff" for c in core):
        return "strong"
    if re.search(r"[A-Za-z]\(|\)\(|[A-Za-z]\d|\d[A-Za-z]|[A-Za-z]_|\^", core):
        return "strong"
    if core.isdigit() or re.fullmatch(r"[\d.,]+", core):
        return "weak"
    if len(core) == 1 and core.isalpha() and core not in article_letters:
        return "weak"
    if re.fullmatch(r"[-−/~]+|[-−/~][\w.]+|[\w.]+[-−/~]", core):
        return "weak"
    return "word"


def _condense_formulas(text: str, lang: str = "es", min_tokens: int = 7, min_strong: int = 3) -> str:
    """Replace long runs of mathematical tokens with the word 'equation' (a spoken placeholder)."""
    is_en = bool(lang and lang.lower().startswith("en"))
    articles = frozenset("aAI") if is_en else frozenset("aAyYoOeEuU")
    placeholder = "equation" if is_en else "ecuación"
    matches = list(re.finditer(r"\S+", text))
    short_words = _SHORT_WORDS_EN if is_en else _SHORT_WORDS_ES
    kinds = [_formula_token_kind(m.group(0), articles, short_words) for m in matches]
    out: list[str] = []
    cursor = 0
    i = 0
    n = len(matches)
    while i < n:
        if kinds[i] == "word":
            i += 1
            continue
        j = i
        while j < n and kinds[j] != "word":
            j += 1
        # trim weak tokens at both ends so the placeholder hugs the first and last real formula token
        a, b = i, j
        while a < b and kinds[a] == "weak" and _FORMULA_PUNCT.match(matches[a].group(0)):
            a += 1
        while b > a and kinds[b - 1] == "weak" and _FORMULA_PUNCT.match(matches[b - 1].group(0)):
            b -= 1
        if b - a >= min_tokens and sum(1 for k in kinds[a:b] if k == "strong") >= min_strong:
            last = matches[b - 1].group(0)
            tail = last[len(last.rstrip(_FORMULA_TRAILING)):]
            out.append(text[cursor:matches[a].start()])
            out.append(placeholder + tail[:1])
            cursor = matches[b - 1].end()
        i = j
    out.append(text[cursor:])
    return "".join(out)


def _verse_line_pauses(text: str) -> str:
    """Verse kept as separate lines gets a brief pause at each line end that has no punctuation of its own."""
    lines = text.split("\n")
    filled = [i for i, l in enumerate(lines) if l.strip()]
    if len(filled) < 4:
        return text
    rest = filled[1:]
    if sum(1 for i in rest if lines[i].lstrip()[:1].isupper() or lines[i].lstrip()[:1] in "¡¿«“\"'") / len(rest) < 0.7:
        return text
    for i in filled[:-1]:
        stripped = lines[i].rstrip()
        if stripped and (stripped[-1].isalnum() or stripped[-1] in ")]»”\"'"):
            lines[i] = stripped + ","
    return "\n".join(lines)


def _verbalize_iso_dates(text: str, lang: str = "es") -> str:
    """Read 2020-12-05 as a date ('5 de diciembre de 2020' / 'December 5, 2020')."""
    is_en = bool(lang and lang.lower().startswith("en"))
    en = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
    es = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre"]

    def _sub(m: re.Match) -> str:
        y, mo, d = m.group(1), int(m.group(2)), int(m.group(3))
        if is_en:
            return f"{en[mo - 1]} {d}, {y}"
        return f"{d} de {es[mo - 1]} de {y}"

    return _ISO_DATE.sub(_sub, text)
