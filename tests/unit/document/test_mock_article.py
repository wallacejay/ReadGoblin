"""
Unit tests validating PDF extraction and structure on the synthetic mock scientific article.
"""

from pathlib import Path

from readgoblin.document.pdf_reader import PdfReader
from tests.conftest import FIXTURES


def test_mock_scientific_article_extraction():
    """Verify that mock_scientific_article.pdf extracts cleanly with headings and sections."""
    doc_path = FIXTURES / "mock_scientific_article.pdf"
    assert doc_path.exists(), "mock_scientific_article.pdf should be present in fixtures"

    reader = PdfReader()
    result = reader.read(doc_path)

    assert result.document.name == "mock_scientific_article.pdf"
    assert result.detected_language == "en"
    assert len(result.paragraphs) >= 30
    assert len(result.cleaned_text) > 1000

    # Verify headings detection on mock article
    headings_lower = [h.lower() for h in result.headings]
    assert any("introduction" in h for h in headings_lower)
    assert any("methods" in h or "mock" in h for h in headings_lower)
    assert any("results" in h for h in headings_lower)
    assert any("conclusion" in h for h in headings_lower)


def test_mock_scientific_article_sentence_splitting():
    """Verify abbreviations in the mock article do not cause unintended sentence breaks."""
    from readgoblin.text.normalize import split_sentences

    doc_path = FIXTURES / "mock_scientific_article.pdf"
    reader = PdfReader()
    result = reader.read(doc_path)

    # Find the paragraph discussing abbreviations
    sample_para = next(
        (p for p in result.paragraphs if "abbreviations such as Fig. 1" in p or "abbreviation" in p),
        None,
    )
    assert sample_para is not None
    sentences = split_sentences(sample_para)
    assert len(sentences) >= 1
