"""Start the compat HTTP server on a fixed port for headless verification."""

from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src")))

from docx_naturalizer.ui.compat import start_server  # noqa: E402


def main() -> int:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    httpd = start_server(port)
    print(f"serving on {httpd.server_address[1]}", flush=True)
    try:
        time.sleep(300)
    finally:
        httpd.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
