"""UI helpers shared by the pywebview shell and the compat fallback.

Nothing here may import ``webview`` — the compat path exists precisely for the
machines where importing it fails.
"""

from __future__ import annotations

import base64
import mimetypes
import os

from ..core import settings

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
INDEX = os.path.join(WEB, "index.html")
ASSETS = os.path.join(WEB, "assets")
DEFAULT_BG = os.path.join(ASSETS, "bg-default.jpg")

MAX_BG_BYTES = 12 * 1024 * 1024
_bg_cache: dict[str, str | None] = {}


def to_data_uri(path: str | None) -> str | None:
    """Read an image and return a data URI, or None when unusable."""
    if not path or not os.path.isfile(path):
        return None
    if path in _bg_cache:
        return _bg_cache[path]
    try:
        if os.path.getsize(path) > MAX_BG_BYTES:
            return None
        mime = mimetypes.guess_type(path)[0] or ""
        if not mime.startswith("image/"):
            return None
        with open(path, "rb") as fh:
            payload = base64.b64encode(fh.read()).decode("ascii")
        uri = f"data:{mime};base64,{payload}"
        _bg_cache[path] = uri
        return uri
    except OSError:
        return None


def default_bg() -> str | None:
    return to_data_uri(DEFAULT_BG)


def current_bg() -> str | None:
    data = settings.load()
    kind = data.get("background_kind", "default")
    if kind == "none":
        return None
    if kind == "custom":
        uri = to_data_uri(data.get("background_path") or "")
        if uri:
            return uri
    return default_bg()


def read_index(shim: str = "") -> str:
    """Return the page HTML with the background inlined and an optional shim."""
    with open(INDEX, "r", encoding="utf-8") as fh:
        html = fh.read()
    bg = current_bg()
    css = f'url("{bg}")' if bg else "none"
    html = html.replace("__BG_CSS__", css)
    if shim:
        html = html.replace("</body>", shim + "\n</body>")
    return html
