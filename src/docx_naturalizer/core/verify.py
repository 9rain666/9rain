"""Verification layer: invariants that must survive a rewrite.

If any of these drift, the paragraph (or the whole document) is rolled back.
This is the safety rail that makes the tool usable on a real thesis: a wrong
reference number costs a student more than a timid rewrite ever will.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .metrics import figrefs, citations
from .package import DOCUMENT, DocxPackage
from .xmlutil import (
    M_OMATH,
    M_OMATHPARA,
    W_DELTEXT,
    W_DRAWING,
    W_PICT,
    W_T,
    qn,
)

_CITATION = re.compile(r"[\[［]\s*\d{1,3}(?:\s*[-,，]\s*\d{1,3})*\s*[\]］]")
_FIGREF = re.compile(r"(图|表|Figure|Table|Fig\.?)\s*[0-9一二三四五六七八九十]{1,3}([-—.．][0-9]{1,3})?")


@dataclass
class Snapshot:
    citations: list[str] = field(default_factory=list)
    figrefs: list[str] = field(default_factory=list)
    hyperlinks: int = 0
    drawings: int = 0
    tables: int = 0
    math: int = 0
    texts: int = 0
    chars_visible: int = 0
    paragraphs: int = 0
    footnotes: int = 0

    def as_dict(self) -> dict:
        return {
            "citations": len(self.citations),
            "figrefs": len(self.figrefs),
            "hyperlinks": self.hyperlinks,
            "drawings": self.drawings,
            "tables": self.tables,
            "math": self.math,
            "text_runs": self.texts,
            "chars": self.chars_visible,
            "paragraphs": self.paragraphs,
            "footnotes": self.footnotes,
        }


def _visible_text(document_root) -> str:
    """Concatenate ``w:t`` while skipping ``w:delText`` (i.e. 'after accepting all')."""
    parts: list[str] = []
    for t in document_root.iter(W_T):
        parts.append(t.text or "")
    return "".join(parts)


def snapshot(package: DocxPackage) -> Snapshot:
    doc = package.xml(DOCUMENT)
    body = doc.find(qn("w:body"))
    text = _visible_text(doc)
    snap = Snapshot(
        citations=citations(text),
        figrefs=figrefs(text),
        hyperlinks=len(list(body.iter(qn("w:hyperlink")))) if body is not None else 0,
        drawings=len(list(body.iter(W_DRAWING))) + len(list(body.iter(W_PICT))) if body is not None else 0,
        tables=len(list(body.iter(qn("w:tbl")))) if body is not None else 0,
        math=len(list(body.iter(M_OMATH))) + len(list(body.iter(M_OMATHPARA))) if body is not None else 0,
        texts=len(list(doc.iter(W_T))),
        chars_visible=len(re.sub(r"\s+", "", text)),
        paragraphs=len(list(doc.iter(qn("w:p")))),
    )
    if package.has("word/footnotes.xml"):
        try:
            snap.footnotes = len(list(package.xml("word/footnotes.xml").iter(qn("w:footnote"))))
        except Exception:
            snap.footnotes = -1
    return snap


@dataclass
class Diff:
    ok: bool
    problems: list[str] = field(default_factory=list)
    before: dict = field(default_factory=dict)
    after: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"ok": self.ok, "problems": self.problems, "before": self.before, "after": self.after}


def compare(before: Snapshot, after: Snapshot) -> Diff:
    problems: list[str] = []

    if sorted(before.citations) != sorted(after.citations):
        missing = _multiset_delta(before.citations, after.citations)
        problems.append(f"引用编号发生变化：{missing}")
    if sorted(before.figrefs) != sorted(after.figrefs):
        problems.append(f"图表编号发生变化：{_multiset_delta(before.figrefs, after.figrefs)}")
    if before.hyperlinks != after.hyperlinks:
        problems.append(f"超链接数 {before.hyperlinks} → {after.hyperlinks}")
    if before.drawings != after.drawings:
        problems.append(f"图片数 {before.drawings} → {after.drawings}")
    if before.tables != after.tables:
        problems.append(f"表格数 {before.tables} → {after.tables}")
    if before.math != after.math:
        problems.append(f"公式数 {before.math} → {after.math}")
    if before.paragraphs != after.paragraphs:
        problems.append(f"段落数 {before.paragraphs} → {after.paragraphs}")
    if before.footnotes >= 0 and before.footnotes != after.footnotes:
        problems.append(f"脚注数 {before.footnotes} → {after.footnotes}")
    if before.chars_visible:
        delta = (after.chars_visible - before.chars_visible) / before.chars_visible
        if abs(delta) > 0.15:
            problems.append(f"字数变化 {delta:+.1%} 超过 15%")

    return Diff(ok=not problems, problems=problems, before=before.as_dict(), after=after.as_dict())


def _multiset_delta(a: list[str], b: list[str]) -> str:
    from collections import Counter

    ca, cb = Counter(a), Counter(b)
    removed = list((ca - cb).elements())
    added = list((cb - ca).elements())
    bits = []
    if removed:
        bits.append("少了 " + ", ".join(removed[:6]))
    if added:
        bits.append("多了 " + ", ".join(added[:6]))
    return "；".join(bits) or "顺序变化"


def paragraph_citation_set(text: str) -> set[str]:
    return {m.group(0) for m in _CITATION.finditer(text)}
