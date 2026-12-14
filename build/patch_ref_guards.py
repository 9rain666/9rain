from pathlib import Path

root = Path(r"D:\deepseek\docx-naturalizer")

# 1) classify: long captions (100-200 chars with source notes) are still captions
p = root / "src/docx_naturalizer/core/classify.py"
t = p.read_text(encoding="utf-8")
old = "    if _CAPTION.match(text) and len(text) <= 80:\n        return Kind.CAPTION"
new = ("    # Captions in real theses often carry a source note (\"原图：… Fig. 3，PDF p.4[2]\")\n"
       "    # and run 100-200 characters.  They start with 图/表/Fig + number and do\n"
       "    # NOT end with sentence punctuation; body prose that merely starts with a\n"
       "    # figure reference does.\n"
       "    if _CAPTION.match(text) and (\n"
       "        len(text) <= 80 or not text.rstrip().endswith((\"。\", \"！\", \"？\", \".\", \"!\", \"?\"))\n"
       "    ):\n"
       "        return Kind.CAPTION")
if old not in t:
    raise SystemExit("classify.py 未匹配")
t = t.replace(old, new, 1)
p.write_text(t, encoding="utf-8")
print("classify.py patched")

# 2) pipeline: per-block guards use multisets for citations AND figrefs
p = root / "src/docx_naturalizer/core/pipeline.py"
t = p.read_text(encoding="utf-8")

old = '''                    if paragraph_citation_set(old) != paragraph_citation_set(candidate):
                        rep.note = "引用编号会变，已跳过"
                        rejected.append(f"段 {view.index}: 引用编号变化")
                        continue'''
new = '''                    if sorted(citations(old)) != sorted(citations(candidate)):
                        rep.note = "引用编号会变，已跳过"
                        rejected.append(f"段 {view.index}: 引用编号变化")
                        continue
                    if sorted(figrefs(old)) != sorted(figrefs(candidate)):
                        rep.note = "图表编号会变，已跳过"
                        rejected.append(f"段 {view.index}: 图表编号变化")
                        continue'''
if old not in t:
    raise SystemExit("pipeline guard 未匹配")
t = t.replace(old, new, 1)
p.write_text(t, encoding="utf-8")
print("pipeline.py patched")
