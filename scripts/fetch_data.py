"""Fetch the five public series and refresh the committed extract.

Usage: python scripts/fetch_data.py [--raw data/raw] [--out data/extract]
       python scripts/fetch_data.py --offline data/raw/2026-12-06
       python scripts/fetch_data.py --check
       python scripts/fetch_data.py --check --offline data/raw/2026-12-06

--check downloads (or reuses --offline) the raw files, compares them with the
committed extract and prints new months, revised values and whether a new
quarter is complete. It does not change the extract.
"""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from supply_qbr.content import DECK_SERIES
from supply_qbr.fetch import Opener, fetch_raw, http_get, write_extract
from supply_qbr.refresh import check_raw


def main(argv: list[str] | None = None, opener: Opener = http_get, today: date | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument(
        "--raw",
        type=Path,
        help="where downloads go (default data/raw, or build/check-raw with --check)",
    )
    ap.add_argument("--out", type=Path, default=Path("data/extract"))
    ap.add_argument("--offline", type=Path, help="reuse an existing raw folder")
    ap.add_argument(
        "--check",
        action="store_true",
        help="compare with the committed extract instead of rewriting it",
    )
    args = ap.parse_args(argv)
    # A check downloads into build/ so it never overwrites the raw folder the
    # committed extract was made from (same retrieval date, same folder name).
    raw = args.raw or Path("build/check-raw" if args.check else "data/raw")
    folder = args.offline or fetch_raw(raw, today or date.today(), opener=opener)
    if args.check:
        print(f"raw: {folder}")
        print("\n".join(check_raw(folder, args.out, DECK_SERIES)))
        return
    path = write_extract(folder, args.out)
    print(f"raw: {folder}\nextract: {path}")


if __name__ == "__main__":
    main()
