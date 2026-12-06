"""Turn the raw downloads into one tidy monthly table.

Output rows are (series_id, month, value) where month is the first day of the
month as an ISO date string. Missing observations are dropped, not filled.
"""

from __future__ import annotations

import csv
import io
from datetime import date, datetime

MISSING = {"", ".", "#N/A", "NA", "N/A"}

Row = tuple[str, str, float]


def _month_start(d: date) -> str:
    return date(d.year, d.month, 1).isoformat()


def parse_fred_csv(text: str, series_id: str) -> list[Row]:
    """Parse a FRED fredgraph.csv download (columns: date, series_id)."""
    reader = csv.reader(io.StringIO(text))
    header = next(reader)
    if len(header) != 2 or header[1].strip() != series_id:
        raise ValueError(f"unexpected FRED header for {series_id}: {header}")
    rows: list[Row] = []
    for record in reader:
        if not record:
            continue
        day, raw = record[0].strip(), record[1].strip()
        if raw in MISSING:
            continue
        d = date.fromisoformat(day)
        rows.append((series_id, _month_start(d), float(raw)))
    return rows


def _parse_gscpi_day(text: str) -> date:
    # Rows use "30-Sep-97"; vintage headers use "9/1/2026".
    for fmt in ("%d-%b-%y", "%m/%d/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognised GSCPI date: {text!r}")


def parse_gscpi_csv(text: str) -> tuple[str, list[Row]]:
    """Parse the New York Fed GSCPI interactive CSV.

    The file has one column per monthly release (vintage). Each release
    revises history, so mixing vintages would mix two different estimates.
    We keep only the newest vintage and return its date with the rows.
    """
    reader = csv.reader(io.StringIO(text))
    header = next(reader)
    if not header or header[0].strip() != "Date":
        raise ValueError(f"unexpected GSCPI header: {header[:3]}")
    vintages = [(_parse_gscpi_day(h), i) for i, h in enumerate(header) if i > 0]
    if not vintages:
        raise ValueError("GSCPI file has no vintage columns")
    newest, col = max(vintages)
    rows: list[Row] = []
    for record in reader:
        if len(record) <= col:
            continue
        raw = record[col].strip()
        if raw in MISSING:
            continue
        rows.append(("GSCPI", _month_start(_parse_gscpi_day(record[0])), float(raw)))
    return newest.isoformat(), rows
