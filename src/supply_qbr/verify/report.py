"""The verify report: what was checked on each slide and what failed.

A "figure" is one number token in slide text, one numeric table cell, or one
chart point. SlideReport.check() counts one figure of a given kind and keeps
the message when it does not match; other problems (a missing shape, a wrong
layout) go straight into `errors` without being counted as figures.
DeckReport adds the slides up and gives the plain data that
`supply-qbr verify --json` writes (docs/verify-report.schema.json).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

# Kinds of figure, each counted separately in the report.
TEXT, CELL, POINT = "text", "cell", "point"
# Version of the JSON layout written by DeckReport.to_dict(); bump it when a
# key is renamed or removed so a reader of an uploaded report can tell.
REPORT_SCHEMA_VERSION = 1


def percent(matched: int, checked: int) -> float | None:
    """Share of checked figures that matched, in percent to one decimal.

    None when nothing was checked, so an empty slide does not read as 100%.
    """
    return None if checked == 0 else round(100.0 * matched / checked, 1)


@dataclass
class SlideReport:
    index: int
    key: str
    checked: int = 0
    matched: int = 0
    text_figures: int = 0
    table_cells: int = 0
    chart_points: int = 0
    errors: list[str] = field(default_factory=list)

    def check(self, ok: bool, message: str, kind: str = TEXT) -> None:
        if kind == TEXT:
            self.text_figures += 1
        elif kind == CELL:
            self.table_cells += 1
        elif kind == POINT:
            self.chart_points += 1
        else:
            raise ValueError(f"unknown figure kind {kind!r}")
        self.checked += 1
        if ok:
            self.matched += 1
        else:
            self.errors.append(message)

    @property
    def ok(self) -> bool:
        return not self.errors and self.checked == self.matched

    def to_dict(self) -> dict:
        return {
            "index": self.index,
            "key": self.key,
            "ok": self.ok,
            "figures_checked": self.checked,
            "figures_matched": self.matched,
            "percent_matched": percent(self.matched, self.checked),
            "text_figures": self.text_figures,
            "table_cells": self.table_cells,
            "chart_points": self.chart_points,
            "errors": list(self.errors),
        }


@dataclass
class DeckReport:
    path: str
    slides: list[SlideReport]
    structural_errors: list[str] = field(default_factory=list)
    quarter: str = ""

    @property
    def checked(self) -> int:
        return sum(s.checked for s in self.slides)

    @property
    def matched(self) -> int:
        return sum(s.matched for s in self.slides)

    @property
    def errors(self) -> list[str]:
        return self.structural_errors + [e for s in self.slides for e in s.errors]

    @property
    def ok(self) -> bool:
        return not self.errors and self.checked == self.matched

    def summary_line(self) -> str:
        return f"verify: {self.matched} of {self.checked} figures match"

    def to_dict(self) -> dict:
        """The report as JSON-ready data: deck totals, then one entry per slide.

        Totals are sums over the slides. `errors` holds the deck-level
        problems (slide count, masters, quarter); each slide lists its own,
        and `error_count` counts both.
        """
        return {
            "schema_version": REPORT_SCHEMA_VERSION,
            "deck": self.path,
            "quarter": self.quarter,
            "ok": self.ok,
            "figures_checked": self.checked,
            "figures_matched": self.matched,
            "percent_matched": percent(self.matched, self.checked),
            "text_figures": sum(s.text_figures for s in self.slides),
            "table_cells": sum(s.table_cells for s in self.slides),
            "chart_points": sum(s.chart_points for s in self.slides),
            "error_count": len(self.errors),
            "errors": list(self.structural_errors),
            "slides": [s.to_dict() for s in self.slides],
        }

    def write_json(self, path: Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")
        return path
