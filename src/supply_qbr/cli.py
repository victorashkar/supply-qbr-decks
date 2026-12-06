"""Command line: build and verify quarterly review decks.

  supply-qbr build [--quarter 2026Q3|latest] [--data data/extract] [--out artifacts]
  supply-qbr verify artifacts/supply-qbr-2026Q3.pptx [--data data/extract]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pptx import Presentation

from .content import DECK_SERIES, build_content
from .provenance import Provenance, ProvenanceError, load_provenance
from .render import render_deck
from .verify import verify_deck
from .warehouse import IncompleteQuarterError, Warehouse


def _load(data_dir: Path) -> tuple[Warehouse, Provenance]:
    return Warehouse(data_dir / "monthly.csv"), load_provenance(data_dir / "provenance.json")


def deck_path(out_dir: Path, quarter: str) -> Path:
    return out_dir / f"supply-qbr-{quarter}.pptx"


def cmd_build(args) -> int:
    wh, provenance = _load(args.data)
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
    wh, provenance = _load(args.data)
    quarter = Presentation(args.deck).core_properties.subject
    deck = build_content(wh, quarter, provenance)
    report = verify_deck(args.deck, wh, deck)
    for s in report.slides:
        print(f"slide {s.index} {s.key}: {s.matched} of {s.checked} figures ({s.chart_points} chart points)")
    print(report.summary_line())
    for err in report.errors:
        print(f"  {err}")
    return 0 if report.ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="supply-qbr", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="build and verify one quarter's deck")
    b.add_argument("--quarter", default="latest")
    b.add_argument("--data", type=Path, default=Path("data/extract"))
    b.add_argument("--out", type=Path, default=Path("artifacts"))
    b.set_defaults(func=cmd_build)
    v = sub.add_parser("verify", help="check a saved deck against the data")
    v.add_argument("deck", type=Path)
    v.add_argument("--data", type=Path, default=Path("data/extract"))
    v.set_defaults(func=cmd_verify)
    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except (IncompleteQuarterError, ProvenanceError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
