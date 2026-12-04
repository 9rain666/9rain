"""Sentence-length shaping applied after a model rewrite.

Detection leans on rhythm as much as vocabulary.  The 1.7B model tends to keep
every sentence at 25-40 characters, so the burstiness (CV) barely moves and the
text still reads "AI".  Splitting the longest sentences and merging the
shortest ones raises the variance with rules we can reason about — no model.

Only Chinese is shaped; English documents never reach this path.
"""

from __future__ import annotations

import re

from .content import _inside_quote, _would_orphan
from .metrics import split_sentences

_CJK = re.compile(r"[\u4e00-\u9fff]")


def _split_once(sentence: str, max_len: int) -> list[str]:
    if len(sentence) <= max_len:
        return [sentence]
    mid = len(sentence) / 2
    best = -1
    best_d = 1e9
    for m in re.finditer("，", sentence):
        i = m.start()
        if i <= 10 or i >= len(sentence) - 10:
            continue
        if _inside_quote(sentence, i):
            continue
        head, tail = sentence[:i], sentence[i + 1:]
        if _would_orphan(head, tail):
            continue
        d = abs(i - mid)
        if d < best_d:
            best_d, best = d, i
    if best < 0:
        return [sentence]
    return [sentence[:best] + "。", sentence[best + 1:]]


def _merge_pair(a: str, b: str) -> str:
    return a.rstrip("。！？") + "，" + b


def shape(text: str, max_len: int = 32, min_len: int = 16, rounds: int = 12) -> str:
    """Push sentence lengths apart: split long ones, merge very short ones."""
    if not _CJK.search(text):
        return text
    sents = split_sentences(text)
    if len(sents) < 2:
        return text

    for _ in range(rounds):
        lengths = [len(s) for s in sents]
        longest = max(range(len(sents)), key=lambda i: lengths[i])
        if lengths[longest] > max_len:
            parts = _split_once(sents[longest], max_len)
            if len(parts) == 2:
                sents[longest:longest + 1] = parts
                continue
        if len(sents) > 2:
            pairs = [
                (lengths[i] + lengths[i + 1], i)
                for i in range(len(sents) - 1)
                if lengths[i] < min_len and lengths[i + 1] < min_len
            ]
            if pairs:
                _, i = min(pairs)
                sents[i:i + 2] = [_merge_pair(sents[i], sents[i + 1])]
                continue
        break
    return "".join(sents)
