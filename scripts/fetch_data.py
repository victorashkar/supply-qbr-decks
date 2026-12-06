"""Fetch the five public series and refresh the committed extract.

Usage: python scripts/fetch_data.py [--raw data/raw] [--out data/extract]
       python scripts/fetch_data.py --offline data/raw/2026-12-06
"""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from supply_qbr.fetch import fetch_raw, write_extract


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw", type=Path, default=Path("data/raw"))
    ap.add_argument("--out", type=Path, default=Path("data/extract"))
    ap.add_argument("--offline", type=Path, help="reuse an existing raw folder")
    args = ap.parse_args()
    folder = args.offline or fetch_raw(args.raw, date.today())
    path = write_extract(folder, args.out)
    print(f"raw: {folder}\nextract: {path}")


if __name__ == "__main__":
    main()
