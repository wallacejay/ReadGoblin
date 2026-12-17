"""
English-specific (EN) text normalization rules.

Implements English typography, contraction preservation, academic Latin abbreviations
(e.g., i.e., et al.), honorific titles, and em-dash prose formatting.
"""

from __future__ import annotations

import re

from readgoblin.text.rules.base import ExecutionContext, TextRule


class EnglishApostropheRule(TextRule):
    """
    Normalizes typographic curly apostrophes and single quotes (’, ‘, `)
    into standard ASCII apostrophes (') to ensure contraction splitters work reliably.
    """
    name = "en_apostrophes"
    language = "en"
    priority = 50
    description = "Normalizes curly apostrophes for robust contraction handling."

    _APOSTROPHE_RE = re.compile(r"[\u2019\u2018\u0060]")

    def apply(self, text: str, context: ExecutionContext | None = None) -> str:
        if not text:
            return text
        return self._APOSTROPHE_RE.sub("'", text)


class EnglishHonorificsRule(TextRule):
    """
    Standardizes English titles and honorifics (Mr., Mrs., Ms., Dr., Prof., etc.)
    preventing downstream sentence splitters from breaking on them.
    """
    name = "en_honorifics"
    language = "en"
    priority = 55
    description = "Protects English titles from false sentence boundaries."

    _HONORIFICS_MAP = {
        r"\bMr\.\s+": "Mr. ",
        r"\bMrs\.\s+": "Mrs. ",
        r"\bMs\.\s+": "Ms. ",
        r"\bDr\.\s+": "Dr. ",
        r"\bProf\.\s+": "Prof. ",
        r"\bRev\.\s+": "Rev. ",
        r"\bSt\.\s+": "St. ",
        r"\bGen\.\s+": "Gen. ",
        r"\bCol\.\s+": "Col. ",
        r"\bCapt\.\s+": "Capt. ",
    }

    def apply(self, text: str, context: ExecutionContext | None = None) -> str:
        if not text:
            return text
        for pat, repl in self._HONORIFICS_MAP.items():
            text = re.sub(pat, repl, text, flags=re.IGNORECASE)
        return text


class EnglishLatinAbbreviationsRule(TextRule):
    """
    Protects Latin abbreviations commonly used in English academic and literary prose
    (e.g., i.e., et al., cf., ibid., vs.) from premature sentence boundary splits.
    """
    name = "en_latin_abbreviations"
    language = "en"
    priority = 60
    description = "Protects academic Latin abbreviations (i.e., e.g., et al.) from sentence splits."

    _LATIN_MAP = {
        r"\be\.g\.,?\s*": "e.g., ",
        r"\bi\.e\.,?\s*": "i.e., ",
        r"\bet\s+al\.,?\s*": "et al., ",
        r"\bcf\.\s*": "cf. ",
        r"\bibid\.\s*": "ibid. ",
        r"\bvs\.\s*": "vs. ",
        r"\betc\.\s*": "etc. ",
    }

    def apply(self, text: str, context: ExecutionContext | None = None) -> str:
        if not text:
            return text
        for pat, repl in self._LATIN_MAP.items():
            text = re.sub(pat, repl, text, flags=re.IGNORECASE)
        return text


class EnglishEmDashRule(TextRule):
    """
    Formats unspaced English em-dashes (word—word) with surrounding spaces (word — word)
    so TTS synthesizers treat the dash as an intentional parenthetical clause pause.
    """
    name = "en_em_dash"
    language = "en"
    priority = 65
    description = "Normalizes unspaced English em-dashes for natural TTS phrasing."

    _EM_DASH_RE = re.compile(r"([a-zA-Z0-9,\.!\?])(?:[—–]|--)([a-zA-Z0-9])")

    def apply(self, text: str, context: ExecutionContext | None = None) -> str:
        if not text:
            return text
        return self._EM_DASH_RE.sub(r"\1 — \2", text)

class EnglishInitialismsRule(TextRule):
    """
    Formats standard English initialisms (acronyms pronounced letter-by-letter,
    e.g. FBI, CIA, NSA, MIT, DNA, HTML) with dotted notation so neural TTS voices
    spell them clearly rather than attempting to pronounce an unpronounceable word.
    """
    name = "en_initialisms"
    language = "en"
    priority = 42
    description = "Formats English initialisms (FBI, CIA, MIT, etc.) for clear letter-by-letter speech."

    _INITIALISMS = {
        "FBI": "F.B.I.",
        "CIA": "C.I.A.",
        "NSA": "N.S.A.",
        "BBC": "B.B.C.",
        "MIT": "M.I.T.",
        "UCLA": "U.C.L.A.",
        "DNA": "D.N.A.",
        "RNA": "R.N.A.",
        "HTML": "H.T.M.L.",
        "USB": "U.S.B.",
        "CPU": "C.P.U.",
        "GPU": "G.P.U.",
        "PDF": "P.D.F.",
        "AI": "A.I.",
        "UN": "U.N.",
        "EU": "E.U.",
        "USA": "U.S.A.",
        "UK": "U.K.",
    }

    _INITIALISMS_RE = re.compile(
        r"\b(" + "|".join(re.escape(k) for k in _INITIALISMS) + r")\b"
    )

    def apply(self, text: str, context: ExecutionContext | None = None) -> str:
        if not text:
            return text

        def _rep(m: re.Match) -> str:
            token = m.group(1)
            return self._INITIALISMS.get(token, token)

        return self._INITIALISMS_RE.sub(_rep, text)


class EnglishAcademicTitlesRule(TextRule):
    """
    Standardizes English post-nominal degrees and titles (Ph.D., M.D., Esq., LL.B., etc.)
    so they do not cause premature sentence fragmentation.
    """
    name = "en_academic_titles"
    language = "en"
    priority = 46
    description = "Protects post-nominal titles (Ph.D., M.D., Esq.) from sentence splits."

    _TITLES_MAP = {
        r"\bPhD\b": "Ph.D.",
        r"\bMD\b": "M.D.",
        r"\bEsq\.?\b": "Esq.",
        r"\bLLB\b": "LL.B.",
        r"\bLL\.B\.?\b": "LL.B.",
        r"\bBSc\b": "B.Sc.",
        r"\bMSc\b": "M.Sc.",
        r"\bCPA\b": "C.P.A.",
    }

    def apply(self, text: str, context: ExecutionContext | None = None) -> str:
        if not text:
            return text
        for pat, repl in self._TITLES_MAP.items():
            text = re.sub(pat, repl, text)
        return text


class EnglishOrdinalsCenturiesRule(TextRule):
    """
    Expands English century ordinal phrases (e.g. '21st century' -> 'twenty-first century',
    '20th century' -> 'twentieth century') and ordinal date numbers for fluent TTS speech.
    """
    name = "en_ordinals_centuries"
    language = "en"
    priority = 48
    description = "Expands English centuries (21st century) and dates into spoken words."

    _CENTURY_MAP = {
        "21st": "twenty-first",
        "20th": "twentieth",
        "19th": "nineteenth",
        "18th": "eighteenth",
        "17th": "seventeenth",
        "16th": "sixteenth",
        "15th": "fifteenth",
        "14th": "fourteenth",
        "13th": "thirteenth",
        "12th": "twelfth",
        "11th": "eleventh",
        "10th": "tenth",
        "9th": "ninth",
        "8th": "eighth",
        "7th": "seventh",
        "6th": "sixth",
        "5th": "fifth",
        "4th": "fourth",
        "3rd": "third",
        "2nd": "second",
        "1st": "first",
    }

    _DATE_ORDINALS = {
        "1st": "first", "2nd": "second", "3rd": "third", "4th": "fourth", "5th": "fifth",
        "6th": "sixth", "7th": "seventh", "8th": "eighth", "9th": "ninth", "10th": "tenth",
        "11th": "eleventh", "12th": "twelfth", "13th": "thirteenth", "14th": "fourteenth",
        "15th": "fifteenth", "16th": "sixteenth", "17th": "seventeenth", "18th": "eighteenth",
        "19th": "nineteenth", "20th": "twentieth", "21st": "twenty-first", "22nd": "twenty-second",
        "23rd": "twenty-third", "24th": "twenty-fourth", "25th": "twenty-fifth",
        "26th": "twenty-sixth", "27th": "twenty-seventh", "28th": "twenty-eighth",
        "29th": "twenty-ninth", "30th": "thirtieth", "31st": "thirty-first",
    }

    _MONTHS_PAT = (
        r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+"
    )

    def apply(self, text: str, context: ExecutionContext | None = None) -> str:
        if not text:
            return text

        # 1. Centuries: '21st century' -> 'twenty-first century'
        def _rep_century(m: re.Match) -> str:
            ord_str = m.group(1).lower()
            word = self._CENTURY_MAP.get(ord_str, ord_str)
            return f"{word} {m.group(2)}"

        text = re.sub(
            r"\b(\d{1,2}(?:st|nd|rd|th))\s+(centur(?:y|ies))\b",
            _rep_century,
            text,
            flags=re.IGNORECASE,
        )

        # 2. Date ordinals after month: 'July 4th' -> 'July fourth'
        def _rep_date(m: re.Match) -> str:
            month = m.group(1)
            day_ord = m.group(2).lower()
            word = self._DATE_ORDINALS.get(day_ord, day_ord)
            return f"{month} {word}"

        text = re.sub(
            self._MONTHS_PAT + r"(\d{1,2}(?:st|nd|rd|th))\b",
            _rep_date,
            text,
            flags=re.IGNORECASE,
        )

        return text


class EnglishScholarlyLatinRule(TextRule):
    """
    Expands historical/scholarly Latin citations (e.g. 'ca. 1850' -> 'circa 1850', 'viz.')
    into fluent English words for speech synthesis.
    """
    name = "en_scholarly_latin"
    language = "en"
    priority = 58
    description = "Expands scholarly Latin abbreviations (ca., viz.) into spoken words."

    def apply(self, text: str, context: ExecutionContext | None = None) -> str:
        if not text:
            return text

        # Circa: 'ca. 1850', 'c. 1920'
        text = re.sub(r"\b(?:ca\.|c\.)\s*(\d{3,4})\b", r"circa \1", text, flags=re.IGNORECASE)

        # Viz (videlicet -> namely)
        text = re.sub(r"\bviz\.\s*", "namely, ", text, flags=re.IGNORECASE)

        return text

