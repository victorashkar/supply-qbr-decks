"""Read data/extract/provenance.json, the record of where the extract came from.

fetch.write_extract writes this file next to monthly.csv: the retrieval
date, the GSCPI release (vintage) that was read, the first month kept, the
row count, and for each raw download its URL, size and SHA-256 checksum.
The method and sources slide is built from it, and the verifier checks that
slide against it, so a missing or incomplete file is an error, not a blank.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class ProvenanceError(ValueError):
    pass


@dataclass(frozen=True)
class RawFile:
    file: str
    url: str
    sha256: str
    bytes: int


@dataclass(frozen=True)
class Provenance:
    retrieved: str
    gscpi_vintage: str
    extract_start: str
    rows: int
    extract_sha256: str
    raw_files: dict[str, RawFile]

    @classmethod
    def from_dict(cls, d: dict) -> "Provenance":
        missing = [k for k in ("retrieved", "gscpi_vintage", "extract_start", "rows",
                               "extract_sha256", "raw_files") if k not in d]
        if missing:
            raise ProvenanceError(f"provenance is missing {', '.join(missing)}")
        for key in ("retrieved", "gscpi_vintage", "extract_start"):
            if not DATE_RE.match(str(d[key])):
                raise ProvenanceError(f"provenance {key} {d[key]!r} is not a YYYY-MM-DD date")
        if not isinstance(d["rows"], int) or d["rows"] <= 0:
            raise ProvenanceError(f"provenance rows {d['rows']!r} is not a positive count")
        raw = {}
        for sid, f in d["raw_files"].items():
            try:
                raw[sid] = RawFile(f["file"], f["url"], f["sha256"], int(f["bytes"]))
            except KeyError as exc:
                raise ProvenanceError(f"provenance raw file {sid} has no {exc.args[0]}") from None
            if not SHA256_RE.match(raw[sid].sha256):
                raise ProvenanceError(f"provenance raw file {sid} has a malformed checksum")
        if not SHA256_RE.match(str(d["extract_sha256"])):
            raise ProvenanceError("provenance extract_sha256 is malformed")
        return cls(d["retrieved"], d["gscpi_vintage"], d["extract_start"], d["rows"],
                   d["extract_sha256"], raw)

    def require(self, series_ids: list[str]) -> None:
        """Every series on the deck must have a recorded raw download."""
        absent = [s for s in series_ids if s not in self.raw_files]
        if absent:
            raise ProvenanceError(f"provenance has no raw file for {', '.join(absent)}")


def load_provenance(path: Path) -> Provenance:
    return Provenance.from_dict(json.loads(Path(path).read_text()))
