import json, os, sys

sys.path.insert(0, r"D:\deepseek\docx-naturalizer\src")
from docx_naturalizer.ui.app import Api

api = Api(None)
res = api.run(r"D:\deepseek\docx-naturalizer\samples\lab-report.docx", "clean", "standard", None, False, False)
print("result keys:", sorted(res.keys()))
print("ok:", res.get("ok"))
print("res.output:", repr(res.get("output")))
rep = res.get("report") or {}
print("report.output:", repr(rep.get("output")))
if rep.get("output"):
    print("exists:", os.path.exists(rep["output"]))
print("verify ok:", (rep.get("verify") or {}).get("ok"), "problems:", (rep.get("verify") or {}).get("problems"))
