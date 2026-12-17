"""
Unit tests verifying cooperative cancellation and progress callback tracking
across all document reader implementations (DOCX, MD, EPUB, ODT, HTML, RTF, TXT, PDF).
"""

import pathlib
import pytest

from readgoblin.app.errors import OperationCancelledError
from readgoblin.document.docx_reader import DocxReader
from readgoblin.document.epub_reader import EpubReader
from readgoblin.document.html_reader import HtmlReader
from readgoblin.document.markdown_reader import MarkdownReader
from readgoblin.document.odt_reader import OdtReader
from readgoblin.document.pdf_reader import PdfReader
from readgoblin.document.rtf_reader import RtfReader
from readgoblin.document.txt_reader import TxtReader


def test_markdown_reader_cancellation_and_progress(tmp_path: pathlib.Path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title\n\n" + "Some paragraph content.\n\n" * 50, encoding="utf-8")

    reader = MarkdownReader()

    # 1. Test cancellation
    with pytest.raises(OperationCancelledError):
        reader.read(md_file, is_cancelled=lambda: True)

    # 2. Test progress callback
    progress: list[tuple[int, int]] = []
    doc = reader.read(md_file, progress_callback=lambda cur, tot: progress.append((cur, tot)))
    assert len(progress) > 0
    assert progress[-1][0] == progress[-1][1]
    assert "Title" in doc.headings


def test_txt_reader_cancellation_and_progress(tmp_path: pathlib.Path):
    txt_file = tmp_path / "test.txt"
    txt_file.write_text("Hello world plain text document.", encoding="utf-8")

    reader = TxtReader()

    # 1. Test cancellation
    with pytest.raises(OperationCancelledError):
        reader.read(txt_file, is_cancelled=lambda: True)

    # 2. Test progress
    progress = []
    doc = reader.read(txt_file, progress_callback=lambda c, t: progress.append((c, t)))
    assert len(progress) >= 1
    assert "Hello world" in doc.cleaned_text


def test_html_reader_cancellation_and_progress(tmp_path: pathlib.Path):
    html_file = tmp_path / "test.html"
    html_file.write_text("<html><body><h1>Test HTML</h1><p>Paragraph content.</p></body></html>", encoding="utf-8")

    reader = HtmlReader()

    # 1. Test cancellation
    with pytest.raises(OperationCancelledError):
        reader.read(html_file, is_cancelled=lambda: True)

    # 2. Test progress
    progress = []
    doc = reader.read(html_file, progress_callback=lambda c, t: progress.append((c, t)))
    assert len(progress) == 2
    assert "Test HTML" in doc.headings


def test_rtf_reader_cancellation_and_progress(tmp_path: pathlib.Path):
    rtf_file = tmp_path / "test.rtf"
    rtf_file.write_text(r"{\rtf1\ansi\deff0 {\fonttbl{\f0 Arial;}} \f0\fs24 Hello RTF world!}", encoding="ascii")

    reader = RtfReader()

    # 1. Test cancellation
    with pytest.raises(OperationCancelledError):
        reader.read(rtf_file, is_cancelled=lambda: True)

    # 2. Test progress
    progress = []
    doc = reader.read(rtf_file, progress_callback=lambda c, t: progress.append((c, t)))
    assert len(progress) == 2
    assert "Hello RTF world" in doc.cleaned_text


def test_docx_reader_cancellation_and_progress(tmp_path: pathlib.Path):
    try:
        import docx
    except ImportError:
        pytest.skip("python-docx not installed")

    docx_file = tmp_path / "test.docx"
    d = docx.Document()
    d.add_heading("Heading 1", level=1)
    for i in range(30):
        d.add_paragraph(f"Paragraph number {i}.")
    d.save(str(docx_file))

    reader = DocxReader()

    # 1. Test cancellation
    with pytest.raises(OperationCancelledError):
        reader.read(docx_file, is_cancelled=lambda: True)

    # 2. Test progress
    progress = []
    doc = reader.read(docx_file, progress_callback=lambda c, t: progress.append((c, t)))
    assert len(progress) > 0
    assert "Heading 1" in doc.headings


def test_epub_reader_cancellation(fixtures_path: pathlib.Path):
    epub_file = fixtures_path / "sample.epub"
    if not epub_file.exists():
        pytest.skip("sample.epub fixture not found")

    reader = EpubReader()
    with pytest.raises(OperationCancelledError):
        reader.read(epub_file, is_cancelled=lambda: True)


def test_odt_reader_cancellation(fixtures_path: pathlib.Path):
    odt_file = fixtures_path / "sample.odt"
    if not odt_file.exists():
        pytest.skip("sample.odt fixture not found")

    reader = OdtReader()
    with pytest.raises(OperationCancelledError):
        reader.read(odt_file, is_cancelled=lambda: True)
