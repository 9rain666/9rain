"""Regression tests. These encode the invariants the tool promises to the user."""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

import pytest
from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from docx_naturalizer.core.classify import Kind, StyleMap, assign_kinds  # noqa: E402
from docx_naturalizer.core.content import ContentConfig, rewrite_paragraph  # noqa: E402
from docx_naturalizer.core.format import FormatConfig, FormatStats, clean_text, strip_markdown  # noqa: E402
from docx_naturalizer.core.metrics import split_sentences  # noqa: E402
from docx_naturalizer.core.package import DOCUMENT, DocxPackage  # noqa: E402
from docx_naturalizer.core.pipeline import Options, analyze, process  # noqa: E402
from docx_naturalizer.core.model import AtomKind, parse_paragraph  # noqa: E402
from docx_naturalizer.core.xmlutil import W_DEL, W_DELTEXT, W_INS, W_T, qn  # noqa: E402

from make_fixtures import build  # noqa: E402

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


@pytest.fixture(scope="session")
def hell(tmp_path_factory) -> Path:
    target = tmp_path_factory.mktemp("fixtures") / "hell.docx"
    return Path(build(str(target)))


# ---------------------------------------------------------------- format layer

def test_invisible_chars_removed():
    stats = FormatStats()
    out = clean_text("测试\u200b文本\u200c内容\u00ad。", FormatConfig(), stats)
    assert out == "测试文本内容。"
    assert stats.invisible_removed == 3


def test_markdown_stripped():
    text, hits = strip_markdown("**加粗**和`代码`与[链接](https://e.com)")
    assert "**" not in text and "`" not in text
    assert "加粗" in text and "链接" in text
    assert hits >= 3


def test_markdown_heading_and_bullet():
    assert strip_markdown("### 一级标题")[0] == "一级标题"
    assert strip_markdown("- 列表项")[0] == "列表项"


def test_format_is_idempotent():
    cfg = FormatConfig()
    once = clean_text("文本  \u200b内容\u00a0。", cfg, FormatStats())
    twice = clean_text(once, cfg, FormatStats())
    assert once == twice


# --------------------------------------------------------------- content layer

def test_split_sentences_respects_quotes():
    # A full stop inside quotes must not split the sentence.
    inside = split_sentences("他说：“今天很好。明天更好。”然后就走了。")
    assert len(inside) == 1
    outside = split_sentences("第一句。第二句！“第三句。”")
    assert len(outside) >= 2


def test_filler_removed_from_paragraph_start():
    result = rewrite_paragraph("综上所述，本文认为该方法有效。", ContentConfig())
    assert not result.text.startswith("综上所述")
    assert "本文认为该方法有效" in result.text


def test_mid_filler_removed():
    result = rewrite_paragraph("该方法有效，值得注意的是，它仍有局限。", ContentConfig())
    assert "值得注意的是" not in result.text


def test_long_sentence_split_changes_text():
    long = "本文采用文献研究法与案例分析法相结合的方式，通过对大量样本的观察与统计，归纳出若干典型特征，并在此基础上设计了一套规则化的清洗流程，以期为相关研究提供参考。"
    result = rewrite_paragraph(long, ContentConfig(max_sentence_len=40))
    assert result.ok
    assert len(split_sentences(result.text)) >= 2
    assert result.text != long


def test_rewrite_is_deterministic():
    text = "首先，A；其次，B；最后，C。"
    a = rewrite_paragraph(text, ContentConfig()).text
    b = rewrite_paragraph(text, ContentConfig()).text
    assert a == b


# ------------------------------------------------------------- structure guard

def test_package_roundtrip_preserves_untouched_parts(hell):
    pkg = DocxPackage.open(str(hell))
    data = pkg.to_bytes()
    with zipfile.ZipFile(hell) as a, zipfile.ZipFile(__import__("io").BytesIO(data)) as b:
        names_a, names_b = set(a.namelist()), set(b.namelist())
        assert names_a == names_b
        for name in names_a:
            if name == DOCUMENT:
                continue
            assert a.read(name) == b.read(name), f"part changed unexpectedly: {name}"


def test_paragraph_model_marks_hyperlink_paragraph_frozen(hell):
    pkg = DocxPackage.open(str(hell))
    kinds = [parse_paragraph(p, i) for i, p in enumerate(pkg.iter_body_paragraphs())]
    assert any(v.has_hyperlink for v in kinds)


# ------------------------------------------------------------------- pipeline

def test_pipeline_keeps_invariants(hell, tmp_path):
    out = tmp_path / "out.docx"
    result = process(str(hell), str(out), Options())
    assert result.ok, result.report.get("verify")
    assert out.exists()
    assert result.report["verify"]["ok"]
    assert result.report["rewritten_count"] >= 3


def test_revision_ids_unique(hell, tmp_path):
    out = tmp_path / "out.docx"
    process(str(hell), str(out), Options())
    pkg = DocxPackage.open(str(out))
    root = pkg.xml(DOCUMENT)
    ids = []
    for tag in (W_INS, W_DEL):
        for el in root.iter(tag):
            ids.append(el.get(f"{{{W}}}id"))
    assert ids, "expected revision marks"
    assert len(ids) == len(set(ids)), "revision ids must be unique"


def test_del_contains_only_deltext(hell, tmp_path):
    out = tmp_path / "out.docx"
    process(str(hell), str(out), Options())
    pkg = DocxPackage.open(str(out))
    root = pkg.xml(DOCUMENT)
    for deletion in root.iter(W_DEL):
        for t in deletion.iter(W_T):
            raise AssertionError("w:t is invalid inside w:del; use w:delText")
        for _ in deletion.iter(W_DELTEXT):
            pass


def test_clean_mode_matches_accept_all(hell, tmp_path):
    """Accepting all revisions must yield the same visible text as direct mode."""
    rev = tmp_path / "rev.docx"
    clean = tmp_path / "clean.docx"
    process(str(hell), str(rev), Options(mode="revision"))
    process(str(hell), str(clean), Options(mode="clean"))

    def visible(path):
        pkg = DocxPackage.open(str(path))
        return "".join(t.text or "" for t in pkg.xml(DOCUMENT).iter(W_T))

    assert visible(rev) == visible(clean)


def test_report_mode_writes_nothing(hell, tmp_path):
    out = tmp_path / "never.docx"
    result = process(str(hell), str(out), Options(mode="report"))
    assert result.output_path is None
    assert not out.exists()


def test_analyze_detects_issues(hell):
    report = analyze(str(hell))
    assert report["issues"]["markdown_leaks"] >= 1
    assert report["issues"]["invisible_chars"] >= 3
    assert report["issues"]["soft_line_breaks"] >= 3
    assert report["verdict"]


def test_reference_entries_are_never_rewritten(hell, tmp_path):
    out = tmp_path / "out.docx"
    result = process(str(hell), str(out), Options())
    for para in result.report["paragraphs"]:
        if para["kind"] == "reference":
            assert para["rewritten"] is False
