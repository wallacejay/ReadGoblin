import pathlib

import pytest

from readgoblin.app.errors import NoTextExtractedError
from readgoblin.document.txt_reader import TxtReader


def test_txt_utf8_and_structure():
    p = pathlib.Path("tests/fixtures/sample.txt")
    if not p.exists():
        pytest.skip("no fixture")
    ex = TxtReader().read(p)
    assert ex.original_text != ""
    assert "café" in ex.cleaned_text or "cafe" in ex.cleaned_text.lower()
    assert len(ex.paragraphs) >= 2
    assert ex.original_text is not None


def test_txt_empty_raises():
    p = pathlib.Path("tests/fixtures/empty.txt")
    if not p.exists():
        pytest.skip("no fixture")
    with pytest.raises(NoTextExtractedError):
        TxtReader().read(p)


def test_txt_latin1_fallback(tmp_path):
    p = tmp_path / "latin1.txt"
    p.write_bytes("café naïve".encode("windows-1252"))
    ex = TxtReader().read(p)
    assert "café" in ex.cleaned_text
