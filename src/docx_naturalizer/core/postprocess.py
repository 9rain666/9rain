"""Post-processing for model output.

The 1.7B model has two reliable defects measured on real paragraphs:

* it drops the comma after enumerators ("首先图像分类" instead of "首先，图像分类");
* it strips the spacing between Chinese and Latin/numeric tokens
  ("使用ResNet-18作为" instead of "使用 ResNet-18 作为"), undoing our format layer.

The first must be **guided by the original text**: a bare regex cannot tell an
enumerator ("首先，") from an ordinal ("第一作者", "第三章", "最后一行"), and
guessing inserts commas into perfectly good words.  The second is applied only
when the original paragraph itself uses CN<->Latin spacing.
"""

from __future__ import annotations

import re

_ENUMERATORS = ("首先", "其次", "再次", "最后", "第一", "第二", "第三")

# Chinese <-> Latin/digit boundaries.
_CN_THEN_LATIN = re.compile(r"(?<![图表第卷页章节])([\u4e00-\u9fff])([A-Za-z0-9])")
_LATIN_THEN_CN = re.compile(r"([A-Za-z0-9])([\u4e00-\u9fff])")

# Does this paragraph use the "使用 ResNet" spacing convention at all?
_USES_SPACING = re.compile(r"[\u4e00-\u9fff] [A-Za-z0-9]|[A-Za-z0-9] [\u4e00-\u9fff]")

# Collapse the spaces we may have introduced twice.
_DOUBLE_SPACE = re.compile(r" {2,}")
_SPACE_BEFORE_PUNCT = re.compile(r" ([，。、；：！？）】」』])")
_SPACE_AFTER_OPEN = re.compile(r"([（【「『]) ")


# The 1.7B model keeps these even when told not to.  In the model path we can be
# aggressive: an enumerator at the start of a paragraph, or the classic
# "随着…的快速发展，" scaffolding, is pure template and adds nothing.
# Enumerators that survived mid-paragraph ("…。其次，…").
_TEMPLATE_MID = re.compile(r"(?<=[。！？])(?:首先|其次|再次|再者|最后|第一|第二|第三|第四|第五)，\s*")
_TEMPLATE_OPENERS = (
    re.compile(r"^(?:首先|其次|再次|再者|最后|第一|第二|第三|第四|第五)，\s*"),
    re.compile(r"^(?:随着|伴随着)[^，。]{2,40}的(?:快速发展|迅速发展|迅猛发展|不断进步|快速普及|日益普及|广泛应用)，\s*"),
)
def _restore_enum_commas(text: str, original: str) -> str:
    """Put back the enumerator commas the model dropped, using the original."""
    out = text
    for word in _ENUMERATORS:
        if f"{word}，" not in original:
            continue
        # Only touch positions where the comma is missing (next char is CJK).
        out = re.sub(rf"{word}(?=[\u4e00-\u9fff])", f"{word}，", out)
    return out


def _strip_openers(text: str) -> str:
    """The model happily keeps "综上所述" / "在当今社会" — delete them, like rules do."""
    from .content import _FILLERS, _SENT_FILLERS

    out = text
    for _ in range(4):
        before = out
        for rx in _FILLERS:
            out = rx.sub("", out, count=1)
        for rx in _SENT_FILLERS:
            out = rx.sub("", out)
        if out == before:
            break
    return out

def postprocess(text: str, original: str | None = None) -> str:
    """Fix the deterministic defects of the model output."""
    if not text:
        return text

    out = text
    if original:
        # Strip enumerator/template openers first: restoring their commas would
        # just make them survive the removal ("再次说明" -> "再次，说明").
        for rx in _TEMPLATE_OPENERS:
            out = rx.sub("", out, count=1)
        out = _TEMPLATE_MID.sub("", out)
        out = _strip_openers(out)

    if not original or _USES_SPACING.search(original):
        out = _CN_THEN_LATIN.sub(r"\1 \2", out)
        out = _LATIN_THEN_CN.sub(r"\1 \2", out)

    out = _DOUBLE_SPACE.sub(" ", out)
    out = _SPACE_BEFORE_PUNCT.sub(r"\1", out)
    out = _SPACE_AFTER_OPEN.sub(r"\1", out)
    return out.strip()
