"""
Unit tests for the modular TextPipeline, stages, and weighted HeadingClassifier.
"""

from __future__ import annotations

import os
import pytest

from readgoblin.app.errors import OperationCancelledError
from readgoblin.text.pipeline import (
    HeadingClassifier,
    LayoutStage,
    ParagraphStage,
    PipelineResult,
    TextPipeline,
    TypographyStage,
    get_default_pipeline,
)
from readgoblin.text.rules.base import ExecutionContext
from readgoblin.text.normalize import (
    detect_headings,
    normalize_text,
    unwrap_pdf_text,
)


def test_layout_stage_cleans_watermarks_and_pagination():
    stage = LayoutStage()
    text = (
        "www.lectulandia.com - Página 42\n"
        "Capítulo I\n\n"
        "Este es el texto del capítulo.\n"
        "15\n"
        "Continúa la narración con un corte.\n"
        "* * *\n"
        "Nueva escena tras el asterismo.\n"
        "Page 3 of 10\n"
        "Fin de página."
    )
    cleaned = stage.process(text)
    assert "lectulandia" not in cleaned
    assert "\n15\n" not in cleaned
    assert "* * *" not in cleaned
    assert "Page 3 of 10" not in cleaned
    assert "Capítulo I" in cleaned
    assert "Fin de página." in cleaned


def test_paragraph_stage_poetry_and_table_preservation():
    stage = ParagraphStage()
    verse_block = (
        "Volverán las oscuras golondrinas\n"
        "en tu balcón sus nidos a colgar,\n"
        "y otra vez con el ala a sus cristales\n"
        "jugando llamarán."
    )
    table_block = (
        "Frecuencia       5.42          GHz\n"
        "Acoplamiento     120.5         MHz\n"
        "Disipación       14.2          kHz"
    )
    full_text = f"{verse_block}\n\n{table_block}"

    # Default behavior without metadata: standard unwrap
    default_out = stage.process(full_text)
    assert default_out

    # Behavior with preserve_verse=True: lines within stanzas remain intact
    ctx = ExecutionContext(metadata={"preserve_verse": True})
    verse_out = stage.process(full_text, context=ctx)
    assert "Volverán las oscuras golondrinas\nen tu balcón sus nidos a colgar" in verse_out
    assert "Frecuencia       5.42          GHz\nAcoplamiento     120.5         MHz" in verse_out


def test_typography_stage_heals_math_and_applies_rules():
    stage = TypographyStage()
    raw = (
        "La \ufb01sica cu\u00b4 antica usa la constante \\hbar y 1 2 \\omega.\n"
        "—¡No temáis! —dijo Don Quijote—, que no hay peligro."
    )

    # Base typography (ligatures, accents, planck, fraction)
    cleaned, warnings = stage.process_with_warnings(raw)
    assert "fisica" in cleaned
    assert "cuántica" in cleaned
    assert "ħ" in cleaned
    assert "1/2" in cleaned

    # With linguistic rules active: narrative incise em-dashes sanitized for TTS prosody
    ctx = ExecutionContext(language="es", metadata={"apply_linguistic_rules": True})
    rule_cleaned, _ = stage.process_with_warnings(raw, context=ctx)
    assert ", dijo Don Quijote," in rule_cleaned


def test_heading_classifier_scoring_and_vetoes():
    classifier = HeadingClassifier()
    paras = [
        "1. Introduction",
        "This section introduces the theoretical framework and foundational concepts.",
        "DOÑA ANA",  # Drama cue veto
        "Señor don Juan, ¿qué hacéis aquí?",
        "Phys. Rev. A 102, 052418",  # Publication header veto
        "DOI: 10.5555/PhysRevA.999.000002",  # DOI veto
        "14. Chris J. Sheperd, “Imperial Science",  # Footnote citation veto
        "CHAPTER 1 Systems of Linear Equations 1",  # TOC line with page veto
        "2. Methodology",
        "We describe the numerical discretization schemes and convergence metrics.",
        "E(0) = mc^2",  # Math formula veto
        "3. Results and Discussion",
        "Analysis of dressed states under multi-photon drive conditions.",
    ]
    headings = classifier.classify(paras)
    titles = [h[1] for h in headings]

    # Valid headings must be detected
    assert "1. Introduction" in titles
    assert "2. Methodology" in titles
    assert "3. Results and Discussion" in titles

    # Vetoed candidates must never appear
    assert "DOÑA ANA" not in titles
    assert not any("Phys. Rev." in t for t in titles)
    assert not any("DOI:" in t for t in titles)
    assert not any("Chris J. Sheperd" in t for t in titles)
    assert "CHAPTER 1 Systems of Linear Equations 1" not in titles
    assert not any("E(0)" in t for t in titles)


def test_text_pipeline_process_document():
    pipeline = TextPipeline()
    doc = (
        "www.lectulandia.com - Página 1\n"
        "Chapter 1\n\n"
        "The \ufb01rst experiment was designed to measure cavity dephasing.\n\n"
        "Chapter 2\n\n"
        "The second experiment tested nonlinear dispersive shifts."
    )
    result = pipeline.process_document(doc)
    assert isinstance(result, PipelineResult)
    assert "lectulandia" not in result.unwrapped_text
    assert "first experiment" in result.normalized_text
    assert len(result.headings) == 2
    assert "Chapter 1" in result.headings[0][1]
    assert "Chapter 2" in result.headings[1][1]


def test_text_pipeline_cancellation_cooperation():
    pipeline = TextPipeline()
    cancelled_ctx = ExecutionContext(is_cancelled=lambda: True)

    with pytest.raises(OperationCancelledError):
        pipeline.unwrap_pdf("Some long text here", context=cancelled_ctx)

    with pytest.raises(OperationCancelledError):
        pipeline.normalize("Some text", context=cancelled_ctx)

    with pytest.raises(OperationCancelledError):
        pipeline.detect_headings(["Heading 1", "Body text"], context=cancelled_ctx)


def test_public_facade_routing():
    """Verify that public facades (unwrap_pdf_text, normalize_text, detect_headings) route cleanly to TextPipeline."""
    text = "The \ufb01eld was large."
    unwrapped = unwrap_pdf_text(text)
    assert "field" in unwrapped

    paras = ["Chapter 1", "Body text here."]
    heads = detect_headings(paras)
    assert len(heads) == 1
    assert "Chapter 1" in heads[0][1]

    norm, warnings = normalize_text("Line 1\r\nLine 2")
    assert norm == "Line 1\nLine 2"
    assert isinstance(warnings, list)


def test_process_document_dynamic_language_and_active_rules():
    """
    Verify that TextPipeline.process_document automatically detects language
    and activates linguistic rules and verse preservation by default.
    """
    pipeline = TextPipeline()

    # Spanish document with narrative incises and verse
    es_doc = (
        "—¡No temáis! —dijo Don Quijote—, que no hay peligro en este camino.\n\n"
        "Volverán las oscuras golondrinas\n"
        "en tu balcón sus nidos a colgar,\n"
        "y otra vez con el ala a sus cristales\n"
        "jugando llamarán."
    )
    res_es = pipeline.process_document(es_doc)
    # Narrative incise converted to comma pause by Spanish rule
    assert ", dijo Don Quijote," in res_es.normalized_text
    # Verse stanza lines preserved
    assert "Volverán las oscuras golondrinas\nen tu balcón sus nidos a colgar" in res_es.unwrapped_text

    # English document
    en_doc = (
        "Chapter 1\n\n"
        "The first experiment was designed by Dr. Smith to measure cavity dephasing.\n"
        "He concluded that the measurement was accurate."
    )
    res_en = pipeline.process_document(en_doc)
    assert len(res_en.headings) >= 1
    assert "first experiment" in res_en.normalized_text


def test_unwrap_pdf_text_preserves_verse_with_metadata():
    """Verify that the unwrap_pdf_text facade preserves poetry stanzas when requested."""
    verse = (
        "Volverán las oscuras golondrinas\n"
        "en tu balcón sus nidos a colgar,\n"
        "y otra vez con el ala a sus cristales\n"
        "jugando llamarán."
    )
    unwrapped = unwrap_pdf_text(verse, metadata={"preserve_verse": True})
    assert "Volverán las oscuras golondrinas\nen tu balcón sus nidos a colgar" in unwrapped

def test_numbered_verses_preserved_and_not_discarded_as_toc():
    """
    Verify that poetic stanzas with verse numbers or marginal numbering
    are preserved under preserve_verse=True and not falsely discarded as a Table of Contents.
    """
    stage = ParagraphStage()
    numbered_poem = (
        "1 En un lugar de la Mancha\n"
        "2 de cuyo nombre no quiero\n"
        "3 acordarme vivía un hidalgo\n"
        "4 de los de lanza en astillero"
    )
    ctx = ExecutionContext(metadata={"preserve_verse": True})
    out = stage.process(numbered_poem, context=ctx)
    assert "1 En un lugar de la Mancha\n2 de cuyo nombre no quiero" in out

    # Conversely, an actual Table of Contents block with leader dots must NOT be treated as poetry
    toc_block = (
        "Capítulo I ............... 15\n"
        "Capítulo II .............. 32\n"
        "Capítulo III ............. 48\n"
        "Capítulo IV .............. 65"
    )
    assert stage._is_poetry_block(toc_block.splitlines()) is False



def test_undetectable_text_falls_back_to_english_rules(monkeypatch):
    """Text whose language cannot be detected is processed with English rules, not Spanish ones."""
    from readgoblin.text.language import HeuristicDetector

    monkeypatch.setattr(HeuristicDetector, "detect", lambda self, text: None)
    ctx = ExecutionContext(language="auto")
    TextPipeline().process_document("Some text of unknown language.", ctx)
    assert ctx.language == "en"
