"""Command line: build and verify quarterly review decks.

  supply-qbr build [--quarter 2026Q3|latest] [--data data/extract] [--out artifacts] [--db FILE]
  supply-qbr build-all [--quarters 2021Q4,2023Q2,2025Q3,latest] [--data ...] [--out ...] [--db FILE]
  supply-qbr verify artifacts/supply-qbr-2026Q3.pptx [--data data/extract] [--db FILE] [--json report.json]
  supply-qbr dbt-report dbt/target/run_results.json
  supply-qbr study [--data data/extract] [--db FILE] [--out docs/threshold-study.md]
  supply-qbr compare [--quarters 2021Q4,2023Q2,2025Q3,latest] [--data ...] [--db FILE] [--out docs/quarter-comparison.md]

Without --db, build, build-all, verify, study and compare first run `dbt build` over <data>/monthly.csv
into build/warehouse.duckdb and print how many dbt tests passed. With --db
they read a DuckDB file that `dbt build` has already written. verify --json
also writes the per-slide counts and errors to a JSON file.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pptx import Presentation

from .dbt_build import DbtBuildError, summarize_run_results
from .compare import compare
from .compare import report_markdown as compare_markdown
from .content import DECK_SERIES, build_content
from .provenance import Provenance, ProvenanceError, load_provenance
from .render import render_deck
from .study import report_markdown, run_study
from .verify import verify_deck
from .warehouse import IncompleteQuarterError, Warehouse, parse_quarter


DEFAULT_DB = Path("build/warehouse.duckdb")

# The committed example decks in artifacts/, chosen so the story differs:
# 2021Q4 is the highest quarterly GSCPI in the extract (pressure peak),
# 2023Q2 is the second quarter in a row the inventory ratio rose (stock
# build), 2025Q3 has new orders down and no watch rule triggered, and
# "latest" is the newest quarter complete for all five series.
EXAMPLE_QUARTERS = ("2021Q4", "2023Q2", "2025Q3", "latest")


def _load(data_dir: Path, db: Path | None) -> tuple[Warehouse, Provenance]:
    provenance = load_provenance(data_dir / "provenance.json")
    if db is not None:
        return Warehouse(db), provenance
    wh = Warehouse.from_csv(data_dir / "monthly.csv", DEFAULT_DB)
    print(wh.dbt_summary.summary_line())
    return wh, provenance


def deck_path(out_dir: Path, quarter: str) -> Path:
    return out_dir / f"supply-qbr-{quarter}.pptx"


def resolve_quarters(wh: Warehouse, quarters: list[str]) -> list[str]:
    """Replace "latest" with the newest complete quarter, check the format and
    drop repeats (keeping the first), so "2026Q3,latest" builds one deck."""
    out: list[str] = []
    for q in quarters:
        q = wh.latest_complete_quarter(DECK_SERIES) if q == "latest" else q
        parse_quarter(q)
        if q not in out:
            out.append(q)
    return out


def parse_quarter_list(text: str) -> list[str]:
    quarters = [q.strip() for q in text.split(",") if q.strip()]
    if not quarters:
        raise argparse.ArgumentTypeError("give at least one quarter, for example 2021Q4,latest")
    for q in quarters:
        if q != "latest":
            try:
                parse_quarter(q)
            except ValueError as exc:
                raise argparse.ArgumentTypeError(str(exc)) from None
    return quarters


def _write_and_verify(wh: Warehouse, deck, out: Path) -> bool:
    path = render_deck(deck, deck_path(out, deck.quarter))
    report = verify_deck(path, wh, deck)
    print(f"built {path} ({len(deck.slides)} slides)")
    print(report.summary_line())
    for err in report.errors:
        print(f"  {err}")
    return report.ok


def cmd_build(args) -> int:
    wh, provenance = _load(args.data, args.db)
    [quarter] = resolve_quarters(wh, [args.quarter])
    deck = build_content(wh, quarter, provenance)
    return 0 if _write_and_verify(wh, deck, args.out) else 1


def cmd_build_all(args) -> int:
    """Build and verify one deck per quarter from a single dbt build.

    The content of every deck is computed before any file is written, so a
    quarter that is incomplete (or lacks the 12 quarters of chart history)
    stops the run with the output folder untouched.
    """
    wh, provenance = _load(args.data, args.db)
    decks = [build_content(wh, q, provenance) for q in resolve_quarters(wh, args.quarters)]
    ok = [_write_and_verify(wh, deck, args.out) for deck in decks]
    print(f"build-all: {sum(ok)} of {len(decks)} decks verified")
    return 0 if all(ok) else 1


def cmd_verify(args) -> int:
    wh, provenance = _load(args.data, args.db)
    quarter = Presentation(args.deck).core_properties.subject
    deck = build_content(wh, quarter, provenance)
    report = verify_deck(args.deck, wh, deck)
    for s in report.slides:
        print(
            f"slide {s.index} {s.key}: {s.matched} of {s.checked} figures "
            f"({s.text_figures} text, {s.table_cells} table cells, {s.chart_points} chart points)"
        )
    print(report.summary_line())
    for err in report.errors:
        print(f"  {err}")
    if args.json is not None:
        print(f"wrote {report.write_json(args.json)}")
    return 0 if report.ok else 1


def cmd_dbt_report(args) -> int:
    summary = summarize_run_results(args.run_results)
    print(summary.summary_line())
    for failure in summary.failures:
        print(f"  {failure}")
    return 0 if summary.ok else 1


STUDY_COMMAND = "supply-qbr study --out docs/threshold-study.md"


def cmd_study(args) -> int:
    wh, _ = _load(args.data, args.db)
    text = report_markdown(run_study(wh), STUDY_COMMAND)
    if args.out is None:
        print(text, end="")
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    return 0


COMPARE_COMMAND = "supply-qbr compare --out docs/quarter-comparison.md"


def cmd_compare(args) -> int:
    wh, _ = _load(args.data, args.db)
    text = compare_markdown(compare(wh, resolve_quarters(wh, args.quarters)), COMPARE_COMMAND)
    if args.out is None:
        print(text, end="")
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    return 0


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
    a = sub.add_parser("build-all", help="build and verify several quarters' decks from one dbt build")
    a.add_argument("--quarters", type=parse_quarter_list, default=list(EXAMPLE_QUARTERS),
                   help="comma-separated quarters, 'latest' allowed (default: %s)" % ",".join(EXAMPLE_QUARTERS))
    a.add_argument("--data", type=Path, default=Path("data/extract"))
    a.add_argument("--out", type=Path, default=Path("artifacts"))
    a.add_argument("--db", type=Path, default=None,
                   help="DuckDB file already built by dbt build (default: run dbt build first)")
    a.set_defaults(func=cmd_build_all)
    v = sub.add_parser("verify", help="check a saved deck against the data")
    v.add_argument("deck", type=Path)
    v.add_argument("--data", type=Path, default=Path("data/extract"))
    v.add_argument("--db", type=Path, default=None,
                   help="DuckDB file already built by dbt build (default: run dbt build first)")
    v.add_argument("--json", type=Path, default=None, metavar="REPORT",
                   help="also write the per-slide report to this JSON file")
    v.set_defaults(func=cmd_verify)
    r = sub.add_parser("dbt-report", help="count models and tests in a dbt run_results.json")
    r.add_argument("run_results", type=Path)
    r.set_defaults(func=cmd_dbt_report)
    st = sub.add_parser("study", help="measure what the findings thresholds do on the data")
    st.add_argument("--data", type=Path, default=Path("data/extract"))
    st.add_argument("--db", type=Path, default=None,
                    help="DuckDB file already built by dbt build (default: run dbt build first)")
    st.add_argument("--out", type=Path, default=None,
                    help="write the Markdown report here (default: print it)")
    st.set_defaults(func=cmd_study)
    c = sub.add_parser("compare", help="table of what the decks report for several quarters")
    c.add_argument("--quarters", type=parse_quarter_list, default=list(EXAMPLE_QUARTERS),
                   help="comma-separated quarters, 'latest' allowed (default: %s)" % ",".join(EXAMPLE_QUARTERS))
    c.add_argument("--data", type=Path, default=Path("data/extract"))
    c.add_argument("--db", type=Path, default=None,
                   help="DuckDB file already built by dbt build (default: run dbt build first)")
    c.add_argument("--out", type=Path, default=None,
                   help="write the Markdown report here (default: print it)")
    c.set_defaults(func=cmd_compare)
    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except (IncompleteQuarterError, ProvenanceError, DbtBuildError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
