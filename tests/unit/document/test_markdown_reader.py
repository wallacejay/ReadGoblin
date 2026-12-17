import pathlib

import pytest

from readgoblin.document.markdown_reader import MarkdownReader


def test_markdown_not_spoken_literally():
    p = pathlib.Path("tests/fixtures/sample.md")
    if not p.exists():
        pytest.skip("no fixture")
    ex = MarkdownReader().read(p)
    assert "**" not in ex.cleaned_text
    assert "# " not in ex.cleaned_text
    assert "bold" in ex.cleaned_text.lower()
    assert "Heading Level 2" in ex.cleaned_text or "heading" in ex.cleaned_text.lower()


def test_markdown_code_preserved(tmp_path):
    p = tmp_path / "code.md"
    p.write_text("# Title\n\n```python\nprint('hi')\n```\n\nEnd", encoding="utf-8")
    ex = MarkdownReader().read(p)
    assert "Title" in ex.cleaned_text
    assert "print('hi')" in ex.cleaned_text
    assert "End" in ex.cleaned_text


def test_markdown_code_with_blank_lines(tmp_path):
    p = tmp_path / "code_blank.md"
    p.write_text("# Doc\n\n```python\nx = 1\n\ny = 2\n```\n\nTail", encoding="utf-8")
    ex = MarkdownReader().read(p)
    assert "x = 1" in ex.cleaned_text
    assert "y = 2" in ex.cleaned_text
    assert "Tail" in ex.cleaned_text



def test_markdown_bullet_and_numbered_lists(tmp_path):
    p = tmp_path / "lists.md"
    text = """# Lists
- First bullet
- Second bullet
- Third bullet

1. Step one
2. Step two
3. Step three
"""
    p.write_text(text, encoding="utf-8")
    ex = MarkdownReader().read(p)
    assert "First bullet" in ex.cleaned_text
    assert "Second bullet" in ex.cleaned_text
    assert "Step one" in ex.cleaned_text
    assert "Step two" in ex.cleaned_text
    assert "Step three" in ex.cleaned_text
    # Verify that bullet dashes are stripped
    assert not any(p.startswith("- ") for p in ex.paragraphs)


def test_markdown_numbered_wrapped_sentence_not_split(tmp_path):
    """Wrapped sentence ending in a number and period should not be treated as a list item when not in a list."""
    p = tmp_path / "wrapped.md"
    text = """A major quantum breakthrough happened in
2019. It revolutionized the entire field."""
    p.write_text(text, encoding="utf-8")
    ex = MarkdownReader().read(p)
    assert len(ex.paragraphs) == 1
    assert "2019. It revolutionized" in ex.paragraphs[0]


def test_markdown_thematic_break_not_bullet(tmp_path):
    """Thematic break '* * *' must not be parsed as a bullet with content '* *'."""
    p = tmp_path / "thematic.md"
    text = """First paragraph.

* * *

Second paragraph."""
    p.write_text(text, encoding="utf-8")
    ex = MarkdownReader().read(p)
    assert len(ex.paragraphs) == 2
    assert "First paragraph." in ex.paragraphs[0]
    assert "Second paragraph." in ex.paragraphs[1]


def test_markdown_blockquote_and_table(tmp_path):
    p = tmp_path / "quote_table.md"
    text = """# Notes

> Science is what we understand well enough to explain to a computer.

| Metric | Score |
|---|---|
| Accuracy | 99% |
| Speed | 10ms |
"""
    p.write_text(text, encoding="utf-8")
    ex = MarkdownReader().read(p)
    assert "Science is what we understand" in ex.cleaned_text
    assert not any(p.startswith(">") for p in ex.paragraphs)
    assert "Accuracy, 99%" in ex.cleaned_text or "Accuracy" in ex.cleaned_text


def test_markdown_html_whitelist_preserves_math_and_autolinks(tmp_path):
    p = tmp_path / "math_html.md"
    text = """Testing inequality where x < y and y > z in math.
Also check autolink <https://readgoblin.org> and tags <br> and <p>paragraph</p>."""
    p.write_text(text, encoding="utf-8")
    ex = MarkdownReader().read(p)
    # Math inequalities preserved
    assert "x < y and y > z" in ex.cleaned_text
    # Autolink preserved
    assert "https://readgoblin.org" in ex.cleaned_text
    # HTML tags stripped
    assert "<br>" not in ex.cleaned_text
    assert "<p>" not in ex.cleaned_text
