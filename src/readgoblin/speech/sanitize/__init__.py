"""
Text sanitization and mathematical symbol filtering for speech synthesis.

Converts mathematical notations, Unicode operators, Greek characters, and
LaTeX artifacts into spoken words or readable placeholders, preventing TTS
engines from choking on complex equations.
"""

from __future__ import annotations

from readgoblin.speech.sanitize.tables import (  # noqa: F401
    _EMOJI_PATTERN,
    _GREEK_REPLACEMENTS_EN,
    _GREEK_REPLACEMENTS_ES,
    _INITIALISMS_EN,
    _INITIALISMS_ES,
    _LOANWORDS_AND_NAMES_ES,
    _MATH_DENSITY_THRESHOLD,
    _MATH_EXTRA_CHARS,
    _MATH_MODIFIER_STRIP,
    _MATH_PLACEHOLDER,
    _MATH_PLACEHOLDER_EN,
    _MATH_PLACEHOLDER_ES,
    _MATH_REPLACEMENTS_EN,
    _MATH_REPLACEMENTS_ES,
    _MATH_UNICODE_CATEGORIES,
    _TTS_SAFE_CHARS,
    _TYPOGRAPHIC_BASE,
    _TYPOGRAPHIC_LANG_EN,
    _TYPOGRAPHIC_LANG_ES,
)
from readgoblin.speech.sanitize.text_basics import (  # noqa: F401
    _CITATION_LIKE,
    _COMMON_EXTENSIONS,
    _EQ_NUM,
    _RANGE_CONTEXT_WORDS,
    _RANGE_NUM,
    _SUPERSCRIPT_DIGITS,
    _is_citation_like,
    _is_math_heavy,
    _keep_numeric_dash,
    _spoken_arrows_and_comparisons,
    _spoken_subscripts,
    _spoken_true_minus,
    _superscript_body,
    _superscripts_to_caret,
    _verbalize_equation_refs,
    _verbalize_numeric_ranges,
    _verbalize_reference_labels,
    sanitize_citations_and_urls,
    sanitize_markdown_for_tts,
)
from readgoblin.speech.sanitize.units import (  # noqa: F401
    _AMPERE_PREFIXES,
    _BASE_UNITS,
    _DENOM_SYMS,
    _EXTRA_UNITS,
    _ION_RE,
    _MICRO,
    _MOLAR_RE,
    _NUMBER,
    _PREFIXES_EN,
    _PREFIXES_ES,
    _SI_UNITS,
    _UNIT_RE,
    _UNIT_SYMS,
    _UNIT_TABLE,
    _is_one,
    _spoken_ions,
    _spoken_units,
    _unit_table,
)
from readgoblin.speech.sanitize.quantum import (  # noqa: F401
    _APS_CORRUPT_CHARS,
    _APS_QUANTUM_INDICATORS,
    _verbalize_state_content,
    sanitize_aps_revtex_artifacts,
    sanitize_file_extensions,
    sanitize_hamiltonians,
    sanitize_hermitian_conjugate,
    sanitize_quantum_notation,
)
from readgoblin.speech.sanitize.equations import (  # noqa: F401
    sanitize_greek_and_units,
    sanitize_math_for_tts,
    sanitize_medium_equations,
)
from readgoblin.speech.sanitize.names import (  # noqa: F401
    _MONTHS_EN,
    _MONTHS_ES,
    _ROMAN_LABELS_EN,
    _ROMAN_LABELS_ES,
    _ROMAN_VALID,
    _ROMAN_VALUES,
    _arabic_after_labels,
    _expand_scholarly_abbreviations,
    _roman_to_int,
    sanitize_abbreviations_and_titles,
    sanitize_initialisms_and_acronyms,
    sanitize_loanwords_and_scientific_names,
    sanitize_ordinals,
    sanitize_roman_numerals,
)
from readgoblin.speech.sanitize.notation import (  # noqa: F401
    _FOOTNOTE_AFTER_STOP,
    _FOOTNOTE_GLUED,
    _FOOTNOTE_SUFFIX,
    _FORMULA_PUNCT,
    _FORMULA_TRAILING,
    _FUNCTION_NAMES,
    _ISO_DATE,
    _MATH_CHARS,
    _SHORT_WORDS_EN,
    _SHORT_WORDS_ES,
    _WORD_TOKEN_RE,
    _condense_formulas,
    _formula_token_kind,
    _strip_footnote_markers,
    _verbalize_iso_dates,
    _verse_line_pauses,
)
from readgoblin.speech.sanitize.core import (  # noqa: F401
    _sanitize_for_tts_cached,
    sanitize_for_tts,
)
from readgoblin.speech.sanitize.neutral import sanitize_generic  # noqa: F401
