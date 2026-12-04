"""Content layer: deterministic, rule-based "naturalisation" of body prose.

Design stance: **surgery on structure, not synonym swapping.**  Synonym
replacement makes text *more* machine-like because it preserves the underlying
template.  What actually reads as AI is: uniform sentence length, stacked
written connectives, formulaic openers ("首先/综上所述/值得注意的是"), and
parallel "not only … but also" frames.

So this module only does four things, all of them reversible and explainable:

1. delete high-confidence formulaic openers;
2. thin out over-used connectives;
3. split over-long sentences at a safe seam;
4. (optional) merge two adjacent very short sentences.

Every rule is pure ``str -> str`` so it can be unit-tested and diffed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .metrics import measure, split_sentences


@dataclass
class Change:
    rule: str
    detail: str
    before: str = ""
    after: str = ""

    def as_dict(self) -> dict:
        return {"rule": self.rule, "detail": self.detail}


@dataclass
class ContentConfig:
    remove_fillers: bool = True
    remove_enumerators: bool = False
    thin_connectives: bool = True
    split_long_sentences: bool = True
    merge_short_sentences: bool = False
    max_sentence_len: int = 55
    min_sentence_len: int = 12
    length_tolerance: float = 0.20  # reject a rewrite that changes length by more
    min_absolute_change: int = 22   # ... unless the absolute change is this small


@dataclass
class RewriteResult:
    text: str
    changes: list[Change] = field(default_factory=list)
    rejected: str = ""

    @property
    def ok(self) -> bool:
        return not self.rejected


# High-confidence AI openers: deleting them never loses information.
_FILLERS = (
    re.compile(r"^(?:综上所述|综上所言|综上|总而言之|总的来说|概而言之|总体而言)[，,]\s*"),
    re.compile(r"^(?:值得注意的是|需要注意的是|值得一提的是|不容忽视的是)[，,]\s*"),
    re.compile(r"^(?:不难发现|不难看出|显而易见|毋庸置疑|众所周知)[，,]\s*"),
    re.compile(r"^(?:与此同时|此外|另外|除此之外)[，,]\s*"),
    re.compile(r"^(?:在当今社会(?:中)?|在当今时代|在当下社会)[，,]\s*"),
)

# Structural enumerators: kept by default (real papers use them), removable on demand.
_ENUMERATORS = (
    re.compile(r"^(?:首先|其次|再次|最后|第一|第二|第三|第四)[，,]\s*"),
)

# Mid-sentence connective thinning: only the clearly redundant ones.
_THIN = (
    (re.compile(r"，并且(?=[\u4e00-\u9fff])"), "，"),
    (re.compile(r"，从而(?=[\u4e00-\u9fff])"), "，"),
    (re.compile(r"，进而(?=[\u4e00-\u9fff])"), "，"),
    (re.compile(r"，与此同时(?=[\u4e00-\u9fff])"), "，"),
)

_SEAM = ("；", "，并且", "，同时", "，此外", "，而且", "，因此", "，从而", "，但是")

# Mid-sentence parenthetical filler: always redundant, deleting it never loses
# information and noticeably de-templates the prose.
# The same openers also appear at a sentence boundary ("…。值得注意的是，").
# Anchor-^ patterns miss those, and in AI text that is where most of them are.
_SENT_FILLERS = tuple(re.compile(r"(?<=[。！？])" + rx.pattern[1:]) for rx in _FILLERS)
_MID_FILLERS = (
    re.compile(r"，(?:值得注意的是|需要注意的是|值得一提的是|不难发现|不难看出|不可否认的是)[，,]"),
    re.compile(r"，(?:众所周知|毋庸置疑)[，,]"),
)

# A split is only safe when both halves can stand alone.  Four guards encode
# the four ways a cut produces a fragment instead of a sentence:
#   1. a lead-in verb ("研究结果表明"/"他表示") left without its content
#   2. a subordinate clause ("由于…"/"随着…") left without its main clause
#   3. one half of a correlative pair ("不仅…而且"/"不是…而是") separated
#   4. a prepositional phrase ("通过对…的对比") left dangling
_VERB_START = re.compile(
    r"^(确定|提出|设计|构建|采用|实现|验证|分析|研究|发现|表明|显示|证明|说明|"
    r"导致|使得|提高|降低|提升|减少|增加|形成|完成|得到|取得|"
    r"可以|能够|可见|看出|认为|觉得|知道|希望|建议|需要|应当|可能)"
)
_PREP_HEAD = re.compile(
    r"(通过|根据|基于|对于|关于|针对|随着|由于|为了|鉴于)[^。]{0,100}$"
)

# "研究结果表明"/"数据显示"/"他表示" must keep their content in the same sentence.
_LEAD_IN_END = re.compile(
    r"(表明|显示|发现|指出|说明|证明|认为|提出|强调|证实|揭示|看出|可见|"
    r"表示|称|写道|问道|坦言|声称|透露|回应)$"
)

# A subordinate clause that opens the sentence needs its main clause.
_SUBORDINATE_HEAD = re.compile(r"^(由于|因为|鉴于|既然|随着|为了|尽管|虽然|如果|假如|一旦|当)")

# Correlative pairs must stay in one sentence.  The window is generous because a
# pair can straddle a long enumeration ("不仅……A、B、C……，而且……").
_PAIRED_HEAD = re.compile(r"(不仅|不但|不只|并非|不是|之所以|既)[^。]{0,160}$")
_PAIRED_TAIL = re.compile(r"^(而且|而是|更|还|也|又|是因为)")

# A cut inside quotation marks would produce unmatched quotes on both halves.
_QUOTE_OPEN = "“‘「『"
_QUOTE_CLOSE = "”’」』"


def _inside_quote(text: str, idx: int) -> bool:
    depth = 0
    for ch in text[:idx]:
        if ch in _QUOTE_OPEN:
            depth += 1
        elif ch in _QUOTE_CLOSE and depth > 0:
            depth -= 1
    return depth > 0


def _would_orphan(head: str, tail: str) -> bool:
    """True when cutting between head and tail would leave a fragment."""
    if _LEAD_IN_END.search(head):
        return True
    if _SUBORDINATE_HEAD.match(head):
        return True
    if _PAIRED_HEAD.search(head) and _PAIRED_TAIL.match(tail):
        return True
    if _PREP_HEAD.search(head):
        return True
    # Very short head followed by a verb: almost certainly a dangling clause.
    if _VERB_START.match(tail) and len(head.strip()) <= 10:
        return True
    return False


def _split_at(seam: str, sentence: str) -> tuple[str, str] | None:
    idx = sentence.find(seam)
    if idx <= 8 or idx >= len(sentence) - 8:
        return None
    if _inside_quote(sentence, idx):
        return None
    head = sentence[:idx]
    rest = sentence[idx + len(seam):]
    # Keep a leading connective with the *tail*: turning "A，因此B" into "A。B。"
    # silently deletes the causal link, while "A。因此B。" preserves it.
    tail = (seam[1:] if seam.startswith("，") else "") + rest
    if _would_orphan(head, tail):
        return None
    head += "。"
    return head, tail


def _comma_fallback(sentence: str, max_len: int) -> tuple[str, str] | None:
    """When no connective seam exists, cut at the comma closest to the midpoint."""
    if len(sentence) <= max_len * 1.8:
        return None
    midpoint = len(sentence) / 2
    best: tuple[str, str] | None = None
    best_distance = 1e9
    for match in re.finditer("，", sentence):
        idx = match.start()
        if idx <= 8 or idx >= len(sentence) - 8:
            continue
        if _inside_quote(sentence, idx):
            continue
        head = sentence[:idx]
        tail = sentence[idx + 1:]
        # Don't split right before a possessive/"的" continuation.
        if tail.startswith(("的", "地", "得")):
            continue
        if _would_orphan(head, tail):
            continue
        distance = abs(idx - midpoint)
        if distance < best_distance:
            best_distance = distance
            best = (head + "。", tail)
    return best if best_distance < len(sentence) * 0.3 else None


def _split_long(sentence: str, max_len: int, changes: list[Change]) -> list[str]:
    if len(re.sub(r"\s+", "", sentence)) <= max_len:
        return [sentence]
    best: tuple[str, str] | None = None
    best_balance = 1e9
    for seam in _SEAM:
        cut = _split_at(seam, sentence)
        if cut is None:
            continue
        balance = abs(len(cut[0]) - len(cut[1]))
        if balance < best_balance:
            best, best_balance = cut, balance
    if best is None:
        best = _comma_fallback(sentence, max_len)
    if best is None:
        return [sentence]
    head, tail = best
    changes.append(Change("split_sentence", f"在“{head[-6:]}”后断句", sentence, head + "｜" + tail))
    out: list[str] = []
    for piece in (head, tail):
        out.extend(_split_long(piece, max_len, changes))
    return out


def _merge_short(sentences: list[str], min_len: int, changes: list[Change]) -> list[str]:
    merged: list[str] = []
    i = 0
    while i < len(sentences):
        cur = sentences[i]
        while (
            i + 1 < len(sentences)
            and len(re.sub(r"\s+", "", cur)) < min_len
            and len(re.sub(r"\s+", "", sentences[i + 1])) < min_len
            and not re.match(r"^(?:首先|其次|最后|不过|但是|所以|因为)", sentences[i + 1])
        ):
            nxt = sentences[i + 1]
            combined = cur.rstrip("。！？") + "，" + nxt
            changes.append(Change("merge_sentence", "合并两个短句", cur + " " + nxt, combined))
            cur = combined
            i += 1
        merged.append(cur)
        i += 1
    return merged


def rewrite_paragraph(text: str, cfg: ContentConfig) -> RewriteResult:
    """Return a rewritten paragraph.  Never touches citations, numbers or names."""
    original = text
    changes: list[Change] = []
    body = text
    leading_indent = ""
    m = re.match(r"^[ \t\u3000]+", body)
    if m:
        leading_indent = m.group(0)
        body = body[len(leading_indent):]

    # English documents take a separate, smaller rule set.  Everything above
    # (classification, format layer) is language-neutral; the content rules are
    # not, so route early instead of letting Chinese regexes no-op.
    from .english import is_english, rewrite as rewrite_en

    if is_english(body):
        en_body, en_changes = rewrite_en(
            body, cfg.max_sentence_len if cfg.split_long_sentences else 0
        )
        if en_body != body:
            changes.extend(
                Change(rule=c["rule"], detail=c["detail"], before=c["before"], after=c["after"])
                for c in en_changes
            )
            if original:
                delta_chars = abs(len(en_body) - len(original))
                # English openers are long ("It is worth noting that ") and a
                # single deletion can exceed 50% of a short paragraph, so the
                # Chinese absolute budget is far too tight here.
                limit = max(60, int(len(original) * cfg.length_tolerance))
                if delta_chars > limit:
                    return RewriteResult(
                        text=original, rejected=f"长度变化 {delta_chars} 字超阈值 {limit}"
                    )
            body = en_body
        return RewriteResult(text=leading_indent + body, changes=changes)
    if cfg.remove_fillers:
        for _ in range(4):  # allow stacked openers
            before = body
            for rx in _FILLERS:
                body = rx.sub("", body, count=1)
            for rx in _SENT_FILLERS:
                body = rx.sub("", body)
            if body == before:
                break
            changes.append(Change("remove_filler", "删除段首/句首套话", before[:28], body[:28]))

    if cfg.remove_enumerators:
        for rx in _ENUMERATORS:
            new = rx.sub("", body, count=1)
            if new != body:
                changes.append(Change("remove_enumerator", "删除序号连接词", body[:24], new[:24]))
                body = new
                break

    if cfg.thin_connectives:
        for rx, repl in _THIN:
            new = rx.sub(repl, body)
            if new != body:
                changes.append(Change("thin_connective", "精简冗余连接词", body[:24], new[:24]))
                body = new
        for rx in _MID_FILLERS:
            new = rx.sub("，", body)
            if new != body:
                changes.append(Change("remove_mid_filler", "删除句中冗余插入语", body[:24], new[:24]))
                body = new

    sentences = split_sentences(body)
    if cfg.split_long_sentences and sentences:
        rebuilt: list[str] = []
        for sent in sentences:
            rebuilt.extend(_split_long(sent, cfg.max_sentence_len, changes))
        sentences = rebuilt
    if cfg.merge_short_sentences and len(sentences) > 1:
        sentences = _merge_short(sentences, cfg.min_sentence_len, changes)

    if changes:
        body = "".join(sentences) if sentences else body
        # Guard against a runaway rewrite.  A ratio alone is wrong for short
        # paragraphs (deleting "综上所述，" from a 16-char sentence is a 30% drop
        # yet a perfectly good edit), so allow a small absolute budget too.
        if original:
            delta_chars = abs(len(body) - len(original))
            limit = max(cfg.min_absolute_change, int(len(original) * cfg.length_tolerance))
            if delta_chars > limit:
                return RewriteResult(text=original, rejected=f"长度变化 {delta_chars} 字超阈值 {limit}")
        body = leading_indent + body

    return RewriteResult(text=body, changes=changes)


def burstiness_gain(before: str, after: str) -> dict:
    a = measure(before)
    b = measure(after)
    return {
        "cv_before": round(a.cv, 3),
        "cv_after": round(b.cv, 3),
        "cv_delta": round(b.cv - a.cv, 3),
        "adjacent_before": round(a.adjacent_diff, 1),
        "adjacent_after": round(b.adjacent_diff, 1),
    }
