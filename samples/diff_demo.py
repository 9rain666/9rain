"""Print a per-paragraph before/after diff for a processed document.

Usage:  python samples/diff_demo.py samples/lab-report.docx
"""

from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src")))

from docx import Document  # noqa: E402

from docx_naturalizer.core.pipeline import Options, process  # noqa: E402
from docx_naturalizer.core.html_render import _iter_blocks, _text_of  # noqa: E402


def visible_paragraphs(path: str) -> list[str]:
    doc = Document(path)
    out: list[str] = []
    for block in _iter_blocks(doc):
        if hasattr(block, "runs") and hasattr(block, "_p"):
            text = _text_of(block._p).strip()
            if text:
                out.append(text)
    return out


def main() -> int:
    src = sys.argv[1] if len(sys.argv) > 1 else "samples/lab-report.docx"
    level = sys.argv[2] if len(sys.argv) > 2 else "standard"
    from docx_naturalizer.cli import _content_for

    tmp = os.path.join(tempfile.mkdtemp(), "out.docx")
    result = process(src, tmp, Options(mode="revision", content=_content_for(level)))
    if not result.ok:
        print("pipeline rejected:", result.report["verify"])
        return 1

    before = visible_paragraphs(src)
    after = visible_paragraphs(tmp)
    rewritten = {p["index"] for p in result.report["paragraphs"] if p["rewritten"]}

    print(f"level={level}  rewritten={result.report['rewritten_count']}/{len(before)}")
    for i, (a, b) in enumerate(zip(before, after)):
        if i not in rewritten:
            continue
        print(f"\n--- #{i} ---")
        print("BEFORE:", a)
        print("AFTER :", b)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
