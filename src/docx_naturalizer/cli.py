"""Command-line entry point.  The GUI calls the same functions, not this module's argv."""

from __future__ import annotations

import argparse
import json
import sys

from .core.content import ContentConfig
from .core.format import FormatConfig
from .core.pipeline import Options, analyze, process
from .core.revision import RevisionConfig


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="docx-nat",
        description="离线清洗并自然化 .docx 中的 AI 生成论文草稿（修订模式输出）",
    )
    p.add_argument("input", help="输入的 .docx 文件")
    p.add_argument("-o", "--out", help="输出路径（默认在原文件旁生成 *_修订.docx）")
    p.add_argument(
        "--mode",
        choices=["revision", "clean", "report"],
        default="revision",
        help="revision=修订标记（默认）；clean=直接改；report=只体检不写出",
    )
    p.add_argument(
        "--level",
        choices=["conservative", "standard", "aggressive"],
        default="standard",
        help="改写强度",
    )
    p.add_argument("--no-rewrite", action="store_true", help="只做格式清洗，不改写正文")
    p.add_argument("--model", action="store_true", help="用本地模型改写（需要 full 版模型文件）")
    p.add_argument("--author", default="docx-naturalizer", help="修订标记中显示的作者名")
    p.add_argument("--cn-en-space", choices=["keep", "remove", "add"], default="keep", help="中英文之间空格策略")
    p.add_argument("--json", action="store_true", help="输出完整 JSON 报告")
    return p


def _content_for(level: str) -> ContentConfig:
    if level == "conservative":
        return ContentConfig(
            remove_fillers=True,
            remove_enumerators=False,
            thin_connectives=False,
            split_long_sentences=False,
            merge_short_sentences=False,
            max_sentence_len=60,
        )
    if level == "aggressive":
        return ContentConfig(
            remove_fillers=True,
            remove_enumerators=True,
            thin_connectives=True,
            split_long_sentences=True,
            merge_short_sentences=True,
            max_sentence_len=45,
            min_sentence_len=14,
            length_tolerance=0.18,
        )
    return ContentConfig()


def main(argv: list[str] | None = None) -> int:
    # Windows consoles default to GBK; force UTF-8 so Chinese reports are readable
    # even when stdout is piped into the GUI or a log file.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass
    args = build_parser().parse_args(argv)

    if args.mode == "report":
        report = analyze(args.input)
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            _print_analysis(report)
        return 0

    opts = Options(
        fmt=FormatConfig(cn_en_space=args.cn_en_space),
        content=_content_for(args.level),
        revision=RevisionConfig(author=args.author),
        mode=args.mode,
        rewrite=not args.no_rewrite,
        use_model=getattr(args, "model", False),
    )
    result = process(args.input, args.out, opts)
    if args.json:
        print(json.dumps(result.report, ensure_ascii=False, indent=2))
    else:
        _print_result(result.report)
    return 0 if result.ok else 2


def _print_analysis(report: dict) -> None:
    print(f"文件：{report['input']}")
    print(f"段落：{report['paragraphs']}  字数：{report['health']['chars']}")
    print("\n段落构成：")
    for kind, n in sorted(report["kinds"].items(), key=lambda kv: -kv[1]):
        print(f"  {kind:<16} {n}")
    print("\n体检结论：")
    for note in report["verdict"]:
        print(f"  · {note}")


def _print_result(report: dict) -> None:
    print(f"改写段落：{report['rewritten_count']}  修订：{report['revision']}")
    if report.get("format"):
        f = report["format"]
        print(
            f"格式清理：不可见字符 {f['invisible_removed']}，Markdown {f['markdown_stripped']}，"
            f"标点 {f['punct_normalized']}，空白 {f['spaces_normalized']}"
        )
    h = report["health"]
    print(f"句长变异系数：{h['before']['cv']} → {h['after']['cv']}")
    print(f"连接词密度：{h['before']['ai_per_kchars']} → {h['after']['ai_per_kchars']} /千字")
    if report["ok"]:
        print(f"\n已写出：{report['output']}")
    else:
        print("\n校验未通过，未写出文件：")
        for p in report["verify"]["problems"]:
            print(f"  ! {p}")


if __name__ == "__main__":
    sys.exit(main())
