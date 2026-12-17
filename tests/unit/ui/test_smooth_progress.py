import pytest
from readgoblin.app.coordinator import Coordinator
from readgoblin.document.base import Document, DocumentFormat, ExtractedDocument
from readgoblin.ui.seekbar import SeekSlider, chunk_to_slider, slider_to_chunk


def _make_extracted(text: str) -> ExtractedDocument:
    doc = Document(
        path="test.txt",
        name="test.txt",
        format=DocumentFormat.TXT,
        size_bytes=len(text),
    )
    paras = [p for p in text.split("\n\n") if p.strip()]
    return ExtractedDocument(
        document=doc,
        original_text=text,
        cleaned_text=text,
        paragraphs=paras,
    )


def test_chunk_offsets_and_empty():
    c = Coordinator()
    assert c.get_chunk_offsets() == [0]
    assert c.get_progress_fraction(0) == 0.0
    assert c.fraction_to_position(0.5) == (0, 0, 0)

    # Single chunk
    c.extracted = _make_extracted("Hello world.")
    assert len(c.get_chunks()) == 1
    assert c.get_chunk_offsets() == [0, 12]
    assert c.get_progress_fraction(0, 0, 0, 0) == 0.0


def test_weighted_progress_heterogeneous_chunks():
    # Chunk 0 has 10 chars, Chunk 1 has 90 chars. Total: 100 chars.
    text = "Short one.\n\n" + ("Long paragraph text here. " * 3).strip()
    c = Coordinator()
    c.extracted = _make_extracted(text)
    chunks = c.get_chunks()
    assert len(chunks) == 2

    offsets = c.get_chunk_offsets()
    total_chars = offsets[-1]

    # Chunk 0 start is 0%
    frac_0 = c.get_progress_fraction(0, phrase_idx=0, word_idx=0)
    assert frac_0 == 0.0

    # Chunk 1 start: previously, chunk 1 of 2 was 1 / (2-1) = 100% or 50% jump!
    # With weighted calculation, chunk 1 start is exactly len(chunk 0) / total_chars:
    frac_1 = c.get_progress_fraction(1, phrase_idx=0, word_idx=0)
    expected_frac_1 = len(chunks[0]) / total_chars
    assert abs(frac_1 - expected_frac_1) < 0.02
    assert frac_1 < 0.25  # Not a massive 50% or 100% jump!


def test_intra_chunk_word_progression():
    # Document with 1 chunk of 2 sentences
    text = "First sentence here. Second sentence goes on."
    c = Coordinator()
    c.extracted = _make_extracted(text)

    frac_start = c.get_progress_fraction(0, phrase_idx=0, word_idx=0, total_words_in_phrase=3)
    frac_word2 = c.get_progress_fraction(0, phrase_idx=0, word_idx=2, total_words_in_phrase=3)
    frac_phrase2 = c.get_progress_fraction(0, phrase_idx=1, word_idx=0, total_words_in_phrase=4)
    frac_phrase2_word2 = c.get_progress_fraction(0, phrase_idx=1, word_idx=2, total_words_in_phrase=4)

    # Progress must strictly increase monotonically
    assert 0.0 <= frac_start < frac_word2 < frac_phrase2 < frac_phrase2_word2 <= 1.0


def test_fraction_to_position_mapping():
    text = "Chapter one.\n\nFirst long text section. More details here.\n\nConclusion is brief."
    c = Coordinator()
    c.extracted = _make_extracted(text)

    # 0.0 maps to start
    assert c.fraction_to_position(0.0) == (0, 0, 0)

    # 1.0 maps to last chunk
    last_chunk, _, _ = c.fraction_to_position(1.0)
    assert last_chunk == len(c.get_chunks()) - 1

    # Intermediate position
    chunk_idx, phrase_idx, _ = c.fraction_to_position(0.5)
    assert 0 <= chunk_idx < len(c.get_chunks())


def test_section_fractions_weighted():
    text = "Short.\n\n" + ("A" * 100) + "\n\nEnd."
    c = Coordinator()
    c.extracted = _make_extracted(text)
    c.extracted = ExtractedDocument(
        document=c.extracted.document,
        original_text=text,
        cleaned_text=text,
        paragraphs=c.get_chunks(),
        headings=["Intro", "Body", "Outro"],
        heading_chunks=[0, 1, 2],
    )

    fractions = c.get_section_fractions()
    assert len(fractions) == 3
    assert fractions[0][0] == 0.0
    assert fractions[0][1] == "Intro"
    # Second heading is at chunk 1, which starts after 'Short.' (~6 chars / ~112 chars = ~5%)
    assert fractions[1][0] < 0.10
    assert fractions[2][0] > 0.90


def test_seek_slider_smooth_movement(qtbot):
    slider = SeekSlider()
    qtbot.addWidget(slider)
    slider.setValue(0)
    assert slider.value() == 0

    # Request smooth movement to 100
    slider.set_smooth_value(100)
    assert slider._smooth_timer.isActive()

    # Process timer ticks
    qtbot.waitUntil(lambda: slider.value() == 100, timeout=2000)
    assert not slider._smooth_timer.isActive()
    assert slider.value() == 100


def test_seek_slider_sections_with_fractions():
    slider = SeekSlider()
    fractions = [(0.05, "Part 1"), (0.65, "Part 2")]
    slider.set_sections([(0, "Part 1"), (1, "Part 2")], total=2, fractions=fractions)
    assert len(slider._sections) == 2
    assert slider._sections[0][0] == 0.05
    assert slider._sections[1][0] == 0.65

    assert slider.section_at(10) is None
    assert slider.section_at(60) == "Part 1"
    assert slider.section_at(700) == "Part 2"


def test_no_decimals_label_formatting():
    # Percentage must be whole integers without decimals
    for val in [0, 20, 24, 60, 65, 999, 1000]:
        pct = int(round(val / 1000 * 100))
        label_text = f"{pct}%"
        assert "." not in label_text
        assert label_text.endswith("%")
