from pathlib import Path

p = Path(r"D:\deepseek\docx-naturalizer\src\docx_naturalizer\ui\web\index.html")
t = p.read_text(encoding="utf-8")

old = '''    if (!res.ok) {
      $("#pdfNote").textContent = res.error ? res.error.split("\\n")[0] : "生成失败";
      return;
    }
    state.output = res.output;'''

new = '''    if (!res.ok) {
      const probs = res.report && res.report.verify && res.report.verify.problems;
      $("#pdfNote").textContent = probs && probs.length
        ? "失败：" + probs[0]
        : (res.error ? res.error.split("\\n")[0] : "生成失败");
      return;
    }
    if (res.output) state.output = res.output;'''

if old not in t:
    raise SystemExit("index.html 未匹配")
t = t.replace(old, new, 1)
p.write_text(t, encoding="utf-8")
print("index.html 已修")
