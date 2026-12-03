"""Low-level OOXML helpers shared by every stage.

We deliberately do **not** use ``python-docx``'s convenience writers here:

* ``Paragraph.text = ...`` calls ``clear()``, which drops hyperlinks, drawings
  and field codes that live as siblings of the runs.
* ``Paragraph.runs`` only walks direct ``w:r`` children, so it silently skips
  runs inside ``w:hyperlink``, ``w:ins`` and ``w:del``.
* There is no API at all for ``w:ins`` / ``w:del`` (track changes) in 1.2.0.

Everything below therefore works on the lxml tree directly and only replaces
what it explicitly decides to replace.
"""

from __future__ import annotations

from lxml import etree

# ---------------------------------------------------------------------------
# Namespaces
# ---------------------------------------------------------------------------

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
PIC = "http://schemas.openxmlformats.org/drawingml/2006/picture"
XML = "http://www.w3.org/XML/1998/namespace"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"

NSMAP = {
    "w": W,
    "r": R,
    "m": M,
    "wp": WP,
    "a": A,
    "pic": PIC,
    "mc": MC,
}


def qn(tag: str) -> str:
    """``qn('w:p')`` -> ``'{http://...}p'``."""
    prefix, _, local = tag.partition(":")
    if not local:
        raise ValueError(f"expected a prefixed name, got {tag!r}")
    return f"{{{NSMAP[prefix]}}}{local}"


# Frequently used expanded names (avoid qn() in hot loops).
W_P = qn("w:p")
W_R = qn("w:r")
W_T = qn("w:t")
W_RPR = qn("w:rPr")
W_PPR = qn("w:pPr")
W_BR = qn("w:br")
W_TAB = qn("w:tab")
W_CR = qn("w:cr")
W_DRAWING = qn("w:drawing")
W_PICT = qn("w:pict")
W_OBJECT = qn("w:object")
W_FLDCHAR = qn("w:fldChar")
W_INSTRTEXT = qn("w:instrText")
W_FLDSIMPLE = qn("w:fldSimple")
W_HYPERLINK = qn("w:hyperlink")
W_SDT = qn("w:sdt")
W_SDTCONTENT = qn("w:sdtContent")
W_BOOKMARK_START = qn("w:bookmarkStart")
W_BOOKMARK_END = qn("w:bookmarkEnd")
W_PROOFERR = qn("w:proofErr")
W_INS = qn("w:ins")
W_DEL = qn("w:del")
W_DELTEXT = qn("w:delText")
W_INSTR_DEL = qn("w:delInstrText")
W_SYM = qn("w:sym")
W_NOBREAKHYPHEN = qn("w:noBreakHyphen")
W_SOFT_HYPHEN = qn("w:softHyphen")
W_LAST_RENDERED_PAGE_BREAK = qn("w:lastRenderedPageBreak")
M_OMATH = qn("m:oMath")
M_OMATHPARA = qn("m:oMathPara")

XML_SPACE = f"{{{XML}}}space"


def local_name(el: etree._Element) -> str:
    tag = el.tag
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1]


def get_or_add(parent: etree._Element, tag: str, index: int | None = None) -> etree._Element:
    """Return the first child with *tag*, creating it (in schema order) if absent.

    ``index`` inserts at that position when creating; ``None`` appends.
    """
    found = parent.find(qn(tag))
    if found is not None:
        return found
    child = etree.SubElement(parent, qn(tag))
    if index is not None:
        parent.remove(child)
        parent.insert(index, child)
    return child


def is_element(node: object) -> bool:
    return isinstance(node, etree._Element)


def paragraph_text_runs_are_dirty(paragraph: etree._Element) -> bool:
    """A paragraph is 'dirty' if it contains anything we must not rewrite."""
    for el in paragraph.iter():
        if el.tag in (W_DRAWING, W_PICT, W_OBJECT, W_FLDCHAR, W_INSTRTEXT, W_FLDSIMPLE, M_OMATH, M_OMATHPARA):
            return True
    return False


def clone(el: etree._Element) -> etree._Element:
    """Deep-copy an element (keeps namespace declarations local)."""
    return etree.fromstring(etree.tostring(el))


def depth_first_text(el: etree._Element) -> str:
    """Concatenate ``w:t`` / ``w:tab`` / ``w:br`` inside *el* (visible text only)."""
    out: list[str] = []
    for node in el.iter():
        if node.tag == W_T:
            out.append(node.text or "")
        elif node.tag == W_TAB:
            out.append("\t")
        elif node.tag in (W_BR, W_CR):
            out.append("\n")
    return "".join(out)
