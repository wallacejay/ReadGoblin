"""
Unified Token Masking & Placeholder Preservation Engine.

Purpose:
    Protects non-translatable and non-prose textual entities (mathematical formulas,
    quantum notation, URLs, email addresses, code blocks, checkboxes, and leader dots)
    from being corrupted by normalization regexes or translation models.

Architecture:
    Provides TokenMasker and canonical functions (mask_placeholders, unmask_placeholders)
    shared between document text normalization (readgoblin.text) and offline neural
    translation (readgoblin.translation).
"""

from __future__ import annotations

import logging
import re
from re import Pattern
from typing import NamedTuple

logger = logging.getLogger(__name__)

DIRAC_PATTERN: str = r"[|⟨〈][^|⟨⟩〈\n\r]{1,30}[⟩〉|]"

MATH_FUNC_PATTERN: str = (
    r"\b(?:"
    r"[a-zA-Z\u03b1-\u03c9\u0391-\u03a9\u00b5][a-zA-Z0-9\u03b1-\u03c9\u0391-\u03a9\u00b5]*_[a-zA-Z0-9\u03b1-\u03c9\u0391-\u03a9\u00b5]+"
    r"|[\u03b1-\u03c9\u0391-\u03a9\u00b5]"
    r"|(?:[sS]in|[cC]os|[tT]an|[cC]ot|[sS]ec|[cC]sc|[lL]n|[lL]og|[eE]xp|[dD]et|[tT]r|[dD]im|[kK]er|[dD]eg|[gG]cd|[mM]in|[mM]ax|[lL]im)"
    r"|[A-Z][a-zA-Z0-9]{0,2}"
    r"|(?!\b(?:in|on|at|by|to|if|is|as|of|an|or|no|do|so|my|we|he|it|de|en|la|el|un|es|al|se|ya|su|lo)\b)[a-zA-Z]{1,2}"
    r")\s*\((?!\s*[sSeE]{1,2}\s*\))([a-zA-Z0-9\u03b1-\u03c9\u0391-\u03a9\u00b5\s,\+\-\*/\(\)\.\u2212\^_]+)\)"
)

_ATOM: str = (
    r"(?:"
    r"\\[a-zA-Z]+"
    r"|[α-ωΑ-Ωµ†‡]"
    r"|\d+(?:\.\d+)?(?:[a-zA-Zα-ωΑ-Ωµ](?:_[0-9a-zA-Zα-ωΑ-Ωµ]+)?)?"
    r"|[a-zA-Zα-ωΑ-Ωµ]{1,4}(?:_[0-9a-zA-Zα-ωΑ-Ωµ\+\-]+|\^[0-9a-zA-Zα-ωΑ-Ωµ\+\-]+)+"
    r"|(?!\b(?:and|or|for|the|not|is|in|to|at|by|if|of|as|on|an|no|de|la|el|en|un|es|con|por)\b)(?<![a-zA-Z])[a-zA-Z]{1,2}(?![a-zA-Z])"
    r"|\([^\)\n]*[=≈≠≤≥→⇒⇔±∓⊗√×∝\u2212\^~/\+\*\-†‡][^\)\n]*\)"
    r")"
)

_STRONG_OP: str = r"[=≈≠≤≥→⇒⇔±∓⊗√∝\u2212\^~]"

_SCI_SLASH: str = (
    r"(?<=[0-9α-ωΑ-Ωµ†‡\\_\)])\s*/\s*(?=[0-9α-ωΑ-Ωµ†‡\\_\(])"
    r"|(?<=[a-zA-Z])\s*/\s*(?=[0-9α-ωΑ-Ωµ†‡\\])"
    r"|(?<=[0-9α-ωΑ-Ωµ†‡\\])\s*/\s*(?=[a-zA-Z])"
)

_ARITH_OP: str = rf"(?:\s*[\+\*]\s*|\s*-\s*(?=[0-9a-zA-Zα-ωΑ-Ωµ\\\(])|{_SCI_SLASH})"

MATH_EQUATION_PATTERN: str = (
    rf"(?:{_ATOM}\s*)+(?:{_STRONG_OP}|{_ARITH_OP})(?:\s*{_ATOM}|\s*{_STRONG_OP}|\s*{_ARITH_OP})*"
)

DEFAULT_PRESERVE_PATTERNS: list[str] = [
    r"https?://[^\s<>\"']+[^\s<>\"'.,;:!?\)]",              # URLs (excluding trailing punctuation)
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", # Emails
    r"\$\$[\s\S]*?\$\$",                                   # Display math ($$...$$)
    r"\$(?!\s)[^$\n]+(?<!\s)\$",                           # Inline math ($...$)
    r"\\\[[\s\S]*?\\\]",                                   # LaTeX display math (\[...\])
    r"\\\([^\n\r]+?\\\)",                                  # LaTeX inline math (\(...\))
    r"```[\s\S]*?```",                                     # Code blocks
    r"`[^`\n]+`",                                          # Inline code
    r"_{3,}",                                              # Underline/fill-in lines (e.g. ________)
    r"-{4,}",                                              # Horizontal divider dashed lines
    r"={3,}",                                              # Double rule divider lines
    r"\.{4,}",                                             # Leader dots in tables of contents
    r"\[[ xX✓✔]\]",                                        # Checkboxes [ ] or [x]
    r"\([ xX✓✔]\)",                                        # Radio buttons ( ) or (x)
    r"[☐☑☒]",                                              # Unicode ballot boxes
    # Academic & Quantum Math Notation
    DIRAC_PATTERN,                                          # Dirac bracket notation: ⟨σ z⟩, |e⟩
    MATH_FUNC_PATTERN,                                      # Math function/variable: uA(ω), H(t), f(x+1)
    MATH_EQUATION_PATTERN,                                  # Math equations & scientific arithmetic
    r"(?<![a-zA-Z\u0370-\u03ff])[α-ωΑ-Ωµ](?![a-zA-Z\u0370-\u03ff])", # Standalone Greek letters
    r"[⊗≈≠≤≥→⇒⇔±∓√∝∂∇∫∑∏]",                                 # Standalone math operators
]


class MaskedText(NamedTuple):
    """Result of token masking operation."""
    text: str
    placeholders: list[str]


class TokenMasker:
    """
    Stateful or configurable token masking engine.

    Replaces matched patterns with opaque placeholder tokens (e.g. [RG0], [RG1])
    and restores them accurately after downstream processing.
    """

    def __init__(
        self,
        patterns: list[str] | None = None,
        prefix: str = "RG",
    ) -> None:
        self.prefix = prefix
        self.patterns = patterns or DEFAULT_PRESERVE_PATTERNS
        self._compiled_re: Pattern = re.compile("|".join(f"({p})" for p in self.patterns))
        # Regex matching the placeholder tokens, resilient to whitespace injected by tokenizers
        self._token_restore_re: Pattern = re.compile(
            rf"\[\s*{re.escape(self.prefix)}\s*(\d+)\s*\]",
            flags=re.IGNORECASE,
        )

    def mask(self, text: str) -> MaskedText:
        """
        Mask all matching entities in the text with numbered tokens.

        Args:
            text: Raw input text.

        Returns:
            MaskedText tuple with (masked_text, placeholders_list).
        """
        if not text:
            return MaskedText(text="", placeholders=[])

        placeholders: list[str] = []

        def _replace(match: re.Match) -> str:
            idx = len(placeholders)
            placeholders.append(match.group(0))
            return f"[{self.prefix}{idx}]"

        masked = self._compiled_re.sub(_replace, text)
        return MaskedText(text=masked, placeholders=placeholders)

    def unmask(
        self,
        text: str,
        placeholders: list[str],
        fallback_append: bool = True,
        fallback: str = "keep_original",
    ) -> str:
        """
        Restore original entities from numbered tokens.

        Args:
            text: Text containing placeholder tokens.
            placeholders: List of original entity strings extracted during mask.
            fallback_append: If True, any placeholder lost/omitted by downstream
                             processors is appended to the end of the text.
            fallback: How to handle unrecognized or out-of-bounds tokens in text:
                      "keep_original" (default) preserves token as-is, "empty" deletes it.

        Returns:
            Restored text string.
        """
        if not text:
            return ""
        if not placeholders:
            return text

        used: set[int] = set()

        def _restore(match: re.Match) -> str:
            try:
                idx = int(match.group(1))
                if 0 <= idx < len(placeholders):
                    used.add(idx)
                    return placeholders[idx]
                else:
                    logger.warning(
                        "Encountered out-of-bounds placeholder token [%s%s] (max index is %s)",
                        self.prefix,
                        idx,
                        len(placeholders) - 1,
                    )
            except (ValueError, IndexError):
                logger.warning(
                    "Encountered malformed placeholder token %s",
                    match.group(0),
                )
            return match.group(0) if fallback == "keep_original" else ""

        restored = self._token_restore_re.sub(_restore, text)

        # Safety fallback: if any placeholder was dropped, append to end
        if fallback_append:
            missing = [placeholders[i] for i in range(len(placeholders)) if i not in used]
            if missing:
                logger.warning(
                    "Dropped placeholder tokens %s appended to end of text",
                    missing,
                )
                restored = restored.rstrip() + " " + " ".join(missing)

        return restored


# Default canonical instance
_DEFAULT_MASKER = TokenMasker()


def mask_placeholders(text: str) -> tuple[str, list[str]]:
    """
    Mask non-translatable/complex entities using the default TokenMasker.

    Returns:
        Tuple of (masked_text, placeholders_list).
    """
    result = _DEFAULT_MASKER.mask(text)
    return result.text, result.placeholders


def unmask_placeholders(
    text: str,
    placeholders: list[str],
    fallback_append: bool = True,
    fallback: str = "keep_original",
) -> str:
    """
    Restore masked entities using the default TokenMasker.

    Returns:
        Restored text.
    """
    return _DEFAULT_MASKER.unmask(
        text,
        placeholders,
        fallback_append=fallback_append,
        fallback=fallback,
    )


# Backwards compatibility aliases
mask_translation_placeholders = mask_placeholders
unmask_translation_placeholders = unmask_placeholders
