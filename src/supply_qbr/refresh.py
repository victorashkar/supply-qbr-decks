"""Compare a fresh download with the committed extract.

The publishers add a month at a time and revise earlier months, so before
rebuilding the decks an analyst wants to know three things: which months are
new for each series, which already-published values changed, and whether a
new quarter is now complete for every deck series (so a new deck can be
built). Nothing here writes files; `scripts/fetch_data.py --check` prints the
report and leaves the committed extract alone.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path

Key = tuple[str, str]  # (series_id, "YYYY-MM-01")

# Values in the extract are written with repr(), so an unchanged value reads
# back identical. The tolerance only absorbs float noise, not real revisions:
# the smallest step any series is published in is 0.01 (ratios) or 0.001
# (GSCPI), far above it.
REVISION_TOLERANCE = 1e-9


@dataclass(frozen=True)
class Revision:
    month: str
    old: float
    new: float

    @property
    def change(self) -> float:
        return self.new - self.old


@dataclass
class SeriesChange:
    series_id: str
    new_months: list[str] = field(default_factory=list)
    revisions: list[Revision] = field(default_factory=list)
    dropped_months: list[str] = field(default_factory=list)
    old_last: str | None = None
    new_last: str | None = None

    @property
    def changed(self) -> bool:
        return bool(self.new_months or self.revisions or self.dropped_months)


@dataclass
class RefreshReport:
    series: dict[str, SeriesChange]
    old_quarter: str | None
    new_quarter: str | None

    @property
    def changed(self) -> bool:
        return any(s.changed for s in self.series.values())

    @property
    def new_quarter_complete(self) -> bool:
        # "2026Q4" > "2026Q3" as strings, so plain comparison orders quarters.
        if self.new_quarter is None:
            return False
        return self.old_quarter is None or self.new_quarter > self.old_quarter


def read_extract(path: Path) -> dict[Key, float]:
    """Read data/extract/monthly.csv into {(series_id, month): value}."""
    with path.open(newline="") as fh:
        return {(r["series_id"], r["month"]): float(r["value"]) for r in csv.DictReader(fh)}


def quarter_of(month: str) -> str:
    year, mon = int(month[:4]), int(month[5:7])
    return f"{year}Q{(mon - 1) // 3 + 1}"


def _quarter_months(quarter: str) -> set[str]:
    year, q = int(quarter[:4]), int(quarter[5])
    return {f"{year}-{m:02d}-01" for m in range(3 * q - 2, 3 * q + 1)}


def last_complete_quarter(months: set[str]) -> str | None:
    """Newest quarter whose three months are all present."""
    for quarter in sorted({quarter_of(m) for m in months}, reverse=True):
        if _quarter_months(quarter) <= months:
            return quarter
    return None


def latest_complete_quarter(data: dict[Key, float], series_ids: list[str]) -> str | None:
    """Newest quarter complete for every listed series (the 'latest' deck).

    Same rule as `Warehouse.latest_complete_quarter`: take each series' last
    complete quarter and keep the earliest of them.
    """
    lasts = []
    for sid in series_ids:
        last = last_complete_quarter({m for s, m in data if s == sid})
        if last is None:
            return None
        lasts.append(last)
    return min(lasts)


def compare(
    old: dict[Key, float], new: dict[Key, float], series_ids: list[str], start: str
) -> RefreshReport:
    """Compare two {(series, month): value} tables from `start` onward."""
    old = {k: v for k, v in old.items() if k[1] >= start}
    new = {k: v for k, v in new.items() if k[1] >= start}
    changes: dict[str, SeriesChange] = {}
    for sid in series_ids:
        old_months = {m for s, m in old if s == sid}
        new_months = {m for s, m in new if s == sid}
        change = SeriesChange(
            sid,
            new_months=sorted(new_months - old_months),
            dropped_months=sorted(old_months - new_months),
            old_last=max(old_months, default=None),
            new_last=max(new_months, default=None),
        )
        for month in sorted(old_months & new_months):
            before, after = old[(sid, month)], new[(sid, month)]
            if abs(after - before) > REVISION_TOLERANCE:
                change.revisions.append(Revision(month, before, after))
        changes[sid] = change
    return RefreshReport(
        changes,
        latest_complete_quarter(old, series_ids),
        latest_complete_quarter(new, series_ids),
    )


def _month(m: str | None) -> str:
    return m[:7] if m else "none"


def _value(v: float) -> str:
    return f"{v:,.3f}".rstrip("0").rstrip(".") if abs(v) < 1000 else f"{v:,.0f}"


def format_report(report: RefreshReport) -> list[str]:
    lines = []
    for change in report.series.values():
        head = f"{change.series_id}: latest month {_month(change.old_last)}"
        if change.new_last != change.old_last:
            head += f" -> {_month(change.new_last)}"
        lines.append(head)
        if change.new_months:
            lines.append("  new months: " + ", ".join(_month(m) for m in change.new_months))
        if change.revisions:
            lines.append(f"  revised values: {len(change.revisions)}")
            for r in change.revisions:
                lines.append(
                    f"    {_month(r.month)}: {_value(r.old)} -> {_value(r.new)}"
                    f" ({'+' if r.change >= 0 else '-'}{_value(abs(r.change))})"
                )
        if change.dropped_months:
            lines.append(
                "  months no longer in the download: "
                + ", ".join(_month(m) for m in change.dropped_months)
            )
        if not change.changed:
            lines.append("  no new months, no revisions")
    old_q, new_q = report.old_quarter or "none", report.new_quarter or "none"
    if report.new_quarter_complete:
        lines.append(
            f"Latest complete quarter for all series: {old_q} -> {new_q}. "
            f"{new_q} can now be reported."
        )
    else:
        was = "unchanged" if new_q == old_q else f"was {old_q}"
        lines.append(
            f"Latest complete quarter for all series: {new_q} ({was}); "
            "no new quarter to report yet."
        )
    if any(c.revisions for c in report.series.values()):
        lines.append(
            "Past values were revised: a deck rebuilt from this download can "
            "show different figures for quarters already reported."
        )
    return lines


def check_raw(folder: Path, extract_dir: Path, series_ids: list[str]) -> list[str]:
    """Compare the raw files in `folder` with the extract in `extract_dir`."""
    from .fetch import EXTRACT_START, parse_raw

    manifest, rows = parse_raw(folder)
    fresh = {(sid, month): value for sid, month, value in rows}
    committed = read_extract(extract_dir / "monthly.csv")
    prov_path = extract_dir / "provenance.json"
    prov = json.loads(prov_path.read_text()) if prov_path.exists() else {}
    report = compare(committed, fresh, series_ids, prov.get("extract_start", EXTRACT_START))
    header = [
        f"Committed extract: retrieved {prov.get('retrieved', 'unknown')}, "
        f"GSCPI vintage {prov.get('gscpi_vintage', 'unknown')}",
        f"Fresh download:    retrieved {manifest['retrieved']}, "
        f"GSCPI vintage {manifest['gscpi_vintage']}",
    ]
    return header + format_report(report)
