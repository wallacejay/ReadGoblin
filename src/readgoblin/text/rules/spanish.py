"""
Spanish-specific (ES) text normalization and dialogue rules.

Implements Spanish typography standards (RAE), dialogue dashes, Siglo de Oro drama
character speech cues, narrative incises, and honorific abbreviations.
"""

from __future__ import annotations

import re

from readgoblin.text.rules.base import ExecutionContext, TextRule

_SPANISH_DIALOGUE_VERBS = frozenset({
    "dijo", "respondió", "respondio", "contestó", "contesto", "añadió", "anadio",
    "pensó", "penso", "murmuró", "murmuro", "exclamó", "exclamo", "gritó", "grito",
    "preguntó", "pregunto", "susurró", "susurro", "repuso", "indicó", "indico",
    "señaló", "senalo", "agregó", "agrego", "comentó", "comento", "prosiguió", "prosiguio",
    "exclamaba", "decía", "decia", "respondía", "respondia", "pensaba", "gritaba",
})


class SpanishNarrativeInciseRule(TextRule):
    """
    Convert Spanish narrative incises wrapped in em-dashes ('—dijo él—') into comma pauses
    so TTS voices do not utter 'guion' or pause unnaturally.
    """
    name = "es_narrative_incise"
    language = "es"
    priority = 50
    description = "Converts narrative dialogue incises into natural pauses."

    _INCISE_RE = re.compile(
        r"\s+[-–—]\s*([a-záéíóúüA-ZÁÉÍÓÚÜÑ\s]+?)\s*[-–—]([,.;:!?]|\s+)",
    )

    def apply(self, text: str, context: ExecutionContext | None = None) -> str:
        if not text:
            return text

        def _replace_incise(m: re.Match) -> str:
            inside = m.group(1).strip()
            trail = m.group(2)
            words = inside.split()
            # Guard: single-letter variable or lone word that is not a dialogue verb
            if len(words) < 2 and (not words or words[0].lower() not in _SPANISH_DIALOGUE_VERBS):
                return m.group(0)
            if trail in ",.;:!?":
                return f", {inside}{trail} "
            return f", {inside}, "

        return self._INCISE_RE.sub(_replace_incise, text)


class SpanishDialogueOpeningRule(TextRule):
    """
    Normalizes opening dialogue em-dashes at paragraph or line beginnings
    so TTS engines introduce a natural speaking pause rather than saying 'guion'.
    """
    name = "es_dialogue_opening"
    language = "es"
    priority = 52
    description = "Normalizes leading dialogue em-dashes into clean dialogue starts."

    _LINE_START_DASH_RE = re.compile(r"(?m)^[ \t]*[-–—]\s*(?=[a-zA-ZáéíóúüñÁÉÍÓÚÜÑ«“\"'¡¿])")

    def apply(self, text: str, context: ExecutionContext | None = None) -> str:
        if not text:
            return text
        return self._LINE_START_DASH_RE.sub("— ", text)


class SpanishDramaCueRule(TextRule):
    """
    Identifies and formats classical Spanish drama character speaking markers
    (e.g., 'ROSAURA:', 'CLOTALDO:', 'SEGISMUNDO:', 'DOÑA ANA:') so they don't break
    sentence flow or masquerade as section headings.
    """
    name = "es_drama_cues"
    language = "es"
    priority = 55
    description = "Formats character dialogue cues in Spanish plays."

    _DRAMA_CUE_RE = re.compile(
        r"(?m)^([A-ZÁÉÍÓÚÑ]{3,}(?:\s+[A-ZÁÉÍÓÚÑ]{3,})?)\s*:\s*",
    )

    def apply(self, text: str, context: ExecutionContext | None = None) -> str:
        if not text:
            return text
        return self._DRAMA_CUE_RE.sub(r"\1: ", text)


class SpanishAbbreviationsRule(TextRule):
    """
    Protects Spanish abbreviations and honorifics (Dr., Dña., D., cap., pág., etc.)
    from triggering false sentence splits.
    """
    name = "es_abbreviations"
    language = "es"
    priority = 60
    description = "Prevents premature sentence splitting on Spanish abbreviations."

    _ABBR_MAP = {
        r"\bDr\.\s+": "Dr. ",
        r"\bDra\.\s+": "Dra. ",
        r"\bD\.\s+": "D. ",
        r"\bDña\.\s+": "Dña. ",
        r"\bSr\.\s+": "Sr. ",
        r"\bSra\.\s+": "Sra. ",
        r"\bp[aá]g\.\s+(\d+)": r"pág. \1",
        r"\bcap\.\s+(\d+)": r"cap. \1",
        r"\bvol\.\s+(\d+)": r"vol. \1",
        r"\bart\.\s+(\d+)": r"art. \1",
        r"\bej\.\s+": "ej. ",
    }

    def apply(self, text: str, context: ExecutionContext | None = None) -> str:
        if not text:
            return text
        for pattern, repl in self._ABBR_MAP.items():
            text = re.sub(pattern, repl, text, flags=re.IGNORECASE)
        return text


class SpanishRedactedNamesRule(TextRule):
    """
    Normalizes 18th/19th century redacted literary names ('conde de M***', 'ciudad de W***')
    into cleanly spoken initials ('conde de M', 'ciudad de W').
    """
    name = "es_redacted_names"
    language = "es"
    priority = 65
    description = "Converts asterisk-redacted historical names to spoken initials."

    _REDACTED_RE = re.compile(r"\b([A-ZÁÉÍÓÚÜÑ])\*{2,}")

    def apply(self, text: str, context: ExecutionContext | None = None) -> str:
        if not text:
            return text
        return self._REDACTED_RE.sub(r"\1", text)


class SpanishInvertedPunctuationRule(TextRule):
    """
    Cleans extra spaces immediately following opening inverted punctuation marks (¿, ¡).
    E.g. '¿ Quién es ?' -> '¿Quién es?'.
    """
    name = "es_inverted_punctuation"
    language = "es"
    priority = 70
    description = "Removes spurious whitespace after Spanish opening punctuation (¿, ¡)."

    def apply(self, text: str, context: ExecutionContext | None = None) -> str:
        if not text:
            return text
        text = re.sub(r"¿\s+", "¿", text)
        text = re.sub(r"¡\s+", "¡", text)
        return text

class SpanishRomanCenturiesRule(TextRule):
    """
    Expands Roman numeral century references into natural spoken Spanish words.
    E.g. 'siglo XXI' -> 'siglo veintiuno', 'siglos XVIII y XIX' -> 'siglos dieciocho y diecinueve',
    'siglo IV a. C.' -> 'siglo cuatro antes de Cristo'.
    """
    name = "es_roman_centuries"
    language = "es"
    priority = 44
    description = "Expands Roman numeral centuries into fluent spoken Spanish words."

    _ROMAN_MAP = {
        "XXI": "veintiuno",
        "XX": "veinte",
        "XIX": "diecinueve",
        "XVIII": "dieciocho",
        "XVII": "diecisiete",
        "XVI": "dieciséis",
        "XV": "quince",
        "XIV": "catorce",
        "XIII": "trece",
        "XII": "doce",
        "XI": "once",
        "X": "diez",
        "IX": "nueve",
        "VIII": "ocho",
        "VII": "siete",
        "VI": "seis",
        "V": "cinco",
        "IV": "cuatro",
        "III": "tres",
        "II": "dos",
        "I": "primero",
    }

    _ERA_MAP = {
        "a. C.": "antes de Cristo",
        "a.C.": "antes de Cristo",
        "a. c.": "antes de Cristo",
        "a.c.": "antes de Cristo",
        "d. C.": "después de Cristo",
        "d.C.": "después de Cristo",
        "d. c.": "después de Cristo",
        "d.c.": "después de Cristo",
    }

    def apply(self, text: str, context: ExecutionContext | None = None) -> str:
        if not text:
            return text

        # 1. Plural centuries with conjunctions: 'siglos XVIII y XIX', 'siglos I al IV'
        def _rep_plural(m: re.Match) -> str:
            pref = m.group(1)
            c1 = m.group(2).upper()
            conj = m.group(3)
            c2 = m.group(4).upper()
            w1 = self._ROMAN_MAP.get(c1, c1)
            w2 = self._ROMAN_MAP.get(c2, c2)
            return f"{pref} {w1} {conj} {w2}"

        text = re.sub(
            r"\b([Ss]iglos)\s+([IVXLCDM]+)\s+(y|e|al|a)\s+([IVXLCDM]+)\b",
            _rep_plural,
            text,
        )

        # 2. Singular centuries with optional era (a. C. / d. C.): 'siglo XXI', 'siglo IV a. C.'
        def _rep_singular(m: re.Match) -> str:
            pref = m.group(1)
            c = m.group(2).upper()
            era = m.group(3)
            w = self._ROMAN_MAP.get(c, c)
            if era:
                norm_era = re.sub(r"\s+", " ", era.strip()).lower()
                era_str = "antes de Cristo" if norm_era.startswith("a") else "después de Cristo"
                return f"{pref} {w} {era_str}"
            return f"{pref} {w}"

        text = re.sub(
            r"\b([Ss]iglo)\s+([IVXLCDM]+)(?:\s+([ad]\.?\s*[Cc]\.?))?(?=\s|[.,;:!?]|$)",
            _rep_singular,
            text,
        )

        return text


class SpanishOrdinalsRule(TextRule):
    """
    Expands Spanish ordinal numbers with superscripts (1.ª, 1.º, 3.er) into full spoken words
    so speech synthesizers do not awkwardly spell 'uno punto a' or 'tres punto er'.
    E.g. '1.ª edición' -> 'primera edición', '3.er lugar' -> 'tercer lugar', '2.º premio' -> 'segundo premio'.
    """
    name = "es_ordinals"
    language = "es"
    priority = 46
    description = "Converts Spanish ordinal abbreviations (1.ª, 1.º, 3.er) into full spoken words."

    _ORDINALS_MAP = {
        # Feminine
        "1.ª": "primera", "1ª": "primera",
        "2.ª": "segunda", "2ª": "segunda",
        "3.ª": "tercera", "3ª": "tercera",
        "4.ª": "cuarta", "4ª": "cuarta",
        "5.ª": "quinta", "5ª": "quinta",
        "6.ª": "sexta", "6ª": "sexta",
        "7.ª": "séptima", "7ª": "séptima",
        "8.ª": "octava", "8ª": "octava",
        "9.ª": "novena", "9ª": "novena",
        "10.ª": "décima", "10ª": "décima",
        "11.ª": "undécima", "11ª": "undécima",
        "12.ª": "duodécima", "12ª": "duodécima",
        "20.ª": "vigésima", "20ª": "vigésima",
        # Masculine apocopated
        "1.er": "primer", "1er": "primer",
        "3.er": "tercer", "3er": "tercer",
        # Masculine full
        "1.º": "primer", "1º": "primer",
        "2.º": "segundo", "2º": "segundo",
        "3.º": "tercero", "3º": "tercero",
        "4.º": "cuarto", "4º": "cuarto",
        "5.º": "quinto", "5º": "quinto",
        "6.º": "sexto", "6º": "sexto",
        "7.º": "séptimo", "7º": "séptimo",
        "8.º": "octavo", "8º": "octavo",
        "9.º": "noveno", "9º": "noveno",
        "10.º": "décimo", "10º": "décimo",
        "11.º": "undécimo", "11º": "undécimo",
        "12.º": "duodécimo", "12º": "duodécimo",
        "20.º": "vigésimo", "20º": "vigésimo",
    }

    # Pattern matches 1.ª, 1ª, 3.er, 10.º, etc.
    _ORDINAL_RE = re.compile(
        r"\b(\d{1,2}(?:\.[ªº]|(?<=\d)[ªº]|\.er|\.a|\.o))\b"
    )

    def apply(self, text: str, context: ExecutionContext | None = None) -> str:
        if not text:
            return text

        def _replace_ordinal(m: re.Match) -> str:
            token = m.group(1)
            return self._ORDINALS_MAP.get(token, token)

        return self._ORDINAL_RE.sub(_replace_ordinal, text)


class SpanishUnitsAndPagingRule(TextRule):
    """
    Expands common Spanish pagination, metric, and volume abbreviations into fluent prose for speech.
    E.g. 'págs. 24-26' -> 'páginas 24 a 26', 'km/h' -> 'kilómetros por hora', 'vol. 3' -> 'volumen 3'.
    """
    name = "es_units_and_paging"
    language = "es"
    priority = 48
    description = "Expands pagination and metric unit abbreviations into fluent spoken Spanish."

    def apply(self, text: str, context: ExecutionContext | None = None) -> str:
        if not text:
            return text

        # Page ranges: 'págs. 24-26', 'págs. 10 a 15'
        text = re.sub(r"\bp[aá]gs?\.\s*(\d+)\s*[-–—]\s*(\d+)\b", r"páginas \1 a \2", text, flags=re.IGNORECASE)
        text = re.sub(r"\bp[aá]g\.\s*(\d+)\b", r"página \1", text, flags=re.IGNORECASE)

        # Volumes, chapters, and articles
        text = re.sub(r"\bvols?\.\s*(\d+)\b", r"volumen \1", text, flags=re.IGNORECASE)
        text = re.sub(r"\bcap\.\s*(\d+)\b", r"capítulo \1", text, flags=re.IGNORECASE)
        text = re.sub(r"\bsec\.\s*(\d+)\b", r"sección \1", text, flags=re.IGNORECASE)
        text = re.sub(r"\bart\.\s*(\d+)\b", r"artículo \1", text, flags=re.IGNORECASE)

        # Common metric units in running text
        text = re.sub(r"\bkm/h\b", "kilómetros por hora", text)
        text = re.sub(r"\b(\d+)\s*m²\b", r"\1 metros cuadrados", text)
        text = re.sub(r"\b(\d+)\s*m³\b", r"\1 metros cúbicos", text)

        return text


class SpanishStageDirectionsRule(TextRule):
    """
    Converts parenthesized stage directions in theatre/drama scripts into smooth speech pauses with commas
    so TTS voices do not utter 'paréntesis abierto aparte paréntesis cerrado'.
    E.g. 'DON JUAN: (Aparte) Ya cayó.' -> 'DON JUAN: , aparte , Ya cayó.'
    """
    name = "es_stage_directions"
    language = "es"
    priority = 57
    description = "Converts theatrical stage directions into natural speech pauses."

    _STAGE_DIRECTIONS = (
        "Aparte", "Vase", "Vanse", "Pausa", "Mutis", "Transición", "Transicion",
        "Bajo", "En voz baja", "Riendo", "Llorando", "Con ironía", "Con ironia",
        "Se sienta", "Se levanta", "Dudando", "Asustado", "Asustada",
        "Pensativo", "Pensativa", "Gritando", "Entra", "Salen", "Entran",
    )

    _STAGE_RE = re.compile(
        r"\(\s*(" + "|".join(re.escape(sd) for sd in _STAGE_DIRECTIONS) + r")(?:\s+[^)]+)?\s*\)\s*",
        flags=re.IGNORECASE,
    )

    def apply(self, text: str, context: ExecutionContext | None = None) -> str:
        if not text:
            return text

        def _rep_stage(m: re.Match) -> str:
            sd = m.group(1).lower()
            return f", {sd}, "

        return self._STAGE_RE.sub(_rep_stage, text)

