"""
Base classes and execution context for the bilingual text normalization rule engine.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ExecutionContext:
    """
    Carries execution state, cancellation checks, language, and telemetry
    across the text processing pipeline.
    """
    language: str = "es"
    is_cancelled: Callable[[], bool] | None = None
    progress_callback: Callable[[int, int], None] | None = None
    debug: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    def check_cancelled(self) -> None:
        """Raise an exception if cancellation has been requested by the user."""
        if self.is_cancelled and self.is_cancelled():
            from readgoblin.app.errors import OperationCancelledError
            raise OperationCancelledError("Text processing cancelled by user.")


class TextRule(ABC):
    """
    Abstract base class for a discrete, atomic text normalization rule.

    Attributes:
        name: Unique identifier for the rule (e.g. 'es_narrative_incise').
        language: Target language code ('common', 'es', 'en').
        priority: Execution priority order (lower runs earlier; default 100).
        description: Brief explanation of the transformation.
    """
    name: str = "unnamed_rule"
    language: str = "common"
    priority: int = 100
    description: str = ""

    @abstractmethod
    def apply(self, text: str, context: ExecutionContext | None = None) -> str:
        """
        Execute the transformation on the input string.

        Args:
            text: Text to be processed.
            context: Optional ExecutionContext for cancellation checks and options.

        Returns:
            Transformed text.
        """

    def __repr__(self) -> str:
        return f"<TextRule '{self.name}' [lang={self.language}, priority={self.priority}]>"
