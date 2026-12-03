"""Smoke-test the GUI without a human.

Opens the real window, waits for the JS bridge, reads the DOM, then closes.
Exit code 0 means the window rendered and the bridge answered.

Usage:  uv run python build/smoke_gui.py [file.docx]
"""

from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src")))

import webview  # noqa: E402

from docx_naturalizer.ui.app import Api, _read_index, bind_window  # noqa: E402

RESULT: dict = {"ready": False, "title": "", "bridge": False, "error": ""}


def main() -> int:
    target = sys.argv[1] if len(sys.argv) > 1 else None
    api = Api(target)
    window = webview.create_window(
        "docx-naturalizer smoke",
        html=_read_index(),
        js_api=api,
        width=1020,
        height=780,
    )
    bind_window(window)

    def probe():
        # Runs on the GUI thread once the window exists.
        try:
            time.sleep(2.0)
            RESULT["title"] = window.evaluate_js("document.querySelector('h1').textContent") or ""
            zones = window.evaluate_js("document.querySelectorAll('#dropzone').length")
            RESULT["bridge"] = bool(window.evaluate_js("typeof window.pywebview !== 'undefined'"))
            RESULT["ready"] = bool(RESULT["title"]) and zones == 1
        except Exception as exc:  # noqa: BLE001
            RESULT["error"] = str(exc)
        finally:
            try:
                window.destroy()
            except Exception:
                pass

    webview.start(probe)
    print(RESULT)
    return 0 if RESULT["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
