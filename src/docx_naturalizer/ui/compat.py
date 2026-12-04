"""Compatibility UI: a local HTTP server rendered inside an Edge app window.

This path exists for machines where ``import webview`` fails — almost always
because the bundled pythonnet DLL is damaged or .NET Framework is unhealthy.
It needs no pythonnet, no WebView2 SDK and no COM: only the Edge/Chrome binary
that ships with Windows.

The page is the *same* ``index.html``.  A small shim fakes ``window.pywebview.api``
with ``fetch()`` calls, so none of the UI code has to know which backend it runs
on.  File picking becomes an ``<input type=file>`` upload to the local server.
"""

from __future__ import annotations

import json
import mimetypes
import os
import subprocess
import sys
import tempfile
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from ..cli import _content_for
from ..core import settings
from ..core.pdf import convert, find_edge, quick_tiers
from ..core.local_model import model_available
from ..core.pipeline import Options, analyze, process
from .common import ASSETS, current_bg, read_index

APP_TITLE = "9rain · 论文格式清洗与自然化"
UPLOAD_DIR = os.path.join(tempfile.gettempdir(), "9rain-compat")
PROFILE_DIR = os.path.join(tempfile.gettempdir(), "9rain-compat-profile")

INITIAL_PATH: str | None = None

SHIM = r"""
<script>
(function(){
  const post = async (m, b) => {
    const r = await fetch('/api/' + m, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(b || {})
    });
    return r.json();
  };
  const pickFile = (accept) => new Promise(resolve => {
    const inp = document.createElement('input');
    inp.type = 'file';
    inp.accept = accept;
    inp.style.display = 'none';
    document.body.appendChild(inp);
    inp.onchange = async () => {
      const f = inp.files && inp.files[0];
      inp.remove();
      if (!f) { resolve({ok: true, path: null}); return; }
      try {
        const resp = await fetch('/api/upload?name=' + encodeURIComponent(f.name), {method:'POST', body: f});
        resolve(await resp.json());
      } catch (e) {
        resolve({ok: false, error: String(e)});
      }
    };
    inp.click();
  });
  window.pywebview = { api: {
    initial: () => post('initial'),
    pick: () => pickFile('.docx'),
    inspect: (path) => post('inspect', {path: path}),
    run: (path, mode, level, out, remember, use_model) => post('run', {path: path, mode: mode, level: level, out: out, remember: remember, use_model: !!use_model}),
    make_pdf: (path) => post('make_pdf', {path: path}),
    reveal: (path) => post('reveal', {path: path}),
    open_output: (path) => post('open_output', {path: path}),
    pick_background: async () => {
      const r = await pickFile('image/*');
      if (!r || !r.ok || !r.path) return {ok: true, background: null};
      return post('set_custom_bg', {path: r.path});
    },
    set_background: (kind) => post('set_background', {kind: kind})
  }};
  window.addEventListener('DOMContentLoaded', () => {
    setTimeout(() => window.dispatchEvent(new Event('pywebviewready')), 30);
  });
})();
</script>
"""


def _downloads() -> str:
    try:
        return os.path.join(os.path.expanduser("~"), "Downloads")
    except Exception:  # noqa: BLE001
        return tempfile.gettempdir()


def _fatal(title: str, detail: str) -> None:
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, detail, title, 0x10)
    except Exception:  # noqa: BLE001
        print(f"{title}\n{detail}", file=sys.stderr)


class Handler(BaseHTTPRequestHandler):
    server_version = "9rain-compat/0.2"

    def log_message(self, fmt, *args):  # keep the console quiet
        pass

    # -- responses --------------------------------------------------------
    def _send(self, data: bytes, ctype: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, payload: dict, status: int = 200) -> None:
        self._send(json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8", status)

    # -- routing ----------------------------------------------------------
    def do_GET(self):  # noqa: N802
        path = urlparse(self.path).path
        if path == "/":
            self._send(read_index(SHIM).encode("utf-8"), "text/html; charset=utf-8")
            return
        if path.startswith("/assets/"):
            name = os.path.basename(path)
            target = os.path.join(ASSETS, name)
            if os.path.isfile(target):
                with open(target, "rb") as fh:
                    data = fh.read()
                ctype = mimetypes.guess_type(target)[0] or "application/octet-stream"
                self._send(data, ctype)
                return
        self.send_error(404)

    def do_POST(self):  # noqa: N802
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        try:
            if parsed.path == "/api/upload":
                self._handle_upload(parsed, length)
                return
            raw = self.rfile.read(length) if length else b"{}"
            body = json.loads(raw or b"{}")
            self._json(self._dispatch(parsed.path, body))
        except Exception as exc:  # noqa: BLE001
            self._json({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, 500)

    # -- endpoints --------------------------------------------------------
    def _handle_upload(self, parsed, length: int) -> None:
        qs = parse_qs(parsed.query)
        name = os.path.basename((qs.get("name") or ["upload.docx"])[0]) or "upload.docx"
        os.makedirs(UPLOAD_DIR, exist_ok=True)
        dest = os.path.join(UPLOAD_DIR, name)
        stem, ext = os.path.splitext(dest)
        i = 1
        while os.path.exists(dest):
            dest = f"{stem}-{i}{ext}"
            i += 1
        with open(dest, "wb") as fh:
            fh.write(self.rfile.read(length))
        self._json({"ok": True, "path": dest})

    def _dispatch(self, path: str, body: dict) -> dict:
        if path == "/api/initial":
            data = settings.load()
            return {
                "ok": True,
                "path": INITIAL_PATH,
                "tiers": quick_tiers(),
                "settings": {
                    "background_kind": data.get("background_kind", "default"),
                    "level": data.get("level", "standard"),
                    "mode": data.get("mode", "revision"),
                },
                "background": current_bg(),
                "model_available": model_available(),
            }
        if path == "/api/inspect":
            return {"ok": True, "report": analyze(body["path"]), "tiers": quick_tiers()}
        if path == "/api/run":
            return self._run(body)
        if path == "/api/make_pdf":
            res = convert(body["path"])
            return {"ok": res.ok, "tier": res.tier, "path": res.path, "detail": res.detail}
        if path == "/api/reveal":
            if os.name == "nt":
                subprocess.Popen(["explorer", "/select,", os.path.normpath(body["path"])])
            return {"ok": True}
        if path == "/api/open_output":
            os.startfile(body["path"])  # type: ignore[attr-defined]
            return {"ok": True}
        if path == "/api/set_background":
            kind = body.get("kind")
            if kind not in {"default", "none", "custom"}:
                return {"ok": False, "error": "未知的背景类型"}
            settings.update(background_kind=kind)
            return {"ok": True, "background": current_bg()}
        if path == "/api/set_custom_bg":
            uri = current_bg()
            from .common import to_data_uri

            if not to_data_uri(body.get("path") or ""):
                return {"ok": False, "error": "这个文件无法作为背景"}
            settings.update(background_kind="custom", background_path=body["path"])
            return {"ok": True, "background": current_bg()}
        return {"ok": False, "error": f"unknown endpoint {path}"}

    def _run(self, body: dict) -> dict:
        path = body["path"]
        mode = body.get("mode") or "revision"
        level = body.get("level") or "standard"
        out = body.get("out")
        if not out:
            stem = os.path.splitext(os.path.basename(path))[0]
            suffix = "_修订" if mode == "revision" else "_清洗"
            out = os.path.join(_downloads(), f"{stem}{suffix}.docx")
        use_model = bool(body.get("use_model"))
        result = process(path, out, Options(mode=mode, content=_content_for(level), use_model=use_model))
        return {"ok": result.ok, "report": result.report, "output": result.output_path}


def start_server(port: int = 0) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def run(initial_path: str | None = None) -> int:
    global INITIAL_PATH
    INITIAL_PATH = initial_path
    httpd = start_server(0)
    port = httpd.server_address[1]
    url = f"http://127.0.0.1:{port}"

    edge = find_edge()
    if not edge:
        _fatal("9rain 兼容模式", "未找到 Edge 或 Chrome，无法打开界面。\n请安装/修复 Microsoft Edge 后重试。")
        httpd.shutdown()
        return 1

    try:
        proc = subprocess.Popen(
            [
                edge,
                f"--app={url}",
                f"--user-data-dir={PROFILE_DIR}",
                "--window-size=1040,800",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-features=Translate",
            ]
        )
        proc.wait()
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        _fatal("9rain 兼容模式", f"无法启动浏览器窗口：{exc}")
        return 1
    finally:
        httpd.shutdown()
    return 0
