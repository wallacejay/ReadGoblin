"""Loanwords, ordinals, initialisms, abbreviations and Roman numerals."""

from __future__ import annotations

import re
from readgoblin.speech.sanitize.tables import (
    _INITIALISMS_EN,
    _INITIALISMS_ES,
    _LOANWORDS_AND_NAMES_ES,
)
from readgoblin.speech.sanitize.text_basics import (
    _verbalize_equation_refs,
)





def sanitize_loanwords_and_scientific_names(text: str, lang: str = "es") -> str:
    """
    Phonetically adapt common scientific names, quantum physics models, and technical loanwords
    in Spanish so TTS synthesizers vocalize them naturally rather than applying literal Spanish phonemes.
    """
    if not text or not (lang and lang.lower().startswith("es")):
        return text

    # Guard: If text is predominantly English prose (e.g. caller passed English text with default lang='es'),
    # avoid phonetic loanword substitution that distorts native English sentences.
    en_markers = (" the ", " which ", " that ", " with ", " is ", " are ", " was ", " were ", " this ", " from ", " requires ")
    padded = f" {text.lower()} "
    en_count = sum(1 for m in en_markers if m in padded)
    es_markers = (" el ", " la ", " de ", " del ", " en ", " con ", " los ", " las ", " un ", " una ", " por ", " para ", " que ")
    es_count = sum(1 for m in es_markers if m in padded)
    if en_count >= 2 and es_count == 0:
        return text

    # Sort keys by descending length to match longest multi-word terms first
    sorted_terms = sorted(_LOANWORDS_AND_NAMES_ES.items(), key=lambda kv: len(kv[0]), reverse=True)
    for term, spoken in sorted_terms:
        pre_b = r"\b" if term[0].isalnum() else r"(?<!\w)"
        post_b = r"\b" if term[-1].isalnum() else r"(?!\w)"
        flags = re.IGNORECASE if term.islower() else 0
        text = re.sub(rf"{pre_b}{re.escape(term)}{post_b}", spoken, text, flags=flags)
    return text


def sanitize_ordinals(text: str, lang: str = "es") -> str:
    """
    Verbalize abbreviated Spanish ordinals (1.º, 1°, 1.ª, 1ª, 2.º, etc.)
    with proper gender and apocope (e.g. '1.º tomo' -> 'primer tomo', '1.ª vez' -> 'primera vez').
    """
    if not text or not (lang and lang.lower().startswith("es")):
        return text

    fem_map = {
        "1": "primera", "2": "segunda", "3": "tercera", "4": "cuarta", "5": "quinta",
        "6": "sexta", "7": "séptima", "8": "octava", "9": "novena", "10": "décima"
    }
    masc_apocope = {
        "1": "primer", "2": "segundo", "3": "tercer", "4": "cuarto", "5": "quinto",
        "6": "sexto", "7": "séptimo", "8": "octavo", "9": "noveno", "10": "décimo"
    }
    masc_full = {
        "1": "primero", "2": "segundo", "3": "tercero", "4": "cuarto", "5": "quinto",
        "6": "sexto", "7": "séptimo", "8": "octavo", "9": "noveno", "10": "décimo"
    }

    # Feminine ordinals: 1.ª, 1ª, etc.
    def _repl_fem(m: re.Match) -> str:
        num = m.group(1)
        return fem_map.get(num, m.group(0))

    text = re.sub(r"\b([1-9]|10)[.º°]?\s*ª\b", _repl_fem, text)

    # 1.er / 3.er
    text = re.sub(r"\b1(?:[.º°]?\s*er|\.er)\b", "primer", text, flags=re.IGNORECASE)
    text = re.sub(r"\b3(?:[.º°]?\s*er|\.er)\b", "tercer", text, flags=re.IGNORECASE)

    # Masculine ordinals: e.g. 1.º tomo vs de 1.º
    def _repl_masc(m: re.Match) -> str:
        num = m.group(1)
        following = m.group(2)
        if following and re.match(r"\s+[a-záéíóúüñÁÉÍÓÚÜÑ]", following):
            if re.match(r"\s+de\b", following, flags=re.IGNORECASE):
                word = masc_full.get(num, num)
            else:
                word = masc_apocope.get(num, num)
        else:
            word = masc_full.get(num, num)
        return f"{word}{following}"

    # Must have explicit degree/ordinal mark (º, °, .º) not a lone trailing dot
    text = re.sub(r"\b([1-9]|10)(?:\.[º°]|[º°])\s*([,.;:!?]|\s+[a-záéíóúüñÁÉÍÓÚÜÑ]+|\s*$)", _repl_masc, text)
    return text


def sanitize_initialisms_and_acronyms(text: str, lang: str = "es") -> str:
    """
    Spell out unambiguous technical, institutional, and organizational initialisms
    (e.g. 'API' -> 'A-P-I', 'FBI' -> 'F-B-I', 'EE.UU.' -> 'Estados Unidos')
    so speech synthesis models vocalize them letter-by-letter instead of mispronouncing them.
    """
    if not text:
        return text

    is_en = bool(lang and lang.lower().startswith("en"))
    table = _INITIALISMS_EN if is_en else _INITIALISMS_ES

    # Guard: if the entire clause is in ALL CAPS (e.g. 'HOW TO USE AN API IN PYTHON'),
    # avoid aggressive substitutions that distort title formatting.
    is_all_caps = len(text.split()) >= 4 and text.isupper()
    if is_all_caps:
        return text

    for initialism, spoken in table.items():
        pre_b = r"\b" if initialism[0].isalnum() else r"(?<!\w)"
        post_b = r"\b" if initialism[-1].isalnum() else r"(?!\w)"
        text = re.sub(rf"{pre_b}{re.escape(initialism)}{post_b}", spoken, text)

    return text


_ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
_ROMAN_VALID = re.compile(r"^(?:C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})$")
_ROMAN_LABELS_EN = r"Vol|Volume|Part|Book|Chapter|Ch|Chap|Act|Scene|Section|Table|Canto"
_ROMAN_LABELS_ES = r"Vol|Volumen|Tomo|T|Libro|Cap[íi]tulo|Cap|Parte|Acto|Escena|Canto|Tabla|Secci[óo]n"


def _roman_to_int(numeral: str) -> int | None:
    if not numeral or not _ROMAN_VALID.match(numeral):
        return None
    total = 0
    for cur, nxt in zip(numeral, numeral[1:] + " "):
        value = _ROMAN_VALUES[cur]
        total += -value if nxt != " " and _ROMAN_VALUES[nxt] > value else value
    return total


def _arabic_after_labels(text: str, lang: str = "es") -> str:
    """
    "CHAPTER XII" -> "CHAPTER 12", "Vol. II" -> "Vol. 2", "Tabla IV" -> "Tabla 4".

    A numeral that follows a capitalized label is a number, not letters to spell out. A lone "I"
    only counts when it ends the phrase, so "Part I played" (the pronoun) is left alone.
    """
    labels = _ROMAN_LABELS_EN if (lang and lang.lower().startswith("en")) else _ROMAN_LABELS_ES

    def _sub(m: re.Match) -> str:
        value = _roman_to_int(m.group(3))
        if value is None:
            return m.group(0)
        tail = ""
        if m.group(4):
            second = _roman_to_int(m.group(5))
            if second is None:
                return m.group(0)
            tail = f" {'to' if labels is _ROMAN_LABELS_EN else 'a'} {second}"
        elif m.group(3) == "I" and not re.match(r"\s*(?:[.,:;)\]]|$|of\b|de\b)", m.string[m.end():m.end() + 6]):
            return m.group(0)
        return f"{m.group(1)}{m.group(2)}{value}{tail}"

    pattern = (
        rf"\b((?:{labels}|{labels.upper()})\.?|(?:vols?|t|caps?|chs?|chaps?)\.)(\s+)([IVXLC]{{1,6}})\b"
        r"(?:(\s*[-–—]\s*)([IVXLC]{1,6})\b)?"
    )
    return re.sub(pattern, _sub, text)


_MONTHS_EN = {
    "jan": "January", "feb": "February", "mar": "March", "apr": "April", "jun": "June", "jul": "July",
    "aug": "August", "sep": "September", "sept": "September", "oct": "October", "nov": "November", "dec": "December",
}
_MONTHS_ES = {
    "ene": "enero", "feb": "febrero", "mar": "marzo", "abr": "abril", "jun": "junio", "jul": "julio",
    "ago": "agosto", "sep": "septiembre", "sept": "septiembre", "set": "septiembre", "oct": "octubre",
    "nov": "noviembre", "dic": "diciembre",
}


def _expand_scholarly_abbreviations(text: str, lang: str = "es") -> str:
    """
    Expand abbreviations common in papers and books that the engines would spell out or skip:
    cf., viz., Dept., Univ., month abbreviations before a date, Ud./Vd., apdo., s. XIX, ed. by...
    """
    is_en = bool(lang and lang.lower().startswith("en"))
    text = _arabic_after_labels(text, lang=lang)

    def _keep_case(word: str):
        return lambda m: (word[0].upper() + word[1:]) if m.group(0)[0].isupper() else word

    if is_en:
        text = re.sub(r"\b[Cc]f\.\s*", _keep_case("compare "), text)
        text = re.sub(r"\bviz\.,?\s*", "namely, ", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(?:ca|c)\.\s*(?=\d{3,4}\b)", "circa ", text)
        text = re.sub(r"\bDept\.(?=\s)", "Department", text)
        text = re.sub(r"\bUniv\.(?=\s)", "University", text)
        text = re.sub(r"\bInc\.", "Incorporated", text)
        text = re.sub(r"\bLtd\.", "Limited", text)
        text = re.sub(r"\bCorp\.", "Corporation", text)
        text = re.sub(
            r"\b(Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)\.\s*(?=\d)",
            lambda m: _MONTHS_EN[m.group(1).lower()] + " ",
            text,
        )
        text = re.sub(r"\bApp\.\s*(?=[A-Z0-9])", "Appendix ", text)
        text = re.sub(r"\(Eds\.\)", "(editors)", text)
        text = re.sub(r"\(Ed\.\)", "(editor)", text)
        text = re.sub(r"\bed\.\s+by\b", "edited by", text)
        text = re.sub(r"\btrans\.\s+by\b", "translated by", text)
        text = re.sub(r"\b(\d+(?:st|nd|rd|th))\s+ed\.", r"\1 edition", text)
        text = re.sub(r"\brev\.\s+ed\.", "revised edition", text)
        text = re.sub(r"\bPh\.\s?D\.", "P H D", text)
        text = re.sub(r"\bM\.\s?D\.", "M D", text)
        text = re.sub(r"\bU\.S\.A\.", "U S A", text)
        text = re.sub(r"\bU\.S\.(?=[\s,;:)]|$)", "U S", text)
        text = re.sub(r"\bU\.K\.", "U K", text)
        text = re.sub(r"\bN\.B\.", "note well", text)
        text = re.sub(r"\bP\.S\.", "postscript", text)
        text = re.sub(r"\bibid\.", "ibidem", text, flags=re.IGNORECASE)
        text = re.sub(r"\bop\.\s*cit\.", "work cited", text, flags=re.IGNORECASE)
        text = re.sub(r"\bloc\.\s*cit\.", "place cited", text, flags=re.IGNORECASE)
        text = re.sub(r"\bMt\.\s+(?=[A-Z])", "Mount ", text)
        text = re.sub(r"\btab\.\s*(?=\d)", "table ", text, flags=re.IGNORECASE)
    else:
        text = re.sub(r"\b[Cc]f\.\s*", _keep_case("compárese "), text)
        text = re.sub(r"\bUds\.", "ustedes", text)
        text = re.sub(r"\bVds\.", "ustedes", text)
        text = re.sub(r"\b(?:Ud|Vd)\.", "usted", text)
        text = re.sub(r"\bapdo\.\s*(?=\d)", "apartado ", text, flags=re.IGNORECASE)
        text = re.sub(r"\bdpto\.", "departamento", text, flags=re.IGNORECASE)
        text = re.sub(r"\bUniv\.(?=\s)", "Universidad", text)
        text = re.sub(r"\bS\.\s?A\.(?=[\s,;:)]|$)", "sociedad anónima", text)
        text = re.sub(r"\bS\.\s?L\.(?=[\s,;:)]|$)", "sociedad limitada", text)
        text = re.sub(r"\bLtda\.", "limitada", text)
        text = re.sub(r"\bvols\.\s*(?=\d)", "volúmenes ", text, flags=re.IGNORECASE)
        text = re.sub(r"\bvol\.\s*(?=\d)", "volumen ", text, flags=re.IGNORECASE)
        text = re.sub(r"(?<![\w.])t\.\s*(?=\d)", "tomo ", text)
        text = re.sub(r"(?<![\w.])ss\.\s*(?=[IVXLC]{1,6}\b)", "siglos ", text)
        text = re.sub(r"(?<![\w.])s\.\s*(?=[IVXLC]{1,6}\b)", "siglo ", text)
        months_es = r"(Ene|Feb|Mar|Abr|Jun|Jul|Ago|Sept|Sep|Set|Oct|Nov|Dic)"
        text = re.sub(
            rf"(?i)\b{months_es}\.\s*(?=\d)",
            lambda m: _MONTHS_ES[m.group(1).lower()] + " ",
            text,
        )
        text = re.sub(rf"(?i)(?<=\bde ){months_es}\.", lambda m: _MONTHS_ES[m.group(1).lower()], text)
        text = re.sub(r"\bFr\.\s+(?=[A-ZÁÉÍÓÚÑ])", "Fray ", text)
        text = re.sub(r"\bSta\.\s+(?=[A-ZÁÉÍÓÚÑ])", "Santa ", text)
        text = re.sub(r"\bSto\.\s+(?=[A-ZÁÉÍÓÚÑ])", "Santo ", text)
        text = re.sub(r"\bS\.\s?M\.(?=[\s,;:)]|$)", "Su Majestad", text)
        text = re.sub(r"\bN\.\s?del\s?T\.", "nota del traductor", text)
        text = re.sub(r"\bN\.\s?del\s?E\.", "nota del editor", text)
        text = re.sub(r"\bi\.\s?e\.,?\s*", "es decir, ", text, flags=re.IGNORECASE)
        text = re.sub(r"\bíd\.|\bid\.(?=[\s,;:)])", "ídem", text)
    return text


def sanitize_abbreviations_and_titles(text: str, lang: str = "es") -> str:
    """
    Verbalize common honorifics, military titles, academic terms, and Latin abbreviations.
    """
    if not text:
        return text

    is_en = bool(lang and lang.lower().startswith("en"))
    text = _expand_scholarly_abbreviations(text, lang=lang)

    if is_en:
        # Titles before proper names
        text = re.sub(r"\bMr\.\s+(?=[A-Z])", "Mister ", text)
        text = re.sub(r"\bMrs\.\s+(?=[A-Z])", "Missus ", text)
        text = re.sub(r"\bMs\.\s+(?=[A-Z])", "Mizz ", text)
        text = re.sub(r"\bDr\.\s+(?=[A-Z])", "Doctor ", text)
        text = re.sub(r"\bProf\.\s+(?=[A-Z])", "Professor ", text)
        text = re.sub(r"\bRev\.\s+(?=[A-Z])", "Reverend ", text)
        text = re.sub(r"\bGen\.\s+(?=[A-Z])", "General ", text)
        text = re.sub(r"\bCol\.\s+(?=[A-Z])", "Colonel ", text)
        text = re.sub(r"\bCapt\.\s+(?=[A-Z])", "Captain ", text)
        text = re.sub(r"\bMaj\.\s+(?=[A-Z])", "Major ", text)
        text = re.sub(r"\bSgt\.\s+(?=[A-Z])", "Sergeant ", text)
        # Saint vs Street: "St. Patrick" -> "Saint Patrick", "Baker St." -> "Baker Street"
        text = re.sub(r"\bSt\.\s+(?=[A-Z])", "Saint ", text)
        text = re.sub(r"(?<=[a-zA-Z])\s+St\.(?=[,.;:!?\s]|$)", " Street", text)
        # Junior / Senior after name: "Martin Luther King, Jr." -> "Martin Luther King, Junior"
        text = re.sub(r"(?<=[a-zA-Z]),?\s+Jr\.(?=[,.;:!?\s]|$)", ", Junior", text)
        text = re.sub(r"(?<=[a-zA-Z]),?\s+Sr\.(?=[,.;:!?\s]|$)", ", Senior", text)
        # Latin & common abbreviations
        text = re.sub(r"\be\.g\.,?\s*", "for example, ", text, flags=re.IGNORECASE)
        text = re.sub(r"\bi\.e\.,?\s*", "that is, ", text, flags=re.IGNORECASE)
        text = re.sub(r"\betc\.(?=[,.;:!?\s]|$)", "et cetera", text, flags=re.IGNORECASE)
        text = re.sub(r"\bvs\.(?=[,.;:!?\s]|$)", "versus ", text, flags=re.IGNORECASE)
        text = re.sub(r"\bet\s+al\.(?=[,.;:!?\s]|$)", "and others", text, flags=re.IGNORECASE)
        text = re.sub(r"\bapprox\.\s*", "approximately ", text, flags=re.IGNORECASE)
        # Page, volume, chapter numbers
        text = re.sub(r"\bpp\.\s*(\d+)", r"pages \1", text, flags=re.IGNORECASE)
        text = re.sub(r"\bp\.\s*(\d+)", r"page \1", text, flags=re.IGNORECASE)
        text = re.sub(r"\bvol\.\s*(\d+)", r"volume \1", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(?:ch|chap)\.\s*(\d+)", r"chapter \1", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(?:sec|sect)\.\s*(\d+)", r"section \1", text, flags=re.IGNORECASE)
        text = re.sub(r"\bfig\.\s*(\d+)", r"figure \1", text, flags=re.IGNORECASE)
        text = re.sub(r"\bfigs\.\s*(\d+)", r"figures \1", text, flags=re.IGNORECASE)
        text = _verbalize_equation_refs(text, lang=lang)
        text = re.sub(r"\bno\.\s*(\d+)", r"number \1", text, flags=re.IGNORECASE)
        # Time notation: e.g. "5 p.m." -> "5 P M"
        text = re.sub(r"(\d{1,2})\s*p\.m\.", r"\1 P M", text, flags=re.IGNORECASE)
        text = re.sub(r"(\d{1,2})\s*a\.m\.", r"\1 A M", text, flags=re.IGNORECASE)
    else:
        # Spanish professional, academic and honorific titles
        text = re.sub(r"\bLic\.\s+(?=[A-ZÁÉÍÓÚÜÑ])", "Licenciado ", text)
        text = re.sub(r"\bLicda\.\s+(?=[A-ZÁÉÍÓÚÜÑ])", "Licenciada ", text)
        text = re.sub(r"\bIng\.\s+(?=[A-ZÁÉÍÓÚÜÑ])", "Ingeniero ", text)
        text = re.sub(r"\bInga\.\s+(?=[A-ZÁÉÍÓÚÜÑ])", "Ingeniera ", text)
        text = re.sub(r"\bArq\.\s+(?=[A-ZÁÉÍÓÚÜÑ])", "Arquitecto ", text)
        text = re.sub(r"\bArqa\.\s+(?=[A-ZÁÉÍÓÚÜÑ])", "Arquitecta ", text)
        text = re.sub(r"\bMtro\.\s+(?=[A-ZÁÉÍÓÚÜÑ])", "Maestro ", text)
        text = re.sub(r"\bMtra\.\s+(?=[A-ZÁÉÍÓÚÜÑ])", "Maestra ", text)
        text = re.sub(r"\bSr\.\s+(?=[A-ZÁÉÍÓÚÜÑ])", "Señor ", text)
        text = re.sub(r"\bSra\.\s+(?=[A-ZÁÉÍÓÚÜÑ])", "Señora ", text)
        text = re.sub(r"\bSrta\.\s+(?=[A-ZÁÉÍÓÚÜÑ])", "Señorita ", text)
        text = re.sub(r"\bDr\.\s+(?=[A-ZÁÉÍÓÚÜÑ])", "Doctor ", text)
        text = re.sub(r"\bDra\.\s+(?=[A-ZÁÉÍÓÚÜÑ])", "Doctora ", text)
        text = re.sub(r"\bProf\.\s+(?=[A-ZÁÉÍÓÚÜÑ])", "Profesor ", text)
        text = re.sub(r"\bProfa\.\s+(?=[A-ZÁÉÍÓÚÜÑ])", "Profesora ", text)
        text = re.sub(r"\b(?:Dña|Doña)\.\s+(?=[A-ZÁÉÍÓÚÜÑ])", "Doña ", text)
        text = re.sub(r"\b(?:Don|D)\.\s+(?=[A-ZÁÉÍÓÚÜÑ])", "Don ", text)

        # Academic, legal and bibliographic abbreviations
        text = re.sub(r"\bart\.\s*(\d+)", r"artículo \1", text, flags=re.IGNORECASE)
        text = re.sub(r"\barts\.\s*(\d+)", r"artículos \1", text, flags=re.IGNORECASE)
        text = _verbalize_equation_refs(text, lang=lang)
        text = re.sub(r"\bp\.?\s*ej\.?,?\s*", "por ejemplo, ", text, flags=re.IGNORECASE)
        text = re.sub(r"\bv\.?\s*gr\.?,?\s*", "verbigracia, ", text, flags=re.IGNORECASE)
        text = re.sub(r"\ba\.\s*C\.(?=[,.;:!?\s]|$)", "antes de Cristo", text)
        text = re.sub(r"\bd\.\s*C\.(?=[,.;:!?\s]|$)", "después de Cristo", text)
        text = re.sub(r"\bc/u(?=[,.;:!?\s]|$)", "cada uno", text, flags=re.IGNORECASE)
        text = re.sub(r"\bop\.\s*cit\.(?=[,.;:!?\s]|$)", "obra citada", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(?:ibíd|ibid)\.(?=[,.;:!?\s]|$)", "ibídem", text, flags=re.IGNORECASE)
        text = re.sub(r"\bloc\.\s*cit\.(?=[,.;:!?\s]|$)", "lugar citado", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(?:núm|num)\.\s*(\d+)", r"número \1", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(?:núms|nums)\.\s*(\d+)", r"números \1", text, flags=re.IGNORECASE)
        text = re.sub(r"\be\.g\.,?\s*", "por ejemplo, ", text, flags=re.IGNORECASE)
        text = re.sub(r"\bi\.e\.,?\s*", "es decir, ", text, flags=re.IGNORECASE)
        text = re.sub(r"\betc\.(?=[,.;:!?\s]|$)", "etcétera", text, flags=re.IGNORECASE)
        text = re.sub(r"\bvs\.(?=[,.;:!?\s]|$)", "versus ", text, flags=re.IGNORECASE)
        text = re.sub(r"\bet\s+al\.(?=[,.;:!?\s]|$)", "y otros", text, flags=re.IGNORECASE)
        text = re.sub(r"\bapprox\.\s*", "aproximadamente ", text, flags=re.IGNORECASE)
        text = re.sub(r"\baprox\.\s*", "aproximadamente ", text, flags=re.IGNORECASE)
        # Page, volume, chapter numbers in Spanish
        text = re.sub(r"\b(?:págs|pags|pp)\.\s*(\d+)", r"páginas \1", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(?:pág|pag|p)\.\s*(\d+)", r"página \1", text, flags=re.IGNORECASE)
        text = re.sub(r"\bvol\.\s*(\d+)", r"volumen \1", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(?:cap|caps)\.\s*(\d+)", r"capítulo \1", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(?:sec|secs)\.\s*(\d+)", r"sección \1", text, flags=re.IGNORECASE)
        text = re.sub(r"\bt\.\s*(\d+)", r"tomo \1", text, flags=re.IGNORECASE)
        text = re.sub(r"\bts\.\s*(\d+)", r"tomos \1", text, flags=re.IGNORECASE)

        text = re.sub(r"\bfig\.\s*(\d+)", r"figura \1", text, flags=re.IGNORECASE)
        text = re.sub(r"\bfigs\.\s*(\d+)", r"figuras \1", text, flags=re.IGNORECASE)
        text = re.sub(r"\beq\.\s*\(?(\d+)\)?", r"ecuación \1", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(?:núm|num|no)\.\s*(\d+)", r"número \1", text, flags=re.IGNORECASE)

    return text


def sanitize_roman_numerals(text: str, lang: str = "es") -> str:
    """
    Phonetically verbalize centuries, monarchs, and popes with Roman numerals.
    Ensures safe contextual matching (e.g. 'Henry VIII', 'Siglo XXI', 'century XXI').
    """
    if not text:
        return text

    is_en = bool(lang and lang.lower().startswith("en"))

    _ROMAN_CENTURIES_ES: dict[str, str] = {
        "XXI": "veintiuno", "XX": "veinte", "XIX": "diecinueve", "XVIII": "dieciocho",
        "XVII": "diecisiete", "XVI": "dieciséis", "XV": "quince", "XIV": "catorce",
        "XIII": "trece", "XII": "doce", "XI": "once", "X": "diez", "IX": "nueve",
        "VIII": "ocho", "VII": "siete", "VI": "seis", "V": "cinco", "IV": "cuatro",
        "III": "tres", "II": "dos", "I": "primero",
    }

    _ROMAN_CENTURIES_EN: dict[str, str] = {
        "XXI": "twenty-first", "XX": "twentieth", "XIX": "nineteenth", "XVIII": "eighteenth",
        "XVII": "seventeenth", "XVI": "sixteenth", "XV": "fifteenth", "XIV": "fourteenth",
        "XIII": "thirteenth", "XII": "twelfth", "XI": "eleventh", "X": "tenth", "IX": "ninth",
        "VIII": "eighth", "VII": "seventh", "VI": "sixth", "V": "fifth", "IV": "fourth",
        "III": "third", "II": "second", "I": "first",
    }

    _MONARCHS_EN: dict[str, str] = {
        "I": "the First", "II": "the Second", "III": "the Third", "IV": "the Fourth",
        "V": "the Fifth", "VI": "the Sixth", "VII": "the Seventh", "VIII": "the Eighth",
        "IX": "the Ninth", "X": "the Tenth", "XI": "the Eleventh", "XII": "the Twelfth",
        "XIII": "the Thirteenth", "XIV": "the Fourteenth", "XV": "the Fifteenth", "XVI": "the Sixteenth",
    }

    _MONARCHS_ES: dict[str, str] = {
        "I": "primero", "II": "segundo", "III": "tercero", "IV": "cuarto",
        "V": "quinto", "VI": "sexto", "VII": "séptimo", "VIII": "octavo",
        "IX": "noveno", "X": "décimo", "XI": "once", "XII": "doce",
        "XIII": "trece", "XIV": "catorce", "XV": "quince", "XVI": "dieciséis",
    }

    # 1. Centuries in Spanish: "siglo XXI", "siglos XVIII y XIX"
    def _siglo_es(m: re.Match) -> str:
        word = m.group(1)
        num = m.group(2).upper()
        spoken = _ROMAN_CENTURIES_ES.get(num, num)
        if m.group(4):
            sep = " a " if re.fullmatch(r"\s*[-–—]\s*", m.group(3)) else m.group(3)
            second = m.group(4)
            return f"{word} {spoken}{sep}{_ROMAN_CENTURIES_ES.get(second, second)}"
        return f"{word} {spoken}"

    text = re.sub(
        r"\b((?i:siglos?))\s+((?i:[IVXLCDM]{1,6}))\b(?:(\s*[-–—]\s*|\s+[yea]\s+)([IVXLCDM]{1,6})\b)?",
        _siglo_es,
        text,
    )

    # 2. Centuries in English: "century XXI"
    def _century_en(m: re.Match) -> str:
        num = m.group(1).upper()
        spoken = _ROMAN_CENTURIES_EN.get(num, num)
        return f"{spoken} century"

    text = re.sub(
        r"(?i)\bcentury\s+([IVXLCDM]{1,6})\b",
        _century_en,
        text,
    )

    # 3. Monarchs, Popes, and Dynasties
    _NAMES_PATTERN = (
        r"(?i)\b(Henry|Elizabeth|Edward|George|Charles|James|William|Richard|Louis|Philip|Alexander|"
        r"Nicholas|Carlos|Felipe|Juan\s+Pablo|Benedicto|Pío|Pio|Inocencio|Gregorio|León|Leon|Fernando|"
        r"Alfonso|Luis|Pedro|Napole[oó]n)\s+([IVXLCDM]{1,5})\b"
    )

    def _monarch_sub(m: re.Match) -> str:
        name = m.group(1)
        num = m.group(2).upper()
        if is_en:
            spoken_num = _MONARCHS_EN.get(num, num)
        else:
            spoken_num = _MONARCHS_ES.get(num, num)
        return f"{name} {spoken_num}"

    text = re.sub(_NAMES_PATTERN, _monarch_sub, text)

    return text
