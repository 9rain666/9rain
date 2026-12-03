"""Track-changes writer (``w:ins`` / ``w:del``).

Hard constraints taken from the OOXML schema and verified against MS Learn:

* ``w:id`` is required, a non-negative integer, and **unique across the whole
  package** (document + footnotes + endnotes + every header/footer).  Insertions
  and deletions share one counter.
* ``w:author`` is required; ``w:date`` is optional (ISO-8601 UTC).
* Inside ``w:del``, runs may only contain ``w:delText`` (and ``w:delInstrText``
  for field codes) — ``w:t`` is *invalid* there.
* ``w:hyperlink`` and ``w:fldSimple`` can never be children of ``w:ins``/``w:del``;
  insertions/deletions must live *inside* the hyperlink instead.
* ``w:rPr`` must remain the first child of its run.

Because of these rules the writer never wraps a hyperlink, drawing or ``m:oMath``
element.  Those atoms act as barriers: only the text island between them is
rewritten, which is exactly what :class:`~.model.TextBlock` models.
"""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass

from lxml import etree

from .model import TextBlock
from .package import DocxPackage
from .xmlutil import (
    W_BR,
    W_CR,
    W_DEL,
    W_DELTEXT,
    W_INS,
    W_RPR,
    W_R,
    W_T,
    W_TAB,
    qn,
)

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def _w(attr: str) -> str:
    return f"{{{W_NS}}}{attr}"


@dataclass
class RevisionConfig:
    author: str = "docx-naturalizer"
    initials: str = "DN"


class RevisionWriter:
    def __init__(self, package: DocxPackage, config: RevisionConfig | None = None) -> None:
        self.package = package
        self.config = config or RevisionConfig()
        self._next_id = self._scan_max_id() + 1
        self.insertions = 0
        self.deletions = 0

    # -- id allocation ----------------------------------------------------
    def _scan_max_id(self) -> int:
        maximum = 0
        for name in self.package.xml_names():
            if not any(
                marker in name
                for marker in ("document.xml", "footnotes.xml", "endnotes.xml", "header", "footer")
            ):
                continue
            try:
                root = self.package.xml(name)
            except Exception:
                continue
            for tag in (W_INS, W_DEL, qn("w:moveFrom"), qn("w:moveTo"), qn("w:rPrChange"), qn("w:pPrChange")):
                for el in root.iter(tag):
                    raw = el.get(_w("id"))
                    if raw and raw.lstrip("-").isdigit():
                        maximum = max(maximum, int(raw))
        return maximum

    def _new_id(self) -> str:
        value = self._next_id
        self._next_id += 1
        return str(value)

    def _attrs(self) -> dict[str, str]:
        return {
            _w("id"): self._new_id(),
            _w("author"): self.config.author,
            _w("date"): _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }

    # -- core -------------------------------------------------------------
    def replace_block(self, block: TextBlock, new_text: str) -> bool:
        """Wrap *block* in a deletion and append *new_text* as an insertion.

        Returns True when the paragraph was modified.
        """
        runs = block.runs
        if not runs:
            return False
        old_text = block.text
        if old_text == new_text:
            return False

        parent = runs[0].getparent()
        if parent is None:
            return False
        # All runs of a block must share one parent; otherwise bail out (safety).
        if any(r.getparent() is not parent for r in runs):
            return False

        anchor = parent.index(runs[0])
        rpr_source = None
        for run in runs:
            rpr = run.find(W_RPR)
            if rpr is not None:
                rpr_source = etree.fromstring(etree.tostring(rpr))
                break

        # 1. deletion
        deletion = etree.Element(W_DEL)
        for key, value in self._attrs().items():
            deletion.set(key, value)
        for run in runs:
            parent.remove(run)
            self._to_deleted_run(run)
            deletion.append(run)
        parent.insert(anchor, deletion)
        self.deletions += 1

        # 2. insertion
        if new_text:
            insertion = etree.Element(W_INS)
            for key, value in self._attrs().items():
                insertion.set(key, value)
            run = etree.SubElement(insertion, W_R)
            if rpr_source is not None:
                run.append(rpr_source)
            t = etree.SubElement(run, W_T)
            t.text = new_text
            t.set(XML_SPACE, "preserve")
            parent.insert(anchor + 1, insertion)
            self.insertions += 1

        return True

    @staticmethod
    def _to_deleted_run(run: etree._Element) -> None:
        """Rename ``w:t`` -> ``w:delText`` inside a run that moves into ``w:del``."""
        for child in list(run):
            if child.tag == W_T:
                child.tag = W_DELTEXT
                child.set(XML_SPACE, "preserve")
            elif child.tag in (W_TAB, W_BR, W_CR):
                continue
            elif child.tag == W_RPR:
                continue
            # Anything else (symbols, etc.) stays put; Word tolerates them.

    # -- hyperlink-safe variant -------------------------------------------
    def replace_runs_inside(self, container: etree._Element, runs: list[etree._Element], new_text: str) -> bool:
        """Same as :meth:`replace_block` but for runs nested in ``w:hyperlink``."""
        if not runs or not new_text:
            return False
        anchor = container.index(runs[0])
        rpr_source = None
        for run in runs:
            rpr = run.find(W_RPR)
            if rpr is not None:
                rpr_source = etree.fromstring(etree.tostring(rpr))
                break
        deletion = etree.Element(W_DEL)
        for key, value in self._attrs().items():
            deletion.set(key, value)
        for run in runs:
            container.remove(run)
            self._to_deleted_run(run)
            deletion.append(run)
        container.insert(anchor, deletion)
        self.deletions += 1

        insertion = etree.Element(W_INS)
        for key, value in self._attrs().items():
            insertion.set(key, value)
        run = etree.SubElement(insertion, W_R)
        if rpr_source is not None:
            run.append(rpr_source)
        t = etree.SubElement(run, W_T)
        t.text = new_text
        t.set(XML_SPACE, "preserve")
        container.insert(anchor + 1, insertion)
        self.insertions += 1
        return True

    def summary(self) -> dict:
        return {"insertions": self.insertions, "deletions": self.deletions}


class DirectWriter:
    """Same interface as :class:`RevisionWriter` but edits text in place.

    Used by ``--mode clean``: the first run of a block receives the new text,
    later runs of the same block are removed (they belong to one contiguous
    text island, so their character formatting is redundant).
    """

    def __init__(self) -> None:
        self.insertions = 0
        self.deletions = 0

    def replace_block(self, block: TextBlock, new_text: str) -> bool:
        runs = block.runs
        if not runs or block.text == new_text:
            return False
        first = runs[0]
        for child in list(first):
            if child.tag in (W_T, W_TAB, W_BR, W_CR):
                first.remove(child)
        t = etree.SubElement(first, W_T)
        t.text = new_text
        t.set(XML_SPACE, "preserve")
        for run in runs[1:]:
            parent = run.getparent()
            if parent is not None:
                parent.remove(run)
        self.insertions += 1
        return True

    def summary(self) -> dict:
        return {"insertions": self.insertions, "deletions": self.deletions}
