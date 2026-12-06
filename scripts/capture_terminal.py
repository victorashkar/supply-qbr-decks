"""Run real commands and save their output as a terminal-style SVG.

Usage: python scripts/capture_terminal.py docs/verify-output.svg

The image is produced from the actual stdout of the commands below, not
typed by hand, so the README picture always shows what the code printed.
"""

from __future__ import annotations

import html
import subprocess
import sys
from pathlib import Path

COMMANDS = [
    [sys.executable, "-m", "supply_qbr", "build", "--quarter", "latest", "--out", "build/decks"],
    [sys.executable, "-m", "supply_qbr", "verify", "artifacts/supply-qbr-2026Q3.pptx"],
]
SHOWN = ["supply-qbr build --quarter latest --out build/decks",
         "supply-qbr verify artifacts/supply-qbr-2026Q3.pptx"]

LINE_H, CHAR_W, PAD = 20, 8.4, 16


def capture() -> list[str]:
    lines: list[str] = []
    for cmd, shown in zip(COMMANDS, SHOWN):
        out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
        lines.append(f"$ {shown}")
        lines.extend(out.rstrip("\n").splitlines())
        lines.append("")
    return lines[:-1]


def to_svg(lines: list[str]) -> str:
    width = int(max(len(line) for line in lines) * CHAR_W + 2 * PAD)
    height = len(lines) * LINE_H + 2 * PAD
    rows = []
    for i, line in enumerate(lines):
        colour = "#8bd5ca" if line.startswith("$") else "#e5e7eb"
        y = PAD + (i + 1) * LINE_H - 5
        rows.append(
            f'<text x="{PAD}" y="{y}" fill="{colour}" xml:space="preserve">{html.escape(line)}</text>'
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'font-family="Menlo, Consolas, monospace" font-size="14">\n'
        f'<rect width="100%" height="100%" rx="6" fill="#1f2937"/>\n' + "\n".join(rows) + "\n</svg>\n"
    )


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/verify-output.svg")
    out.write_text(to_svg(capture()))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
