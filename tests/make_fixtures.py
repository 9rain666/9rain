"""Build a deliberately nasty .docx used as the regression corpus.

The sample contains everything a real thesis contains and a naive rewriter
breaks: heading levels, a hyperlink, an inline image, a merged-cell table, an
OMML formula, a caption, a bibliography entry, markdown leakage, zero-width
characters, soft line breaks and stacked AI connectives.
"""

from __future__ import annotations

import os
import struct
import zlib

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.abspath(os.path.join(HERE, "..", "samples"))


def tiny_png(width: int = 16, height: int = 16, color: tuple[int, int, int] = (70, 120, 200)) -> bytes:
    r, g, b = color
    raw = b"".join(b"\x00" + bytes([r, g, b]) * width for _ in range(height))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def add_hyperlink(paragraph, url: str, text: str) -> None:
    part = paragraph.part
    r_id = part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)
    from docx.oxml import OxmlElement

    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)
    run = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "0563C1")
    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    rpr.append(color)
    rpr.append(underline)
    run.append(rpr)
    t = OxmlElement("w:t")
    t.text = text
    run.append(t)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def add_omml(paragraph, latex_like: str) -> None:
    """Insert a minimal m:oMathPara so the document exercises the math freeze path."""
    from docx.oxml import OxmlElement

    math_para = OxmlElement("m:oMathPara")
    omath = OxmlElement("m:oMath")
    run = OxmlElement("m:r")
    t = OxmlElement("m:t")
    t.text = latex_like
    run.append(t)
    omath.append(run)
    math_para.append(omath)
    paragraph._p.append(math_para)


def add_zero_width(paragraph, text: str) -> None:
    run = paragraph.add_run(text)
    run.font.size = Pt(10.5)
    return run


def build(path: str | None = None) -> str:
    os.makedirs(SAMPLES, exist_ok=True)
    path = path or os.path.join(SAMPLES, "hell.docx")
    png = os.path.join(SAMPLES, "tiny.png")
    with open(png, "wb") as fh:
        fh.write(tiny_png())

    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "宋体"
    normal.font.size = Pt(10.5)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    doc.add_heading("第一章 绪论", level=1)

    p = doc.add_paragraph()
    p.add_run("**研究背景**：").bold = True
    p.add_run(
        "随着人工智能技术的快速发展，大语言模型在文本生成领域展现出了强大的能力，"
        "值得注意的是，其在学术写作中的应用也日益广泛。"
    )

    p = doc.add_paragraph()
    p.add_run(
        "首先，AI 生成文本具有效率高的特点；其次，其在语言表达上较为规范；最后，"
        "其也存在一些明显的问题，例如句式单一、段落结构模板化。"
    )

    p = doc.add_paragraph()
    p.add_run("综上所述，").bold = False
    p.add_run(
        "本文旨在探讨 AI 生成文本的痕迹特征，并提出相应的清洗与改写策略，"
        "相关研究可参见文献[1]与文献[2]，具体方法见")
    add_hyperlink(p, "https://example.org/paper.pdf", "示例论文")
    p.add_run("。")

    p = doc.add_paragraph()
    p.add_run("此外，不难发现，许多学生在使用 AI 辅助写作后，直接复制粘贴到 Word 中，")
    p.add_run("导致出现了大量的格式问题\u200b，例如零宽字符\u200c、多余空格\u00a0以及")
    p.add_run("异常段落标记。\u200d")
    p.add_run("\n这些软换行\n常常把一段文字\n拆成很多行\n")

    p = doc.add_paragraph()
    p.add_run("图 1  AI 文本痕迹示意图")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    p = doc.add_paragraph()
    p.add_run("下面是一张图片：")
    p.add_run().add_picture(png, width=Inches(1.2))

    doc.add_heading("1.1 研究方法", level=2)
    p = doc.add_paragraph(
        "本文采用文献研究法与案例分析法相结合的方式，通过对大量样本的观察与统计，"
        "归纳出 AI 生成文本在句式长度、连接词使用频率以及段落结构等方面的典型特征，"
        "并在此基础上设计了一套规则化的清洗流程，以期为相关研究提供参考。"
    )

    p = doc.add_paragraph()
    p.add_run("公式如下：")
    p2 = doc.add_paragraph()
    add_omml(p2, "E = mc²")

    table = doc.add_table(rows=3, cols=3)
    table.style = "Table Grid"
    hdr = table.rows[0].cells
    hdr[0].text = "指标"
    hdr[1].text = "AI 文本"
    hdr[2].text = "人类文本"
    for i, (a, b, c) in enumerate(
        [("平均句长", "28.4", "21.7"), ("连接词密度", "18.2", "9.6")], start=1
    ):
        cells = table.rows[i].cells
        cells[0].text = a
        cells[1].text = b
        cells[2].text = c
    table.rows[1].cells[1].merge(table.rows[1].cells[2])

    doc.add_heading("参考文献", level=1)
    for i, ref in enumerate(
        [
            "[1] 张三. 人工智能与学术写作[J]. 现代教育技术, 2025, 35(4): 12-19.",
            "[2] 李四. 大语言模型文本特征研究[D]. 北京: 某大学, 2025.",
        ],
        start=1,
    ):
        doc.add_paragraph(ref)

    doc.core_properties.author = "AI Assistant"
    doc.core_properties.last_modified_by = "ChatGPT"
    doc.save(path)
    return path


if __name__ == "__main__":
    print(build())
