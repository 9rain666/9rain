"""Text metrics used by both the rewriter and the health report.

The feature set is deliberately explicit and inspectable: every number the tool
shows the user can be recomputed by hand from the paragraph text.
"""

from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field

_SENT_END = "。！？!?"
_OPEN = "（(【[{「『“\"'"
_CLOSE = "）)】]}」』”\"'"
_QUOTE_OPEN = "「『“\"'"
_QUOTE_CLOSE = "」』”\"'"

# Written-register connectives that LLMs over-use (10-gram style leakage is
# harder to compute but this is the cheap, explainable proxy).
AI_CONNECTIVES = (
    "首先", "其次", "再次", "最后", "综上所述", "综上", "总而言之", "总的来说",
    "值得注意的是", "不难发现", "显而易见", "毋庸置疑", "众所周知", "此外",
    "与此同时", "进而", "从而", "因此", "并且", "一方面", "另一方面",
)

HUMAN_CONNECTIVES = ("但是", "不过", "可是", "其实", "毕竟", "所以", "因为", "结果")

AI_FRAMES = (
    re.compile(r"不仅.{0,40}?而且"),
    re.compile(r"不仅.{0,40}?更"),
    re.compile(r"不是.{0,40}?而是"),
    re.compile(r"既.{0,20}?又"),
    re.compile(r"一方面.{0,60}?另一方面"),
)

# English connectives that signal template prose (used only for English text).
_EN_AI_CONNECTIVES = (
    "in conclusion", "moreover", "furthermore", "in addition", "additionally",
    "it is worth noting", "overall", "in today's society", "notably",
    "last but not least", "first and foremost",
)
_CJK = re.compile(r"[\u4e00-\u9fff]")
_CITATION = re.compile(r"[\[［]\s*\d{1,3}(?:\s*[-,，]\s*\d{1,3})*\s*[\]］]")
_FIGREF = re.compile(r"(图|表|Figure|Table|Fig\.?)\s*[0-9一二三四五六七八九十]{1,3}([-—.．][0-9]{1,3})?")


def split_sentences(text: str) -> list[str]:
    """Split prose into sentences; English text uses its own splitter."""
    if not _CJK.search(text):
        from .english import split_sentences as split_en

        return split_en(text)
    sentences: list[str] = []
    buf: list[str] = []
    depth = 0
    quote = False
    for ch in text:
        buf.append(ch)
        if ch in _OPEN and ch not in _QUOTE_OPEN:
            depth += 1
        elif ch in _CLOSE and ch not in _QUOTE_CLOSE:
            depth = max(0, depth - 1)
        elif ch in _QUOTE_OPEN:
            quote = not quote
        elif ch in _QUOTE_CLOSE:
            quote = not quote
        elif ch in _SENT_END and depth == 0 and not quote:
            sentences.append("".join(buf))
            buf = []
    tail = "".join(buf)
    if tail.strip():
        sentences.append(tail)
    return [s for s in (x.strip() for x in sentences) if s]


def sentence_lengths(text: str) -> list[int]:
    return [len(re.sub(r"\s+", "", s)) for s in split_sentences(text)]


def chinese_char_count(text: str) -> int:
    return len(_CJK.findall(text))


def burstiness(lengths: list[int]) -> dict[str, float]:
    if len(lengths) < 2:
        return {"cv": 0.0, "adjacent_diff": 0.0, "mean": float(lengths[0]) if lengths else 0.0, "stdev": 0.0}
    mean = statistics.fmean(lengths)
    stdev = statistics.pstdev(lengths)
    adj = statistics.fmean(abs(b - a) for a, b in zip(lengths, lengths[1:]))
    return {
        "cv": stdev / mean if mean else 0.0,
        "adjacent_diff": adj,
        "mean": mean,
        "stdev": stdev,
    }


def connective_density(text: str) -> dict[str, float]:
    cjk = chinese_char_count(text)
    # English has no CJK chars; use word count so the density stays meaningful.
    chars = cjk if cjk else max(1, len(text.split()))
    ai = sum(text.count(w) for w in AI_CONNECTIVES)
    human = sum(text.count(w) for w in HUMAN_CONNECTIVES)
    if not cjk:
        lowered = text.lower()
        ai = sum(lowered.count(w) for w in _EN_AI_CONNECTIVES)
    return {
        "ai_connectives": ai,
        "human_connectives": human,
        "ai_per_kchars": ai * 1000 / chars,
        "human_per_kchars": human * 1000 / chars,
    }


def ai_frame_hits(text: str) -> int:
    return sum(len(r.findall(text)) for r in AI_FRAMES)


@dataclass
class Health:
    chars: int = 0
    sentences: int = 0
    mean_len: float = 0.0
    stdev_len: float = 0.0
    cv: float = 0.0
    adjacent_diff: float = 0.0
    ai_connectives: int = 0
    human_connectives: int = 0
    ai_per_kchars: float = 0.0
    frames: int = 0
    citations: int = 0
    figrefs: int = 0
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "chars": self.chars,
            "sentences": self.sentences,
            "mean_len": round(self.mean_len, 1),
            "stdev_len": round(self.stdev_len, 1),
            "cv": round(self.cv, 3),
            "adjacent_diff": round(self.adjacent_diff, 1),
            "ai_connectives": self.ai_connectives,
            "human_connectives": self.human_connectives,
            "ai_per_kchars": round(self.ai_per_kchars, 2),
            "frames": self.frames,
            "citations": self.citations,
            "figrefs": self.figrefs,
        }


def measure(text: str) -> Health:
    lengths = sentence_lengths(text)
    b = burstiness(lengths)
    c = connective_density(text)
    return Health(
        chars=chinese_char_count(text) or len(re.sub(r"\s+", "", text)),
        sentences=len(lengths),
        mean_len=b["mean"],
        stdev_len=b["stdev"],
        cv=b["cv"],
        adjacent_diff=b["adjacent_diff"],
        ai_connectives=int(c["ai_connectives"]),
        human_connectives=int(c["human_connectives"]),
        ai_per_kchars=c["ai_per_kchars"],
        frames=ai_frame_hits(text),
        citations=len(_CITATION.findall(text)),
        figrefs=len(_FIGREF.findall(text)),
    )


def citations(text: str) -> list[str]:
    return [m.group(0) for m in _CITATION.finditer(text)]


def figrefs(text: str) -> list[str]:
    # Normalise internal whitespace: "图 1" and "图1" are the same reference.
    return [re.sub(r"\s+", "", m.group(0)) for m in _FIGREF.finditer(text)]
