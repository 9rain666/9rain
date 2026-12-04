# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for docx-naturalizer (onedir, windowed).

Notes
-----
* ``collect_data_files('docx')`` is mandatory: ``python-docx`` ships
  ``templates/default.docx`` and friends, and without them ``Document()`` raises
  at import-adjacent time — the classic "exe 闪退".  The self-test exercises
  exactly that call path.
* ``upx=False`` on purpose: UPX-compressed bootloaders are a well-known
  false-positive magnet for Defender/SmartScreen.
* ``onedir`` instead of ``onefile``: faster cold start and fewer AV flags.
"""

import os

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
SRC = os.path.join(ROOT, "src")

datas = [
    (
        os.path.join(SRC, "docx_naturalizer", "ui", "web", "index.html"),
        os.path.join("docx_naturalizer", "ui", "web"),
    ),
    (
        os.path.join(SRC, "docx_naturalizer", "ui", "web", "assets"),
        os.path.join("docx_naturalizer", "ui", "web", "assets"),
    ),
]
datas += collect_data_files("docx")

binaries = []
binaries += collect_dynamic_libs("clr_loader")
binaries += collect_dynamic_libs("pythonnet")

hiddenimports = [
    "webview.platforms.edgechromium",
    "webview.platforms.winforms",
    "clr",
    "pythonnet",
    "clr_loader",
    "clr_loader.util",
    "docx",
    "docx.opc",
    "docx.oxml",
    "lxml.etree",
    # Lazy imports: the compat fallback and the shared UI helpers must be
    # bundled even though they are only imported when webview is unavailable.
    "docx_naturalizer.ui.compat",
    "docx_naturalizer.ui.common",
    "docx_naturalizer.ui.app",
    "docx_naturalizer.core.local_model",
    "docx_naturalizer.core.postprocess",
    "docx_naturalizer.core.english",
    "docx_naturalizer.core.shaping",
]

excludes = [
    "tkinter",
    "unittest",
    "pydoc",
    "doctest",
    "lib2to3",
    "test",
    "pytest",
    "pygments",
    "setuptools",
    "pip",
    "IPython",
]

a = Analysis(
    [os.path.join(SRC, "docx_naturalizer", "__main__.py")],
    pathex=[SRC],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="9rain",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=os.path.join(ROOT, "build", "icon.ico") if os.path.isfile(os.path.join(ROOT, "build", "icon.ico")) else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="9rain",
)
