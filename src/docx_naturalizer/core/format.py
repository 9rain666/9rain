"""Format layer: character-level cleanup that cannot change meaning.

Everything here is *silent*: it edits the run text in place without emitting
track-change marks.  Formatting repairs are not editorial decisions, and
wrapping them in ``w:ins``/``w:del`` would turn the document into a wall of red.

Rules are idempotent: running the cleaner twice yields the same bytes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from lxml import etree

from .model import AtomKind, ParagraphView
from .package import DOCUMENT, DocxPackage
from .xmlutil import W_BR, W_T, qn

# ---------------------------------------------------------------------------
# Character sets
# ---------------------------------------------------------------------------

# Zero-width / bidi / soft-hyphen characters that never carry meaning.
INVISIBLE = "\u200b\u200c\u200d\u200e\u200f\u2060\u2061\u2062\u2063\u2064\ufeff\u00ad\u180e\u202a\u202b\u202c\u202d\u202e"

# NBSP and friends are *not* invisible: they are spaces that behave like glue.
NBSP = "\u00a0\u2007\u202f"
IDEO_SPACE = "\u3000"

_WS_RUN = re.compile(r"[ \t]{2,}")
_REPEAT_PUNCT = re.compile(r"([，。、；：！？,.!?;:])\1{1,}")
_ELLIPSIS = re.compile(r"\.{3,}|。{3,}|·{3,}")
_DASH = re.compile(r"(?<!-)--(?!-)")
_PERCENT_SPACE = re.compile(r"(\d)\s+([%％])")
_CN_EN_GAP = re.compile(r"([\u4e00-\u9fff])([A-Za-z0-9])|([A-Za-z0-9])([\u4e00-\u9fff])")

# Leading markdown that survives a copy/paste from a chat UI.
_MD_HEADING = re.compile(r"^\s*#{1,6}\s+")
_MD_BULLET = re.compile(r"^\s*[-*+•]\s+")
_MD_ORDERED = re.compile(r"^\s*\d{1,2}[.)]\s+")
_MD_QUOTE = re.compile(r"^\s*(>\s*)+")
_MD_HRULE = re.compile(r"^\s*(?:-{3,}|\*{3,}|_{3,})\s*$")

_MD_BOLD = re.compile(r"\*\*(.+?)\*\*|__(.+?)__")
_MD_ITALIC = re.compile(r"(?<!\*)\*(?!\s)([^*\n]+?)(?<!\s)\*(?!\*)|(?<!_)_(?!\s)([^_\n]+?)(?<!\s)_(?!_)")
_MD_CODE = re.compile(r"`([^`\n]+)`")
_MD_LINK = re.compile(r"!?\[([^\]\n]*)\]\((https?://[^)\s]+)\)")
_MD_IMG_ONLY = re.compile(r"!\[[^\]\n]*\]\([^)\n]*\)")
_MD_TABLE_PIPE = re.compile(r"^\s*\|(.+)\|\s*$")


@dataclass
class FormatConfig:
    strip_markdown: bool = True
    normalize_punct: bool = True
    normalize_spaces: bool = True
    cn_en_space: str = "keep"  # keep | remove | add
    strip_leading_indent_chars: bool = True


@dataclass
class FormatStats:
    invisible_removed: int = 0
    markdown_stripped: int = 0
    punct_normalized: int = 0
    spaces_normalized: int = 0
    soft_breaks_collapsed: int = 0
    paragraphs_touched: int = 0
    details: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "invisible_removed": self.invisible_removed,
            "markdown_stripped": self.markdown_stripped,
            "punct_normalized": self.punct_normalized,
            "spaces_normalized": self.spaces_normalized,
            "soft_breaks_collapsed": self.soft_breaks_collapsed,
            "paragraphs_touched": self.paragraphs_touched,
        }


# ---------------------------------------------------------------------------
# Pure text helpers (unit-testable without XML)
# ---------------------------------------------------------------------------

def strip_markdown(text: str) -> tuple[str, int]:
    """Remove markdown syntax that leaked into a Word paragraph. Returns (text, hits)."""
    hits = 0
    out = text

    if _MD_HRULE.match(out):
        return "", 1

    for regex in (_MD_HEADING, _MD_QUOTE, _MD_BULLET, _MD_ORDERED):
        new = regex.sub("", out, count=1)
        if new != out:
            hits += 1
            out = new

    out, n = _MD_IMG_ONLY.subn("", out)
    hits += n
    out, n = _MD_LINK.subn(lambda m: m.group(1) or m.group(2), out)
    hits += n
    out, n = _MD_BOLD.subn(lambda m: m.group(1) or m.group(2), out)
    hits += n
    out, n = _MD_CODE.subn(lambda m: m.group(1), out)
    hits += n
    out, n = _MD_ITALIC.subn(lambda m: m.group(1) or m.group(2), out)
    hits += n

    m = _MD_TABLE_PIPE.match(out)
    if m:
        cells = [c.strip() for c in m.group(1).split("|")]
        if len(cells) >= 2:
            out = "、".join(c for c in cells if c)
            hits += 1

    return out, hits


def clean_text(text: str, cfg: FormatConfig, stats: FormatStats) -> str:
    if not text:
        return text

    before = text
    stripped = "".join(ch for ch in text if ch not in INVISIBLE)
    if len(stripped) != len(text):
        stats.invisible_removed += len(text) - len(stripped)
        text = stripped

    if cfg.normalize_spaces:
        new = text.replace(NBSP, " ")
        if new != text:
            stats.spaces_normalized += 1
            text = new
        # Collapse runs of ASCII spaces/tabs, but never the leading indent marker.
        lead = ""
        m = re.match(r"^[ \t]*", text)
        if m:
            lead = m.group(0)
        body = text[len(lead):]
        new_body = _WS_RUN.sub(" ", body)
        if new_body != body:
            stats.spaces_normalized += 1
        text = lead + new_body

    if cfg.normalize_punct:
        new = _REPEAT_PUNCT.sub(r"\1", text)
        new = _ELLIPSIS.sub("……", new)
        new = _DASH.sub("——", new)
        new = _PERCENT_SPACE.sub(r"\1\2", new)
        if new != text:
            stats.punct_normalized += 1
            text = new

    if cfg.cn_en_space == "add":
        new = _CN_EN_GAP.sub(lambda m: (m.group(1) + " " + m.group(2)) if m.group(1) else (m.group(3) + " " + m.group(4)), text)
        text = new
    elif cfg.cn_en_space == "remove":
        new = _CN_EN_GAP.sub(lambda m: (m.group(1) + m.group(2)) if m.group(1) else (m.group(3) + m.group(4)), text)
        text = new

    if text != before:
        stats.details.append(f"文本清理：{before[:24]!r} → {text[:24]!r}")
    return text


def clean_paragraph_leading(text: str, cfg: FormatConfig, stats: FormatStats) -> str:
    """Strip markdown prefix and a stray leading space used as fake indentation."""
    if not cfg.strip_markdown:
        return text
    new, hits = strip_markdown(text)
    if hits:
        stats.markdown_stripped += hits
        stats.details.append(f"剥离 Markdown 标记 {hits} 处：{text[:30]!r}")
    if cfg.strip_leading_indent_chars:
        new = new.lstrip(" \t" + IDEO_SPACE + "\u00a0")
    return new


# ---------------------------------------------------------------------------
# XML application
# ---------------------------------------------------------------------------

def collapse_soft_breaks(element: etree._Element, stats: FormatStats) -> None:
    """Turn ``w:br`` inside a paragraph into a space.

    Pasting from a chat UI routinely turns one paragraph into ten "lines" using
    soft returns.  A ``w:br`` is *not* a paragraph mark, so a document that looks
    like ten paragraphs is really one — and that is exactly the "段落符痕迹" users
    complain about.  Explicit page/column breaks are left untouched.
    """
    for br in list(element.iter(W_BR)):
        kind = br.get(qn("w:type"))
        if kind not in (None, "textWrapping"):
            continue
        br.tag = W_T
        br.attrib.clear()
        br.text = " "
        br.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        stats.soft_breaks_collapsed += 1
    for cr in list(element.iter(qn("w:cr"))):
        cr.tag = W_T
        cr.attrib.clear()
        cr.text = " "
        cr.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        stats.soft_breaks_collapsed += 1


def apply_format(package: DocxPackage, views: list[ParagraphView], cfg: FormatConfig) -> FormatStats:
    stats = FormatStats()
    for view in views:
        touched = False
        collapse_soft_breaks(view.element, stats)
        for block in view.blocks:
            first = True
            for atom in block.atoms:
                if atom.kind is not AtomKind.TEXT:
                    continue
                run = atom.element
                old = "".join((t.text or "") for t in run.iter(W_T))
                new = clean_paragraph_leading(old, cfg, stats) if first else old
                first = False
                new = clean_text(new, cfg, stats)
                if new != old:
                    runs = list(run.iter(W_T))
                    if not runs:
                        continue
                    runs[0].text = new
                    runs[0].set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                    for extra in runs[1:]:
                        extra.text = ""
                    touched = True
        if touched:
            stats.paragraphs_touched += 1
    if stats.paragraphs_touched:
        package.touch(DOCUMENT)
    return stats
