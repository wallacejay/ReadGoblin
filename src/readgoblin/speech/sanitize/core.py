"""Public entry point: sanitize_for_tts."""

from __future__ import annotations

import dataclasses
import functools
import re
import unicodedata
from readgoblin.speech.reading_options import ReadingOptions
from readgoblin.speech.reading_options import get_reading_options
from readgoblin.speech.sanitize.document_profile import (
    MATH_FUNCTIONS,
    NEUTRAL,
    DocumentProfile,
    get_document_profile,
)
from readgoblin.speech.sanitize.equations import (
    sanitize_greek_and_units,
    sanitize_math_for_tts,
    sanitize_medium_equations,
)
from readgoblin.speech.sanitize.names import (
    sanitize_abbreviations_and_titles,
    sanitize_initialisms_and_acronyms,
    sanitize_loanwords_and_scientific_names,
    sanitize_ordinals,
    sanitize_roman_numerals,
)
from readgoblin.speech.sanitize.neutral import sanitize_generic
from readgoblin.speech.sanitize.notation import (
    _condense_formulas,
    _strip_footnote_markers,
    _strip_single_glued_notes,
    _verbalize_iso_dates,
    _verse_line_pauses,
)
from readgoblin.speech.sanitize.quantum import (
    sanitize_aps_revtex_artifacts,
    sanitize_file_extensions,
    sanitize_hamiltonians,
    sanitize_hermitian_conjugate,
    sanitize_quantum_notation,
)
from readgoblin.speech.sanitize.tables import (
    _EMOJI_PATTERN,
    _TTS_SAFE_CHARS,
    _TYPOGRAPHIC_BASE,
    _TYPOGRAPHIC_LANG_EN,
    _TYPOGRAPHIC_LANG_ES,
)
from readgoblin.speech.sanitize.text_basics import (
    _keep_numeric_dash,
    _spoken_arrows_and_comparisons,
    _spoken_subscripts,
    _spoken_true_minus,
    _superscripts_to_caret,
    sanitize_citations_and_urls,
    sanitize_markdown_for_tts,
)
from readgoblin.speech.sanitize.units import (
    _spoken_ions,
    _spoken_units,
)
from readgoblin.text.languages import uses_generic_sanitizer



def sanitize_for_tts(
    text: str,
    lang: str = "en",
    speak_links: bool | None = None,
    options: ReadingOptions | None = None,
    profile: DocumentProfile | None = None,
) -> str:
    """Sanitize ``text`` for speech using ``options`` (default: the active reading rules).

    ``speak_links`` overrides only the link rule when given explicitly. ``profile`` describes the whole
    document (default: the open document's, see ``document_profile``).
    """
    opts = options if options is not None else get_reading_options()
    if speak_links is not None:
        opts = dataclasses.replace(opts, skip_links=not speak_links)
    prof = profile if profile is not None else get_document_profile()
    return _sanitize_for_tts_cached(text, lang, opts, prof)


@functools.lru_cache(maxsize=1024)
def _sanitize_for_tts_cached(text: str, lang: str, options: ReadingOptions, profile: DocumentProfile = NEUTRAL) -> str:
    """
    Clean and format text specifically for speech engine consumption.

    Purpose:
        Prepares raw text for synthesis by normalizing Unicode forms (NFKC),
        stripping control characters, running Markdown sanitization, citations/URL cleaning,
        quantum notation (kets/bras/daggers), Greek variables, math sanitization, and
        converting em-dashes into brief speech pauses (commas).

    Usage:
        safe_text = sanitize_for_tts(raw_chunk, lang="es")

    Args:
        text: Text string about to be sent to a speech engine.
        lang: Target language code. "es" and "en" (and None or empty, which behave as "es") use the
            full language-specific sanitizer; any other two-letter code that has no dedicated
            sanitizer in ``readgoblin.text.languages`` uses the language-neutral one.

    Returns:
        Sanitized, fluent string ready for audio generation.
    """
    if not text:
        return text

    if uses_generic_sanitizer(lang):
        return sanitize_generic(text, options, lang, profile)

    if "\n" in text:
        text = _verse_line_pauses(text)
    if options.condense_formulas:
        text = _condense_formulas(text, lang)

    # 1. Markdown syntax removal (run before apostrophe conversion so `inline code` backticks are not converted to quotes)
    normalized = sanitize_markdown_for_tts(text, lang=lang)

    # '$' standing for the integral sign in some PDF fonts: "= $ 1 g(x) dx" (upper limit, integrand, differential)
    normalized = re.sub(r"\$\s+(?=[\d∞π][^$\n]{0,70}?\bd[a-zθφρ]\b)", "∫ ", normalized)

    # Recombine prefixed or postfixed diereses (e.g. Schr¨odinger -> Schrödinger)
    umlauts = {"a": "ä", "e": "ë", "i": "ï", "o": "ö", "u": "ü", "A": "Ä", "E": "Ë", "I": "Ï", "O": "Ö", "U": "Ü"}
    normalized = re.sub(r"[\u00a8\u0308]\s*([aeiouAEIOU])", lambda m: umlauts.get(m.group(1), m.group(0)), normalized)
    normalized = re.sub(r"([aeiouAEIOU])\s*[\u00a8\u0308]", lambda m: umlauts.get(m.group(1), m.group(0)), normalized)

    # Reduced Planck constant variants before NFKC decomposition (e.g. ¯h -> ħ)
    normalized = re.sub(r"[¯\u00af]\s*h|h\s*[¯\u00af]|\\(?:hbar|bar\{h\})\b", " ħ ", normalized)

    # "nº 119", "n.º 5", "N° 3": 'número' abbreviation (the degree-like sign must not be read as 'grados' or 'o')
    normalized = re.sub(
        r"(?<![^\W\d_])[Nn]\s*\.?\s*[º°]\.?\s*(?=\d)",
        "number " if (lang and lang.lower().startswith("en")) else "número ",
        normalized,
    )
    # Verbalize Spanish ordinals (1.º, 1.ª, 3.er) before NFKC decomposes 'º' and 'ª' into plain letters 'o' and 'a'
    normalized = sanitize_ordinals(normalized, lang=lang)

    normalized = normalized.replace("´", "'").replace("`", "'")
    normalized = re.sub(r"(\d)\s*º\s*([CF])\b", r"\1 °\2", normalized)  # masculine ordinal used as a degree sign
    normalized = _superscripts_to_caret(normalized)
    # Font quirks in physics PDFs: U+01EB is the lunate epsilon glyph; a lone circumflex letter is an operator hat (Û, î)
    normalized = normalized.replace("\u01eb", "\u03f5")
    normalized = re.sub(
        r"(?<![^\W\d_]{2})([ÎÛî])(?![^\W\d_]{2})",
        lambda m: f"{unicodedata.normalize('NFD', m.group(1))[0]} hat",
        normalized,
    )
    normalized = unicodedata.normalize("NFKC", normalized)
    if options.spell_dates:
        normalized = _verbalize_iso_dates(normalized, lang=lang)
    # Area/volume units typed with a plain digit exponent: 'mW/cm2', '10 mm2', 'mW cm-2' -> 'mW/cm^2'
    _len_units = r"(?:nm|µm|μm|mm|cm|dm|km|m)"
    normalized = re.sub(rf"(?<=/)({_len_units})([23])(?![\w^]|\.\d)", r"\1^\2", normalized)
    normalized = re.sub(rf"(?<=\d)(\s?)({_len_units})([23])(?![\w^]|\.\d)", r"\1\2^\3", normalized)
    normalized = re.sub(r"(?<=\bm/s)2(?![\w^]|\.\d)", "^2", normalized)
    normalized = re.sub(
        rf"\b(W|mW|µW|μW|J|mJ|µJ|μJ|nJ)\s+({_len_units})[-−]([123])(?![\w^]|\.\d)", r"\1/\2^\3", normalized
    )
    if options.strip_footnote_marks:
        normalized = _strip_footnote_markers(normalized)
        if profile.glued_note_numbers:
            normalized = _strip_single_glued_notes(normalized, profile.keep_tokens, MATH_FUNCTIONS)
    # Normalize compound terms joined by en-dash/em-dash before acronym and loanword passes
    normalized = _keep_numeric_dash(normalized)

    # 2. Citations, intervals, URLs, PACS, and abbreviations
    normalized = sanitize_citations_and_urls(
        normalized, lang=lang, speak_links=not options.skip_links, speak_emails=not options.skip_emails
    )

    # 2b. Initialisms and technical acronyms (A-P-I, F-B-I, etc.)
    normalized = sanitize_initialisms_and_acronyms(normalized, lang=lang)

    # 2b2. Multidisciplinary scientific loanwords and names in Spanish
    normalized = sanitize_loanwords_and_scientific_names(normalized, lang=lang)

    # 2c. Honorific titles and textual abbreviations (Mister, Doctor, for example, etc.)
    normalized = sanitize_abbreviations_and_titles(normalized, lang=lang)

    # 2d. Roman numerals in historical contexts (centuries, monarchs, and popes)
    normalized = sanitize_roman_numerals(normalized, lang=lang)

    # 2e. Common file extensions with natural prosodic pauses (Paper.tex -> Paper dot tex, )
    normalized = sanitize_file_extensions(normalized, lang=lang)

    # 3. Strip emojis, dingbats, box-drawing characters, and control codes
    normalized = _EMOJI_PATTERN.sub(" ", normalized)
    normalized = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", normalized)
    normalized = re.sub(r"(?<!\S)[\u0300-\u036f]+", "", normalized)

    # 3b. APS / RevTeX font artifacts (¼, þ, ð, Þ, h ˆa† ˆai) when in quantum operator context
    normalized = sanitize_aps_revtex_artifacts(normalized)

    # 3c. Hermitian conjugate (+ h.c. -> más el conjugado hermítico)
    normalized = sanitize_hermitian_conjugate(normalized, lang=lang)

    # 4. Hamiltonians (hat, daggers, subindices +, -, n, 0, int, eff, sys, etc.)
    normalized = sanitize_hamiltonians(normalized, lang=lang)

    # 4b. Quantum notation & operators (kets, bras, brakets, creation daggers, projectors, expectation values, modules)
    normalized = sanitize_quantum_notation(normalized, lang=lang)

    # 4c. Medium-length equations (commutators, anticommutators, fractions, powers, sums, roots, Newton fluxions, Lindblad)
    normalized = sanitize_medium_equations(normalized, lang=lang)

    # 4c2. Units after numbers, ion charges and chi-squared (before Greek letters become words)
    normalized = _spoken_units(normalized, lang=lang)
    normalized = _spoken_ions(normalized, lang=lang)

    # 4d. Arrows (to / tends to) and comparison signs (less / greater than), before generic math operators
    normalized = _spoken_arrows_and_comparisons(normalized, lang=lang)

    # 5. Math operators, formulas, multiplication, and dense equation detection
    normalized = sanitize_math_for_tts(normalized, lang=lang)

    # 6. Greek letters and micro-units
    normalized = sanitize_greek_and_units(normalized, lang=lang)
    normalized = _spoken_subscripts(normalized)
    normalized = _spoken_true_minus(normalized, lang=lang)
    # A capital letter + hyphen + digits is a name, not a subtraction: "K-12", "B-12"
    normalized = re.sub(r"(?<![\w\-])([A-Z])-(\d{1,3})\b", r"\1 \2", normalized)

    # 7. Typographic replacements
    # 7a. Protect compound words connected with en-dash/em-dash (e.g. 'two-level–bosonic-mode' -> 'two-level-bosonic-mode')
    normalized = _keep_numeric_dash(normalized)

    # 7b. Dialogue dashes: an opening dash after a colon only marks the speech
    # ("dijo: —Vámonos" -> "dijo: Vámonos"), and a dash must not leave a stray
    # space before the comma it becomes ("señor —respondió" -> "señor, respondió").
    normalized = re.sub(r"(:)[ \t]*[—–][ \t]*(?=[A-ZÁÉÍÓÚÜÑ¡¿«\"'])", r"\1 ", normalized)
    normalized = re.sub(r"[ \t]+(?=[—–])", "", normalized)

    for char, replacement in _TYPOGRAPHIC_BASE:
        normalized = normalized.replace(char, replacement)
    lang_typos = _TYPOGRAPHIC_LANG_EN if (lang and lang.lower().startswith("en")) else _TYPOGRAPHIC_LANG_ES
    for char, replacement in lang_typos:
        normalized = normalized.replace(char, replacement)

    normalized = re.sub(r"\b(degrees|grados)[ \t]+(?=[.,;:!?)])", r"\1", normalized)

    # 8. Spoken pauses for narrative dashes vs mathematical subtractions
    minus_word = " minus " if lang and lang.lower().startswith("en") else " menos "

    # 8a. Subtraction between numbers (e.g. 500 - 200, 10.5 - 3.2):
    normalized = re.sub(r"(\b\d+(?:\.\d+)?)\s*[-−]\s*(\d+(?:\.\d+)?\b)", rf"\1{minus_word}\2", normalized)

    # 8b. Subtraction involving variables, Greek letters, or subscripts (e.g. x - y, n - 1, 1 - x, \omega - \Delta):
    var_pat = r"[a-zA-Z\u0370-\u03ff](?:_[a-zA-Z0-9]+)?"
    normalized = re.sub(rf"(\b{var_pat})\s*[-−]\s*({var_pat}\b)", rf"\1{minus_word}\2", normalized)
    normalized = re.sub(rf"(\b{var_pat})\s*[-−]\s*(\d+\b)", rf"\1{minus_word}\2", normalized)
    normalized = re.sub(rf"(\b\d+)\s*[-−]\s*({var_pat}\b)", rf"\1{minus_word}\2", normalized)

    # 8c. Single-character mathematical variable subtractions:
    normalized = re.sub(r"(?<=\b[A-Za-z0-9]\b)\s*[-−]\s*(?=\b[A-Za-z0-9]\b)", minus_word, normalized)

    # 8d. Spoken pauses for narrative dashes between words or clauses (execution - nothing -> execution, nothing):
    # Preserves single hyphens in compound words like 'qubit-cavity' or 'two-level-bosonic-mode'
    normalized = re.sub(r"\s+[-—–]\s+", ", ", normalized)
    # Ensure missing space after commas followed by letters for proper prosody & speech pauses
    normalized = re.sub(r"([a-zA-Z0-9\)])\,([a-zA-Z])", r"\1, \2", normalized)
    normalized = re.sub(r"[ \t]+", " ", normalized)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)

    # Final safety net: eliminate any remaining character outside the range
    # the TTS phonemizer can handle, preventing ONNX index-out-of-bounds crashes.
    normalized = _TTS_SAFE_CHARS.sub(" ", normalized)
    normalized = re.sub(r"[ \t]+", " ", normalized)
    return normalized.strip()


# Keep the cache-management API of the previous lru_cache-decorated function (used by tests and tools).
sanitize_for_tts.cache_clear = _sanitize_for_tts_cached.cache_clear  # type: ignore[attr-defined]
sanitize_for_tts.cache_info = _sanitize_for_tts_cached.cache_info  # type: ignore[attr-defined]
