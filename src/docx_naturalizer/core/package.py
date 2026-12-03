"""OPC (zip) container handling.

The golden rule: **only the parts we actually edit are re-serialised**.  Every
other part (images, footnotes, media, embedded fonts, customXml …) is copied
byte-for-byte.  That is what keeps pictures and tables intact, and it is why we
do not round-trip the file through ``python-docx``'s package writer.
"""

from __future__ import annotations

import io
import os
import posixpath
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field

from lxml import etree

DOCUMENT = "word/document.xml"
STYLES = "word/styles.xml"
FOOTNOTES = "word/footnotes.xml"
ENDNOTES = "word/endnotes.xml"
NUMBERING = "word/numbering.xml"
HEADER_PREFIX = "word/header"
FOOTER_PREFIX = "word/footer"
CONTENT_TYPES = "[Content_Types].xml"


class DocxError(Exception):
    """Base error for unreadable / unsupported documents."""


@dataclass
class DocxPackage:
    """An in-memory OPC package with lazy XML parsing and dirty tracking."""

    parts: dict[str, bytes] = field(repr=False)
    order: list[str]
    comment: str = ""
    _xml: dict[str, etree._Element] = field(default_factory=dict, repr=False)
    _dirty: set[str] = field(default_factory=set, repr=False)

    # -- construction -----------------------------------------------------
    @classmethod
    def open(cls, path: str | os.PathLike[str]) -> "DocxPackage":
        path = os.fspath(path)
        if not os.path.isfile(path):
            raise DocxError(f"文件不存在：{path}")
        try:
            with zipfile.ZipFile(path) as zf:
                bad = zf.testzip()
                if bad is not None:
                    raise DocxError(f"压缩包损坏（首个坏部件：{bad}）")
                parts: dict[str, bytes] = {}
                order: list[str] = []
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    order.append(info.filename)
                    parts[info.filename] = zf.read(info.filename)
        except zipfile.BadZipFile as exc:  # .doc renamed to .docx, or a damaged file
            raise DocxError("不是有效的 .docx（ZIP/OPC）文件；若是旧版 .doc 请先用 Word 另存为 .docx") from exc
        if DOCUMENT not in parts:
            raise DocxError("缺少 word/document.xml，无法作为 Word 文档处理")
        return cls(parts=parts, order=order)

    @classmethod
    def from_bytes(cls, data: bytes) -> "DocxPackage":
        with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as fh:
            fh.write(data)
            tmp = fh.name
        try:
            return cls.open(tmp)
        finally:
            try:
                os.unlink(tmp)
            except OSError:
                pass

    # -- XML access -------------------------------------------------------
    def xml(self, name: str) -> etree._Element:
        cached = self._xml.get(name)
        if cached is not None:
            return cached
        raw = self.parts.get(name)
        if raw is None:
            raise DocxError(f"缺少部件 {name}")
        parser = etree.XMLParser(resolve_entities=False, huge_tree=True, remove_blank_text=False)
        try:
            root = etree.fromstring(raw, parser)
        except etree.XMLSyntaxError as exc:
            raise DocxError(f"部件 {name} 的 XML 无法解析：{exc}") from exc
        self._xml[name] = root
        return root

    def touch(self, name: str) -> None:
        """Mark a part as modified so it is re-serialised on save."""
        self._dirty.add(name)

    def has(self, name: str) -> bool:
        return name in self.parts

    def xml_names(self) -> list[str]:
        return [n for n in self.order if n.endswith(".xml")]

    # -- traversal --------------------------------------------------------
    def body(self) -> etree._Element:
        return self.xml(DOCUMENT).find("{%s}body" % _W)

    def iter_body_paragraphs(self):
        """Yield top-level ``w:p`` in document order from ``w:body``.

        Paragraphs nested in tables, text boxes or content controls are
        intentionally **not** yielded: they are frozen in this MVP.
        """
        body = self.body()
        for child in body:
            if child.tag == "{%s}p" % _W:
                yield child

    def iter_all_paragraphs(self):
        """Yield every paragraph in body *and* tables (read-only diagnostics)."""
        body = self.body()
        yield from body.iter("{%s}p" % _W)

    # -- serialisation ----------------------------------------------------
    def _serialise(self, name: str) -> bytes:
        root = self._xml[name]
        return etree.tostring(
            root,
            xml_declaration=True,
            encoding="UTF-8",
            standalone=True,
        )

    def to_bytes(self) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            emitted: set[str] = set()
            for name in self.order:
                if name in emitted:
                    continue
                payload = self._serialise(name) if name in self._dirty and name in self._xml else self.parts[name]
                zf.writestr(name, payload)
                emitted.add(name)
            # Parts added after open() (never happens today, but keep it honest).
            for name, payload in self.parts.items():
                if name not in emitted:
                    zf.writestr(name, payload)
        return buf.getvalue()

    def save(self, path: str | os.PathLike[str]) -> None:
        """Atomically write the package, keeping a ``.bak`` of an existing target."""
        path = os.fspath(path)
        directory = os.path.dirname(os.path.abspath(path)) or "."
        os.makedirs(directory, exist_ok=True)
        if os.path.exists(path):
            backup = f"{path}.bak"
            shutil.copy2(path, backup)
        payload = self.to_bytes()
        fd, tmp = tempfile.mkstemp(prefix=".dn-", suffix=".docx", dir=directory)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(payload)
            os.replace(tmp, path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise


_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def resolve_rel_target(source_part: str, target: str) -> str:
    """Resolve an OPC relationship target relative to its source part."""
    if target.startswith("/"):
        return target.lstrip("/")
    base = posixpath.dirname(source_part)
    return posixpath.normpath(posixpath.join(base, target))
