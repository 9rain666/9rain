"""Paragraph classification — the foundation every later stage depends on.

Style names alone are not enough in real student papers: headings are often
typed as bold "Normal" text, and captions are often plain paragraphs.  We
combine four signals: style definition (name + outline level), numbering
pattern, inline emphasis/alignment, and text shape.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from lxml import etree

from .model import ParagraphView
from .xmlutil import W_PPR, qn


class Kind(str, Enum):
    HEADING = "heading"
    TITLE = "title"
    TOC = "toc"
    CAPTION = "caption"
    REFERENCE = "reference"      # one bibliography entry
    REFERENCE_TITLE = "reference_title"
    ABSTRACT_TITLE = "abstract_title"
    EMPTY = "empty"
    FORMULA = "formula"
    CODE = "code"
    BODY = "body"
    FROZEN = "frozen"            # contains image / math / field / hyperlink


# Kinds we never rewrite.
FROZEN_KINDS = {
    Kind.HEADING,
    Kind.TITLE,
    Kind.TOC,
    Kind.CAPTION,
    Kind.REFERENCE,
    Kind.REFERENCE_TITLE,
    Kind.ABSTRACT_TITLE,
    Kind.EMPTY,
    Kind.FORMULA,
    Kind.CODE,
    Kind.FROZEN,
}


@dataclass
class StyleDef:
    style_id: str
    name: str
    outline_level: int | None
    based_on: str | None

    @property
    def is_heading(self) -> bool:
        n = self.name.lower()
        return (
            n.startswith("heading")
            or n.startswith("标题")
            or n in {"title", "subtitle"}
            or self.outline_level is not None
        )


class StyleMap:
    def __init__(self, package) -> None:
        self.by_id: dict[str, StyleDef] = {}
        if not package.has("word/styles.xml"):
            return
        root = package.xml("word/styles.xml")
        w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        for style in root.iter(f"{{{w}}}style"):
            if style.get(f"{{{w}}}type") not in (None, "paragraph"):
                continue
            sid = style.get(f"{{{w}}}styleId")
            if not sid:
                continue
            name_el = style.find(f"{{{w}}}name")
            name = (name_el.get(f"{{{w}}}val") if name_el is not None else "") or sid
            based = style.find(f"{{{w}}}basedOn")
            based_on = based.get(f"{{{w}}}val") if based is not None else None
            outline_el = style.find(f"{{{w}}}pPr/{{{w}}}outlineLvl")
            outline = None
            if outline_el is not None:
                try:
                    outline = int(outline_el.get(f"{{{w}}}val", "9"))
                except ValueError:
                    outline = None
            self.by_id[sid] = StyleDef(sid, name, outline, based_on)

    def get(self, style_id: str | None) -> StyleDef | None:
        if not style_id:
            return None
        seen: set[str] = set()
        cur = self.by_id.get(style_id)
        while cur is not None and cur.style_id not in seen:
            if cur.outline_level is not None or cur.is_heading:
                return cur
            seen.add(cur.style_id)
            cur = self.by_id.get(cur.based_on) if cur.based_on else None
        return self.by_id.get(style_id)


# ---------------------------------------------------------------------------
# Text-shape signals
# ---------------------------------------------------------------------------

_REF_ENTRY = re.compile(r"^\s*[\[［]\s*\d{1,3}\s*[\]］]")
_REF_ENTRY_ALT = re.compile(r"^\s*\d{1,3}\.\s*[\u4e00-\u9fa5A-Z]")
_CAPTION = re.compile(
    r"^\s*(图|表|Figure|Fig\.?|Table|Tab\.?)\s*[0-9一二三四五六七八九十]{1,3}\s*([-—.．][0-9]{1,3})?\s*[:：.、\s]",
    re.IGNORECASE,
)
_NUMBERED_HEADING = re.compile(
    r"^\s*(第\s*[一二三四五六七八九十百零〇\d]+\s*[章节部分篇]"
    r"|[一二三四五六七八九十]{1,3}\s*[、.．]"
    r"|\d+(\.\d+){0,3}\s*[、.．\s])"
)
_ABSTRACT = re.compile(r"^\s*(摘\s*要|Abstract|ABSTRACT|关键词|关键字|Key\s*words?)\s*[:：]?\s*$")
_REF_TITLE = re.compile(r"^\s*(参\s*考\s*文\s*献|References|Bibliography|REFERENCES)\s*[:：]?\s*$", re.IGNORECASE)
_SENTENCE_END = re.compile(r"[。！？；!?;]\s*$")


def _is_bold(paragraph: etree._Element) -> bool:
    for rpr in paragraph.iter(qn("w:rPr")):
        if rpr.find(qn("w:b")) is not None:
            val = rpr.find(qn("w:b")).get(qn("w:val"))
            if val not in ("0", "false"):
                return True
    return False


def _alignment(paragraph: etree._Element) -> str | None:
    ppr = paragraph.find(W_PPR)
    if ppr is None:
        return None
    jc = ppr.find(qn("w:jc"))
    return jc.get(qn("w:val")) if jc is not None else None


# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------

def classify(view: ParagraphView, styles: StyleMap) -> Kind:
    style = styles.get(view.style_id)
    name = (style.name if style else "") or ""
    lname = name.lower()
    text = view.text.strip()

    # 1. Structural content we must never touch.
    if view.has_math and not text:
        return Kind.FORMULA
    if view.has_field and not text:
        return Kind.FROZEN
    if lname.startswith("toc") or (style and style.style_id.lower().startswith("toc")):
        return Kind.TOC

    # 2. Explicit style-level headings.
    if style and style.outline_level is not None and style.outline_level < 9:
        return Kind.HEADING
    if lname.startswith("heading") or lname.startswith("标题") or lname in {"title", "subtitle"}:
        return Kind.TITLE if lname in {"title", "subtitle"} else Kind.HEADING

    # 3. Empty paragraphs.
    if not text:
        return Kind.EMPTY

    # 4. Bibliography / abstract landmarks.
    if _REF_TITLE.match(text):
        return Kind.REFERENCE_TITLE
    if _ABSTRACT.match(text):
        return Kind.ABSTRACT_TITLE
    if len(text) <= 20 and _REF_ENTRY.match(text):
        return Kind.REFERENCE
    if _REF_ENTRY.match(text) or (len(text) > 20 and _REF_ENTRY_ALT.match(text) and text.count(".") >= 2):
        return Kind.REFERENCE

    # 5. Captions.
    if style and lname.startswith(("caption", "题注")):
        return Kind.CAPTION
    # Captions in real theses often carry a source note ("原图：… Fig. 3，PDF p.4[2]")
    # and run 100-200 characters.  They start with 图/表/Fig + number and do
    # NOT end with sentence punctuation; body prose that merely starts with a
    # figure reference does.
    if _CAPTION.match(text) and (
        len(text) <= 80 or not text.rstrip().endswith(("。", "！", "？", ".", "!", "?"))
    ):
        return Kind.CAPTION

    # 6. Paragraph containing an unfreezable object but with text around it.
    #    Hyperlinks are safe to keep in prose: the text islands around them are
    #    rewritten independently and the link element itself is never wrapped.
    if view.has_math or view.has_image or view.has_field:
        return Kind.FROZEN

    # 7. Pseudo-headings typed as body text.
    if len(text) <= 40 and not _SENTENCE_END.search(text):
        if _NUMBERED_HEADING.match(text):
            return Kind.HEADING
        if _is_bold(view.element) and _alignment(view.element) in ("center", "left") and len(text) <= 24:
            return Kind.HEADING

    return Kind.BODY


def assign_kinds(views: list[ParagraphView], styles: StyleMap) -> None:
    for view in views:
        view.kind = classify(view, styles).value
