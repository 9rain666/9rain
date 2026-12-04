"""Post-processing for model output.

The 1.7B model rewrites well but has two reliable defects measured on real
paragraphs:

* it drops the comma after enumerators ("首先图像分类" instead of "首先，图像分类");
* it strips the spacing between Chinese and Latin/numeric tokens
  ("使用ResNet-18作为" instead of "使用 ResNet-18 作为"), undoing our format layer.

Both are mechanical, so rules fix them deterministically after the model runs.
"""

from __future__ import annotations

import re

# Enumerator at a sentence start that lost its comma.
_ENUM_NO_COMMA = re.compile(r"(^|[。！？；])(首先|其次|再次|最后|第一|第二|第三)(?=[\u4e00-\u9fff])")

# Chinese <-> Latin/digit boundaries.
_CN_THEN_LATIN = re.compile(r"([\u4e00-\u9fff])([A-Za-z0-9])")
_LATIN_THEN_CN = re.compile(r"([A-Za-z0-9])([\u4e00-\u9fff])")

# Collapse the spaces we may have introduced twice.
_DOUBLE_SPACE = re.compile(r" {2,}")
_SPACE_BEFORE_PUNCT = re.compile(r" ([，。、；：！？）】」』])")
_SPACE_AFTER_OPEN = re.compile(r"([（【「『]) ")


def postprocess(text: str) -> str:
    """Fix the deterministic defects of the model output."""
    if not text:
        return text
    out = _ENUM_NO_COMMA.sub(r"\1\2，", text)
    out = _CN_THEN_LATIN.sub(r"\1 \2", out)
    out = _LATIN_THEN_CN.sub(r"\1 \2", out)
    out = _DOUBLE_SPACE.sub(" ", out)
    out = _SPACE_BEFORE_PUNCT.sub(r"\1", out)
    out = _SPACE_AFTER_OPEN.sub(r"\1", out)
    return out.strip()
