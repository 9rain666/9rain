import json, sys, urllib.request, urllib.error, os

sys.path.insert(0, r"D:\deepseek\docx-naturalizer\src")
from docx_naturalizer.ui.compat import start_server

httpd = start_server(0)
port = httpd.server_address[1]


def post(path, body):
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


st, res = post("/api/run", {
    "path": r"D:\deepseek\docx-naturalizer\samples\lab-report.docx",
    "mode": "revision", "level": "standard", "out": None, "use_model": False,
})
out = (res.get("report") or {}).get("output")
print("run status", st, "ok", res.get("ok"))
print("res.output =", res.get("output"))
print("report.output =", out)
print("exists:", os.path.exists(out) if out else None)
if out:
    st2, r2 = post("/api/reveal", {"path": out}); print("reveal:", st2, r2)
    st3, r3 = post("/api/make_pdf", {"path": out}); print("make_pdf:", st3, r3.get("ok"), r3.get("tier"), r3.get("path"), r3.get("detail"))
    st4, r4 = post("/api/open_output", {"path": out}); print("open_output:", st4, r4)
httpd.shutdown()
