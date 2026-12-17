import pathlib

import pytest

from readgoblin.app.errors import UnsupportedFormatError
from readgoblin.document.base import Document
from readgoblin.document.registry import get_reader


def test_docx_paragraph_order_if_available(tmp_path):
    try:
        import docx  # type: ignore
    except ImportError:
        pytest.skip("python-docx not installed")
    p = tmp_path / "sample.docx"
    d = docx.Document()
    d.add_paragraph("First paragraph.")
    d.add_paragraph("Second paragraph.")
    d.save(str(p))
    from readgoblin.document.docx_reader import DocxReader

    ex = DocxReader().read(p)
    assert "First paragraph." in ex.cleaned_text
    assert "Second paragraph." in ex.cleaned_text
    assert ex.paragraphs[0] == "First paragraph."


def test_legacy_doc_raises():
    with pytest.raises(UnsupportedFormatError) as exc:
        Document.from_path(pathlib.Path("fake.doc"))
    assert "convert to .docx" in str(exc.value).lower()

    with pytest.raises(UnsupportedFormatError):
        get_reader(pathlib.Path("fake.doc"))


def test_docx_interleaved_tables_and_alignment(tmp_path):
    try:
        import docx  # type: ignore
        from docx.enum.text import WD_ALIGN_PARAGRAPH  # type: ignore
    except ImportError:
        pytest.skip("python-docx not installed")

    p = tmp_path / "table_doc.docx"
    d = docx.Document()

    # Title centered
    p_title = d.add_paragraph("OFICIO COIC/CSGC/1334/26")
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # Intro
    d.add_paragraph("Estimados todos:")

    # Table
    tbl = d.add_table(2, 2)
    tbl.rows[0].cells[0].text = "Convocatoria"
    tbl.rows[0].cells[1].text = "Fecha límite"
    tbl.rows[1].cells[0].text = "Estancias Posdoctorales 2026"
    tbl.rows[1].cells[1].text = "17 de agosto de 2026"

    # Outro right aligned
    p_end = d.add_paragraph("Ciudad Universitaria, 28 de julio")
    p_end.alignment = WD_ALIGN_PARAGRAPH.RIGHT

    d.save(str(p))

    from readgoblin.document.docx_reader import DocxReader
    from readgoblin.document.rich_view import get_document_html
    from readgoblin.document.base import DocumentFormat

    # 1. Test DocxReader extraction order
    ex = DocxReader().read(p)
    assert "OFICIO COIC/CSGC/1334/26" in ex.paragraphs[0]
    assert "Estimados todos:" in ex.paragraphs[1]
    # Table row must be present as a chunk
    assert any("Convocatoria" in para and "Fecha límite" in para for para in ex.paragraphs)
    assert any("Estancias Posdoctorales 2026" in para for para in ex.paragraphs)
    assert "Ciudad Universitaria, 28 de julio" in ex.paragraphs[-1]

    # 2. Test get_document_html rich view
    html_out = get_document_html(p, DocumentFormat.DOCX)
    assert html_out is not None
    assert "<table>" in html_out
    assert "<th>" in html_out
    assert "<td>" in html_out
    assert "Convocatoria" in html_out
    assert "Estancias Posdoctorales 2026" in html_out
    assert "text-align: center" in html_out
    assert "text-align: right" in html_out


def test_docx_nested_table_text_is_kept(tmp_path):
    import docx

    from readgoblin.document.docx_reader import DocxReader

    document = docx.Document()
    outer = document.add_table(rows=1, cols=1)
    cell = outer.cell(0, 0)
    cell.text = "Outer cell text here"
    inner = cell.add_table(rows=1, cols=2)
    inner.cell(0, 0).text = "Inner one text"
    inner.cell(0, 1).text = "Inner two text"
    document.add_paragraph("A closing paragraph long enough to be kept as text by the reader.")
    path = tmp_path / "nested.docx"
    document.save(path)
    text = DocxReader().read(path).cleaned_text
    assert "Outer cell text here" in text
    assert "Inner one text | Inner two text" in text


def test_docx_merged_cells_are_not_repeated(tmp_path):
    import docx

    from readgoblin.document.docx_reader import DocxReader

    document = docx.Document()
    table = document.add_table(rows=1, cols=3)
    table.cell(0, 0).merge(table.cell(0, 2)).text = "Merged header across three columns"
    path = tmp_path / "merged.docx"
    document.save(path)
    assert DocxReader().read(path).cleaned_text.count("Merged header across three columns") == 1
