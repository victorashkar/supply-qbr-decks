"""Download the five public series and write the small committed extract.

`fetch_raw` saves the untouched downloads into data/raw/<retrieval date>/ with
a manifest of URLs and SHA-256 checksums, so a later run can be repeated
offline from exactly the same bytes. `write_extract` parses those files and
writes data/extract/monthly.csv, the trimmed tidy table that is committed to
the repo and that tests and decks read.
"""

from __future__ import annotations

import csv
import hashlib
import json
import urllib.request
from collections.abc import Callable
from datetime import date
from pathlib import Path

from .parse import parse_fred_csv, parse_gscpi_csv
from .sources import SERIES

USER_AGENT = "supply-qbr-decks/0.1 (public data fetch)"
EXTRACT_START = "2018-01-01"

Opener = Callable[[str], bytes]


def http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fetch_raw(root: Path, retrieved: date, opener: Opener = http_get) -> Path:
    """Download every series into root/<retrieved>/ and write manifest.json."""
    folder = root / retrieved.isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    files = {}
    for series in SERIES.values():
        data = opener(series.url)
        name = f"{series.series_id}.csv"
        (folder / name).write_bytes(data)
        files[series.series_id] = {
            "file": name,
            "url": series.url,
            "sha256": sha256(data),
            "bytes": len(data),
        }
    manifest = {"retrieved": retrieved.isoformat(), "files": files}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return folder


def verify_raw(folder: Path) -> dict:
    """Check every raw file against its manifest checksum; return the manifest."""
    manifest = json.loads((folder / "manifest.json").read_text())
    for series_id, info in manifest["files"].items():
        digest = sha256((folder / info["file"]).read_bytes())
        if digest != info["sha256"]:
            raise ValueError(f"{series_id}: checksum mismatch in {folder}")
    return manifest


def parse_raw(folder: Path) -> tuple[dict, list[tuple[str, str, float]]]:
    manifest = verify_raw(folder)
    rows: list[tuple[str, str, float]] = []
    gscpi_vintage = None
    for series_id, info in manifest["files"].items():
        text = (folder / info["file"]).read_text(encoding="utf-8-sig")
        if series_id == "GSCPI":
            gscpi_vintage, parsed = parse_gscpi_csv(text)
        else:
            parsed = parse_fred_csv(text, series_id)
        rows.extend(parsed)
    manifest = dict(manifest, gscpi_vintage=gscpi_vintage)
    return manifest, rows


def write_extract(folder: Path, out_dir: Path, start: str = EXTRACT_START) -> Path:
    """Write the trimmed monthly table plus a provenance manifest."""
    manifest, rows = parse_raw(folder)
    kept = sorted(r for r in rows if r[1] >= start)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "monthly.csv"
    with path.open("w", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(["series_id", "month", "value"])
        for series_id, month, value in kept:
            writer.writerow([series_id, month, repr(value)])
    provenance = {
        "retrieved": manifest["retrieved"],
        "gscpi_vintage": manifest["gscpi_vintage"],
        "extract_start": start,
        "raw_files": manifest["files"],
        "extract_sha256": sha256(path.read_bytes()),
        "rows": len(kept),
    }
    (out_dir / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    return path
