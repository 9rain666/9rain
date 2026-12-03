"""Drive the GUI through a full run so a screenshot can capture the result panel.

Developer aid, not part of the product.  Instead of simulating clicks it runs
the pipeline in Python and calls the page's own ``renderResult(report)``, which
is deterministic and avoids async timing issues.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src")))

import webview  # noqa: E402

from docx_naturalizer.cli import _content_for  # noqa: E402
from docx_naturalizer.core.pipeline import Options, process  # noqa: E402
from docx_naturalizer.ui.app import Api, _read_index, bind_window  # noqa: E402

TARGET = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "samples/lab-report.docx")
LEVEL = sys.argv[2] if len(sys.argv) > 2 else "standard"


def main() -> int:
    api = Api(TARGET)
    window = webview.create_window(
        "9rain · demo",
        html=_read_index(),
        js_api=api,
        width=1020,
        height=780,
    )
    bind_window(window)

    def drive():
        # Wait for the page script to be live.
        for _ in range(40):
            try:
                if window.evaluate_js("typeof renderResult === 'function'"):
                    break
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.5)

        out = os.path.join(tempfile.mkdtemp(prefix="dn-demo-"), "demo.docx")
        result = process(TARGET, out, Options(mode="revision", content=_content_for(LEVEL)))
        report = json.dumps(result.report, ensure_ascii=False)
        try:
            window.evaluate_js(
                f"renderResult({report}); "
                "document.querySelector('#resultPanel').scrollIntoView({block:'start'});"
            )
        except Exception as exc:  # noqa: BLE001
            print("render error:", exc)

    webview.start(drive)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
