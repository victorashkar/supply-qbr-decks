"""Command line: build and verify quarterly review decks.

  supply-qbr build [--quarter 2026Q3|latest] [--data data/extract] [--out artifacts] [--db FILE]
  supply-qbr verify artifacts/supply-qbr-2026Q3.pptx [--data data/extract] [--db FILE]
  supply-qbr dbt-report dbt/target/run_results.json

Without --db, build and verify first run `dbt build` over <data>/monthly.csv
into build/warehouse.duckdb and print how many dbt tests passed. With --db
they read a DuckDB file that `dbt build` has already written.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pptx import Presentation

from .dbt_build import DbtBuildError, summarize_run_results
from .content import DECK_SERIES, build_content
from .provenance import Provenance, ProvenanceError, load_provenance
from .render import render_deck
from .verify import verify_deck
from .warehouse import IncompleteQuarterError, Warehouse


DEFAULT_DB = Path("build/warehouse.duckdb")


def _load(data_dir: Path, db: Path | None) -> tuple[Warehouse, Provenance]:
    provenance = load_provenance(data_dir / "provenance.json")
    if db is not None:
        return Warehouse(db), provenance
    wh = Warehouse.from_csv(data_dir / "monthly.csv", DEFAULT_DB)
    print(wh.dbt_summary.summary_line())
    return wh, provenance


def deck_path(out_dir: Path, quarter: str) -> Path:
    return out_dir / f"supply-qbr-{quarter}.pptx"


def cmd_build(args) -> int:
    wh, provenance = _load(args.data, args.db)
    quarter = wh.latest_complete_quarter(DECK_SERIES) if args.quarter == "latest" else args.quarter
    deck = build_content(wh, quarter, provenance)
    path = render_deck(deck, deck_path(args.out, quarter))
    report = verify_deck(path, wh, deck)
    print(f"built {path} ({len(deck.slides)} slides)")
    print(report.summary_line())
    for err in report.errors:
        print(f"  {err}")
    return 0 if report.ok else 1


def cmd_verify(args) -> int:
    wh, provenance = _load(args.data, args.db)
    quarter = Presentation(args.deck).core_properties.subject
    deck = build_content(wh, quarter, provenance)
    report = verify_deck(args.deck, wh, deck)
    for s in report.slides:
        print(f"slide {s.index} {s.key}: {s.matched} of {s.checked} figures ({s.chart_points} chart points)")
    print(report.summary_line())
    for err in report.errors:
        print(f"  {err}")
    return 0 if report.ok else 1


def cmd_dbt_report(args) -> int:
    summary = summarize_run_results(args.run_results)
    print(summary.summary_line())
    for failure in summary.failures:
        print(f"  {failure}")
    return 0 if summary.ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="supply-qbr", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="build and verify one quarter's deck")
    b.add_argument("--quarter", default="latest")
    b.add_argument("--data", type=Path, default=Path("data/extract"))
    b.add_argument("--out", type=Path, default=Path("artifacts"))
    b.add_argument("--db", type=Path, default=None,
                   help="DuckDB file already built by dbt build (default: run dbt build first)")
    b.set_defaults(func=cmd_build)
    v = sub.add_parser("verify", help="check a saved deck against the data")
    v.add_argument("deck", type=Path)
    v.add_argument("--data", type=Path, default=Path("data/extract"))
    v.add_argument("--db", type=Path, default=None,
                   help="DuckDB file already built by dbt build (default: run dbt build first)")
    v.set_defaults(func=cmd_verify)
    r = sub.add_parser("dbt-report", help="count models and tests in a dbt run_results.json")
    r.add_argument("run_results", type=Path)
    r.set_defaults(func=cmd_dbt_report)
    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except (IncompleteQuarterError, ProvenanceError, DbtBuildError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
