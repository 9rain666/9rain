"""docx -> PDF with three auto-detected tiers.

T1  Word COM (best fidelity, needs a *working* Word install)
T2  LibreOffice headless (good fidelity, needs soffice on PATH or a known dir)
T3  docx -> HTML -> Edge/Chrome ``--headless --print-to-pdf``
    (always available on Win10/11 because Edge ships with the OS; layout is
     simplified and that fact is reported to the user)

The tier actually used is always returned, so the UI can be honest about it.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass

from .html_render import render_html

_EDGE_CANDIDATES = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
)

_SOFFICE_CANDIDATES = (
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
)

_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


@dataclass
class PdfResult:
    ok: bool
    tier: str
    path: str | None = None
    detail: str = ""


def find_edge() -> str | None:
    for candidate in _EDGE_CANDIDATES:
        if os.path.isfile(candidate):
            return candidate
    return None


def find_soffice() -> str | None:
    found = shutil.which("soffice")
    if found:
        return found
    for candidate in _SOFFICE_CANDIDATES:
        if os.path.isfile(candidate):
            return candidate
    return None


def has_word() -> bool:
    if os.name != "nt":
        return False
    try:
        import winreg

        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\WINWORD.EXE")
        winreg.QueryValueEx(key, "")
        return True
    except OSError:
        return False


_word_ok: bool | None = None
_WORD_CACHE_TTL = 7 * 24 * 3600  # a week is plenty


def _word_cache_path() -> str:
    return os.path.join(tempfile.gettempdir(), "dn-word-probe.json")


def _read_word_cache() -> bool | None:
    try:
        import json
        import time

        with open(_word_cache_path(), "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if time.time() - float(data.get("at", 0)) > _WORD_CACHE_TTL:
            return None
        return bool(data.get("ok"))
    except (OSError, ValueError, TypeError):
        return None


def _write_word_cache(value: bool) -> None:
    try:
        import json
        import time

        with open(_word_cache_path(), "w", encoding="utf-8") as fh:
            json.dump({"ok": value, "at": time.time()}, fh)
    except OSError:
        pass


def probe_word(timeout: int = 10) -> bool:
    """Can Word actually be automated *right now*?

    The registry key only proves Word is installed.  In a non-interactive
    session (or with a broken activation) ``New-Object -ComObject`` fails with
    ``CO_E_SERVER_EXEC_FAILURE`` after a long delay, so we probe once with a
    short timeout and cache the answer on disk for a week.
    """
    global _word_ok
    if _word_ok is not None:
        return _word_ok
    if not has_word():
        _word_ok = False
        return False
    cached = _read_word_cache()
    if cached is not None:
        _word_ok = cached
        return cached
    script = "try{$w=New-Object -ComObject Word.Application; $w.Quit(); 'DN_OK'}catch{'DN_FAIL'}"
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=_NO_WINDOW,
        )
        _word_ok = "DN_OK" in (proc.stdout or "")
    except (subprocess.TimeoutExpired, OSError):
        _word_ok = False
    _write_word_cache(bool(_word_ok))
    return bool(_word_ok)


def quick_tiers() -> dict[str, bool]:
    """Cheap availability check for the UI: no COM, no subprocess."""
    return {
        "word": has_word(),
        "libreoffice": find_soffice() is not None,
        "browser": find_edge() is not None,
    }


def available_tiers() -> dict[str, bool]:
    return {"word": probe_word(), "libreoffice": find_soffice() is not None, "browser": find_edge() is not None}


def convert(docx_path: str, pdf_path: str | None = None, prefer: str | None = None) -> PdfResult:
    docx_path = os.path.abspath(docx_path)
    if not os.path.isfile(docx_path):
        return PdfResult(False, "none", detail=f"文件不存在：{docx_path}")
    pdf_path = os.path.abspath(pdf_path or os.path.splitext(docx_path)[0] + ".pdf")
    os.makedirs(os.path.dirname(pdf_path) or ".", exist_ok=True)

    order = [prefer] if prefer else ["word", "libreoffice", "browser"]
    tiers = available_tiers()
    errors: list[str] = []

    for tier in order:
        if not tiers.get(tier):
            continue
        try:
            if tier == "word":
                return _via_word(docx_path, pdf_path)
            if tier == "libreoffice":
                return _via_soffice(docx_path, pdf_path)
            if tier == "browser":
                return _via_browser(docx_path, pdf_path)
        except Exception as exc:  # noqa: BLE001 - we fall through to the next tier
            errors.append(f"{tier}: {exc}")

    detail = "；".join(errors) if errors else "没有可用的 PDF 引擎（未检测到 Word / LibreOffice / Edge）"
    return PdfResult(False, "none", detail=detail)


def _via_word(docx_path: str, pdf_path: str) -> PdfResult:
    script = f"""
$ErrorActionPreference='Stop'
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {{
  $doc = $word.Documents.Open('{docx_path.replace("'", "''")}', $false, $true)
  $doc.SaveAs2('{pdf_path.replace("'", "''")}', 17)
  $doc.Close($false)
}} finally {{
  $word.Quit()
}}
"""
    with tempfile.NamedTemporaryFile("w", suffix=".ps1", delete=False, encoding="utf-8-sig") as fh:
        fh.write(script)
        tmp = fh.name
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", tmp],
            capture_output=True,
            text=True,
            timeout=180,
            creationflags=_NO_WINDOW,
        )
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass
    if proc.returncode != 0 or not os.path.isfile(pdf_path):
        raise RuntimeError((proc.stderr or proc.stdout or "Word 转换失败").strip()[:400])
    return PdfResult(True, "word", pdf_path, "Word 引擎（版式最还原）")


def _via_soffice(docx_path: str, pdf_path: str) -> PdfResult:
    soffice = find_soffice()
    if not soffice:
        raise RuntimeError("未找到 soffice")
    outdir = os.path.dirname(pdf_path) or "."
    proc = subprocess.run(
        [
            soffice,
            "--headless",
            "--norestore",
            "--convert-to",
            "pdf",
            "--outdir",
            outdir,
            docx_path,
        ],
        capture_output=True,
        text=True,
        timeout=240,
        creationflags=_NO_WINDOW,
    )
    produced = os.path.join(outdir, os.path.splitext(os.path.basename(docx_path))[0] + ".pdf")
    if not os.path.isfile(produced):
        raise RuntimeError((proc.stderr or proc.stdout or "LibreOffice 转换失败").strip()[:400])
    if os.path.abspath(produced) != os.path.abspath(pdf_path):
        shutil.move(produced, pdf_path)
    return PdfResult(True, "libreoffice", pdf_path, "LibreOffice 引擎（版式接近 Word）")


def _via_browser(docx_path: str, pdf_path: str) -> PdfResult:
    browser = find_edge()
    if not browser:
        raise RuntimeError("未找到 Edge/Chrome")
    document, stats = render_html(docx_path)
    workdir = tempfile.mkdtemp(prefix="dn-pdf-")
    html_path = os.path.join(workdir, "doc.html")
    with open(html_path, "w", encoding="utf-8") as fh:
        fh.write(document)
    try:
        proc = subprocess.run(
            [
                browser,
                "--headless=new",
                "--disable-gpu",
                "--no-first-run",
                "--no-default-browser-check",
                f"--user-data-dir={os.path.join(workdir, 'ud')}",
                f"--print-to-pdf={pdf_path}",
                "--no-pdf-header-footer",
                "file:///" + html_path.replace("\\", "/"),
            ],
            capture_output=True,
            text=True,
            timeout=180,
            creationflags=_NO_WINDOW,
        )
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    if not os.path.isfile(pdf_path) or os.path.getsize(pdf_path) < 1024:
        raise RuntimeError((proc.stderr or "浏览器打印失败").strip()[:400])
    note = "浏览器引擎（简化版式：无页眉页脚/分栏/文本框）"
    if stats.skipped_images:
        note += f"；跳过 {stats.skipped_images} 个不支持的图片格式"
    return PdfResult(True, "browser", pdf_path, note)
