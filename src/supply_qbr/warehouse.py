"""Query the quarterly rollups in the DuckDB file that dbt builds."""

from __future__ import annotations

import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

import duckdb

from .dbt_build import DbtSummary, run_dbt_build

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


_ROW_COLUMNS = (
    "series_id, quarter, avg_value, prev_q_value, qoq_diff, qoq_pct, "
    "prev_y_value, yoy_diff, yoy_pct"
)


def quarter_index(quarter: str) -> int:
    """Running quarter number (year * 4 + quarter - 1), the qidx column dbt writes."""
    year, qtr = parse_quarter(quarter)
    return year * 4 + qtr - 1


class Warehouse:
    """Read-only view of the DuckDB file built by the dbt project in dbt/.

    The quarterly rollup itself is the dbt model dbt/models/marts/quarterly.sql;
    this class only queries the tables dbt built (quarterly, quarter_coverage).
    """

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        if not self.db_path.exists():
            raise FileNotFoundError(
                f"{self.db_path} not found; run dbt build (see README) or Warehouse.from_csv"
            )
        self.con = duckdb.connect(str(self.db_path), read_only=True)
        tables = {r[0] for r in self.con.execute("SELECT table_name FROM information_schema.tables").fetchall()}
        missing = {"quarterly", "quarter_coverage"} - tables
        if missing:
            raise ValueError(f"{self.db_path} has no {', '.join(sorted(missing))} table; was it built by dbt?")
        self.dbt_summary: DbtSummary | None = None

    @classmethod
    def from_csv(cls, monthly_csv: Path, db_path: Path | None = None) -> "Warehouse":
        """Run dbt build over monthly_csv, then open the DuckDB file it wrote.

        Without db_path the file goes to a temporary directory that lives as
        long as the returned Warehouse.
        """
        tmp = None
        if db_path is None:
            tmp = tempfile.TemporaryDirectory(prefix="supply-qbr-wh-")
            db_path = Path(tmp.name) / "warehouse.duckdb"
        summary = run_dbt_build(monthly_csv, db_path)
        wh = cls(db_path)
        wh.dbt_summary = summary
        wh._tmp = tmp
        return wh

    def quarters(self, series_id: str) -> list[QuarterRow]:
        rows = self.con.execute(
            f"SELECT {_ROW_COLUMNS} FROM quarterly WHERE series_id = ? ORDER BY qidx",
            [series_id],
        ).fetchall()
        return [QuarterRow(*r) for r in rows]

    def quarter(self, series_id: str, quarter: str) -> QuarterRow:
        parse_quarter(quarter)
        row = self.con.execute(
            f"SELECT {_ROW_COLUMNS} FROM quarterly WHERE series_id = ? AND quarter = ?",
            [series_id, quarter],
        ).fetchone()
        if row is None:
            self._refuse(series_id, quarter)
        return QuarterRow(*row)

    def _refuse(self, series_id: str, quarter: str) -> None:
        have = self.con.execute(
            "SELECT n_months FROM quarter_coverage WHERE series_id = ? AND quarter = ?",
            [series_id, quarter],
        ).fetchone()
        months = have[0] if have else 0
        raise IncompleteQuarterError(
            f"{series_id} {quarter} has {months} of 3 months; refusing to report it"
        )

    def history(self, series_id: str, end_quarter: str, n: int) -> list[QuarterRow]:
        """The n complete quarters ending at end_quarter, oldest first.

        One range query on qidx fetches all n rows. If any quarter in the
        range is not in the quarterly table (no months, or fewer than three),
        the oldest such quarter is refused with the same error as quarter().
        """
        if n < 1:
            raise ValueError(f"history needs at least one quarter, got n={n}")
        end = quarter_index(end_quarter)
        start = end - (n - 1)
        rows = self.con.execute(
            f"SELECT {_ROW_COLUMNS}, qidx FROM quarterly "
            "WHERE series_id = ? AND qidx BETWEEN ? AND ? ORDER BY qidx",
            [series_id, start, end],
        ).fetchall()
        got = [r[-1] for r in rows]
        if got != list(range(start, end + 1)):
            missing = next(i for i in range(start, end + 1) if i not in set(got))
            self._refuse(series_id, f"{missing // 4}Q{missing % 4 + 1}")
        return [QuarterRow(*r[:-1]) for r in rows]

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
