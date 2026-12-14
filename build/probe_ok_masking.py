import sys
sys.path.insert(0, r"D:\deepseek\docx-naturalizer\src")

from docx_naturalizer.ui import app as appmod
from docx_naturalizer.core import pipeline
from docx_naturalizer.core.pipeline import Result

# Simulate a verify failure inside process()
orig = appmod.process
def fake_process(path, out, opts):
    return Result(ok=False, output_path=None, report={"ok": False, "verify": {"ok": False, "problems": ["图表编号发生变化：..."], "before": {}, "after": {}}, "hint": "校验未通过，未写出文件。"})
appmod.process = fake_process
try:
    api = appmod.Api(None)
    res = api.run(r"D:\deepseek\docx-naturalizer\samples\lab-report.docx", "clean", "standard", None, False, True)
    print("Api.run returned -> ok:", res.get("ok"), "| output:", res.get("output"), "| report.ok:", res.get("report", {}).get("ok"))
finally:
    appmod.process = orig
