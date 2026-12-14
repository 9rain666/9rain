"""Pipeline: open → classify → format → rewrite → verify → emit.

The order is deliberate.  Format cleanup runs first so the rewriter sees clean
text.  Verification runs last, on the in-memory package, *before* anything is
written to disk.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Literal

from .classify import FROZEN_KINDS, Kind, StyleMap, assign_kinds
from .content import ContentConfig, rewrite_paragraph
from .postprocess import postprocess
from .shaping import shape
from .format import FormatConfig, FormatStats, apply_format, strip_markdown
from .metrics import Health, citations, figrefs, measure, split_sentences
from .model import ParagraphView, parse_paragraph
from .package import DOCUMENT, DocxPackage
from .revision import DirectWriter, RevisionConfig, RevisionWriter
from .verify import Diff, Snapshot, compare, paragraph_citation_set, snapshot
from .xmlutil import W_BR


@dataclass
class Options:
    fmt: FormatConfig = field(default_factory=FormatConfig)
    content: ContentConfig = field(default_factory=ContentConfig)
    revision: RevisionConfig = field(default_factory=RevisionConfig)
    mode: Literal["revision", "clean", "report"] = "revision"
    rewrite: bool = True
    use_model: bool = False


@dataclass
class ParagraphReport:
    index: int
    kind: str
    chars: int
    rewritten: bool = False
    changes: list[dict] = field(default_factory=list)
    note: str = ""

    def as_dict(self) -> dict:
        return {
            "index": self.index,
            "kind": self.kind,
            "chars": self.chars,
            "rewritten": self.rewritten,
            "changes": self.changes,
            "note": self.note,
        }


@dataclass
class Result:
    ok: bool
    output_path: str | None
    report: dict


# ---------------------------------------------------------------------------
# Read-only analysis (the "health check" mode)
# ---------------------------------------------------------------------------

def _iter_body_views(package: DocxPackage) -> list[ParagraphView]:
    return [parse_paragraph(p, i) for i, p in enumerate(package.iter_body_paragraphs())]


def analyze(path: str) -> dict:
    package = DocxPackage.open(path)
    views = _iter_body_views(package)
    styles = StyleMap(package)
    assign_kinds(views, styles)

    from collections import Counter

    kinds = Counter(v.kind for v in views)
    full_text = "".join(v.text for v in views)
    health = measure(full_text)

    md_hits = 0
    invisible = 0
    for view in views:
        _, hits = strip_markdown(view.text)
        md_hits += hits
        invisible += sum(view.text.count(ch) for ch in "\u200b\u200c\u200d\ufeff\u00ad")

    empty = kinds.get(Kind.EMPTY.value, 0)
    consecutive_empty = 0
    run = 0
    for view in views:
        if view.kind == Kind.EMPTY.value:
            run += 1
            consecutive_empty = max(consecutive_empty, run)
        else:
            run = 0
    breaks = sum(len(list(v.element.iter(W_BR))) for v in views)

    # Footnotes are never rewritten (the risk outweighs the benefit), but the
    # user deserves to know they were skipped instead of discovering it later.
    footnotes = 0
    if package.has("word/footnotes.xml"):
        try:
            notes = package.xml("word/footnotes.xml").iter(qn("w:footnote"))
            footnotes = sum(1 for n in notes if n.get(qn("w:type")) not in ("separator", "continuationSeparator"))
        except Exception:
            footnotes = -1

    return {
        "input": os.path.abspath(path),
        "paragraphs": len(views),
        "kinds": dict(kinds),
        "health": health.as_dict(),
        "issues": {
            "markdown_leaks": md_hits,
            "invisible_chars": invisible,
            "empty_paragraphs": empty,
            "max_consecutive_empty": consecutive_empty,
            "soft_line_breaks": breaks,
            "empty_ratio": round(empty / max(1, len(views)), 3),
            "footnotes": footnotes,
        },
        "verdict": _verdict(md_hits, invisible, empty, consecutive_empty, breaks, health, footnotes),
    }


def _verdict(md: int, inv: int, empty: int, consec: int, breaks: int, h: Health, footnotes: int = 0) -> list[str]:
    notes: list[str] = []
    if md:
        notes.append(f"发现 {md} 处 Markdown 残留（**加粗**、#标题、- 列表等），是最显眼的粘贴痕迹。")
    if inv:
        notes.append(f"发现 {inv} 个零宽/不可见字符，会让查重与检索出错。")
    if consec >= 2:
        notes.append(f"最多连续 {consec} 个空段落，属于典型的 AI 排版泄漏。")
    if breaks >= 3:
        notes.append(f"段内软换行 {breaks} 处，粘贴常把一段拆成多行。")
    if h.cv and h.cv < 0.40:
        notes.append(f"句长变异系数 {h.cv:.2f} 偏平（人写议论文通常更高），句式节奏偏机械。")
    if h.ai_per_kchars > 12:
        notes.append(f"书面语连接词密度 {h.ai_per_kchars:.1f}/千字 偏高。")
    if h.frames:
        notes.append(f"命中 {h.frames} 个模板化框架句（不仅…而且 / 不是…而是 等）。")
    if footnotes > 0:
        notes.append(f"检测到 {footnotes} 条脚注：脚注内容不会被改写（风险高于收益），只做数量校验。")
    elif footnotes < 0:
        notes.append("脚注文件解析失败，已跳过脚注处理。")
    if not notes:
        notes.append("未发现明显的格式或句式痕迹。")
    return notes


# ---------------------------------------------------------------------------
# Full processing
# ---------------------------------------------------------------------------

def process(path: str, output_path: str | None = None, opts: Options | None = None) -> Result:
    opts = opts or Options()
    package = DocxPackage.open(path)
    before_snap: Snapshot = snapshot(package)
    health_before = measure("".join(v.text for v in _iter_body_views(package)))

    # 1. classify + format (silent repairs)
    views = _iter_body_views(package)
    styles = StyleMap(package)
    assign_kinds(views, styles)
    fmt_stats: FormatStats = apply_format(package, views, opts.fmt)

    # Re-parse: atom text caches are now stale.
    views = _iter_body_views(package)
    assign_kinds(views, styles)

    writer = RevisionWriter(package, opts.revision) if opts.mode == "revision" else DirectWriter()
    paragraph_reports: list[ParagraphReport] = []
    rejected: list[str] = []

    model = None
    model_gpu = False
    model_error = ""
    if opts.use_model:
        try:
            from .local_model import last_error, load_default

            model = load_default()
            if model is None:
                model_error = last_error() or "模型不可用（未找到模型文件）"
            else:
                model_gpu = bool(getattr(model, "gpu", False))
        except Exception as exc:  # noqa: BLE001
            model_error = f"{type(exc).__name__}: {exc}"

    try:
        for view in views:
            rep = ParagraphReport(index=view.index, kind=view.kind, chars=len(view.text))
            if opts.rewrite and view.kind == Kind.BODY.value and not view.is_frozen:
                for block in view.blocks:
                    old = block.text
                    if not old.strip() or len(old.strip()) < 8:
                        continue

                    candidate: str | None = None
                    if model is not None:
                        raw = model.rewrite(old)
                        if raw:
                            candidate = shape(postprocess(raw, old))
                            rep.changes.append({"rule": "model_rewrite", "detail": "模型改写"})
                        else:
                            rep.note = model.last_error or "模型无输出"
                            rejected.append(f"段 {view.index}: 模型无输出")
                            continue
                    else:
                        result = rewrite_paragraph(old, opts.content)
                        if not result.ok:
                            rep.note = result.rejected
                            rejected.append(f"段 {view.index}: {result.rejected}")
                            continue
                        if result.text == old:
                            continue
                        candidate = result.text
                        rep.changes.extend(c.as_dict() for c in result.changes)

                    if not candidate or candidate == old:
                        continue
                    if sorted(citations(old)) != sorted(citations(candidate)):
                        rep.note = "引用编号会变，已跳过"
                        rejected.append(f"段 {view.index}: 引用编号变化")
                        continue
                    if sorted(figrefs(old)) != sorted(figrefs(candidate)):
                        rep.note = "图表编号会变，已跳过"
                        rejected.append(f"段 {view.index}: 图表编号变化")
                        continue
                    # The model can drop whole clauses; a large length swing is
                    # the cheapest signal that it did.
                    ratio = abs(len(candidate) - len(old)) / max(1, len(old))
                    if ratio > 0.35:
                        rep.note = f"改写长度变化 {ratio:.0%}，已跳过"
                        rejected.append(f"段 {view.index}: 长度变化过大")
                        continue
                    if writer.replace_block(block, candidate):
                        rep.rewritten = True
            elif view.kind in {k.value for k in FROZEN_KINDS} and view.text.strip():
                rep.note = "受保护，未改写" if view.kind != Kind.EMPTY.value else ""
            paragraph_reports.append(rep)
    finally:
        if model is not None:
            try:
                from .local_model import shutdown

                shutdown()
            except Exception:  # noqa: BLE001
                pass

    if writer.insertions or writer.deletions:
        package.touch(DOCUMENT)

    after_snap = snapshot(package)
    diff: Diff = compare(before_snap, after_snap)
    health_after = measure(_visible_text(package))

    report = {
        "input": os.path.abspath(path),
        "output": os.path.abspath(output_path) if output_path else None,
        "mode": opts.mode,
        "ok": diff.ok,
        "format": fmt_stats.as_dict(),
        "revision": writer.summary(),
        "verify": diff.as_dict(),
        "health": {"before": health_before.as_dict(), "after": health_after.as_dict()},
        "paragraphs": [p.as_dict() for p in paragraph_reports],
        "rewritten_count": sum(1 for p in paragraph_reports if p.rewritten),
        "model_error": model_error,
        "model_gpu": model_gpu,
        "rejected": rejected,
    }

    if opts.mode == "report":
        return Result(ok=diff.ok, output_path=None, report=report)

    if not diff.ok:
        report["hint"] = "校验未通过，未写出文件。请把上面的 problems 发回来。"
        return Result(ok=False, output_path=None, report=report)

    out = output_path or _default_output(path, opts.mode)
    package.save(out)
    report["output"] = os.path.abspath(out)
    return Result(ok=True, output_path=out, report=report)


def _visible_text(package: DocxPackage) -> str:
    from .xmlutil import W_T

    doc = package.xml(DOCUMENT)
    return "".join(t.text or "" for t in doc.iter(W_T))


def _default_output(path: str, mode: str) -> str:
    stem, _ = os.path.splitext(os.path.abspath(path))
    suffix = "_修订" if mode == "revision" else "_清洗"
    return f"{stem}{suffix}.docx"
