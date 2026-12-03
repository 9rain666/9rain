"""Post-build self-test: proves the frozen exe actually works.

`PyInstaller` failures are usually *missing data files* or *missing hidden
imports*, and they only surface on a machine that has no development
environment.  This routine exercises the whole chain inside the frozen app:

    build a docx from scratch -> clean+rewrite it -> validate invariants
    -> convert to PDF (best available tier) -> report timings

Run it right after packaging:

    dist\\docx-naturalizer\\docx-naturalizer.exe --selftest
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
import traceback


def run(verbose: bool = True) -> int:
    t0 = time.perf_counter()
    steps: list[tuple[str, bool, str]] = []

    def step(name: str):
        def deco(fn):
            started = time.perf_counter()
            try:
                detail = fn() or ""
                steps.append((name, True, f"{detail} ({time.perf_counter() - started:.2f}s)"))
            except Exception as exc:  # noqa: BLE001
                steps.append((name, False, f"{exc}\n{traceback.format_exc(limit=3)}"))
            return fn

        return deco

    workdir = tempfile.mkdtemp(prefix="dn-selftest-")
    src = os.path.join(workdir, "sample.docx")
    out = os.path.join(workdir, "out.docx")

    @step("import core modules")
    def _imports():
        from .core import classify, content, format as fmt, html_render, metrics, model, package, pdf, pipeline, revision, verify  # noqa: F401

        return "ok"

    @step("python-docx default template")
    def _template():
        from docx import Document

        doc = Document()  # this is what --collect-data python-docx protects
        doc.add_paragraph("模板检查")
        doc.save(src)
        return f"{os.path.getsize(src)} bytes"

    @step("build fixture")
    def _fixture():
        from docx import Document
        from docx.shared import Pt

        doc = Document()
        doc.add_heading("第一章 测试", level=1)
        doc.add_paragraph("综上所述，本文认为该方法具有良好的效果，值得注意的是，其仍存在一定的局限性。")
        doc.add_paragraph("首先，甲；其次，乙；最后，丙。")
        table = doc.add_table(rows=2, cols=2)
        table.style = "Table Grid"
        table.cell(0, 0).text = "指标"
        table.cell(0, 1).text = "数值"
        doc.add_paragraph("[1] 张三. 测试文献[J]. 2025.")
        doc.save(src)
        return "ok"

    @step("pipeline (revision mode)")
    def _pipeline():
        from .core.pipeline import Options, process

        result = process(src, out, Options())
        if not result.ok:
            raise RuntimeError(f"pipeline rejected: {result.report.get('verify')}")
        return f"{result.report['rewritten_count']} paras rewritten, {os.path.getsize(out)} bytes"

    @step("verify output reopens")
    def _reopen():
        from .core.package import DocxPackage

        pkg = DocxPackage.open(out)
        return f"{len(pkg.order)} parts"

    @step("pdf fallback")
    def _pdf():
        from .core.pdf import convert

        res = convert(out, os.path.join(workdir, "out.pdf"))
        if not res.ok:
            raise RuntimeError(res.detail)
        return f"tier={res.tier}"

    ok = all(s[1] for s in steps)
    lines = ["=== docx-naturalizer self-test ==="]
    for name, good, detail in steps:
        lines.append(f"[{'PASS' if good else 'FAIL'}] {name}: {detail}")
    lines.append(f"total: {time.perf_counter() - t0:.2f}s")
    lines.append("RESULT: " + ("OK" if ok else "FAILED"))
    text = "\n".join(lines)

    # A windowed (console=False) exe has sys.stdout is None, so a bare print()
    # would raise and mask the real result.  Always write a log file.
    log_path = os.path.join(tempfile.gettempdir(), "docx-naturalizer-selftest.log")
    try:
        with open(log_path, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    except OSError:
        log_path = ""
    if verbose and sys.stdout is not None:
        try:
            print(text)
        except Exception:  # noqa: BLE001
            pass
    # Never show a modal dialog here: an automated build must not hang on a
    # MessageBox nobody will click.  The log file is the contract.
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(run())
