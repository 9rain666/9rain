"""Entry point.

* ``python -m docx_naturalizer``            -> GUI
* ``python -m docx_naturalizer file.docx``  -> GUI with the file preloaded
* ``python -m docx_naturalizer --selftest`` -> headless packaged-build check

All imports are absolute on purpose: PyInstaller runs this file as a top-level
script, where ``__package__`` is empty and relative imports raise
``ImportError`` — which, in a windowed build, surfaces only as a silent crash.

Before importing anything GUI-related we verify the one native dependency
(pythonnet's managed DLL).  A damaged DLL is the single most common field
failure, and without this check the user sees a 40-line traceback instead of an
actionable sentence.
"""

from __future__ import annotations

import os
import sys

PYTHONNET_DLL_SIZE = 451584  # Python.Runtime.dll from pythonnet 3.2.1


def _fatal(title: str, detail: str) -> None:
    """Show a Chinese message box without importing anything GUI-ish."""
    text = (
        f"{detail}\n\n"
        "建议按顺序排查：\n"
        "1. 删掉整个 9rain 文件夹，重新解压\n"
        "   （解压前先把压缩包加入杀毒软件白名单）\n"
        "2. 确认系统已启用 .NET Framework 4.8（Win10 1903+ / Win11 自带）\n"
        "3. 如仍失败，运行微软的 .NET Framework 修复工具\n\n"
        "把这个提示截图发回反馈即可。"
    )
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, text, title, 0x10)
    except Exception:  # noqa: BLE001
        print(f"{title}\n{text}", file=sys.stderr)


def _preflight() -> tuple[bool, str]:
    """Check the bundled pythonnet DLL when frozen.  Returns (ok, detail)."""
    if not getattr(sys, "frozen", False):
        return True, ""
    base = os.path.dirname(os.path.abspath(sys.executable))
    dll = os.path.join(base, "_internal", "pythonnet", "runtime", "Python.Runtime.dll")
    if not os.path.isfile(dll):
        return False, f"缺少运行文件：\n{dll}"
    size = os.path.getsize(dll)
    if size != PYTHONNET_DLL_SIZE:
        return False, (
            f"运行文件损坏：\n{dll}\n"
            f"当前 {size} 字节，应为 {PYTHONNET_DLL_SIZE} 字节。\n"
            "通常是解压不完整或被杀毒软件截断。"
        )
    return True, ""


def _find_docx(argv: list[str]) -> str | None:
    for arg in argv[1:]:
        if arg.lower().endswith(".docx") and os.path.isfile(arg):
            return os.path.abspath(arg)
    return None


def _run_compat(target: str | None) -> int:
    from docx_naturalizer.ui.compat import run as compat_run

    return compat_run(target)


def main() -> int:
    if "--selftest" in sys.argv:
        from docx_naturalizer.selftest import run

        return run()

    target = _find_docx(sys.argv)

    # ``--compat`` forces the Edge-based UI even when pywebview works; useful
    # for reproducing field reports without uninstalling anything.
    if "--compat" in sys.argv:
        return _run_compat(target)

    # A damaged pythonnet DLL only breaks the pywebview shell — the compat
    # shell needs no pythonnet at all, so take it immediately instead of dying
    # with a dialog the user cannot act on.
    ok, detail = _preflight()
    if not ok:
        try:
            return _run_compat(target)
        except Exception as exc:  # noqa: BLE001
            _fatal(
                "9rain 启动失败",
                detail + f"\n\n兼容模式也启动失败：\n{type(exc).__name__}: {exc}",
            )
            return 1

    try:
        from docx_naturalizer.ui.app import main as gui_main
    except Exception as exc:  # noqa: BLE001
        try:
            return _run_compat(target)
        except Exception as exc2:  # noqa: BLE001
            _fatal(
                "9rain 启动失败",
                "界面组件加载失败：\n"
                f"{type(exc).__name__}: {exc}\n\n"
                f"兼容模式也启动失败：\n{type(exc2).__name__}: {exc2}\n\n"
                "这通常意味着 .NET Framework 组件异常，或运行文件被拦截。",
            )
            return 1

    return gui_main(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
