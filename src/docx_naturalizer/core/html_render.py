"""A deliberately small docx -> HTML renderer.

Two uses:
1. the T3 PDF fallback (``HTML -> Edge --headless --print-to-pdf``);
2. the preview pane in the GUI.

It is *not* a faithful layout engine: no headers/footers, no text boxes, no
multi-column, no tab stops.  That is the documented trade-off of the fallback;
T1/T2 exist for faithful output.
"""

from __future__ import annotations

import base64
import html
from dataclasses import dataclass

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

_HEADING_STYLE = {"Heading 1": 1, "Heading 2": 2, "Heading 3": 3, "Heading 4": 4, "Heading 5": 5, "Heading 6": 6}

# python-docx's namespace map does not include the math prefix.
_M_T = "{http://schemas.openxmlformats.org/officeDocument/2006/math}t"


@dataclass
class RenderStats:
    paragraphs: int = 0
    tables: int = 0
    images: int = 0
    skipped_images: int = 0


def _iter_blocks(doc):
    body = doc.element.body
    for child in body.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, doc)
        elif child.tag == qn("w:tbl"):
            yield Table(child, doc)


def _run_html(run) -> str:
    text = html.escape(run.text or "")
    if not text:
        return ""
    if run.bold:
        text = f"<strong>{text}</strong>"
    if run.italic:
        text = f"<em>{text}</em>"
    if run.underline:
        text = f"<u>{text}</u>"
    return text


def _text_of(el) -> str:
    """Concatenate ``w:t``/``m:t`` below *el*, ignoring ``w:delText`` entirely.

    ``python-docx``'s ``Paragraph.text`` only walks direct ``w:r`` children, so
    it loses inserted (``w:ins``) text, hyperlink text and math.  For a preview
    that must look like "accepted all revisions", we walk the tree ourselves.
    """
    out: list[str] = []
    for node in el.iter():
        if node.tag in (qn("w:t"), _M_T):
            out.append(node.text or "")
        elif node.tag == qn("w:tab"):
            out.append(" ")
        elif node.tag in (qn("w:br"), qn("w:cr")):
            out.append("\n")
    return "".join(out)


def _paragraph_inner(paragraph: Paragraph, doc, stats: RenderStats) -> str:
    """Render runs / hyperlinks / insertions / math, skipping deletions."""
    parts: list[str] = []
    for child in paragraph._p.iterchildren():
        tag = child.tag
        if tag == qn("w:pPr"):
            continue
        if tag == qn("w:del"):
            continue
        if tag == qn("w:ins"):
            parts.append(html.escape(_text_of(child)).replace("\n", "<br>"))
            continue
        if tag == qn("w:r"):
            # A run may carry an image; text runs render with formatting.
            image = _image_html_from_run(child, doc, stats)
            if image:
                parts.append(image)
                continue
            text = html.escape(_text_of(child)).replace("\n", "<br>")
            if not text:
                continue
            rpr = child.find(qn("w:rPr"))
            if rpr is not None:
                if rpr.find(qn("w:b")) is not None:
                    text = f"<strong>{text}</strong>"
                if rpr.find(qn("w:i")) is not None:
                    text = f"<em>{text}</em>"
                if rpr.find(qn("w:u")) is not None:
                    text = f"<u>{text}</u>"
            parts.append(text)
            continue
        if tag == qn("w:hyperlink"):
            text = html.escape(_text_of(child))
            rid = child.get(qn("r:id"))
            url = ""
            if rid:
                try:
                    rel = doc.part.rels[rid]
                    url = getattr(rel, "target_ref", "") or ""
                except Exception:
                    url = ""
            parts.append(f'<a href="{html.escape(url)}">{text}</a>' if url else text)
            continue
        if tag in (qn("m:oMath"), qn("m:oMathPara")):
            math = html.escape(_text_of(child))
            if math:
                parts.append(f'<span class="math">{math}</span>')
            continue
        # sdt / fldSimple / bookmarks: fall back to visible text.
        text = html.escape(_text_of(child))
        if text:
            parts.append(text)
    return "".join(parts)


def _image_html_from_run(run, doc, stats: RenderStats) -> str:
    out: list[str] = []
    for blip in run.iter(qn("a:blip")):
        rid = blip.get(qn("r:embed"))
        if not rid:
            continue
        try:
            part = doc.part.related_parts[rid]
        except Exception:
            stats.skipped_images += 1
            continue
        content_type = getattr(part, "content_type", "") or ""
        if content_type not in {"image/png", "image/jpeg", "image/gif", "image/bmp", "image/webp"}:
            stats.skipped_images += 1
            continue
        data = base64.b64encode(part.blob).decode("ascii")
        out.append(f'<img src="data:{content_type};base64,{data}" alt="">')
        stats.images += 1
    return "".join(out)


def _paragraph_html(paragraph: Paragraph, doc, stats: RenderStats) -> str:
    stats.paragraphs += 1
    style = paragraph.style.name if paragraph.style is not None else ""
    style_id = (paragraph.style.style_id if paragraph.style is not None else "") or ""
    inner = _paragraph_inner(paragraph, doc, stats)

    if style in _HEADING_STYLE:
        level = _HEADING_STYLE[style]
        return f"<h{level}>{inner or '&nbsp;'}</h{level}>"
    if style.lower() in {"title", "subtitle"} or style_id in {"Title", "Subtitle"}:
        return f'<h1 class="doc-title">{inner or "&nbsp;"}</h1>'
    if not inner.strip():
        return ""
    align = ""
    if paragraph.alignment is not None and int(paragraph.alignment) == 1:
        align = ' class="center"'
    return f"<p{align}>{inner}</p>"


def _table_html(table: Table) -> str:
    rows: list[str] = []
    for row in table.rows:
        cells: list[str] = []
        for cell in row.cells:
            span = 1
            tc_pr = cell._tc.tcPr
            if tc_pr is not None:
                grid = tc_pr.find(qn("w:gridSpan"))
                if grid is not None:
                    try:
                        span = int(grid.get(qn("w:val")) or 1)
                    except ValueError:
                        span = 1
            attr = f' colspan="{span}"' if span > 1 else ""
            text = "<br>".join(html.escape(_text_of(p._p)) for p in cell.paragraphs if _text_of(p._p).strip())
            cells.append(f"<td{attr}>{text}</td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    return "<table>" + "".join(rows) + "</table>"


def render_html(path: str, title: str = "") -> tuple[str, RenderStats]:
    doc = Document(path)
    stats = RenderStats()
    parts: list[str] = []
    for block in _iter_blocks(doc):
        if isinstance(block, Paragraph):
            parts.append(_paragraph_html(block, doc, stats))
        elif isinstance(block, Table):
            stats.tables += 1
            parts.append(_table_html(block))
    body = "\n".join(p for p in parts if p)
    document = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>{html.escape(title or '预览')}</title>
<style>
  @page {{ size: A4; margin: 2.2cm 2.4cm; }}
  body {{ font-family: "SimSun", "Songti SC", "Microsoft YaHei", serif; font-size: 10.5pt;
          line-height: 1.75; color: #111; }}
  h1,h2,h3,h4,h5,h6 {{ font-family: "SimHei","Microsoft YaHei",sans-serif; line-height: 1.4;
          margin: 1.2em 0 0.6em; }}
  h1 {{ font-size: 16pt; }} h2 {{ font-size: 14pt; }} h3 {{ font-size: 12pt; }}
  p {{ margin: 0 0 0.55em; text-align: justify; }}
  p.center {{ text-align: center; }}
  img {{ max-width: 100%; }}
  table {{ border-collapse: collapse; width: 100%; margin: 0.8em 0; font-size: 9.5pt; }}
  td, th {{ border: 1px solid #666; padding: 4px 6px; vertical-align: top; }}
  .doc-title {{ text-align: center; font-size: 20pt; margin: 0 0 1em; }}
</style></head><body>
{body}
</body></html>
"""
    return document, stats
