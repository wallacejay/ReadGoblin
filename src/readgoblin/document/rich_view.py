"""
Offline helper to generate formatted HTML for rich document formats (.md, .html, .rtf, .docx, .odt).

Purpose:
    Renders human-readable styled HTML representation for the 'Vista Original' tab
    without executing external network calls or untrusted code.
"""

from __future__ import annotations

import html
import pathlib
import re
import xml.etree.ElementTree as ET
import zipfile

from readgoblin.document.base import DocumentFormat
from readgoblin.document.rtf_parser import parse_rtf_to_html, read_rtf_content
from readgoblin.document.limits import read_zip_member


def get_document_html(
    path: str | pathlib.Path, doc_format: DocumentFormat, extracted=None
) -> str | None:
    """
    Generate styled HTML markup representing the visual format of a document.

    Args:
        path: Path to the target document.
        doc_format: DocumentFormat enum of the target.
        extracted: Optional pre-extracted document structure to avoid re-reading.

    Returns:
        HTML string suitable for QTextEdit.setHtml(), or None if format has no rich representation.
    """
    p = pathlib.Path(path)
    if not p.exists():
        return None

    if doc_format == DocumentFormat.MD:
        return _render_markdown(p)
    if doc_format == DocumentFormat.HTML:
        return _render_html(p)
    if doc_format == DocumentFormat.ODT:
        return _render_odt(p)
    if doc_format == DocumentFormat.DOCX:
        return _render_docx(p)
    if doc_format == DocumentFormat.RTF:
        return _render_rtf(p)
    if doc_format == DocumentFormat.EPUB:
        return _render_epub(p)
    if doc_format == DocumentFormat.PDF:
        return _render_pdf(p, extracted=extracted)
    return None


def _render_pdf(path: pathlib.Path, extracted=None) -> str:
    """Extract styled headings and paragraphs from PDF for rich interactive karaoke view."""
    try:
        if extracted is not None:
            ext = extracted
        else:
            from readgoblin.document.pdf_reader import PdfReader

            r = PdfReader()
            ext = r.read(path)
        if not ext.paragraphs:
            return ""

        out: list[str] = []
        headings_set = {h.strip().lower() for h in ext.headings if h.strip()}

        for i, p in enumerate(ext.paragraphs):
            p_clean = p.strip()
            if not p_clean:
                continue
            is_heading = (i in ext.heading_chunks) or (p_clean.lower() in headings_set)
            if is_heading:
                if len(p_clean) < 60 and not p_clean.endswith("."):
                    out.append(f"<h2>{html.escape(p_clean)}</h2>")
                else:
                    out.append(f"<h3>{html.escape(p_clean)}</h3>")
            else:
                out.append(f"<p>{html.escape(p_clean)}</p>")

        return _wrap_html("\n".join(out))
    except Exception:
        return ""


def _render_markdown(path: pathlib.Path) -> str:
    """Convert Markdown file to styled HTML using the standard markdown library."""
    try:
        import markdown
    except ImportError:
        return f"<pre>{html.escape(path.read_text(encoding='utf-8', errors='replace'))}</pre>"

    raw = path.read_text(encoding="utf-8", errors="replace")
    body = markdown.markdown(raw, extensions=["tables", "fenced_code"])
    return _wrap_html(body)


def _render_html(path: pathlib.Path) -> str:
    """Read HTML file, stripping scripts and site headers for clean display in QTextEdit."""
    content = ""
    for enc in ("utf-8", "utf-8-sig", "latin-1", "cp1252"):
        try:
            content = path.read_text(encoding=enc)
            break
        except (UnicodeDecodeError, OSError):
            continue
    if not content:
        content = path.read_bytes().decode("utf-8", errors="replace")

    # Strip script, noscript, and site boilerplate tags
    safe = re.sub(r"<script.*?>.*?</script>", "", content, flags=re.DOTALL | re.IGNORECASE)
    safe = re.sub(r"<noscript.*?>.*?</noscript>", "", safe, flags=re.DOTALL | re.IGNORECASE)
    safe = re.sub(r"<nav.*?>.*?</nav>", "", safe, flags=re.DOTALL | re.IGNORECASE)
    safe = re.sub(r"<footer.*?>.*?</footer>", "", safe, flags=re.DOTALL | re.IGNORECASE)
    return safe


def _render_epub(path: pathlib.Path) -> str:
    """Extract chapter bodies from EPUB archive into a styled HTML representation."""
    try:
        from readgoblin.document.epub_reader import get_epub_file_sequence

        with zipfile.ZipFile(str(path), "r") as z:
            file_sequence = get_epub_file_sequence(z)
            if not file_sequence:
                return ""

            chapter_htmls: list[str] = []
            for fpath in file_sequence:
                raw = read_zip_member(z, fpath).decode("utf-8", errors="replace")
                body_match = re.search(r"<body.*?>(.*?)</body>", raw, re.DOTALL | re.IGNORECASE)
                c_body = body_match.group(1) if body_match else raw
                c_body = re.sub(r"<(script|style).*?>.*?</\1>", "", c_body, flags=re.DOTALL | re.IGNORECASE)
                chapter_htmls.append(c_body)

            return _wrap_html("\n<hr>\n".join(chapter_htmls))
    except Exception:
        return ""


def _render_odt(path: pathlib.Path) -> str:
    """Extract paragraphs, headings, and tables from ODT content.xml as formatted HTML."""
    try:
        with zipfile.ZipFile(str(path), "r") as z:
            if "content.xml" not in z.namelist():
                return ""
            xml_data = read_zip_member(z, "content.xml")
        root = ET.fromstring(xml_data)
    except Exception:
        return ""

    out: list[str] = []

    def get_tag_name(elem: ET.Element) -> str:
        return elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag

    def render_odt_table(tbl_elem: ET.Element) -> str:
        tbl_html = ["<table>"]
        rows = [e for e in tbl_elem if get_tag_name(e) == "table-row"]
        for row_idx, row in enumerate(rows):
            tbl_html.append("  <tr>")
            cells = [e for e in row if get_tag_name(e) in ("table-cell", "covered-table-cell")]
            for cell in cells:
                if get_tag_name(cell) == "covered-table-cell":
                    continue
                cell_texts = []
                for p in cell.iter():
                    if get_tag_name(p) == "p":
                        t = "".join(p.itertext()).strip()
                        if t:
                            cell_texts.append(html.escape(t))
                cell_content = "<br>".join(cell_texts) if cell_texts else html.escape("".join(cell.itertext()).strip())
                tag = "th" if row_idx == 0 else "td"
                tbl_html.append(f"    <{tag}>{cell_content}</{tag}>")
            tbl_html.append("  </tr>")
        tbl_html.append("</table>")
        return "\n".join(tbl_html)

    body_text = root.find(".//{urn:oasis:names:tc:opendocument:xmlns:office:1.0}body/{urn:oasis:names:tc:opendocument:xmlns:office:1.0}text")
    elements_to_process = list(body_text) if body_text is not None else list(root.iter())

    for elem in elements_to_process:
        tag = get_tag_name(elem)
        if tag == "h":
            lvl = elem.attrib.get("{urn:oasis:names:tc:opendocument:xmlns:text:1.0}outline-level", "2")
            lvl = min(max(int(lvl) if lvl.isdigit() else 2, 1), 6)
            text = "".join(elem.itertext()).strip()
            if text:
                out.append(f"<h{lvl}>{html.escape(text)}</h{lvl}>")
        elif tag == "p":
            text = "".join(elem.itertext()).strip()
            if text:
                out.append(f"<p>{html.escape(text)}</p>")
        elif tag == "table":
            tbl_markup = render_odt_table(elem)
            if tbl_markup:
                out.append(tbl_markup)

    return _wrap_html("\n".join(out))


def _render_docx(path: pathlib.Path) -> str:
    """Convert DOCX paragraphs, formatting runs, alignments, and tables to HTML."""
    try:
        import docx
        from docx.table import Table
        from docx.text.paragraph import Paragraph

        d = docx.Document(str(path))
    except Exception:
        return ""

    out: list[str] = []

    def render_paragraph(p: Paragraph) -> str:
        style_name = ""
        try:
            style_name = (p.style.name or "").lower()
        except Exception:
            pass

        # Text alignment
        style_attrs = []
        if getattr(p, "alignment", None) is not None:
            align_name = getattr(p.alignment, "name", str(p.alignment)).upper()
            if "CENTER" in align_name:
                style_attrs.append("text-align: center;")
            elif "RIGHT" in align_name:
                style_attrs.append("text-align: right;")
            elif "JUSTIFY" in align_name:
                style_attrs.append("text-align: justify;")

        style_str = f' style="{" ".join(style_attrs)}"' if style_attrs else ""

        # Build paragraph HTML with bold/italic/underline runs
        runs_html: list[str] = []
        for run in p.runs:
            t = html.escape(run.text or "")
            if not t:
                continue
            if run.bold:
                t = f"<b>{t}</b>"
            if run.italic:
                t = f"<i>{t}</i>"
            if run.underline:
                t = f"<u>{t}</u>"
            runs_html.append(t)

        p_inner = "".join(runs_html).strip()
        if not p_inner:
            return ""

        if "heading 1" in style_name:
            return f"<h1{style_str}>{p_inner}</h1>"
        elif "heading 2" in style_name:
            return f"<h2{style_str}>{p_inner}</h2>"
        elif "heading 3" in style_name:
            return f"<h3{style_str}>{p_inner}</h3>"
        elif "heading" in style_name:
            return f"<h4{style_str}>{p_inner}</h4>"
        elif "bullet" in style_name or "list" in style_name:
            list_bullet = "" if p_inner.startswith(("•", "-", "*", "–", "—")) else "• "
            extra_css = f'margin-left: 20px;{" " + " ".join(style_attrs) if style_attrs else ""}'
            return f'<p style="{extra_css}">{list_bullet}{p_inner}</p>'
        else:
            return f"<p{style_str}>{p_inner}</p>"

    def render_table(tbl: Table) -> str:
        tbl_html: list[str] = ["<table>"]
        for row_idx, row in enumerate(tbl.rows):
            tbl_html.append("  <tr>")
            seen_cells = set()
            for cell in row.cells:
                cell_id = id(getattr(cell, "_tc", cell))
                if cell_id in seen_cells:
                    continue
                seen_cells.add(cell_id)

                cell_paras = []
                for cp in cell.paragraphs:
                    c_rendered = render_paragraph(cp)
                    if c_rendered:
                        cell_paras.append(c_rendered)
                cell_inner = "".join(cell_paras) if cell_paras else html.escape(cell.text.strip())

                tag = "th" if row_idx == 0 else "td"
                tbl_html.append(f"    <{tag}>{cell_inner}</{tag}>")
            tbl_html.append("  </tr>")
        tbl_html.append("</table>")
        return "\n".join(tbl_html)

    body_elements = getattr(getattr(d, "element", None), "body", None)
    if body_elements is not None:
        for child in body_elements:
            tag = child.tag.lower()
            if tag.endswith("p"):
                p_html = render_paragraph(Paragraph(child, d))
                if p_html:
                    out.append(p_html)
            elif tag.endswith("tbl"):
                t_html = render_table(Table(child, d))
                if t_html:
                    out.append(t_html)
    else:
        for p in d.paragraphs:
            p_html = render_paragraph(p)
            if p_html:
                out.append(p_html)
        for tbl in d.tables:
            t_html = render_table(tbl)
            if t_html:
                out.append(t_html)

    return _wrap_html("\n".join(out))


def _render_rtf(path: pathlib.Path) -> str:
    """Parse key RTF formatting tags into clean semantic HTML."""
    content = read_rtf_content(path)
    body = parse_rtf_to_html(content)
    return _wrap_html(f"<p>{body}</p>")


def _wrap_html(body: str) -> str:
    """Wrap body HTML with typography baseline styling."""
    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        "<style>"
        "body { font-family: 'Segoe UI', sans-serif; line-height: 1.6; margin: 16px; }"
        "h1, h2, h3, h4 { color: #d4af37; margin-top: 1.2em; margin-bottom: 0.5em; }"
        "p { margin-bottom: 1em; }"
        "code { background-color: rgba(128,128,128,0.2); padding: 2px 4px; border-radius: 3px; font-family: Consolas, monospace; }"
        "pre { background-color: rgba(128,128,128,0.15); padding: 10px; border-radius: 4px; overflow-x: auto; }"
        "blockquote { border-left: 3px solid #7fae42; margin-left: 0; padding-left: 12px; color: #888; }"
        "table { border-collapse: collapse; width: 100%; margin: 1em 0; }"
        "th, td { border: 1px solid rgba(128,128,128,0.3); padding: 6px 10px; text-align: left; }"
        "th { background-color: rgba(128,128,128,0.1); }"
        "</style></head><body>"
        + body
        + "</body></html>"
    )
