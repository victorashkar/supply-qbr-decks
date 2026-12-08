"""Turn the raw downloads into one tidy monthly table.

Output rows are (series_id, month, value) where month is the first day of the
month as an ISO date string. Missing observations are dropped, not filled.

A malformed file stops the parse with a ValueError that names the series and
the line: an empty file, a line cut off before its value, a value that is not
a finite number, or a second value for a month already read. An interrupted
download looks like the first two, and none of them should reach a deck.
"""

from __future__ import annotations

import csv
import io
import math
from datetime import date, datetime

MISSING = {"", ".", "#N/A", "NA", "N/A"}

Row = tuple[str, str, float]


def _month_start(d: date) -> str:
    return date(d.year, d.month, 1).isoformat()


def _value(raw: str, where: str) -> float:
    try:
        x = float(raw)
    except ValueError:
        raise ValueError(f"{where}: value {raw!r} is not a number") from None
    if not math.isfinite(x):
        # float() accepts "nan" and "inf"; a quarter average over them is
        # meaningless, so they are refused here, not left to the dbt tests.
        raise ValueError(f"{where}: value {raw!r} is not a finite number")
    return x


def _add(rows: list[Row], seen: set[str], row: Row, where: str) -> None:
    month = row[1]
    if month in seen:
        # A plain row count would take two January values for two of the
        # quarter's three months.
        raise ValueError(f"{where}: second value for month {month}")
    seen.add(month)
    rows.append(row)


def parse_fred_csv(text: str, series_id: str) -> list[Row]:
    """Parse a FRED fredgraph.csv download (columns: date, series_id)."""
    reader = csv.reader(io.StringIO(text))
    header = next(reader, None)
    if header is None:
        raise ValueError(f"{series_id}: file is empty")
    if len(header) != 2 or header[1].strip() != series_id:
        raise ValueError(f"unexpected FRED header for {series_id}: {header}")
    rows: list[Row] = []
    seen: set[str] = set()
    for record in reader:
        if not record:
            continue
        where = f"{series_id} line {reader.line_num}"
        if len(record) != 2:
            raise ValueError(f"{where}: expected 2 fields (date, value), got {len(record)}: {record}")
        day, raw = record[0].strip(), record[1].strip()
        if raw in MISSING:
            continue
        try:
            d = date.fromisoformat(day)
        except ValueError:
            raise ValueError(f"{where}: date {day!r} is not YYYY-MM-DD") from None
        _add(rows, seen, (series_id, _month_start(d), _value(raw, where)), where)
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
    header = next(reader, None)
    if header is None:
        raise ValueError("GSCPI: file is empty")
    if not header or header[0].strip() != "Date":
        raise ValueError(f"unexpected GSCPI header: {header[:3]}")
    # An empty header cell (a trailing comma) is not a vintage.
    vintages = [(_parse_gscpi_day(h), i) for i, h in enumerate(header) if i > 0 and h.strip()]
    if not vintages:
        raise ValueError("GSCPI file has no vintage columns")
    newest, col = max(vintages)
    rows: list[Row] = []
    seen: set[str] = set()
    for record in reader:
        if len(record) <= col:
            continue
        raw = record[col].strip()
        if raw in MISSING:
            continue
        where = f"GSCPI line {reader.line_num}"
        try:
            day = _parse_gscpi_day(record[0])
        except ValueError as e:
            raise ValueError(f"{where}: {e}") from None
        _add(rows, seen, ("GSCPI", _month_start(day), _value(raw, where)), where)
    return newest.isoformat(), rows
