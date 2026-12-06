"""Load the tidy monthly table into DuckDB and query quarterly rollups."""

from __future__ import annotations

import re
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

import duckdb

QUARTER_RE = re.compile(r"^(\d{4})Q([1-4])$")


class IncompleteQuarterError(ValueError):
    """Raised when a quarter is asked for before all three months exist."""


@dataclass(frozen=True)
class QuarterRow:
    series_id: str
    quarter: str
    avg_value: float
    prev_q_value: float | None
    qoq_diff: float | None
    qoq_pct: float | None
    prev_y_value: float | None
    yoy_diff: float | None
    yoy_pct: float | None


def parse_quarter(text: str) -> tuple[int, int]:
    m = QUARTER_RE.match(text)
    if not m:
        raise ValueError(f"quarter must look like 2026Q3, got {text!r}")
    return int(m.group(1)), int(m.group(2))


def shift_quarter(quarter: str, n: int) -> str:
    year, qtr = parse_quarter(quarter)
    idx = year * 4 + qtr - 1 + n
    return f"{idx // 4}Q{idx % 4 + 1}"


def quarter_label(quarter: str) -> str:
    year, qtr = parse_quarter(quarter)
    return f"Q{qtr} {year}"


class Warehouse:
    def __init__(self, monthly_csv: Path):
        self.monthly_csv = Path(monthly_csv)
        self.con = duckdb.connect(":memory:")
        self.con.execute(
            "CREATE TABLE monthly AS SELECT series_id, CAST(month AS DATE) AS month, "
            "CAST(value AS DOUBLE) AS value FROM read_csv(?, header = true, "
            "columns = {'series_id': 'VARCHAR', 'month': 'DATE', 'value': 'DOUBLE'})",
            [str(self.monthly_csv)],
        )
        sql = resources.files("supply_qbr").joinpath("sql/quarterly.sql").read_text()
        self.con.execute(sql)

    def quarters(self, series_id: str) -> list[QuarterRow]:
        rows = self.con.execute(
            "SELECT series_id, quarter, avg_value, prev_q_value, qoq_diff, qoq_pct, "
            "prev_y_value, yoy_diff, yoy_pct FROM quarterly WHERE series_id = ? "
            "ORDER BY qidx",
            [series_id],
        ).fetchall()
        return [QuarterRow(*r) for r in rows]

    def quarter(self, series_id: str, quarter: str) -> QuarterRow:
        parse_quarter(quarter)
        row = self.con.execute(
            "SELECT series_id, quarter, avg_value, prev_q_value, qoq_diff, qoq_pct, "
            "prev_y_value, yoy_diff, yoy_pct FROM quarterly "
            "WHERE series_id = ? AND quarter = ?",
            [series_id, quarter],
        ).fetchone()
        if row is None:
            have = self.con.execute(
                "SELECT n_months FROM quarter_coverage WHERE series_id = ? AND quarter = ?",
                [series_id, quarter],
            ).fetchone()
            months = have[0] if have else 0
            raise IncompleteQuarterError(
                f"{series_id} {quarter} has {months} of 3 months; refusing to report it"
            )
        return QuarterRow(*row)

    def history(self, series_id: str, end_quarter: str, n: int) -> list[QuarterRow]:
        """The n complete quarters ending at end_quarter, oldest first."""
        start = shift_quarter(end_quarter, -(n - 1))
        return [self.quarter(series_id, shift_quarter(start, i)) for i in range(n)]

    def latest_complete_quarter(self, series_ids: list[str]) -> str:
        """Newest quarter that is complete for every listed series."""
        row = self.con.execute(
            "SELECT min(last_q) FROM (SELECT series_id, max(qidx) AS last_q "
            "FROM quarterly WHERE series_id IN (SELECT unnest(?)) GROUP BY series_id)",
            [series_ids],
        ).fetchone()
        if row is None or row[0] is None:
            raise IncompleteQuarterError("no complete quarter for the requested series")
        idx = row[0]
        return f"{idx // 4}Q{idx % 4 + 1}"
