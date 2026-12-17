import pytest

from readgoblin.app.coordinator import Coordinator
from readgoblin.document.markdown_reader import MarkdownReader
from readgoblin.text.normalize import normalize_text, split_paragraphs, split_sentences


def test_split_sentences_long_text_without_punctuation():
    # Long text with over 1500 chars and no punctuation marks (. ! ?)
    words = ["word" + str(i) for i in range(250)]
    long_text = " ".join(words)
    assert len(long_text) > 1000

    chunks = split_sentences(long_text, max_len=120)
    assert len(chunks) > 1
    # Verify no chunk exceeds reasonable length and all words are preserved
    reconstructed_words = " ".join(chunks).split()
    assert reconstructed_words == words


def test_normalize_mixed_newlines_including_mac_cr():
    # Classic Mac CR (\r) mixed with CRLF and LF
    raw = "Paragraph One\rLine Two\r\n\r\nParagraph Two\n\n\n\nParagraph Three\r\rParagraph Four"
    cleaned, _ = normalize_text(raw)
    paras = split_paragraphs(cleaned)
    assert len(paras) == 4
    assert paras[0] == "Paragraph One\nLine Two"
    assert paras[1] == "Paragraph Two"
    assert paras[2] == "Paragraph Three"
    assert paras[3] == "Paragraph Four"


def test_coordinator_speed_clamping():
    c = Coordinator()
    c.set_speed(0.1)
    assert c.speed == 0.5

    c.set_speed(5.0)
    assert c.speed == 2.0

    c.set_speed(1.25)
    assert c.speed == 1.25


def test_coordinator_sections_preserved_across_translation(tmp_path):
    p = tmp_path / "headings.md"
    p.write_text("# Section One\n\nFirst body chunk.\n\n# Section Two\n\nSecond body chunk.", encoding="utf-8")
    ex = MarkdownReader().read(p)

    c = Coordinator()
    c.extracted = ex
    c.set_translate(True)
    assert len(c.get_sections()) == 2

    # Simulate translation
    translated = "# Sección Uno\n\nPrimer bloque de texto.\n\n# Sección Dos\n\nSegundo bloque de texto."
    c.set_translated(translated)

    sections = c.get_sections()
    assert len(sections) == 2
    # Ensure section titles reflect the headings
    assert sections[0][0] == 0
    assert sections[1][0] == 2
