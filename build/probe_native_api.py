import json, os, sys

sys.path.insert(0, r"D:\deepseek\docx-naturalizer\src")
from docx_naturalizer.ui.app import Api

api = Api(None)
res = api.run(r"D:\deepseek\docx-naturalizer\samples\lab-report.docx", "revision", "standard", None, False, False)
print("ok:", res.get("ok"))
print("res.output:", res.get("output"))
rep = res.get("report") or {}
print("report.output:", rep.get("output"))
out = rep.get("output")
print("exists:", os.path.exists(out) if out else None)
if out:
    print("reveal:", api.reveal(out))
    r = api.make_pdf(out)
    print("make_pdf:", {k: r.get(k) for k in ("ok", "tier", "path", "detail")})
