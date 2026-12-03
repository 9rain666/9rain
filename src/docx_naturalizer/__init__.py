"""docx-naturalizer: offline format cleanup + rule-based Chinese rewriting for .docx.

The package is intentionally split into a GUI-free ``core`` (pure functions over
OOXML parts) and thin shells (``cli`` and ``ui``).  Both shells call the same
pipeline, so a future plugin or web front-end costs almost nothing.
"""

__version__ = "0.1.0"
