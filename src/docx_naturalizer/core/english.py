"""English content rules for the lite edition.

The Chinese engine is built around full-width punctuation and Chinese function
words; English needs its own sentence splitter (abbreviations!), its own opener
list and its own split seams.  All of it stays rule-based: delete formulaic
openers, split long sentences at safe coordination seams — never paraphrase.

Whole-text detection is deliberately conservative: only text with (almost) no
CJK characters takes this path, so mixed Chinese documents keep the Chinese
engine.
"""

from __future__ import annotations

import re

_CJK = re.compile(r"[\u4e00-\u9fff]")
_LATIN = re.compile(r"[A-Za-z]")

# Formulaic openers that carry no information.  Matched case-insensitively,
# requiring the trailing comma.
OPENERS: tuple[str, ...] = (
    "in conclusion",
    "in summary",
    "to sum up",
    "overall",
    "it is worth noting that",
    "it should be noted that",
    "it is important to note that",
    "notably",
    "moreover",
    "furthermore",
    "in addition",
    "additionally",
    "besides",
    "in today's society",
    "in today’s society",
    "last but not least",
    "first and foremost",
    "as we all know",
    "needless to say",
)

_OPENER_RX = tuple(
    re.compile(r"(?<![A-Za-z])" + re.escape(op) + r"\s*,\s*", re.IGNORECASE) for op in OPENERS
)

# Coordinate seams that can become a sentence break without changing meaning.
#   (seam text, keep the connector in the tail, connector when kept)
_SEAMS: tuple[tuple[str, str], ...] = (
    ("; ", ""),
    (", and ", ""),
    (", but ", "But "),
    (", yet ", "Yet "),
    (", so ", "So "),
)

# Tokens that end with a period but do not end a sentence.
_ABBREV = {
    "et al", "e.g", "i.e", "fig", "figs", "dr", "mr", "mrs", "ms", "prof",
    "vs", "etc", "no", "vol", "pp", "p", "cf", "al", "inc", "ltd", "st",
}

# "It is worth noting that X" carries no information but has no trailing comma.
_THAT_RX = re.compile(
    r"(?<![A-Za-z])(?:it is worth noting|it is worth mentioning|it is important to note|it should be noted) that\s+",
    re.IGNORECASE,
)

# After removing an opener the next word may be lowercase; fix only at sentence
# starts and never for abbreviations that legitimately begin a sentence.
_CAP_FIX = re.compile(r"(^|[.!?]\s+)([a-z])(?=[a-z])")
_NO_CAP = {"e", "i"}
_SENT_END = re.compile(r"[.!?][\"'”’)\]]*\s+")


def is_english(text: str) -> bool:
    """True when the paragraph is English enough to use the English engine."""
    letters = len(_LATIN.findall(text))
    if letters < 20:
        return False
    return letters > len(_CJK.findall(text)) * 3


def split_sentences(text: str) -> list[str]:
    """English sentence splitter with abbreviation and initial protection."""
    parts: list[str] = []
    start = 0
    for m in _SENT_END.finditer(text):
        head = text[start:m.start()]
        chunk = text[start:m.end()]
        last = re.search(r"([A-Za-z][A-Za-z.]+)$", head)
        if last:
            token = last.group(1).rstrip(".").lower()
            # single initials ("J. Smith") and known abbreviations stay attached
            if token in _ABBREV or len(token) == 1:
                continue
        nxt = text[m.end():m.end() + 1]
        if nxt and not (nxt.isupper() or nxt in "\"'‘“(["):
            continue
        if chunk.strip():
            parts.append(chunk.strip())
            start = m.end()
    tail = text[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def strip_openers(text: str) -> tuple[str, list[dict]]:
    """Delete formulaic openers at the paragraph start and after sentence ends."""
    out = text
    changes: list[dict] = []
    for _ in range(4):
        before = out
        for rx in _OPENER_RX:
            new = rx.sub("", out, count=1)
            if new != out:
                changes.append(
                    {"rule": "remove_filler", "detail": "删除段首/句首套话",
                     "before": out[:40], "after": new[:40]}
                )
                out = new
        new = _THAT_RX.sub("", out)
        if new != out:
            changes.append(
                {"rule": "remove_filler", "detail": "删除 that 从句套话",
                 "before": out[:40], "after": new[:40]}
            )
            out = new
        # after a sentence end: "... x. Moreover, y" -> "... x. y"
        for op in OPENERS:
            rx = re.compile(r"(?<=[.!?])\s+" + re.escape(op) + r"\s*,\s*", re.IGNORECASE)
            new = rx.sub(" ", out)
            if new != out:
                changes.append(
                    {"rule": "remove_filler", "detail": "删除句首套话",
                     "before": out[:40], "after": new[:40]}
                )
                out = new
        if out == before:
            break
    out = _CAP_FIX.sub(lambda m: m.group(1) + m.group(2).upper(), out)
    return out, changes


def split_long(sentence: str, max_len: int) -> list[str]:
    """Split one long English sentence at the first safe coordinate seam."""
    if len(sentence) <= max_len:
        return [sentence]
    for seam, connector in _SEAMS:
        idx = sentence.find(seam)
        if idx < 20 or idx > len(sentence) - 20:
            continue
        head = sentence[:idx].rstrip()
        if head.endswith(","):
            continue
        tail = sentence[idx + len(seam):].strip()
        if not tail:
            continue
        # don't split inside an open quotation or parenthesis
        if head.count("(") > head.count(")") or head.count("“") > head.count("”"):
            continue
        if connector:
            tail = connector + tail
        else:
            tail = tail[:1].upper() + tail[1:]
        return [head + ".", tail]
    return [sentence]


def rewrite(text: str, max_len: int) -> tuple[str, list[dict]]:
    """Apply the English lite rules.  Returns (new_text, changes)."""
    changes: list[dict] = []
    body, opener_changes = strip_openers(text)
    changes.extend(opener_changes)
    if not max_len:
        return body, changes

    rebuilt: list[str] = []
    for sent in split_sentences(body):
        rebuilt.extend(split_long(sent, max_len))
    if len(rebuilt) > 1:
        new_body = " ".join(rebuilt)
        if new_body != body:
            changes.append(
                {"rule": "split_long_sentence", "detail": "拆分超长句",
                 "before": body[:40], "after": new_body[:40]}
            )
            body = new_body
    return body, changes
