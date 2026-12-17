import pathlib

import pytest

from readgoblin.app.errors import NoTextExtractedError, UnsupportedFormatError
from readgoblin.document.base import Document
from readgoblin.document.registry import get_reader


def test_unsupported_format_message():
    with pytest.raises(UnsupportedFormatError) as exc:
        get_reader(pathlib.Path("file.pptx"))
    assert "unsupported" in str(exc.value).lower()


def test_legacy_doc_guidance():
    with pytest.raises(UnsupportedFormatError) as exc:
        Document.from_path(pathlib.Path("legacy.doc"))
    assert "convert to .docx" in str(exc.value).lower()


def test_empty_txt_raises():
    from readgoblin.document.txt_reader import TxtReader

    p = pathlib.Path("tests/fixtures/empty.txt")
    if not p.exists():
        pytest.skip("no fixture")
    with pytest.raises(NoTextExtractedError) as exc:
        TxtReader().read(p)
    assert "empty" in str(exc.value).lower()


def test_corrupted_pdf_raises():
    from readgoblin.document.pdf_reader import PdfReader

    p = pathlib.Path("tests/fixtures/corrupted.pdf")
    if not p.exists():
        pytest.skip("no fixture")
    with pytest.raises(Exception) as exc:
        PdfReader().read(p)
    assert exc.value is not None


def test_app_state_error_on_invalid_load():
    from readgoblin.app.coordinator import Coordinator

    c = Coordinator()
    try:
        c.open_document("tests/fixtures/empty.txt")
    except Exception:
        pass
    assert c.state.state.value == "error"
    assert c.state.message is not None
