"""Entry point.

* ``python -m docx_naturalizer``            -> GUI
* ``python -m docx_naturalizer file.docx``  -> GUI with the file preloaded
* ``python -m docx_naturalizer --selftest`` -> headless packaged-build check

All imports are absolute on purpose: PyInstaller runs this file as a top-level
script, where ``__package__`` is empty and relative imports raise
``ImportError`` — which, in a windowed build, surfaces only as a silent crash.
"""

from __future__ import annotations

import sys


def main() -> int:
    if "--selftest" in sys.argv:
        from docx_naturalizer.selftest import run

        return run()
    from docx_naturalizer.ui.app import main as gui_main

    return gui_main(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
