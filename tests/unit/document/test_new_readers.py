"""
Unit tests for the new document readers: EPUB, ODT, HTML, and RTF.

Tests structural paragraph parsing, heading alignment, entity decoding,
and registry integration without network access.
"""

import io
import pathlib
import zipfile
import pytest

from readgoblin.app.errors import DocumentReadError, NoTextExtractedError, UnsupportedFormatError
from readgoblin.document.base import DocumentFormat
from readgoblin.document.epub_reader import EpubReader
from readgoblin.document.html_reader import HtmlReader
from readgoblin.document.odt_reader import OdtReader
from readgoblin.document.registry import get_reader
from readgoblin.document.rtf_reader import RtfReader


# ============================================================================
# HTML Reader Tests
# ============================================================================

def test_html_reader_basic_and_headings(tmp_path: pathlib.Path):
    html_content = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Ignored Title</title>
        <style>body { color: red; }</style>
        <script>console.log("malicious code");</script>
    </head>
    <body>
        <nav><a href="#link">Navigation menu</a></nav>
        <h1>Capítulo Primero: El Descubrimiento</h1>
        <p>En un lugar de la Mancha, de cuyo nombre no quiero acordarme, no ha mucho tiempo que vivía un hidalgo.</p>
        <div>
            <h2>Sección de Aventuras</h2>
            <p>Una olla de algo más vaca que carnero, salpicón las más noches, duelos y quebrantos los sábados.</p>
        </div>
        <footer>Pie de página irrelevante</footer>
    </body>
    </html>
    """
    file_path = tmp_path / "article.html"
    file_path.write_text(html_content, encoding="utf-8")

    reader = HtmlReader()
    assert reader.can_read(file_path)

    extracted = reader.read(file_path)
    assert extracted.document.format == DocumentFormat.HTML
    assert "Capítulo Primero: El Descubrimiento" in extracted.headings
    assert "Sección de Aventuras" in extracted.headings
    # Scripts and styles must be stripped
    assert "malicious code" not in extracted.cleaned_text
    assert "color: red" not in extracted.cleaned_text
    assert "Navigation menu" not in extracted.cleaned_text
    assert "Pie de página" not in extracted.cleaned_text
    assert "Ignored Title" not in extracted.cleaned_text
    # Content must be present
    assert "En un lugar de la Mancha" in extracted.cleaned_text
    assert len(extracted.paragraphs) >= 2


def test_html_reader_entities_and_empty(tmp_path: pathlib.Path):
    html_content = "<p>Tom &amp; Jerry went to the café &copy; 2026</p>"
    file_path = tmp_path / "entities.htm"
    file_path.write_text(html_content, encoding="utf-8")

    reader = HtmlReader()
    assert reader.can_read(file_path)
    extracted = reader.read(file_path)
    assert "Tom & Jerry went to the café © 2026" in extracted.cleaned_text

    # Empty html
    empty_file = tmp_path / "empty.html"
    empty_file.write_text("<html><body><script>alert(1)</script></body></html>", encoding="utf-8")
    with pytest.raises(NoTextExtractedError):
        reader.read(empty_file)


# ============================================================================
# ODT Reader Tests
# ============================================================================

def test_odt_reader_content_and_headings(tmp_path: pathlib.Path):
    content_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
                             xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">
        <office:body>
            <office:text>
                <text:h text:outline-level="1">Introducción a la Inteligencia Artificial</text:h>
                <text:p>La inteligencia artificial ha evolucionado exponencialmente en los últimos años.</text:p>
                <text:h text:outline-level="2">Modelos Neuronales</text:h>
                <text:p>Los modelos de lenguaje <text:s text:c="3"/>procesan secuencias de tokens.</text:p>
            </office:text>
        </office:body>
    </office:document-content>
    """
    odt_path = tmp_path / "test_doc.odt"
    with zipfile.ZipFile(odt_path, "w") as z:
        z.writestr("content.xml", content_xml)

    reader = OdtReader()
    assert reader.can_read(odt_path)

    extracted = reader.read(odt_path)
    assert extracted.document.format == DocumentFormat.ODT
    assert "Introducción a la Inteligencia Artificial" in extracted.headings
    assert "Modelos Neuronales" in extracted.headings
    assert "procesan secuencias de tokens" in extracted.cleaned_text
    # Check space preservation (text:s text:c="3")
    assert "lenguaje" in extracted.original_text and "procesan" in extracted.original_text
    assert "procesan secuencias de tokens." in extracted.paragraphs[3]


def test_odt_reader_corrupt_or_empty(tmp_path: pathlib.Path):
    corrupt_file = tmp_path / "bad.odt"
    corrupt_file.write_bytes(b"NOT A ZIP FILE")
    reader = OdtReader()
    with pytest.raises(DocumentReadError):
        reader.read(corrupt_file)

    missing_content = tmp_path / "nocontent.odt"
    with zipfile.ZipFile(missing_content, "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.text")
    with pytest.raises(DocumentReadError, match="missing content.xml"):
        reader.read(missing_content)


# ============================================================================
# EPUB Reader Tests
# ============================================================================

def test_epub_reader_spine_reading_order(tmp_path: pathlib.Path):
    container_xml = """<?xml version="1.0"?>
    <container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
        <rootfiles>
            <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
        </rootfiles>
    </container>
    """
    content_opf = """<?xml version="1.0" encoding="UTF-8"?>
    <package xmlns="http://www.idpf.org/2007/opf" version="2.0">
        <manifest>
            <item id="chap2" href="text/chapter2.xhtml" media-type="application/xhtml+xml"/>
            <item id="chap1" href="text/chapter1.xhtml" media-type="application/xhtml+xml"/>
        </manifest>
        <spine>
            <itemref idref="chap1"/>
            <itemref idref="chap2"/>
        </spine>
    </package>
    """
    chap1_html = """<?xml version="1.0" encoding="utf-8"?>
    <!DOCTYPE html>
    <html xmlns="http://www.w3.org/1999/xhtml">
    <body>
        <h1>Capítulo 1: El Inicio del Viaje</h1>
        <p>El sol se alzaba sobre las colinas cuando el duende goblin preparó su equipaje.</p>
    </body>
    </html>
    """
    chap2_html = """<?xml version="1.0" encoding="utf-8"?>
    <html xmlns="http://www.w3.org/1999/xhtml">
    <body>
        <h2>Capítulo 2: La Caverna</h2>
        <p>En el interior de la caverna resonaba una melodía misteriosa.</p>
    </body>
    </html>
    """

    epub_path = tmp_path / "book.epub"
    with zipfile.ZipFile(epub_path, "w") as z:
        z.writestr("META-INF/container.xml", container_xml)
        z.writestr("OEBPS/content.opf", content_opf)
        z.writestr("OEBPS/text/chapter1.xhtml", chap1_html)
        z.writestr("OEBPS/text/chapter2.xhtml", chap2_html)

    reader = EpubReader()
    assert reader.can_read(epub_path)

    extracted = reader.read(epub_path)
    assert extracted.document.format == DocumentFormat.EPUB
    assert "Capítulo 1: El Inicio del Viaje" in extracted.headings
    assert "Capítulo 2: La Caverna" in extracted.headings

    # Verify spine reading order (Chapter 1 must precede Chapter 2 in text)
    idx1 = extracted.cleaned_text.find("El Inicio del Viaje")
    idx2 = extracted.cleaned_text.find("La Caverna")
    assert 0 <= idx1 < idx2


def test_epub_reader_corrupt(tmp_path: pathlib.Path):
    bad_file = tmp_path / "broken.epub"
    bad_file.write_bytes(b"Corrupt data")
    reader = EpubReader()
    with pytest.raises(DocumentReadError):
        reader.read(bad_file)


# ============================================================================
# RTF Reader Tests
# ============================================================================

def test_rtf_reader_extraction_and_unicode(tmp_path: pathlib.Path):
    # RTF document with bold formatting, font table discard, and unicode accent
    rtf_content = (
        r"{\rtf1\ansi\ansicpg1252\deff0"
        r"{\fonttbl{\f0\fnil\fcharset0 Arial;}}"
        r"{\colortbl ;\red0\green0\blue0;}"
        r"{\*\generator ReadGoblin Generator;}"
        r"\viewkind4\uc1\pard\lang1033\f0\fs24"
        r"\b CAPITULO 1: LA AVENTURA\b0\par "
        r"Este es un p\'e1rrafo en espa\u241?ol con acentos y texto enriquecido.\par "
        r"Segunda l\'ednea de texto normal.\par "
        r"}"
    )
    rtf_path = tmp_path / "document.rtf"
    rtf_path.write_text(rtf_content, encoding="ascii")

    reader = RtfReader()
    assert reader.can_read(rtf_path)

    extracted = reader.read(rtf_path)
    assert extracted.document.format == DocumentFormat.RTF
    assert "CAPITULO 1: LA AVENTURA" in extracted.headings
    assert "párrafo en español" in extracted.cleaned_text
    assert "Segunda línea de texto normal" in extracted.cleaned_text
    # Fonts and color tables must be omitted
    assert "fonttbl" not in extracted.cleaned_text
    assert "colortbl" not in extracted.cleaned_text


def test_rtf_reader_unicode_fallback_ansi_hex(tmp_path: pathlib.Path):
    """Verify that RTF readers skip ANSI hex/char fallbacks without character duplication."""
    rtf_content = (
        r"{\rtf1\ansi\ansicpg1252\deff0"
        r"\viewkind4\uc1\pard\lang1033"
        r"El a\u241\'f1o de la canci\u243\'f3n y el ni\u241no.\par"
        r"}"
    )
    rtf_path = tmp_path / "accents.rtf"
    rtf_path.write_text(rtf_content, encoding="ascii")

    reader = RtfReader()
    extracted = reader.read(rtf_path)
    assert "El año de la canción y el niño." in extracted.cleaned_text
    assert "añño" not in extracted.cleaned_text
    assert "cancióón" not in extracted.cleaned_text
    assert "niñno" not in extracted.cleaned_text


def test_rtf_reader_invalid_signature(tmp_path: pathlib.Path):
    not_rtf = tmp_path / "fake.rtf"
    not_rtf.write_text("Plain text without rtf header")
    reader = RtfReader()
    with pytest.raises(DocumentReadError, match="missing {\\\\rtf signature"):
        reader.read(not_rtf)


# ============================================================================
# Registry Resolution Tests
# ============================================================================

@pytest.mark.parametrize(
    "ext,expected_cls",
    [
        (".epub", EpubReader),
        (".odt", OdtReader),
        (".html", HtmlReader),
        (".htm", HtmlReader),
        (".rtf", RtfReader),
    ],
)
def test_registry_resolves_new_formats(ext, expected_cls):
    reader = get_reader(f"sample{ext}")
    assert isinstance(reader, expected_cls)


def test_registry_legacy_doc_rejection():
    with pytest.raises(UnsupportedFormatError, match="Legacy .doc is not supported"):
        get_reader("legacy.doc")


def test_html_reader_header_in_article_preserved_and_top_chrome_ignored(tmp_path):
    p = tmp_path / "article.html"
    html_content = """<!DOCTYPE html>
<html>
<head><title>Page Title</title></head>
<body>
<header><h1>Global Site Navigation Header</h1></header>
<nav><a href="#home">Home</a></nav>
<main>
    <article>
        <header><h2>Article One Title</h2></header>
        <p>This is the first article paragraph.</p>
    </article>
    <section>
        <header><h3>Section Subheading</h3></header>
        <p>This is section text.</p>
    </section>
</main>
<footer>Site footer copyright</footer>
</body>
</html>"""
    p.write_text(html_content, encoding="utf-8")
    ex = HtmlReader().read(p)

    # Site chrome header and footer ignored
    assert "Global Site Navigation Header" not in ex.cleaned_text
    assert "Site footer copyright" not in ex.cleaned_text

    # Article and section headers inside container elements are preserved!
    assert "Article One Title" in ex.cleaned_text
    assert "This is the first article paragraph." in ex.cleaned_text
    assert "Section Subheading" in ex.cleaned_text
    assert "This is section text." in ex.cleaned_text


def test_html_reader_epub_mode_preserves_all_headers(tmp_path):
    p = tmp_path / "chapter.html"
    html_content = """<html><body>
<header><h1>Chapter 1: The Beginning</h1></header>
<p>Chapter body text goes here.</p>
</body></html>"""
    p.write_text(html_content, encoding="utf-8")
    ex = HtmlReader().read(p, ignore_site_chrome=False)
    assert "Chapter 1: The Beginning" in ex.cleaned_text
    assert "Chapter body text goes here." in ex.cleaned_text


def test_html_reader_malformed_unclosed_tags_do_not_suppress_subsequent_text(tmp_path):
    from readgoblin.document.html_reader import _HTMLContentExtractor

    extractor = _HTMLContentExtractor(ignore_site_chrome=True)
    html_content = """
    <article>
        <header>Unclosed header without proper closure
        <p>Inside article paragraph.</p>
    </article>
    <p>Following paragraph after article must be read.</p>
    """
    extractor.feed(html_content)
    text = extractor.get_text()
    assert "Following paragraph after article must be read." in text


def test_html_reader_epub_mode_ignores_nav_and_footer_while_preserving_header(tmp_path):
    """In EPUB mode, header is preserved, but nav (TOC) and footer are still strictly ignored."""
    p = tmp_path / "epub_chapter.html"
    html_content = """<html><body>
<header><h1>Chapter 1: The Beginning</h1></header>
<nav epub:type="toc">
    <h2>Table of Contents</h2>
    <ul><li><a href="#c1">Chapter 1</a></li></ul>
</nav>
<p>Chapter body text goes here.</p>
<footer>Copyright Notice 2026</footer>
</body></html>"""
    p.write_text(html_content, encoding="utf-8")
    ex = HtmlReader().read(p, ignore_site_chrome=False)

    # Chapter header preserved
    assert "Chapter 1: The Beginning" in ex.cleaned_text
    assert "Chapter body text goes here." in ex.cleaned_text

    # Nav / Table of contents and footer MUST be ignored
    assert "Table of Contents" not in ex.cleaned_text
    assert "Copyright Notice 2026" not in ex.cleaned_text

def test_html_reader_unclosed_ignorable_in_container_purged_on_container_close(tmp_path):
    """An unclosed ignorable tag (<nav>, <footer>) inside a container must be purged when the container closes."""
    p = tmp_path / "unclosed_nav.html"
    html_content = "<article><nav>sin cerrar<p>texto</p></article><p>después</p>"
    p.write_text(html_content, encoding="utf-8")
    ex = HtmlReader().read(p)
    assert "después" in ex.cleaned_text
    assert "texto" not in ex.cleaned_text
    assert "sin cerrar" not in ex.cleaned_text



def test_odt_nested_paragraph_is_read_once(tmp_path):
    """A paragraph inside a frame/text box is read as its own paragraph, not repeated in the outer one."""
    import zipfile

    from readgoblin.document.odt_reader import OdtReader

    ns = (
        'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
        'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0"'
    )
    body = (
        "<text:p>Before the frame there is plain text. <draw:frame><draw:text-box>"
        "<text:p>The caption inside the frame has several words.</text:p></draw:text-box></draw:frame>"
        " After the frame the sentence ends here.</text:p>"
    )
    xml = f"<office:document-content {ns}><office:body><office:text>{body}</office:text></office:body></office:document-content>"
    path = tmp_path / "nested.odt"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("content.xml", xml)
    doc = OdtReader().read(path)
    assert doc.cleaned_text.count("The caption inside the frame") == 1
    assert "Before the frame there is plain text." in doc.cleaned_text
    assert "After the frame the sentence ends here." in doc.cleaned_text


def test_epub_reports_skipped_chapters(tmp_path, monkeypatch):
    """A chapter that cannot be parsed is skipped with a visible warning instead of silently."""
    import zipfile

    from readgoblin.document import epub_reader
    from readgoblin.document.epub_reader import EpubReader

    path = tmp_path / "book.epub"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("c1.xhtml", "<html><body><p>" + "A readable chapter with plenty of words. " * 5 + "</p></body></html>")
        z.writestr("c2.xhtml", "<html><body><p>Second chapter text goes here and is long enough.</p></body></html>")
    monkeypatch.setattr(epub_reader, "get_epub_file_sequence", lambda z: ["c1.xhtml", "c2.xhtml", "missing.xhtml"])
    doc = EpubReader().read(path)
    assert any("1 EPUB chapter" in w for w in doc.warnings)


def test_zip_member_over_limit_is_refused(tmp_path):
    import zipfile

    import pytest

    from readgoblin.app.errors import DocumentReadError
    from readgoblin.document.limits import read_zip_member

    path = tmp_path / "bomb.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("big.xml", b"a" * 200_000)
    with zipfile.ZipFile(path) as z:
        assert len(read_zip_member(z, "big.xml")) == 200_000
        with pytest.raises(DocumentReadError, match="too large"):
            read_zip_member(z, "big.xml", max_bytes=1000)


def test_oversized_file_is_refused_by_registry(tmp_path, monkeypatch):
    import pytest

    from readgoblin.app.errors import DocumentReadError
    from readgoblin.document import limits
    from readgoblin.document.registry import get_reader

    f = tmp_path / "a.txt"
    f.write_text("hello world")
    monkeypatch.setattr(limits, "MAX_DOCUMENT_BYTES", 5)
    with pytest.raises(DocumentReadError, match="too large"):
        get_reader(f)


def test_docx_with_oversized_member_is_refused(tmp_path):
    import zipfile

    import pytest

    from readgoblin.app.errors import DocumentReadError
    from readgoblin.document import limits
    from readgoblin.document.docx_reader import DocxReader

    path = tmp_path / "bomb.docx"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", b"a" * 50_000)
    with pytest.raises(DocumentReadError, match="too large"):
        limits.ensure_archive_safe(path, max_member_bytes=1000)
    with pytest.raises(DocumentReadError):
        DocxReader().read(path)  # also not a valid docx: must fail cleanly, not hang


def test_odt_huge_space_run_is_clamped(tmp_path):
    """A crafted <text:s text:c="99999999"/> must not expand to hundreds of megabytes."""
    import zipfile

    from readgoblin.document.odt_reader import OdtReader

    ns = (
        'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
    )
    body = '<text:p>Start of the paragraph<text:s text:c="99999999"/>end of the paragraph with more words.</text:p>'
    xml = f"<office:document-content {ns}><office:body><office:text>{body}</office:text></office:body></office:document-content>"
    path = tmp_path / "spaces.odt"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("content.xml", xml)
    doc = OdtReader().read(path)
    assert len(doc.original_text) < 5000
    assert "Start of the paragraph" in doc.cleaned_text and "end of the paragraph" in doc.cleaned_text
