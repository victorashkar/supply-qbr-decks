"""Measure deck build time and verification coverage on the committed extract.

Usage: python benchmarks/bench.py [--runs 5] [--quarter latest] [--json out.json]

For each run it times the four stages separately (dbt build of the
DuckDB warehouse with its tests, compute slide content, write the .pptx, reopen and verify it) and reports
the median. It also reports what the verifier covered on the last run, and
whether every run wrote a byte-identical deck (same SHA-256). Each run
builds the warehouse with dbt again, so the runs are seconds apart on the
clock.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import tempfile
import time
from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from supply_qbr.content import DECK_SERIES, build_content
from supply_qbr.provenance import Provenance, load_provenance
from supply_qbr.render import render_deck
from supply_qbr.repro import sha256_file
from supply_qbr.template import CONTENT_LAYOUT
from supply_qbr.verify import verify_deck
from supply_qbr.warehouse import Warehouse

ROOT = Path(__file__).resolve().parent.parent


def run_once(data: Path, quarter: str, provenance: Provenance, out: Path) -> tuple[dict, object, str]:
    t = {}
    t0 = time.perf_counter()
    wh = Warehouse.from_csv(data / "monthly.csv", out / "bench.duckdb")
    t["dbt_build_s"] = time.perf_counter() - t0
    q = wh.latest_complete_quarter(DECK_SERIES) if quarter == "latest" else quarter
    t0 = time.perf_counter()
    deck = build_content(wh, q, provenance)
    t["content_s"] = time.perf_counter() - t0
    t0 = time.perf_counter()
    path = render_deck(deck, out / f"bench-{q}.pptx")
    t["render_s"] = time.perf_counter() - t0
    t0 = time.perf_counter()
    report = verify_deck(path, wh, deck)
    t["verify_s"] = time.perf_counter() - t0
    t["total_s"] = sum(t.values())
    return t, (report, wh.dbt_summary), str(path)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--quarter", default="latest")
    ap.add_argument("--data", type=Path, default=ROOT / "data" / "extract")
    ap.add_argument("--json", type=Path)
    args = ap.parse_args()
    provenance = load_provenance(args.data / "provenance.json")
    retrieved = provenance.retrieved

    timings = []
    hashes = []
    with tempfile.TemporaryDirectory() as tmp:
        for _ in range(args.runs):
            t, (report, dbt), path = run_once(args.data, args.quarter, provenance, Path(tmp))
            timings.append(t)
            hashes.append(sha256_file(path))
        prs = Presentation(path)
        slides = list(prs.slides)
        on_master = sum(s.slide_layout.name == CONTENT_LAYOUT for s in slides)
        pictures = sum(
            sh.shape_type == MSO_SHAPE_TYPE.PICTURE for s in slides for sh in s.shapes
        )
        size = Path(path).stat().st_size

    median = {k: statistics.median(t[k] for t in timings) for k in timings[0]}
    result = {
        "quarter": Path(path).stem.removeprefix("bench-"),
        "data_retrieved": retrieved,
        "runs": args.runs,
        "median_seconds": {k: round(v, 4) for k, v in median.items()},
        "dbt_models_built": dbt.models_ok,
        "dbt_tests_passed": dbt.tests_passed,
        "dbt_tests": dbt.tests,
        "figures_checked": report.checked,
        "figures_matched": report.matched,
        "chart_points_checked": sum(s.chart_points for s in report.slides),
        "slides": len(slides),
        "slides_on_master_layout": on_master,
        "picture_shapes": pictures,
        "deck_bytes": size,
        "builds_compared": len(hashes),
        "builds_identical": len(set(hashes)) == 1,
        "deck_sha256": hashes[-1],
        "python": platform.python_version(),
        "machine": platform.machine(),
    }
    print(f"quarter {result['quarter']} (data retrieved {retrieved}), {args.runs} runs")
    for k, v in result["median_seconds"].items():
        print(f"  median {k:<12} {v * 1000:8.1f} ms")
    print(f"  {dbt.summary_line()}")
    print(f"  {report.summary_line()}")
    print(f"  chart points checked: {result['chart_points_checked']}")
    print(f"  slides on master layout: {on_master} of {len(slides)}; picture shapes: {pictures}")
    print(f"  deck size: {size} bytes")
    same = "identical" if result["builds_identical"] else "DIFFERENT"
    print(f"  bytes of the {len(hashes)} builds: {same} ({len(set(hashes))} distinct SHA-256)")
    if args.json:
        args.json.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
