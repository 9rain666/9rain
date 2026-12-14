"""Regression tests. These encode the invariants the tool promises to the user."""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

import pytest
from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from docx_naturalizer.core.classify import Kind, StyleMap, assign_kinds  # noqa: E402
from docx_naturalizer.core.content import ContentConfig, rewrite_paragraph
from docx_naturalizer.core.postprocess import postprocess  # noqa: E402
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


# ------------------------------------------------ split-safety regressions

def test_no_split_after_lead_in_verb():
    text = "研究结果表明，所提出的方法能够有效提升分类准确率。"
    result = rewrite_paragraph(text, ContentConfig(max_sentence_len=10))
    assert "研究结果表明。" not in result.text


def test_no_split_after_quote_lead_in():
    text = "公司首席执行官在今天上午召开的内部会议上明确表示，测试计划将推迟到下个季度。"
    result = rewrite_paragraph(text, ContentConfig(max_sentence_len=10))
    assert "表示。" not in result.text


def test_no_split_on_subordinate_clause():
    text = "由于近年来极端天气事件发生频率明显上升，各地都在加快推进防灾基础设施建设。"
    result = rewrite_paragraph(text, ContentConfig(max_sentence_len=10))
    assert "明显上升。" not in result.text


def test_no_split_inside_correlative_pair():
    text = "这项改革不仅能够提升基层政务服务的整体效率，而且大幅减少了企业和群众办事需要重复提交的材料数量。"
    result = rewrite_paragraph(text, ContentConfig(max_sentence_len=10))
    assert "效率。而且" not in result.text


def test_no_split_after_prepositional_phrase():
    text = "本文通过对大量已有工作的梳理与对比，确定了网络结构、训练策略以及数据增强方案。"
    result = rewrite_paragraph(text, ContentConfig(max_sentence_len=10))
    assert "对比。" not in result.text


def test_no_split_inside_quotation():
    text = (
        "公司发言人在季度业绩发布会上郑重表示：“本年度董事会审议通过的既定经营目标与利润分配方案必须按期完成，"
        "但是具体的推进节奏与资源配置方式可以由各业务团队灵活把握。”"
    )
    result = rewrite_paragraph(text, ContentConfig(max_sentence_len=10))
    assert "按期完成。" not in result.text


def test_no_split_when_correlative_pair_is_far_apart():
    text = (
        "这项历时三年、投入大量人力物力的重大科研项目不仅需要对现有理论体系进行全面而深入的梳理、"
        "对海量实验数据进行严格的清洗与交叉验证、对各关键环节的技术路线进行反复而充分的论证与优化，"
        "而且还需要在成果转化阶段与多家企业开展深度合作。"
    )
    result = rewrite_paragraph(text, ContentConfig(max_sentence_len=10))
    assert "。而且" not in result.text


def test_no_split_after_long_prepositional_phrase():
    text = (
        "通过在全国十余个省市开展的大规模用户访谈、与三十多位行业资深专家的多轮深度讨论，"
        "以及对过去五年历史运营数据的系统性回溯分析，我们发现用户的实际需求远比最初设想的要复杂。"
    )
    result = rewrite_paragraph(text, ContentConfig(max_sentence_len=10))
    assert "回溯分析。" not in result.text


# ------------------------------------------------ model post-processing

def test_postprocess_strips_enumerators_in_model_path():
    original = "首先，图像分类是基础。其次，深度学习很重要。"
    model_out = "首先，图像分类是基础。其次，深度学习很重要。"
    fixed = postprocess(model_out, original)
    assert "首先" not in fixed
    assert "其次" not in fixed


def test_postprocess_never_touches_ordinals():
    # "第一作者" must not become "第一，作者"
    original = "第一作者是张三，第三章讨论结果，最后一行是结论。"
    assert postprocess(original, original) == original


def test_postprocess_restores_cn_en_spacing():
    original = "使用 ResNet-18 作为骨干网络，输入图像缩放到 32×32。"
    out = postprocess("使用ResNet-18作为骨干网络，输入图像缩放到32×32。", original)
    assert "使用 ResNet-18 作为" in out
    assert "缩放到 32×32" in out


def test_postprocess_keeps_document_without_spacing():
    original = "第100轮学习率降为0.1，使用ResNet18。"
    out = postprocess("第100轮学习率降为0.1，使用ResNet18。", original)
    assert "第100轮" in out
def test_sentence_initial_filler_removed():
    text = "短视频迅速普及。值得注意的是，它影响了学习专注力。"
    out = rewrite_paragraph(text, ContentConfig()).text
    assert "值得注意的是" not in out


def test_postprocess_strips_model_kept_openers():
    original = "综上所述，本文认为该方法有效。在当今社会，这一点很重要。"
    model_out = "综上所述，本文认为该方法有效。在当今社会，这一点很重要。"
    out = postprocess(model_out, original)
    assert "综上所述" not in out
    assert "在当今社会" not in out
# ------------------------------------------------ english rules

def test_english_openers_removed():
    text = "In conclusion, AI matters. It is worth noting that it is useful."
    out = rewrite_paragraph(text, ContentConfig()).text
    assert out == "AI matters. It is useful."


def test_english_long_sentence_split_at_but():
    text = (
        "This approach is simple, but it ignores the fact that the model was trained on a "
        "narrow dataset, so the results may not generalise to other domains."
    )
    out = rewrite_paragraph(text, ContentConfig(max_sentence_len=60)).text
    assert "simple." in out
    assert "But it ignores" in out


def test_english_abbreviation_does_not_end_a_sentence():
    from docx_naturalizer.core.english import split_sentences as en_split

    text = "Smith et al. (2020) showed this. It works well."
    assert len(en_split(text)) == 2


def test_english_metrics_are_not_zero():
    from docx_naturalizer.core.metrics import measure

    h = measure("This is a short sentence. This one is a little bit longer than the first one.")
    assert h.chars > 0
    assert h.sentences == 2
    assert h.cv > 0
def test_figrefs_ignore_internal_spacing():
    from docx_naturalizer.core.metrics import figrefs

    assert figrefs("见图1和表 2") == figrefs("见图 1 和表2")


def test_postprocess_does_not_space_figure_numbers():
    out = postprocess("见图1和表2，第3章。", "见图1和表2，第3章。")
    assert "图1" in out and "表2" in out and "第3章" in out

def test_long_caption_with_source_note_is_caption(tmp_path):
    from docx import Document
    from docx_naturalizer.core.pipeline import Options, process

    doc = Document()
    doc.add_paragraph(
        "图2  Pine HC与RF HC的微观结构与孔结构表征（a,b）HRTEM及结构精修；（c）SAXS平均孔径；"
        "（d）真密度—闭孔体积关系；（e）BET比表面积与孔径分布。原图：Chen et al., 2026, "
        "Natl. Sci. Rev., Fig. 3，PDF p.4[2]"
    )
    src = tmp_path / "cap.docx"
    doc.save(str(src))
    out = tmp_path / "cap-out.docx"
    result = process(str(src), str(out), Options(mode="revision"))
    para = result.report["paragraphs"][0]
    assert para["kind"] == "caption"
    assert para["rewritten"] is False


def test_model_block_skipped_when_figref_changes(monkeypatch, tmp_path):
    from docx import Document
    from docx_naturalizer.core import local_model
    from docx_naturalizer.core.pipeline import Options, process

    doc = Document()
    doc.add_paragraph("如图1所示，该方法能够显著提升分类准确率，并且在多个数据集上取得了良好效果。")
    src = tmp_path / "in.docx"
    doc.save(str(src))

    class FakeModel:
        gpu = False
        last_error = ""
        def rewrite(self, text):
            return "如图所示，该方法能够显著提升分类准确率，并且在多个数据集上取得了良好效果。"

    monkeypatch.setattr(local_model, "load_default", lambda: FakeModel())
    monkeypatch.setattr(local_model, "last_error", lambda: "")
    monkeypatch.setattr(local_model, "shutdown", lambda: None)

    out = tmp_path / "out.docx"
    result = process(str(src), str(out), Options(mode="clean", use_model=True))
    assert result.ok
    assert result.report["rewritten_count"] == 0
    assert any("图表编号" in x for x in result.report["rejected"])
