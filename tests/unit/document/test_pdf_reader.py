import pathlib

import pytest

from readgoblin.app.errors import DocumentReadError, NoTextExtractedError


def _make_pdf_with_text(tmp_path, text: str) -> pathlib.Path:
    try:
        from pypdf import PdfWriter
        from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject, ArrayObject

        writer = PdfWriter()
        writer.add_blank_page(width=300, height=400)
        p = tmp_path / "sample.pdf"
        with open(p, "wb") as f:
            writer.write(f)
        return p
    except Exception:
        pytest.skip("pypdf not available for fixture generation")
        return tmp_path / "skip.pdf"


def test_pdf_empty_raises():
    from readgoblin.document.pdf_reader import PdfReader

    p = pathlib.Path("tests/fixtures/corrupted.pdf")
    if p.exists():
        with pytest.raises((NoTextExtractedError, DocumentReadError)):
            PdfReader().read(p)


def test_pdf_image_only_or_empty_via_mock(tmp_path, monkeypatch):
    from readgoblin.document.pdf_reader import PdfReader

    p = tmp_path / "empty.pdf"
    try:
        from pypdf import PdfWriter

        w = PdfWriter()
        w.add_blank_page(width=200, height=200)
        with open(p, "wb") as f:
            w.write(f)
    except ImportError:
        pytest.skip("pypdf not installed")
    with pytest.raises(NoTextExtractedError):
        PdfReader().read(p)


def test_pdf_reader_can_read():
    from readgoblin.document.pdf_reader import PdfReader

    assert PdfReader().can_read(pathlib.Path("a.pdf")) is True
    assert PdfReader().can_read(pathlib.Path("a.txt")) is False


def test_pdf_reader_sanitizes_null_bytes_and_preserves_identifiers():
    """Verify that null bytes emitted by identity fonts are normalized to hyphens and not lost."""
    from readgoblin.text.normalize import dehyphenate_text, unwrap_pdf_text

    raw = "Invoice N3WA3LL0\x000003 and Receipt 2784\x005202\x006930."
    clean = dehyphenate_text(raw)
    assert "\x00" not in clean
    assert "N3WA3LL0-0003" in clean
    assert "2784-5202-6930" in clean


def test_detect_headings_excludes_prices_dates_addresses_and_identifiers():
    """Verify that invoice data (prices, dates, addresses, invoice numbers) are not misclassified as headings."""
    from readgoblin.text.normalize import detect_headings

    paras = [
        "Receipt",
        "Invoice number N3WA3LL0-0003",
        "San Francisco, California 94158",
        "Calle Profesor Pedro Lopez Marquez",
        "Aug 7-Sep 7, 2026",
        "1 MXN$399.00 MXN$399.00",
        "Payment history",
        "Visa - 6972 August 7, 2026 MXN$399.00 2784-5202-6930",
    ]
    headings = [h for _, h in detect_headings(paras)]
    assert "Payment history" in headings
    assert "San Francisco, California 94158" not in headings
    assert "Calle Profesor Pedro Lopez Marquez" not in headings
    assert "Aug 7-Sep 7, 2026" not in headings
    assert "1 MXN$399.00 MXN$399.00" not in headings
    assert "Invoice number N3WA3LL0-0003" not in headings
