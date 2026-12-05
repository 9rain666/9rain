"""Patch app.py: add the render watchdog and the ready() heartbeat method."""

from __future__ import annotations

from pathlib import Path

P = Path(r"D:\deepseek\docx-naturalizer\src\docx_naturalizer\ui\app.py")
raw = P.read_bytes().decode("utf-8")
t = raw.replace("\r\n", "\n")
lines = t.split("\n")

# 1) import threading
if "import threading" not in lines:
    i = lines.index("import sys")
    lines.insert(i + 1, "import threading")

# 2) Api.ready()
if not any("def ready(self)" in ln for ln in lines):
    i = lines.index("    def initial(self):")
    block = [
        "    def ready(self):",
        '        """Heartbeat from the page; a black WebView2 window never sends it."""',
        "        _READY.set()",
        "        return self._ok()",
        "",
    ]
    lines[i:i] = block

# 3) watchdog around webview.start()
start = lines.index("    window.events.loaded += bind_drop")
end = lines.index("    return 0", start)
new_tail = [
    "    window.events.loaded += bind_drop",
    "",
    "    # WebView2 can open a window and render nothing (a black window) on some",
    "    # GPU drivers without raising anything.  The page calls api.ready() once",
    "    # it has actually rendered; if that never arrives, close the window and",
    "    # run the Edge-based shell instead.",
    '    fired = {"v": False}',
    "",
    "    def _watchdog():",
    "        if not _READY.is_set():",
    '            fired["v"] = True',
    "            try:",
    "                window.destroy()",
    "            except Exception:  # noqa: BLE001",
    "                pass",
    "",
    '    timer = threading.Timer(float(os.environ.get("DN_UI_TIMEOUT", "15")), _watchdog)',
    "    timer.daemon = True",
    "    timer.start()",
    "    try:",
    '        webview.start(debug=bool(os.environ.get("DN_DEBUG")))',
    "    except Exception:  # noqa: BLE001",
    "        traceback.print_exc()",
    "        from .compat import run as compat_run",
    "",
    "        return compat_run(_find_docx_argv(argv))",
    "    finally:",
    "        timer.cancel()",
    "",
    '    if fired["v"]:',
    "        from .compat import run as compat_run",
    "",
    "        return compat_run(_find_docx_argv(argv))",
    "    return 0",
]
lines[start:end + 1] = new_tail

P.write_bytes("\n".join(lines).replace("\n", "\r\n").encode("utf-8"))
print("patched:", P)
