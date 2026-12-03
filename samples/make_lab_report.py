"""Generate a realistic 'AI-flavoured' lab report used for demos and manual QA.

The text below is deliberately written the way a chat model writes an
experimental report: uniform sentence length, stacked written connectives,
formulaic openers, markdown residue that survived a copy-paste, and a few
zero-width characters.  Running 9rain on it is the quickest way to see what the
tool does (and does not) change.
"""

from __future__ import annotations

import os

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

HERE = os.path.dirname(os.path.abspath(__file__))

TITLE = "基于卷积神经网络的图像分类实验报告"

ABSTRACT = (
    "随着人工智能技术的快速发展，深度学习在计算机视觉领域取得了显著的成果，"
    "值得注意的是，图像分类作为计算机视觉的基础任务之一，其研究具有重要的理论意义与应用价值。"
    "本文基于卷积神经网络，在 CIFAR-10 数据集上开展了一系列实验，"
    "**实验结果表明**，所提出的方法能够有效提升分类准确率，"
    "为相关研究提供了有价值的参考。"
)

KEYWORDS = "**关键词**：深度学习；图像分类；卷积神经网络；数据增强"

SECTIONS: list[tuple[str, list[str]]] = [
    (
        "1 引言",
        [
            "在当今社会，人工智能技术已经渗透到各个行业，其中计算机视觉的发展尤为迅速。"
            "首先，图像分类是计算机视觉的基础任务，其性能直接影响目标检测、语义分割等下游任务的效果；"
            "其次，传统的图像分类方法依赖于人工设计特征，泛化能力有限；"
            "最后，深度学习的兴起为图像分类提供了新的解决思路。",
            "此外，不难发现，卷积神经网络凭借其局部连接与权值共享的特性，"
            "在图像分类任务中展现出了强大的特征提取能力，"
            "相关研究已经在多个公开数据集上取得了超过人类水平的识别精度。",
        ],
    ),
    (
        "2 实验方法",
        [
            "本文采用文献研究法与实验分析法相结合的方式，通过对大量已有工作的梳理与对比，"
            "确定了网络结构、训练策略以及数据增强方案，"
            "并在此基础上设计了一套完整的实验流程，以期为后续研究提供可复现的参考。",
            "具体而言，实验采用 ResNet-18 作为骨干网络，输入图像统一缩放至 32×32，"
            "训练轮数为 200 轮，批大小为 128，初始学习率设置为 0.1，"
            "并在第 100 轮与第 150 轮分别将学习率衰减为原来的十分之一。\u200b",
            "数据增强方面，本文采用了随机裁剪、水平翻转以及颜色抖动三种策略，"
            "值得注意的是，颜色抖动的强度需要谨慎设置，过强的抖动会破坏图像的语义信息。",
        ],
    ),
    (
        "3 实验结果",
        [
            "实验结果表明，所提出的方法在 CIFAR-10 数据集上取得了 94.3% 的分类准确率，"
            "相比于基线模型提升了 2.1 个百分点，"
            "并且在不同随机种子下进行五次重复实验，准确率的标准差仅为 0.3%，"
            "说明模型具有较好的稳定性与鲁棒性\u200c。",
            "**表 1** 给出了不同方法在 CIFAR-10 上的对比结果。",
        ],
    ),
    (
        "4 讨论",
        [
            "值得注意的是，尽管所提出的方法取得了较好的效果，但仍然存在一些局限性，"
            "例如模型参数量较大、推理速度较慢，难以部署到移动端设备上。",
            "此外，本文的实验仅在一个数据集上进行，泛化能力仍有待进一步验证，"
            "未来的工作将从模型压缩与跨数据集迁移两个方面展开。",
        ],
    ),
    (
        "5 结论",
        [
            "综上所述，本文基于卷积神经网络对图像分类任务进行了系统的研究，"
            "通过合理的网络设计与训练策略，取得了较好的分类效果。"
            "总而言之，深度学习在图像分类领域仍具有广阔的研究空间，"
            "未来的研究可以进一步探索轻量化模型与自监督学习的结合。",
        ],
    ),
]

REFERENCES = [
    "[1] 张三. 卷积神经网络在图像分类中的应用[J]. 计算机学报, 2024, 47(3): 112-125.",
    "[2] 李四. 深度学习综述[J]. 自动化学报, 2023, 49(8): 1523-1540.",
    "[3] 王五. 数据增强方法研究[D]. 北京: 某大学, 2024.",
]


def build(path: str | None = None) -> str:
    path = path or os.path.join(HERE, "lab-report.docx")
    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "宋体"
    normal.font.size = Pt(10.5)
    from docx.oxml.ns import qn

    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run(TITLE)
    run.bold = True
    run.font.size = Pt(16)

    doc.add_heading("摘要", level=1)
    doc.add_paragraph(ABSTRACT)
    doc.add_paragraph(KEYWORDS)

    for heading, paragraphs in SECTIONS:
        doc.add_heading(heading, level=1)
        for text in paragraphs:
            doc.add_paragraph(text)

    doc.add_heading("参考文献", level=1)
    for ref in REFERENCES:
        doc.add_paragraph(ref)

    # A couple of empty paragraphs: the "空白行洪泛" that paste-from-chat produces.
    doc.add_paragraph("")
    doc.add_paragraph("")

    doc.save(path)
    return path


if __name__ == "__main__":
    print(build())
