"""Measure deck build time and verification coverage on the committed extract.

Usage: python benchmarks/bench.py [--runs 5] [--quarter latest] [--json out.json]
                                  [--checkout-runs 3]

For each run it times the four stages separately (dbt build of the
DuckDB warehouse with its tests, compute slide content, write the .pptx, reopen and verify it) and reports
the median. It also reports what the verifier covered on the last run, slide
by slide, and whether every run wrote a byte-identical deck (same SHA-256).
Each run builds the warehouse with dbt again, so the runs are seconds apart
on the clock.

With --checkout-runs N (N > 0) it also times, N times, the path a new user
takes: `git clone` of this repository's HEAD into an empty folder, then
`supply-qbr build --quarter latest` run from that clone (its own src/, dbt/
and data/), until the deck is written and verified. Installing the Python
dependencies is not part of that time; they must already be installed.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from supply_qbr.content import DECK_SERIES, DeckContent, build_content
from supply_qbr.provenance import Provenance, load_provenance
from supply_qbr.render import render_deck
from supply_qbr.repro import sha256_file
from supply_qbr.template import CONTENT_LAYOUT
from supply_qbr.verify import DeckReport, verify_deck
from supply_qbr.warehouse import Warehouse

ROOT = Path(__file__).resolve().parent.parent


def chart_point_split(deck: DeckContent) -> dict[str, int]:
    """Chart points the verifier should read, split into data and threshold lines.

    Each chart has one point per category for every data series and every
    threshold line (the GSCPI +1.0 and -1.0 lines are threshold series).
    """
    data = threshold = 0
    for slide in deck.slides:
        if slide.chart is not None:
            n = len(slide.chart.categories)
            data += n * len(slide.chart.series)
            threshold += n * len(slide.chart.thresholds)
    return {"data": data, "threshold": threshold}


def per_slide(report: DeckReport) -> list[dict]:
    """One row per slide: figures checked and matched, by kind."""
    return [
        {
            "index": s.index,
            "key": s.key,
            "figures_checked": s.checked,
            "figures_matched": s.matched,
            "text_figures": s.text_figures,
            "table_cells": s.table_cells,
            "chart_points": s.chart_points,
        }
        for s in report.slides
    ]


def built_deck(stdout: str, cwd: Path) -> tuple[Path, str]:
    """From `supply-qbr build` output, the deck it wrote and its verify line.

    Raises ValueError unless the output has a "built" line and a verify line
    in which every figure checked matched.
    """
    lines = stdout.strip().splitlines()
    built = [line.split()[1] for line in lines if line.startswith("built ")]
    verify = [line for line in lines if line.startswith("verify: ")]
    if len(built) != 1 or len(verify) != 1:
        raise ValueError(f"unexpected build output: {stdout!r}")
    words = verify[0].split()  # verify: M of N figures match
    if words[1] != words[3]:
        raise ValueError(f"deck did not verify: {verify[0]}")
    return cwd / built[0], verify[0]


def checkout_once(repo: Path, work: Path) -> tuple[float, Path, str]:
    """Clone HEAD into an empty folder, then build and verify the latest deck there.

    Returns (seconds, deck written, verify line). The build runs with the
    clone as working directory and the clone's src/ first on PYTHONPATH, so
    it uses the clone's code, dbt project and extract, not this checkout's.
    """
    clone = work / "checkout"
    env = dict(os.environ, PYTHONPATH=str(clone / "src"))
    t0 = time.perf_counter()
    subprocess.run(["git", "clone", "--quiet", "--no-hardlinks", str(repo), str(clone)], check=True)
    out = subprocess.run(
        [sys.executable, "-m", "supply_qbr.cli", "build", "--quarter", "latest", "--out", "out"],
        cwd=clone, env=env, check=True, capture_output=True, text=True,
    )
    seconds = time.perf_counter() - t0
    deck, verify = built_deck(out.stdout, clone)
    return seconds, deck, verify


def run_once(data: Path, quarter: str, provenance: Provenance, out: Path):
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
    return t, (report, wh.dbt_summary, deck), str(path)


def time_checkouts(runs: int) -> dict:
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                            check=True, capture_output=True, text=True).stdout.strip()
    times, hashes, verify = [], [], ""
    for _ in range(runs):
        with tempfile.TemporaryDirectory() as tmp:
            seconds, deck, verify = checkout_once(ROOT, Path(tmp))
            times.append(seconds)
            hashes.append(sha256_file(deck))
    return {
        "commit": commit,
        "runs": runs,
        "median_seconds": round(statistics.median(times), 3),
        "min_seconds": round(min(times), 3),
        "max_seconds": round(max(times), 3),
        "verify_line": verify,
        "distinct_deck_sha256": sorted(set(hashes)),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--quarter", default="latest")
    ap.add_argument("--data", type=Path, default=ROOT / "data" / "extract")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--checkout-runs", type=int, default=0,
                    help="also time git clone to verified deck this many times (default 0)")
    args = ap.parse_args()
    provenance = load_provenance(args.data / "provenance.json")
    retrieved = provenance.retrieved

    timings = []
    hashes = []
    with tempfile.TemporaryDirectory() as tmp:
        for _ in range(args.runs):
            t, (report, dbt, deck), path = run_once(args.data, args.quarter, provenance, Path(tmp))
            timings.append(t)
            hashes.append(sha256_file(path))
        prs = Presentation(path)
        slides = list(prs.slides)
        on_master = sum(s.slide_layout.name == CONTENT_LAYOUT for s in slides)
        pictures = sum(
            sh.shape_type == MSO_SHAPE_TYPE.PICTURE for s in slides for sh in s.shapes
        )
        size = Path(path).stat().st_size
    split = chart_point_split(deck)
    checkout = time_checkouts(args.checkout_runs) if args.checkout_runs > 0 else None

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
        "chart_points_data": split["data"],
        "chart_points_threshold": split["threshold"],
        "per_slide": per_slide(report),
        "slides": len(slides),
        "slides_on_master_layout": on_master,
        "picture_shapes": pictures,
        "deck_bytes": size,
        "builds_compared": len(hashes),
        "builds_identical": len(set(hashes)) == 1,
        "deck_sha256": hashes[-1],
        "fresh_checkout": checkout,
        "python": platform.python_version(),
        "machine": platform.machine(),
    }
    print(f"quarter {result['quarter']} (data retrieved {retrieved}), {args.runs} runs")
    for k, v in result["median_seconds"].items():
        print(f"  median {k:<12} {v * 1000:8.1f} ms")
    print(f"  {dbt.summary_line()}")
    print(f"  {report.summary_line()}")
    for row in result["per_slide"]:
        print(
            f"  slide {row['index']} {row['key']:<9} {row['figures_matched']:3d} of {row['figures_checked']:3d} "
            f"({row['text_figures']} text, {row['table_cells']} table cells, {row['chart_points']} chart points)"
        )
    print(f"  chart points checked: {result['chart_points_checked']} "
          f"({split['data']} data, {split['threshold']} threshold)")
    print(f"  slides on master layout: {on_master} of {len(slides)}; picture shapes: {pictures}")
    print(f"  deck size: {size} bytes")
    same = "identical" if result["builds_identical"] else "DIFFERENT"
    print(f"  bytes of the {len(hashes)} builds: {same} ({len(set(hashes))} distinct SHA-256)")
    if checkout:
        print(
            f"  fresh checkout to verified deck ({checkout['runs']} runs of commit {checkout['commit']}): "
            f"median {checkout['median_seconds']:.2f} s, "
            f"{checkout['min_seconds']:.2f} to {checkout['max_seconds']:.2f} s; {checkout['verify_line']}"
        )
    if args.json:
        args.json.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
