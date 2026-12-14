"""pywebview shell for 9rain.

Three ways in, in order of reliability:
1. native file dialog (always works);
2. dropping a file onto the window (pywebview injects ``pywebviewFullPath``);
3. dropping a file onto the .exe icon / passing it on the command line.

The heavy lifting lives in :mod:`docx_naturalizer.core`; this module only
marshals JSON to the web view.
"""

from __future__ import annotations

import base64
import mimetypes
import os
import subprocess
import sys
import threading
import traceback

import webview

from ..core import settings
from ..core.pipeline import Options, analyze, process
from ..core.pdf import convert, quick_tiers
from .common import current_bg as _current_bg, read_index as _read_index, to_data_uri as _to_data_uri

APP_TITLE = "9rain · 论文格式清洗与自然化"

# pywebview walks every attribute of the js_api object when it injects the
# bridge, recursing into any non-callable with a __module__.  Keeping a
# ``webview.Window`` on the Api instance therefore sends it into the whole
# WinForms object graph (AccessibilityObject.Bounds.Empty.Empty… until the
# recursion limit) and freezes startup for tens of seconds.  The window lives
# in a module global instead, and Api only exposes plain data + methods.
_WINDOW: "webview.Window | None" = None
_READY = threading.Event()

def _model_available() -> bool:
    try:
        from ..core.local_model import find_layout

        return find_layout() is not None
    except Exception:  # noqa: BLE001
        return False


class Api:
    def __init__(self, initial_path: str | None = None) -> None:
        # Only plain data here: anything reachable from this object is walked
        # by pywebview when the bridge is injected.
        self.initial_path = initial_path

    # -- helpers ----------------------------------------------------------
    def _ok(self, **kwargs):
        return {"ok": True, **kwargs}

    def _err(self, message: str):
        return {"ok": False, "error": message}

    @staticmethod
    def _window() -> "webview.Window":
        if _WINDOW is None:
            raise RuntimeError("窗口尚未就绪")
        return _WINDOW

    # -- exposed to JS ----------------------------------------------------
    def ready(self):
        """Heartbeat from the page; a black WebView2 window never sends it."""
        _READY.set()
        return self._ok()

    def initial(self):
        data = settings.load()
        return self._ok(
            path=self.initial_path,
            tiers=quick_tiers(),
            settings={
                "background_kind": data.get("background_kind", "default"),
                "level": data.get("level", "standard"),
                "mode": data.get("mode", "revision"),
            },
            background=_current_bg(),
            model_available=_model_available(),
        )

    def pick(self):
        try:
            result = self._window().create_file_dialog(
                webview.OPEN_DIALOG,
                allow_multiple=False,
                file_types=("Word 文档 (*.docx)", "所有文件 (*.*)"),
            )
        except Exception as exc:  # noqa: BLE001
            return self._err(f"无法打开文件对话框：{exc}")
        if not result:
            return self._ok(path=None)
        path = result[0] if isinstance(result, (list, tuple)) else result
        return self._ok(path=path)

    def inspect(self, path: str):
        try:
            return self._ok(report=analyze(path), tiers=quick_tiers())
        except Exception as exc:  # noqa: BLE001
            return self._err(str(exc))

    def run(self, path: str, mode: str = "revision", level: str = "standard", out: str | None = None, remember: bool = True, use_model: bool = False):
        try:
            from ..cli import _content_for  # reuse the CLI's level presets

            # "生成干净版" reuses this endpoint but must not flip the user's
            # saved default from revision to clean.
            if remember:
                settings.update(level=level, mode=mode)
            opts = Options(mode=mode, content=_content_for(level), use_model=use_model)
            result = process(path, out, opts)
            if not result.ok:
                # process() refused to write (verification failed): do NOT wrap
                # this as ok=True, or the UI overwrites state.output with None
                # and every output button silently does nothing.
                return {"ok": False, "report": result.report, "output": None}
            return self._ok(report=result.report, output=result.output_path)
        except Exception as exc:  # noqa: BLE001
            return self._err(f"{exc}\n{traceback.format_exc(limit=2)}")

    def make_pdf(self, path: str):
        try:
            result = convert(path)
            return {"ok": result.ok, "tier": result.tier, "path": result.path, "detail": result.detail}
        except Exception as exc:  # noqa: BLE001
            return self._err(str(exc))

    def reveal(self, path: str):
        try:
            if os.name == "nt" and path:
                subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
            return self._ok()
        except Exception as exc:  # noqa: BLE001
            return self._err(str(exc))

    def open_output(self, path: str):
        try:
            os.startfile(path)  # type: ignore[attr-defined]
            return self._ok()
        except Exception as exc:  # noqa: BLE001
            return self._err(str(exc))

    # -- background -------------------------------------------------------
    def pick_background(self):
        try:
            result = self._window().create_file_dialog(
                webview.OPEN_DIALOG,
                allow_multiple=False,
                file_types=("图片 (*.jpg;*.jpeg;*.png;*.webp;*.bmp)", "所有文件 (*.*)"),
            )
        except Exception as exc:  # noqa: BLE001
            return self._err(f"无法打开文件对话框：{exc}")
        if not result:
            return self._ok(background=None)
        path = result[0] if isinstance(result, (list, tuple)) else result
        uri = _to_data_uri(path)
        if not uri:
            return self._err("这个文件无法作为背景（不是图片、或大于 12MB）")
        settings.update(background_kind="custom", background_path=path)
        return self._ok(background=uri, kind="custom")

    def set_background(self, kind: str):
        if kind not in {"default", "none", "custom"}:
            return self._err("未知的背景类型")
        if kind == "custom":
            data = settings.load()
            if not _to_data_uri(data.get("background_path") or ""):
                return self._err("还没有自定义背景，请先选择图片")
        settings.update(background_kind=kind)
        return self._ok(background=_current_bg(), kind=kind)


def _find_docx_argv(argv: list[str]) -> str | None:
    for arg in argv[1:]:
        if arg.lower().endswith(".docx") and os.path.isfile(arg):
            return os.path.abspath(arg)
    return None


def bind_window(window: "webview.Window") -> None:
    """Attach the live window without exposing it to pywebview's JS bridge walk."""
    global _WINDOW
    _WINDOW = window


def main(argv: list[str] | None = None) -> int:
    argv = list(argv if argv is not None else sys.argv)
    api = Api(_find_docx_argv(argv))
    window = webview.create_window(
        APP_TITLE,
        html=_read_index(),
        js_api=api,
        width=1020,
        height=780,
        min_size=(880, 640),
        background_color="#f6f7f9",
    )
    bind_window(window)

    def bind_drop():
        try:
            window.dom.get_element("#dropzone").on("drop", _on_drop)
        except Exception:  # noqa: BLE001 - drag & drop is a progressive enhancement
            pass

    def _on_drop(event):
        files = (event or {}).get("dataTransfer", {}).get("files", [])
        for item in files:
            path = item.get("pywebviewFullPath")
            if path:
                window.evaluate_js(f"window.__dnDrop && window.__dnDrop({path!r})")
                break

    window.events.loaded += bind_drop

    # WebView2 can open a window and render nothing (a black window) on some
    # GPU drivers without raising anything.  The page calls api.ready() once
    # it has actually rendered; if that never arrives, close the window and
    # run the Edge-based shell instead.
    fired = {"v": False}

    def _watchdog():
        if not _READY.is_set():
            fired["v"] = True
            try:
                window.destroy()
            except Exception:  # noqa: BLE001
                pass

    timer = threading.Timer(float(os.environ.get("DN_UI_TIMEOUT", "15")), _watchdog)
    timer.daemon = True
    timer.start()
    try:
        webview.start(debug=bool(os.environ.get("DN_DEBUG")))
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        from .compat import run as compat_run

        return compat_run(_find_docx_argv(argv))
    finally:
        timer.cancel()

    if fired["v"]:
        from .compat import run as compat_run

        return compat_run(_find_docx_argv(argv))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
