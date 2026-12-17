import pytest

from readgoblin.text.normalize import dehyphenate_text, normalize_text
from readgoblin.speech.sanitize import sanitize_for_tts


def test_dehyphenate_standard_words_en_and_es():
    raw = (
        "In this paper, we propose a computa-\n"
        "tional approach for image represen-\n"
        "tation. Asimismo, esta inves-\n"
        "tigación analiza el recono-\n"
        "cimiento de patrones."
    )
    res = dehyphenate_text(raw)
    assert "computational" in res
    assert "representation" in res
    assert "investigación" in res
    assert "reconocimiento" in res
    assert "computa-" not in res
    assert "inves-" not in res


def test_dehyphenate_preserves_legitimate_prefixes():
    raw = (
        "We evaluate self-\n"
        "driving vehicles and non-\n"
        "linear optimization with anti-\n"
        "inflammatory drugs."
    )
    res = dehyphenate_text(raw)
    assert "self-driving" in res
    assert "non-linear" in res
    assert "anti-inflammatory" in res


def test_dehyphenate_preserves_acronyms_and_models():
    raw = "The COVID-\n19 pandemic and GPT-\n4 architecture."
    res = dehyphenate_text(raw)
    assert "COVID-19" in res
    assert "GPT-4" in res


def test_dehyphenate_removes_soft_hyphens():
    raw = "mul\xadti\xadcol\xadumn text lay\xad\nout"
    res = dehyphenate_text(raw)
    assert res == "multicolumn text layout"


def test_dehyphenate_does_not_affect_bullet_lists():
    raw = (
        "List of contributions:\n"
        "- First item in list\n"
        "- Second item in list"
    )
    res = dehyphenate_text(raw)
    assert "- First item in list" in res
    assert "- Second item in list" in res


def test_sanitize_converts_parenthetical_dashes_to_pauses():
    text = "Machine learning - which is evolving rapidly - requires data."
    sanitized = sanitize_for_tts(text)
    assert "learning, which" in sanitized
    assert "rapidly, requires" in sanitized
    assert " - " not in sanitized


def test_unwrap_pdf_text_multiline_title_and_paragraphs():
    from readgoblin.text.normalize import unwrap_pdf_text

    raw = (
        "A supersymmetry journey from the Jaynes–Cummings to the\n"
        "anisotropic Rabi model\n\n"
        "Abstract.\n"
        "We present a comprehensive study of quantum phase transitions\n"
        "in the anisotropic Rabi model.\n\n"
        "1. Introduction\n"
        "The Jaynes-Cummings model has been widely studied in quantum optics.\n"
        "In particular, its exact solvability makes it an attractive paradigm."
    )
    unwrapped = unwrap_pdf_text(raw)
    paras = unwrapped.split("\n\n")
    assert paras[0] == "A supersymmetry journey from the Jaynes–Cummings to the anisotropic Rabi model"
    assert paras[1] == "Abstract."
    assert "study of quantum phase transitions in the anisotropic Rabi model." in paras[2]
    assert paras[3] == "1. Introduction"


def test_split_sentences_does_not_pause_on_multiline_title():
    from readgoblin.text.normalize import split_sentences

    title = (
        "A supersymmetry journey from the Jaynes–Cummings to the\n"
        "anisotropic Rabi model"
    )
    pieces = split_sentences(title)
    # Must be 1 single piece, not 2 separate pieces
    assert len(pieces) == 1
    assert pieces[0] == "A supersymmetry journey from the Jaynes–Cummings to the anisotropic Rabi model"

def test_unwrap_strips_bare_page_number_lines():
    """pypdf injects lone digit lines at page boundaries; they should be removed."""
    from readgoblin.text.normalize import unwrap_pdf_text

    raw = (
        ") where we can identify the unique ground state subspace\n"
        "5\n"
        "with χ = g,e and the Kronecker delta."
    )
    result = unwrap_pdf_text(raw)
    assert "5\n" not in result
    assert "ground state subspace" in result
    assert "with χ = g,e" in result


def test_unwrap_strips_trailing_page_number_after_equation_ref():
    """'(17) 5' at end of line should become '(17)' — 5 is the page number."""
    from readgoblin.text.normalize import unwrap_pdf_text

    raw = (
        "the SUSY Hamiltonian is positive definite, (17) 5\n"
        "with χ = g,e and the Kronecker delta."
    )
    result = unwrap_pdf_text(raw)
    assert "(17) 5" not in result
    assert "(17)" in result
    assert "with χ = g,e" in result


def test_unwrap_equation_block_joins_across_page_boundary():
    """A paragraph split across a pypdf page boundary should be joined as one paragraph."""
    from readgoblin.text.normalize import unwrap_pdf_text

    raw = (
        "We present results for the anisotropic Rabi model,\n"
        "12\n"
        "which exhibits a rich phase diagram."
    )
    result = unwrap_pdf_text(raw)
    paras = [p for p in result.split("\n\n") if p.strip()]
    # Should be a single paragraph, not two
    assert len(paras) == 1
    assert "anisotropic Rabi model" in paras[0]
    assert "rich phase diagram" in paras[0]


def test_dehyphenate_preserves_compound_modifiers():
    """Verify that common English compound modifiers preserve their hyphenation across linebreaks."""
    raw = (
        "This is a well-\n"
        "known algorithm with real-\n"
        "time capabilities and user-\n"
        "friendly open-\n"
        "source software."
    )
    result = dehyphenate_text(raw)
    assert "well-known" in result
    assert "real-time" in result
    assert "user-friendly" in result
    assert "open-source" in result

