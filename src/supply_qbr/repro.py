"""Make a saved .pptx byte-identical across rebuilds of the same quarter.

python-pptx writes correct XML, but two things in the file depend on the
clock rather than on the data:

1. every zip entry carries the time the file was written, and
2. each chart's embedded Excel workbook (written by XlsxWriter) records its
   own creation time in docProps/core.xml.

normalize_pptx rewrites the zip with every entry stamped with one fixed time
(the data retrieval date), in the order python-pptx wrote them, with the same
file attributes on every operating system, and pins the created and modified
times inside each embedded workbook to that same date. Nothing a reader of
the deck sees changes.
"""

from __future__ import annotations

import hashlib
import io
import re
import zipfile
from datetime import datetime
from pathlib import Path

# Regular file, read/write for the owner and read for others (rw-r--r--),
# stored the same way whatever system builds the deck.
_FILE_ATTR = 0o100644 << 16
_CREATE_SYSTEM = 3  # Unix; fixed so a Windows build gives the same bytes

_W3CDTF = re.compile(
    rb"(<dcterms:(created|modified) xsi:type=\"dcterms:W3CDTF\">)[^<]*(</dcterms:\2>)"
)


def _zip_time(stamp: datetime) -> tuple[int, int, int, int, int, int]:
    if stamp.year < 1980:
        raise ValueError("zip timestamps cannot be earlier than 1980")
    return (stamp.year, stamp.month, stamp.day, stamp.hour, stamp.minute, stamp.second)


def _rezip(entries: list[tuple[zipfile.ZipInfo, bytes]], stamp: datetime) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as out:
        for old, data in entries:
            info = zipfile.ZipInfo(old.filename, date_time=_zip_time(stamp))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = _CREATE_SYSTEM
            info.external_attr = _FILE_ATTR
            out.writestr(info, data)
    return buf.getvalue()


def pin_core_times(core_xml: bytes, stamp: datetime) -> bytes:
    """Set dcterms:created and dcterms:modified in a core.xml part to stamp."""
    value = stamp.strftime("%Y-%m-%dT%H:%M:%SZ").encode()
    return _W3CDTF.sub(lambda m: m.group(1) + value + m.group(3), core_xml)


def _normalize_workbook(blob: bytes, stamp: datetime) -> bytes:
    with zipfile.ZipFile(io.BytesIO(blob)) as zin:
        entries = []
        for info in zin.infolist():
            data = zin.read(info)
            if info.filename == "docProps/core.xml":
                data = pin_core_times(data, stamp)
            entries.append((info, data))
    return _rezip(entries, stamp)


def normalize_pptx(path: Path, stamp: datetime) -> Path:
    """Rewrite the .pptx at path in place so its bytes depend only on its content."""
    path = Path(path)
    with zipfile.ZipFile(path) as zin:
        entries = []
        for info in zin.infolist():
            data = zin.read(info)
            if info.filename.startswith("ppt/embeddings/") and info.filename.endswith(".xlsx"):
                data = _normalize_workbook(data, stamp)
            entries.append((info, data))
    path.write_bytes(_rezip(entries, stamp))
    return path


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
