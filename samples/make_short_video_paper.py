"""Second demo document: a humanities/social-science course paper.

Different failure profile from ``lab-report.docx``:
* much denser formulaic openers ("在当今社会 / 随着… / 值得注意的是")
* a literature-review section with numeric citations that must survive
* soft line breaks inside a paragraph (paste-from-chat artefact)
* markdown headings and bold that never got converted
"""

from __future__ import annotations

import os

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt

HERE = os.path.dirname(os.path.abspath(__file__))

TITLE = "短视频平台对大学生学习行为的影响研究"

ABSTRACT = (
    "随着移动互联网技术的飞速发展，短视频平台已经成为大学生日常生活中不可或缺的一部分，"
    "值得注意的是，其对大学生的学习行为产生了深远的影响。"
    "本文采用问卷调查法，以某高校在校大学生为研究对象，系统分析了短视频使用时长、使用动机与学习投入之间的关系，"
    "**研究结果表明**，适度使用短视频对学习效率具有一定的促进作用，而过度使用则会显著降低学习投入水平，"
    "本研究对于引导大学生合理使用短视频具有重要的现实意义。"
)

KEYWORDS = "**关键词**：短视频；大学生；学习行为；媒介依赖"

BODY: list[tuple[str, list[str]]] = [
    (
        "1 引言",
        [
            "在当今社会，短视频平台凭借其碎片化、强刺激、低门槛的特点迅速占领了用户的注意力市场。"
            "首先，短视频的算法推荐机制能够精准捕捉用户的兴趣偏好，从而延长用户的停留时间；"
            "其次，短视频的内容形态高度碎片化，使得用户能够在极短的时间内获取信息；"
            "最后，短视频的社交属性进一步增强了用户的粘性。",
            "与此同时，大学生群体作为数字原住民，其对短视频的接受程度和使用频率均显著高于其他群体。"
            "不难发现，许多大学生在课堂、自习甚至就寝时间仍在使用短视频，"
            "这一现象引发了教育工作者与家长的广泛担忧。",
        ],
    ),
    (
        "2 文献综述",
        [
            "已有研究主要从媒介依赖、注意力分配与自我调节三个视角展开。"
            "有学者指出，媒介依赖会削弱个体的自我控制能力[1]；"
            "也有研究认为，适度的娱乐性使用有助于缓解学业压力[2]；"
            "此外，部分学者从自我调节的视角出发，强调了个体差异在媒介使用中的调节作用[3]。",
            "值得注意的是，上述研究多集中于西方样本，针对中国大学生群体的实证研究仍相对不足，"
            "这为本研究提供了切入点。",
        ],
    ),
    (
        "3 研究方法",
        [
            "本研究采用问卷调查法，于 2025 年 3 月至 4 月期间，"
            "通过线上问卷平台向某高校在校本科生发放问卷 500 份，回收有效问卷 468 份，有效回收率为 93.6%。",
            "问卷包含三个部分：一是基本信息，包括年级、专业与性别；"
            "二是短视频使用情况，包括日均使用时长、使用时段与主要动机；"
            "三是学习投入量表，采用成熟量表进行测量，内部一致性系数为 0.87。",
        ],
    ),
    (
        "4 结果与分析",
        [
            "数据分析结果表明，大学生日均短视频使用时长与学习投入之间存在显著的负相关关系，"
            "相关系数为 -0.32，且在不同年级之间呈现出一定的差异，"
            "其中大二年级学生的日均使用时长最长，学习投入水平相对较低\u200b。",
            "**表 1** 不同年级大学生的短视频使用时长与学习投入",
            "回归分析进一步显示，在控制了性别、专业与年级等变量之后，"
            "短视频使用时长对学习投入仍然具有显著的负向预测作用，"
            "标准化回归系数为 -0.28，说明短视频使用时长是影响学习投入的重要因素之一。",
        ],
    ),
    (
        "5 讨论",
        [
            "值得注意的是，本研究的发现与部分既有研究并不完全一致。"
            "一方面，有研究认为短视频使用与学业表现之间不存在显著关系，"
            "另一方面，也有研究发现了更为强烈的负向效应，"
            "这种差异可能与样本构成、测量工具以及文化背景的不同有关。",
            "此外，本研究还发现，使用动机在短视频使用与学习投入之间起到了部分中介作用，"
            "换言之，以娱乐消遣为主要动机的使用行为对学习投入的负面影响更为明显。",
        ],
    ),
    (
        "6 结论与建议",
        [
            "综上所述，短视频使用时长对大学生学习投入具有显著的负向影响，"
            "且这种影响在使用动机、年级等变量上表现出一定的差异。"
            "总而言之，短视频平台本身并无好坏之分，关键在于使用者能否建立合理的媒介使用习惯。",
            "基于上述结论，本文提出以下建议：一是高校应加强媒介素养教育，引导学生理性看待短视频；"
            "二是学生自身应增强自我调节能力，合理安排使用时间；"
            "三是家长与学校应形成合力，共同营造健康的数字环境。",
        ],
    ),
]

REFERENCES = [
    "[1] 陈某某. 媒介依赖理论视角下的短视频使用研究[J]. 新闻传播, 2024, 12(3): 45-52.",
    "[2] 刘某. 娱乐性媒介使用与学业压力关系研究[J]. 心理科学, 2023, 46(2): 210-218.",
    "[3] 赵某. 自我调节与数字媒介使用行为[J]. 教育研究, 2024, 45(6): 88-97.",
]


def build(path: str | None = None) -> str:
    path = path or os.path.join(HERE, "short-video-paper.docx")
    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "宋体"
    normal.font.size = Pt(10.5)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run(TITLE)
    run.bold = True
    run.font.size = Pt(16)

    doc.add_heading("摘要", level=1)
    doc.add_paragraph(ABSTRACT)
    doc.add_paragraph(KEYWORDS)

    for heading, paragraphs in BODY:
        doc.add_heading(heading, level=1)
        for text in paragraphs:
            doc.add_paragraph(text)

    doc.add_heading("参考文献", level=1)
    for ref in REFERENCES:
        doc.add_paragraph(ref)

    # A paragraph that was pasted with soft line breaks instead of real ones.
    doc.add_heading("附录：访谈摘录", level=1)
    p = doc.add_paragraph()
    run = p.add_run("受访者 A 表示：")
    run.add_break()
    run.add_text("我每天晚上睡前都会刷一会儿短视频，本来只想看十分钟，")
    run.add_break()
    run.add_text("结果一抬头就已经两个小时过去了，第二天上课特别困。")

    doc.add_paragraph("")
    doc.add_paragraph("")

    doc.save(path)
    return path


if __name__ == "__main__":
    print(build())
