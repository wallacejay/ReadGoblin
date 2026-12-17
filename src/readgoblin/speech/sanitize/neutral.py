"""Language-neutral speech sanitizer.

Used by ``sanitize_for_tts`` for languages that have no dedicated sanitizer (see
``readgoblin.text.languages``). It performs only cleanup that does not depend on the language:
Unicode normalization, markup and control-character removal, typographic symbols and the reading
rules that remove content (links, e-mails, footnote marks).

It deliberately does NOT verbalize anything (numbers, ordinals, dates, abbreviations, Roman numerals,
units, equations, minus signs): every such rule needs words of a specific language, and reading
Spanish or English words inside another language's voice is worse than leaving the text untouched.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable

from readgoblin.speech.reading_options import ReadingOptions
from readgoblin.speech.sanitize.document_profile import MATH_FUNCTIONS, NEUTRAL, DocumentProfile
from readgoblin.speech.sanitize.lexicon import Lexicon, lexicon_for
from readgoblin.speech.sanitize.notation import (
    _strip_footnote_markers,
    _strip_single_glued_notes,
    _verse_line_pauses,
)
from readgoblin.speech.sanitize.tables import _EMOJI_PATTERN, _TTS_SAFE_CHARS, _TYPOGRAPHIC_BASE
from readgoblin.speech.sanitize.text_basics import _BARE_DOI, _strip_bare_dois

_URL = re.compile(r"(?i)\b(?:https?://|www\.)[^\s)\],;]+")
_DOI = re.compile(r"(?i)\b(?:https?://(?:dx\.)?doi\.org/|doi:\s*)10\.\d{4,9}/[-._;()/:A-Za-z0-9]+")
_EMAIL = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")

# Bracketed citation numbers: '[1]', '[2, 3]', '[4-7]', '[12; 15–18]'.
_BRACKET_CITATION = re.compile(r"\[\s*[1-9]\d{0,3}(?:\s*[-–—,;]\s*[1-9]\d{0,3})*\s*\]")
# A bracket right after one of these words is a mathematical interval, not a citation.
_INTERVAL_WORDS = frozenset({"interval", "intervalle", "intervall", "intervallo", "intervalo", "range", "plage"})
_YEAR_END = re.compile(r"(?<!\d)(?:1[5-9]|20)\d\d$")
_NUMBERS = re.compile(r"\d+")
_LAST_WORD = re.compile(r"([^\W\d_]+)\W*$")


# Bra-ket notation: '⟨φ|ψ⟩', '|0⟩', '⟨ψ|' (short contents only, so prose with bars is never touched).
_STATE = r"[^|⟨⟩\n]{1,12}"
_BRAKET = re.compile(rf"⟨({_STATE})\|({_STATE})⟩")
_KET = re.compile(rf"\|({_STATE})⟩")
_BRA = re.compile(rf"⟨({_STATE})\|")
# A Greek word (four or more Greek letters, or any accented Greek letter) is foreign text, not notation:
# it is left alone and dropped by the final safety net, as before.
_GREEK_ACCENTED = "άέήίόύώΐΰϊϋΆΈΉΊΌΎΏ\u1f00-\u1fff"
_GREEK_WORD = re.compile(
    rf"[\u0370-\u03ff\u1f00-\u1fff]{{4,}}|[\u0370-\u03ff]*[{_GREEK_ACCENTED}][\u0370-\u03ff\u1f00-\u1fff]*"
)
# Spans the symbol reading never touches: links, DOIs, e-mail addresses (spoken when the rules ask) and Greek words.
_PROTECTED = re.compile(
    "|".join(p.pattern.removeprefix("(?i)") for p in (_DOI, _URL, _BARE_DOI, _EMAIL, _GREEK_WORD)), re.IGNORECASE
)
# A lone Greek letter that opens a sentence before a capitalized word or a list label is a bullet glyph the
# PDF font mapped to a letter ('Ω Non verrà...', 'Ω 1) ...'): it is dropped, not read as 'omega'.
_GREEK_BULLET = re.compile(
    r"(?:^|(?<=\n)|(?<=[.:?!][ \t])|(?<=[.:?!][ \t]{2}))[\u0391-\u03a9\u03b1-\u03c9][ \t]+"
    r"(?=\d{1,2}\)|[a-z]\)|[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'’])"
)
# A numeric range '12-15', '1990–2000', '1935-36' (not part of a longer chain such as a date or an ISBN).
_RANGE = re.compile(r"(?<![\w/–-])(?<!\d[.,])(\d{1,4})[-–](\d{1,4})(?![\w/–-]|[.,]\d|[-–]\d)")
# A decimal point in a clearly numeric context ('0.01', '2.3 %', '2.3±0.6', '< 0.05'); section, figure and
# equation numbers ('Kapitel 8.4', '(6.40)') keep their point.
_DECIMAL_POINT = re.compile(
    r"(?<![\w.,])(?:(0)\.(\d+)|(\d+)\.(\d{1,2})(?=\s?(?:%|±|‰))|(?<=[=<>±≈≤≥] )(\d+)\.(\d+)|(?<=±)(\d+)\.(\d+))(?!\d|\.\d)"
)
# In Italian and Portuguese '1° deve', '2°ed.' are ordinals written with a degree sign: a small number followed
# by a word (not by a temperature unit) becomes '1º', which espeak-ng reads as an ordinal.
_DEGREE_AS_ORDINAL = re.compile(r"(?<![\d.,])([1-9]|[12]\d|3[01])\s?°(?=\s?(?![CFK]\b)[^\W\d_])")
_DEGREES_C = re.compile(r"(?<=\d)\s?°\s?C\b")
_DEGREES = re.compile(r"(?<=\d)\s?°(?![CFK]\b)")


def _range_sub(lexicon: Lexicon) -> Callable[[re.Match[str]], str]:
    def _sub(m: re.Match[str]) -> str:
        a, b = m.group(1), m.group(2)
        if len(b) < len(a) and int(b) < int(a[-len(b) :] or 0) + 10 ** len(b):
            b_full = a[: len(a) - len(b)] + b  # abbreviated end: '1935-36' -> 1936, 'pp. 225-27' -> 227
            if int(b_full) > int(a):
                return f"{a} {lexicon.range_word} {b_full}"
        if int(b) >= int(a) and len(b) >= len(a):
            return f"{a} {lexicon.range_word} {b}"
        return m.group(0)  # '2-1' is a subtraction

    return _sub


# Ordinals written with a suffix: '2e année', '4ème édition' (a number before a word), and Roman centuries
# 'XIXe siècle', 'XXe,' (two or more numerals, or one before 'siècle'). Stephanus pages ('245e') and formulas
# ('2e⇤') are not followed by a word and stay.
_ORDINAL_NUMBER = re.compile(r"(?<![\w.])([2-9]|[1-9]\d{1,2})(?:e|ème|ᵉ)(?=\s+[A-Za-zÀ-ÖØ-öø-ÿŒœ]{2,})")
_ORDINAL_ROMAN = re.compile(r"\b([IVXLC]{2,}|[IVX](?=(?:e|ème|ᵉ)\s+siècle))(?:e|ème|ᵉ)(?=[\s,.;:)]|$)")
_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def _roman_value(numeral: str) -> int:
    total = 0
    for i, ch in enumerate(numeral):
        value = _ROMAN[ch]
        total += -value if i + 1 < len(numeral) and _ROMAN[numeral[i + 1]] > value else value
    return total


def _expanded(m: re.Match[str], words: str) -> str:
    """Abbreviation words: a full stop kept at the end of the sentence ('ecc.' -> 'eccetera.'), and a space
    before a glued number or word ('cap.6' -> 'capitolo 6')."""
    rest = m.string[m.end() :]
    if not rest.strip():
        return words + "."
    if rest[0].isalnum() and not words.endswith(" "):
        return words + " "
    return words


def _decimal_comma(m: re.Match[str]) -> str:
    groups = [g for g in m.groups() if g is not None]
    return f"{groups[0]},{groups[1]}"


# ASCII relations are read only where they are clearly mathematical.
_ASCII_EQ = re.compile(r"(?<![=<>!:])=(?![=>])")
_ASCII_LT = re.compile(r"(?<=[\s\d)])<(?=[\s\d(−-])")
_ASCII_GT = re.compile(r"(?<=[\s\d)])>(?=[\s\d(−-])")
_ASCII_RELATIONS = frozenset("=<>")


def _verbalize_symbols(text: str, lexicon: Lexicon) -> str:
    """Read Greek letters, operators, kets and micro-units with the words of ``lexicon``'s language.

    Symbols the lexicon has no word for are left to the final safety net (dropped), never read with
    another language's word. Links, e-mail addresses, DOIs and Greek words are left untouched.
    """
    parts = []
    last = 0
    for m in _PROTECTED.finditer(text):
        parts.append(_verbalize_segment(text[last : m.start()], lexicon))
        parts.append(m.group(0))
        last = m.end()
    parts.append(_verbalize_segment(text[last:], lexicon))
    # A word that replaced a symbol must not leave a stray space before punctuation: 'vers ∞.' -> 'vers infini.'
    return re.sub(r"[ \t]+(?=[,.;:!?])", "", "".join(parts))


def _verbalize_segment(text: str, lexicon: Lexicon) -> str:
    text = _GREEK_BULLET.sub("", text)
    text = _BRAKET.sub(lambda m: f" {lexicon.bra} {m.group(1)} {lexicon.ket} {m.group(2)} ", text)
    text = _KET.sub(lambda m: f" {lexicon.ket} {m.group(1)} ", text)
    text = _BRA.sub(lambda m: f" {lexicon.bra} {m.group(1)} ", text)
    for pattern, words in lexicon.abbreviations:
        text = re.sub(pattern, lambda m, w=words: _expanded(m, w), text)
    if lexicon.ordinal_suffix:
        suffix = lexicon.ordinal_suffix
        text = _ORDINAL_NUMBER.sub(lambda m: m.group(1) + suffix, text)
        text = _ORDINAL_ROMAN.sub(lambda m: f"{_roman_value(m.group(1))}{suffix}", text)
    if lexicon.range_word:
        text = _RANGE.sub(_range_sub(lexicon), text)
        text = _DECIMAL_POINT.sub(_decimal_comma, text)
    if lexicon.ordinal_indicators:
        text = _DEGREE_AS_ORDINAL.sub(r"\1º ", text)  # '2°ed.' -> '2º ed.': espeak needs the space
    if lexicon.degrees[0]:
        text = _DEGREES_C.sub(f" {lexicon.degrees[1]}", text)
        text = _DEGREES.sub(f" {lexicon.degrees[0]}", text)
    for unit, words in lexicon.micro_units:
        text = re.sub(rf"(?<![^\W\d_])μ{unit}\b", f" {words} ", text)
    words_for = dict(lexicon.math)
    if "=" in words_for:
        text = _ASCII_EQ.sub(f" {words_for['=']} ", text)
    if "<" in words_for:
        text = _ASCII_LT.sub(f" {words_for['<']} ", text)
    if ">" in words_for:
        text = _ASCII_GT.sub(f" {words_for['>']} ", text)
    for symbol, words in lexicon.math:
        if symbol not in _ASCII_RELATIONS and symbol in text:
            text = text.replace(symbol, f" {words} ")
    greek = dict(lexicon.greek)
    return "".join(f" {greek[c]} " if c in greek else c for c in text)


def _drop_bracket_citations(text: str) -> str:
    """Drop '[n]' citations that follow a word or punctuation, as the en/es sanitizer does.

    A citation after a year ('en 1923 [29]') or opening the sentence is dropped too. Brackets after any
    other number or a symbol ('x ∈ [1, 2]') and after an interval word ('intervalle [1, 2]') stay.
    """

    def _sub(m: re.Match[str]) -> str:
        before = text[: m.start()].rstrip(" \t")
        if not before or _YEAR_END.search(before):
            # A citation opening the sentence ends the previous one, and 'en 1923 [29]' is a citation;
            # years in brackets ('2020 [1934]', an original edition) stay.
            return "" if all(int(n) < 1000 for n in _NUMBERS.findall(m.group(0))) else m.group(0)
        if not (before[-1].isalpha() or before[-1] in ".,;:!?”\")]»"):
            return m.group(0)
        word = _LAST_WORD.search(before)
        if word and word.group(1).casefold() in _INTERVAL_WORDS:
            return m.group(0)
        return ""

    text = _BRACKET_CITATION.sub(_sub, text)
    # Tidy the space left before punctuation: 'limite [1], aliado' -> 'limite, aliado'.
    return re.sub(r"(?<=\S)[ \t]+(?=[,.;:])", "", text)


# 'n.º 5' and '1.º' are written forms of 'nº 5' and '1º'.
_ORDINAL_DOT = re.compile(r"(?<=[\dNn])\.(?=[ºª])")
_PROTECT_ORDINALS = str.maketrans({"º": "\ue000", "ª": "\ue001"})  # private-use: NFKC leaves them alone
_RESTORE_ORDINALS = str.maketrans({"\ue000": "º", "\ue001": "ª"})

_UMLAUTS = {"a": "ä", "e": "ë", "i": "ï", "o": "ö", "u": "ü", "A": "Ä", "E": "Ë", "I": "Ï", "O": "Ö", "U": "Ü"}


def _typographic_replacements() -> list[tuple[str, str]]:
    """The shared typographic table, with spoken words (currency names) replaced by a silent space."""
    return [(old, " " if any(c.isalpha() for c in new) else new) for old, new in _TYPOGRAPHIC_BASE]


_TYPOGRAPHIC_NEUTRAL = _typographic_replacements()


def sanitize_generic(
    text: str, options: ReadingOptions, lang: str = "", profile: DocumentProfile = NEUTRAL
) -> str:
    """Clean ``text`` for speech without language-specific verbalization of numbers, dates or units.

    When ``lang`` has a symbol lexicon (fr/de/it/pt), Greek letters, operators and kets are read with
    that language's words; otherwise they are dropped as before.
    """
    if not text:
        return text

    if "\n" in text:
        text = _verse_line_pauses(text)

    # Markdown syntax: fenced code is skipped, the rest keeps its words.
    text = re.sub(r"```[a-zA-Z0-9_-]*\s*\n.*?\n```", " ", text, flags=re.DOTALL)
    text = re.sub(r"`([^`\n]+)`", r"\1", text)
    text = re.sub(r"(?m)^#{1,6}\s+(.+)$", r"\1, ", text)
    text = re.sub(r"(?m)^>\s*(.+)$", r"\1", text)
    text = re.sub(r"(?m)^(\s*[-*+]\s+)\[[ xX]\]\s+", r"\1", text)
    # A dash opening a line before a capital letter or an opening quote only marks dialogue.
    text = re.sub(r"(?m)^[ \t]*[-–—][ \t]*(?=[A-ZÀ-Þ«“\"'¡¿])", "", text)

    # Recombine prefixed or postfixed diereses (Schr¨odinger -> Schrödinger) and acute-as-apostrophe.
    text = re.sub(r"[¨̈]\s*([aeiouAEIOU])", lambda m: _UMLAUTS[m.group(1)], text)
    text = re.sub(r"([aeiouAEIOU])\s*[¨̈]", lambda m: _UMLAUTS[m.group(1)], text)
    text = text.replace("´", "'").replace("`", "'")
    lexicon = lexicon_for(lang)
    if lexicon is not None and lexicon.ordinal_indicators:
        # espeak-ng reads '1º', '2ª' as ordinals here ('primo', 'segunda'); NFKC would turn them into a plain
        # 'o'/'a', so they are kept across the normalization. (French espeak reads 'º' as 'degré': not kept.)
        text = _ORDINAL_DOT.sub("", text)
        text = unicodedata.normalize("NFKC", text.translate(_PROTECT_ORDINALS)).translate(_RESTORE_ORDINALS)
    else:
        text = unicodedata.normalize("NFKC", text)

    if options.strip_footnote_marks:
        text = _strip_footnote_markers(text)
        if profile.glued_note_numbers:
            text = _strip_single_glued_notes(text, profile.keep_tokens, MATH_FUNCTIONS)
    text = _drop_bracket_citations(text)

    # Reading rules that drop content. When the rule is off the text is left as it is: a spoken
    # form ("link to ...") would need words of the language.
    if options.skip_links:
        text = _DOI.sub(" ", text)
        text = _URL.sub(" ", text)
        text = _strip_bare_dois(text)
        text = re.sub(r"[(\[]\s*[)\]]", "", text)
        text = re.sub(r"[ \t]+([,.;:])", r"\1", text)
    if options.skip_emails:
        text = _EMAIL.sub(" ", text)

    if lexicon is not None:
        text = _verbalize_symbols(text, lexicon)

    # Emojis, control codes and orphan combining marks.
    text = _EMOJI_PATTERN.sub(" ", text)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    text = re.sub(r"(?<!\S)[̀-ͯ]+", "", text)

    # A dash becomes a comma pause; the space before it must not survive as a stray space before the comma.
    text = re.sub(r"[ \t]+(?=[—–])", "", text)
    for char, replacement in _TYPOGRAPHIC_NEUTRAL:
        text = text.replace(char, replacement)

    # A dash with spaces between two words is a pause; digits and symbols around it are left alone.
    text = re.sub(r"(?<=[^\W\d_])[ \t]+[-—–][ \t]+(?=[^\W\d_])", ", ", text)
    text = re.sub(r"([^\W_]|\)),(?=[^\W\d_])", r"\1, ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    # Final safety net, identical to the language-specific path: nothing the phonemizer cannot take.
    text = _TTS_SAFE_CHARS.sub(" ", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()
