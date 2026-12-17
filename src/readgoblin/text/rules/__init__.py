"""
Bilingual Text Normalization Rule Registry & Dispatcher.

Purpose:
    Provides an extensible, modular registry of text normalization rules
    organized by target language (Spanish, English, or Common/Universal).
    Allows transparent addition of new linguistic rules without modifying
    the core pipeline or risking cross-language regressions.
"""

from __future__ import annotations

from readgoblin.text.rules.base import ExecutionContext, TextRule
from readgoblin.text.rules.common import (
    LaTeXAccentRule,
    LigatureRule,
    NullByteAndReplacementCleanerRule,
    TofuAndControlCharCleanerRule,
)
from readgoblin.text.rules.english import (
    EnglishAcademicTitlesRule,
    EnglishApostropheRule,
    EnglishEmDashRule,
    EnglishHonorificsRule,
    EnglishInitialismsRule,
    EnglishLatinAbbreviationsRule,
    EnglishOrdinalsCenturiesRule,
    EnglishScholarlyLatinRule,
)
from readgoblin.text.rules.spanish import (
    SpanishAbbreviationsRule,
    SpanishDialogueOpeningRule,
    SpanishDramaCueRule,
    SpanishInvertedPunctuationRule,
    SpanishNarrativeInciseRule,
    SpanishOrdinalsRule,
    SpanishRedactedNamesRule,
    SpanishRomanCenturiesRule,
    SpanishStageDirectionsRule,
    SpanishUnitsAndPagingRule,
)


class RuleRegistry:
    """
    Registry for managing and executing language-aware text normalization rules.
    """

    def __init__(self) -> None:
        self._rules: list[TextRule] = []
        self._register_builtins()

    def _register_builtins(self) -> None:
        """Register the built-in common, Spanish, and English rules."""
        # Common / Universal
        self.register(LigatureRule())
        self.register(LaTeXAccentRule())
        self.register(TofuAndControlCharCleanerRule())
        self.register(NullByteAndReplacementCleanerRule())

        # Spanish (ES)
        self.register(SpanishRomanCenturiesRule())
        self.register(SpanishOrdinalsRule())
        self.register(SpanishUnitsAndPagingRule())
        self.register(SpanishNarrativeInciseRule())
        self.register(SpanishDialogueOpeningRule())
        self.register(SpanishDramaCueRule())
        self.register(SpanishStageDirectionsRule())
        self.register(SpanishAbbreviationsRule())
        self.register(SpanishRedactedNamesRule())
        self.register(SpanishInvertedPunctuationRule())

        # English (EN)
        self.register(EnglishInitialismsRule())
        self.register(EnglishAcademicTitlesRule())
        self.register(EnglishOrdinalsCenturiesRule())
        self.register(EnglishApostropheRule())
        self.register(EnglishHonorificsRule())
        self.register(EnglishScholarlyLatinRule())
        self.register(EnglishLatinAbbreviationsRule())
        self.register(EnglishEmDashRule())

    def register(self, rule: TextRule) -> None:
        """Register a new text normalization rule."""
        self._rules.append(rule)
        # Sort by priority ascending (lower priority numbers run first)
        self._rules.sort(key=lambda r: r.priority)

    def get_rules(self, language: str = "es") -> list[TextRule]:
        """
        Get all rules applicable to the given language code (common + target language).

        Args:
            language: Target ISO language code ('es', 'en', etc.).

        Returns:
            List of TextRule instances sorted by execution priority.
        """
        target = (language or "es").lower()[:2]
        return [
            rule for rule in self._rules
            if rule.language in ("common", target)
        ]

    def apply_rules(
        self,
        text: str,
        language: str = "es",
        context: ExecutionContext | None = None,
    ) -> str:
        """
        Execute all applicable rules sequentially on the input text.

        Args:
            text: Input string.
            language: Target language code ('es' or 'en').
            context: Optional ExecutionContext for cancellation and options.

        Returns:
            Normalized string.
        """
        if not text:
            return text

        ctx = context or ExecutionContext(language=language)
        applicable_rules = self.get_rules(language=language)

        result = text
        for rule in applicable_rules:
            ctx.check_cancelled()
            result = rule.apply(result, context=ctx)

        return result


# Default singleton instance
_DEFAULT_REGISTRY = RuleRegistry()


def apply_rules(
    text: str,
    language: str = "es",
    context: ExecutionContext | None = None,
) -> str:
    """Convenience function to apply default rules for a specific language."""
    return _DEFAULT_REGISTRY.apply_rules(text, language=language, context=context)


def get_default_registry() -> RuleRegistry:
    """Retrieve the global default RuleRegistry singleton."""
    return _DEFAULT_REGISTRY


def get_default_rules(language: str = "es") -> list[TextRule]:
    """Retrieve default rules for a given language code."""
    return _DEFAULT_REGISTRY.get_rules(language=language)


__all__ = [
    "ExecutionContext",
    "RuleRegistry",
    "TextRule",
    "apply_rules",
    "get_default_registry",
    "get_default_rules",
]
