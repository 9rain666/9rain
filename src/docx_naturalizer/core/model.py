"""Paragraph model: turns a ``w:p`` tree into *atoms* and *rewritable blocks*.

Why a model instead of walking ``paragraph.runs``:

* runs can be interrupted by ``w:hyperlink``, ``w:bookmarkStart``, ``w:fldSimple``,
  ``m:oMath`` … and a rewrite that ignores those anchors silently corrupts them;
* a paragraph's visible text is spread over many runs, so "replace the text"
  is only safe if we know *which* runs form one contiguous text island.

An :class:`Atom` is one indivisible thing in paragraph order.  A
:class:`TextBlock` is a maximal run of adjacent text atoms — the only span we
ever rewrite.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from lxml import etree

from .xmlutil import (
    M_OMATH,
    M_OMATHPARA,
    W_BOOKMARK_END,
    W_BOOKMARK_START,
    W_BR,
    W_CR,
    W_DEL,
    W_DRAWING,
    W_FLDCHAR,
    W_FLDSIMPLE,
    W_HYPERLINK,
    W_INS,
    W_INSTRTEXT,
    W_OBJECT,
    W_PICT,
    W_PPR,
    W_PROOFERR,
    W_R,
    W_SDT,
    W_SDTCONTENT,
    W_SYM,
    W_T,
    W_TAB,
    get_or_add,
    qn,
)


class AtomKind(str, Enum):
    TEXT = "text"
    IMAGE = "image"
    FIELD = "field"
    HYPERLINK = "hyperlink"
    MATH = "math"
    BREAK = "break"
    BOOKMARK = "bookmark"
    NOISE = "noise"  # proofErr etc. — harmless, ignored
    OTHER = "other"


@dataclass
class Atom:
    kind: AtomKind
    element: etree._Element
    text: str = ""

    @property
    def rewritable(self) -> bool:
        return self.kind is AtomKind.TEXT


@dataclass
class TextBlock:
    """A maximal contiguous run of text atoms inside one paragraph."""

    atoms: list[Atom] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "".join(a.text for a in self.atoms)

    @property
    def runs(self) -> list[etree._Element]:
        return [a.element for a in self.atoms]

    def __bool__(self) -> bool:
        return bool(self.atoms)


def _run_kind(run: etree._Element) -> AtomKind:
    if run.find(W_DRAWING) is not None or run.find(W_PICT) is not None or run.find(W_OBJECT) is not None:
        return AtomKind.IMAGE
    if run.find(W_FLDCHAR) is not None or run.find(W_INSTRTEXT) is not None:
        return AtomKind.FIELD
    if run.find(M_OMATH) is not None or run.find(M_OMATHPARA) is not None:
        return AtomKind.MATH
    return AtomKind.TEXT


def _run_text(run: etree._Element) -> str:
    out: list[str] = []
    for child in run:
        if child.tag == W_T:
            out.append(child.text or "")
        elif child.tag == W_TAB:
            out.append("\t")
        elif child.tag in (W_BR, W_CR):
            out.append("\n")
    return "".join(out)


def _hyperlink_text(el: etree._Element) -> str:
    out: list[str] = []
    for t in el.iter(W_T):
        out.append(t.text or "")
    return "".join(out)


@dataclass
class ParagraphView:
    """A paragraph plus the derived information every stage needs."""

    element: etree._Element
    index: int
    style_id: str | None = None
    kind: str = ""  # filled by classify.assign_kinds
    atoms: list[Atom] = field(default_factory=list)
    blocks: list[TextBlock] = field(default_factory=list)

    @property
    def text(self) -> str:
        parts: list[str] = []
        for atom in self.atoms:
            if atom.kind is AtomKind.TEXT:
                parts.append(atom.text)
        return "".join(parts)

    @property
    def has_math(self) -> bool:
        return any(a.kind is AtomKind.MATH for a in self.atoms)

    @property
    def has_image(self) -> bool:
        return any(a.kind is AtomKind.IMAGE for a in self.atoms)

    @property
    def has_field(self) -> bool:
        return any(a.kind is AtomKind.FIELD for a in self.atoms)

    @property
    def has_hyperlink(self) -> bool:
        return any(a.kind is AtomKind.HYPERLINK for a in self.atoms)

    @property
    def is_frozen(self) -> bool:
        """True when rewriting this paragraph could destroy a non-text object.

        Hyperlinks are deliberately *not* in this list: they are separate atoms,
        so the text islands around them can still be rewritten safely.
        """
        return self.has_math or self.has_image or self.has_field


def parse_paragraph(paragraph: etree._Element, index: int) -> ParagraphView:
    view = ParagraphView(element=paragraph, index=index)
    ppr = paragraph.find(W_PPR)
    if ppr is not None:
        style = ppr.find(qn("w:pStyle"))
        if style is not None:
            view.style_id = style.get(qn("w:val"))

    atoms: list[Atom] = []
    for child in paragraph:
        if child.tag == W_PPR:
            continue
        if child.tag == W_R:
            kind = _run_kind(child)
            atoms.append(Atom(kind, child, _run_text(child) if kind is AtomKind.TEXT else ""))
        elif child.tag == W_HYPERLINK:
            atoms.append(Atom(AtomKind.HYPERLINK, child, _hyperlink_text(child)))
        elif child.tag == W_FLDSIMPLE:
            atoms.append(Atom(AtomKind.FIELD, child, _hyperlink_text(child)))
        elif child.tag in (M_OMATH, M_OMATHPARA):
            atoms.append(Atom(AtomKind.MATH, child, ""))
        elif child.tag in (W_BOOKMARK_START, W_BOOKMARK_END):
            atoms.append(Atom(AtomKind.BOOKMARK, child, ""))
        elif child.tag == W_PROOFERR:
            atoms.append(Atom(AtomKind.NOISE, child, ""))
        elif child.tag == W_SDT:
            content = child.find(W_SDTCONTENT)
            atoms.append(Atom(AtomKind.FIELD, child, _hyperlink_text(content) if content is not None else ""))
        elif child.tag == W_INS or child.tag == W_DEL:
            # Existing revisions: treat as untouchable so we never nest revisions.
            atoms.append(Atom(AtomKind.FIELD, child, _hyperlink_text(child)))
        else:
            atoms.append(Atom(AtomKind.OTHER, child, ""))

    view.atoms = atoms

    # Build maximal contiguous text blocks.
    current: TextBlock | None = None
    for atom in atoms:
        if atom.kind is AtomKind.TEXT:
            if current is None:
                current = TextBlock()
                view.blocks.append(current)
            current.atoms.append(atom)
        else:
            current = None
    return view


def visible_text(paragraph: etree._Element) -> str:
    """All visible text in a paragraph, including hyperlink runs (read-only use)."""
    out: list[str] = []
    for child in paragraph:
        if child.tag == W_R:
            out.append(_run_text(child))
        elif child.tag in (W_HYPERLINK, W_FLDSIMPLE):
            out.append(_hyperlink_text(child))
    return "".join(out)


def set_run_text(run: etree._Element, text: str) -> None:
    """Replace a run's visible text, keeping its ``w:rPr`` and dropping stale tabs/breaks."""
    for child in list(run):
        if child.tag in (W_T, W_TAB, W_BR, W_CR, W_SYM):
            run.remove(child)
    t = etree.SubElement(run, W_T)
    t.text = text
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")


def ensure_rpr_first(run: etree._Element) -> etree._Element:
    """``w:rPr`` must be the first child of ``w:r``; create it if missing."""
    first = run[0] if len(run) else None
    if first is not None and first.tag == qn("w:rPr"):
        return first
    rpr = etree.Element(qn("w:rPr"))
    run.insert(0, rpr)
    return rpr
