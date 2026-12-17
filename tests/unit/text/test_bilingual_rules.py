"""
Unit tests for the bilingual text normalization rules (ES / EN) and RuleRegistry.
"""

from __future__ import annotations

import pytest

from readgoblin.app.errors import OperationCancelledError
from readgoblin.text.rules import (
    ExecutionContext,
    RuleRegistry,
    TextRule,
    apply_rules,
    get_default_rules,
)


def test_spanish_narrative_incises():
    """Verify that Spanish narrative dialogue incises with em-dashes become natural pause commas."""
    sample = "—No temáis —dijo Clotaldo con voz grave—, pues nadie os hará daño."
    result = apply_rules(sample, language="es")
    assert ", dijo Clotaldo con voz grave, " in result
    assert "—dijo Clotaldo" not in result


def test_spanish_dialogue_opening():
    """Verify that opening dialogue dashes at line beginnings are formatted cleanly."""
    sample = "—Espera un momento, todavía no comprendo."
    result = apply_rules(sample, language="es")
    assert result.startswith("— Espera")


def test_spanish_drama_cues():
    """Verify that classical Spanish drama character cues are normalized without breaking."""
    sample = "ROSAURA: ¡Ay mísero de mí!\nCLOTALDO: Guardad las armas."
    result = apply_rules(sample, language="es")
    assert "ROSAURA: " in result
    assert "CLOTALDO: " in result


def test_spanish_redacted_names():
    """Verify that historical asterisk-redacted names become cleanly spoken initials."""
    sample = "El conde de M*** visitó la ciudad de W*** en secreto."
    result = apply_rules(sample, language="es")
    assert "conde de M" in result
    assert "ciudad de W" in result
    assert "***" not in result


def test_spanish_inverted_punctuation():
    """Verify that extra spaces following Spanish opening punctuation marks (¿, ¡) are removed."""
    sample = "¿ Qué hora es ? ¡ Qué sorpresa !"
    result = apply_rules(sample, language="es")
    assert "¿Qué hora es ?" in result
    assert "¡Qué sorpresa !" in result


def test_english_apostrophe_normalization():
    """Verify that curly/typographic apostrophes (’, ‘) become ASCII (') for contraction safety."""
    sample = "I couldn’t believe they’d left when Holmes arrived."
    result = apply_rules(sample, language="en")
    assert "couldn't" in result
    assert "they'd" in result


def test_english_honorifics_and_titles():
    """Verify that English titles (Mr., Mrs., Dr., Prof.) are standardized."""
    sample = "Mr.  Holmes spoke with Dr.   Watson and Mrs. Hudson."
    result = apply_rules(sample, language="en")
    assert "Mr. Holmes" in result
    assert "Dr. Watson" in result
    assert "Mrs. Hudson" in result


def test_english_latin_abbreviations():
    """Verify that Latin abbreviations in English (e.g., i.e., et al.) are preserved with proper spacing."""
    sample = "Many authors (e.g. Smith et al.) demonstrated this (i.e. the effect is real)."
    result = apply_rules(sample, language="en")
    assert "e.g., " in result
    assert "et al., " in result
    assert "i.e., " in result


def test_english_em_dash_formatting():
    """Verify that unspaced em-dashes in English prose are formatted with spaces for speech pauses."""
    sample = "He hesitated—as if waiting for a signal—and then stepped forward."
    result = apply_rules(sample, language="en")
    assert "hesitated — as if waiting for a signal — and" in result


def test_language_isolation():
    """Verify that Spanish rules do NOT alter English text, and vice-versa."""
    registry = RuleRegistry()

    # Spanish rule: 'conde de M***' -> 'conde de M'
    # When running under English, Spanish rules are NOT loaded
    english_rules = registry.get_rules(language="en")
    assert not any(r.language == "es" for r in english_rules)

    # When running under Spanish, English rules are NOT loaded
    spanish_rules = registry.get_rules(language="es")
    assert not any(r.language == "en" for r in spanish_rules)


def test_rule_registry_dynamic_extensibility():
    """Verify that developers or AI can register new custom rules dynamically with priority ordering."""
    registry = RuleRegistry()

    class CustomBilingualRule(TextRule):
        name = "custom_shout"
        language = "es"
        priority = 5  # Runs before standard priority (10+)

        def apply(self, text: str, context: ExecutionContext | None = None) -> str:
            return text.replace("alerta", "¡ALERTA MÁXIMA!")

    registry.register(CustomBilingualRule())
    res = registry.apply_rules("Hay una alerta en el sistema.", language="es")
    assert "¡ALERTA MÁXIMA!" in res


def test_execution_context_cancellation_cooperation():
    """Verify that ExecutionContext cooperative cancellation raises OperationCancelledError."""
    cancelled = True
    ctx = ExecutionContext(language="es", is_cancelled=lambda: cancelled)

    with pytest.raises(OperationCancelledError):
        apply_rules("Some long text to normalize", language="es", context=ctx)

def test_spanish_roman_centuries():
    """Verify that singular and plural Roman numeral centuries expand to spoken Spanish."""
    sample = "En el siglo XXI, tras los cambios de los siglos XVIII y XIX, y la ciencia del siglo IV a. C."
    result = apply_rules(sample, language="es")
    assert "siglo veintiuno" in result
    assert "siglos dieciocho y diecinueve" in result
    assert "siglo cuatro antes de Cristo" in result


def test_spanish_ordinals_expansion():
    """Verify that Spanish ordinal abbreviations (1.ª, 3.er, 2.º) expand to full spoken words."""
    sample = "Se publicó la 1.ª edición, logrando el 3.er lugar y el 2.º premio."
    result = apply_rules(sample, language="es")
    assert "primera edición" in result
    assert "tercer lugar" in result
    assert "segundo premio" in result


def test_spanish_units_and_paging():
    """Verify that pagination ranges, volumes, and metric units are expanded cleanly."""
    sample = "Consultar págs. 24-28 del vol. 3 y cap. 5 a 120 km/h en 50 m²."
    result = apply_rules(sample, language="es")
    assert "páginas 24 a 28" in result
    assert "volumen 3" in result
    assert "capítulo 5" in result
    assert "kilómetros por hora" in result
    assert "metros cuadrados" in result


def test_spanish_stage_directions():
    """Verify that theatrical stage directions wrapped in parentheses become smooth speech pauses."""
    sample = "DON JUAN: (Aparte) Ya cayó en el lazo.\nDOÑA INÉS: (Con ironía) No lo creo."
    result = apply_rules(sample, language="es")
    assert "DON JUAN: , aparte, Ya cayó en el lazo." in result
    assert "DOÑA INÉS: , con ironía, No lo creo." in result

def test_english_initialisms():
    """Verify that letter-by-letter English initialisms (FBI, CIA, MIT, etc.) are dotted for clear pronunciation."""
    sample = "The FBI and the CIA reported findings to MIT and the BBC regarding DNA research."
    result = apply_rules(sample, language="en")
    assert "F.B.I." in result
    assert "C.I.A." in result
    assert "M.I.T." in result
    assert "B.B.C." in result
    assert "D.N.A." in result


def test_english_academic_titles():
    """Verify that post-nominal degrees (PhD, MD, Esq.) are standardized."""
    sample = "Arthur Conan Doyle, MD and Oliver Wendell Holmes, PhD met with John Doe, Esq."
    result = apply_rules(sample, language="en")
    assert "M.D." in result
    assert "Ph.D." in result
    assert "Esq." in result


def test_english_ordinals_and_centuries():
    """Verify that century phrases (21st century) and dates (July 4th) are expanded to spoken words."""
    sample = "In the 21st century and the 19th century, celebrations occurred on July 4th and October 31st."
    result = apply_rules(sample, language="en")
    assert "twenty-first century" in result
    assert "nineteenth century" in result
    assert "July fourth" in result
    assert "October thirty-first" in result


def test_english_scholarly_latin():
    """Verify that scholarly Latin abbreviations (ca., viz.) are expanded to fluent English."""
    sample = "The manuscript was authored ca. 1850, viz. during the Victorian era."
    result = apply_rules(sample, language="en")
    assert "circa 1850" in result
    assert "namely, during" in result

