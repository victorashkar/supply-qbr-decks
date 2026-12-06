"""Render the latest committed deck to PNG with headless LibreOffice.

Usage: python scripts/render_slides.py [--artifacts artifacts] [--out docs]
       python scripts/render_slides.py --deck artifacts/supply-qbr-2026Q3.pptx --out build/render

Needs LibreOffice (`soffice`) and poppler (`pdftoppm`) on PATH. Without them,
use the render image, which has both plus the Carlito font:

    docker build -f docker/render.Dockerfile -t supply-qbr-render .
    docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/repo" supply-qbr-render

Steps: LibreOffice converts the .pptx to a PDF (one page per slide), pdftoppm
draws each page as a PNG at --dpi, and the slides are picked by the section
label printed on them ("EXECUTIVE SUMMARY | Q3 2026"), not by position. It
writes:

    slide-summary.png     the executive summary slide
    slide-inventory.png   the inventory slide
    slides.gif            every slide in order, --seconds each
    slide-render.json     the deck's SHA-256, the LibreOffice version and,
                          for each image, the slide it shows

The PNGs are LibreOffice's drawing of the deck, not PowerPoint's. Calibri is
not free to install on Linux; LibreOffice substitutes Carlito, which has the
same letter widths, so line breaks match.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image
from pptx import Presentation

DECK_NAME = re.compile(r"^supply-qbr-(\d{4})Q([1-4])\.pptx$")
# Output file -> the section label (before " | ") of the slide it shows.
STILLS = {"slide-summary.png": "EXECUTIVE SUMMARY", "slide-inventory.png": "INVENTORY"}
GIF_NAME = "slides.gif"
RECORD_NAME = "slide-render.json"
GIF_WIDTH = 960


def latest_deck(artifacts: Path) -> Path:
    """The deck for the latest quarter in `artifacts`, from its file name."""
    decks = []
    for path in artifacts.iterdir():
        m = DECK_NAME.match(path.name)
        if m:
            decks.append(((int(m.group(1)), int(m.group(2))), path))
    if not decks:
        raise FileNotFoundError(f"no supply-qbr-YYYYQn.pptx deck in {artifacts}")
    return max(decks)[1]


def section_labels(deck: Path) -> list[str]:
    """Each slide's section label without the quarter, in slide order."""
    labels = []
    for number, slide in enumerate(Presentation(deck).slides, 1):
        texts = [s.text_frame.text for s in slide.shapes if s.name == "Section" and s.has_text_frame]
        if len(texts) != 1:
            raise ValueError(f"slide {number} of {deck.name} has {len(texts)} Section boxes, expected 1")
        labels.append(texts[0].split(" | ")[0].strip())
    return labels


def slide_number(labels: list[str], section: str) -> int:
    """1-based number of the one slide with this section label."""
    hits = [i for i, label in enumerate(labels, 1) if label == section]
    if len(hits) != 1:
        raise ValueError(f"expected one {section!r} slide, found {len(hits)} in {labels}")
    return hits[0]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tool(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise SystemExit(
            f"{name} not found on PATH. Install LibreOffice and poppler-utils, or run the render "
            "image (see docker/render.Dockerfile)."
        )
    return found


def soffice_version(soffice: str) -> str:
    out = subprocess.run([soffice, "--version"], capture_output=True, text=True, check=True).stdout
    return out.strip().splitlines()[0] if out.strip() else "unknown"


def to_pngs(deck: Path, work: Path, dpi: int) -> list[Path]:
    """Convert the deck to one PNG per slide in `work`, in slide order."""
    soffice, pdftoppm = tool("soffice"), tool("pdftoppm")
    # A private profile, so a running LibreOffice or a read-only home does not
    # block the conversion.
    profile = (work / "profile").resolve().as_uri()
    subprocess.run(
        [soffice, f"-env:UserInstallation={profile}", "--headless",
         "--convert-to", "pdf", "--outdir", str(work), str(deck)],
        check=True, capture_output=True, text=True,
    )
    pdf = work / (deck.stem + ".pdf")
    if not pdf.exists():
        raise RuntimeError(f"LibreOffice did not write {pdf.name}")
    subprocess.run([pdftoppm, "-png", "-r", str(dpi), str(pdf), str(work / "slide")], check=True)
    return page_order(work.glob("slide-*.png"))


def page_order(pngs) -> list[Path]:
    """pdftoppm's slide-N.png files sorted by page number, not by name.

    It pads N to the page count's width (slide-1.png, or slide-01.png from 10
    pages up), so sorting by number keeps slide 10 after slide 9 either way.
    """
    return sorted((Path(p) for p in pngs), key=lambda p: int(p.stem.rsplit("-", 1)[1]))


def make_gif(pngs: list[Path], out: Path, seconds: float, width: int = GIF_WIDTH) -> None:
    """Write an endlessly looping GIF that shows each PNG for `seconds`."""
    frames = []
    for png in pngs:
        with Image.open(png) as im:
            im = im.convert("RGB")
            height = round(im.height * width / im.width)
            frames.append(im.resize((width, height), Image.LANCZOS).quantize(colors=256, dither=Image.Dither.NONE))
    frames[0].save(out, save_all=True, append_images=frames[1:],
                   duration=int(seconds * 1000), loop=0, optimize=True)


def render(deck: Path, out: Path, dpi: int, seconds: float) -> dict:
    labels = section_labels(deck)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        pngs = to_pngs(deck, Path(tmp), dpi)
        if len(pngs) != len(labels):
            raise RuntimeError(f"{deck.name} has {len(labels)} slides but LibreOffice drew {len(pngs)} pages")
        images = {}
        for name, section in STILLS.items():
            number = slide_number(labels, section)
            shutil.copyfile(pngs[number - 1], out / name)
            images[name] = {"slide": number, "section": section}
        make_gif(pngs, out / GIF_NAME, seconds)
        images[GIF_NAME] = {"slides": list(range(1, len(labels) + 1)), "seconds_per_slide": seconds}
    for name, info in images.items():
        with Image.open(out / name) as im:
            info["width"], info["height"] = im.size
        info["bytes"] = (out / name).stat().st_size
    record = {
        "deck": deck.name,
        "deck_sha256": sha256(deck),
        "slides": len(labels),
        "renderer": soffice_version(tool("soffice")),
        "dpi": dpi,
        "images": images,
    }
    (out / RECORD_NAME).write_text(json.dumps(record, indent=2) + "\n")
    return record


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--artifacts", type=Path, default=Path("artifacts"), help="folder of committed decks")
    ap.add_argument("--deck", type=Path, help="render this deck instead of the latest in --artifacts")
    ap.add_argument("--out", type=Path, default=Path("docs"), help="where the images go (default docs)")
    ap.add_argument("--dpi", type=int, default=120, help="PNG resolution; 120 gives 1600 x 900 for a 16:9 slide")
    ap.add_argument("--seconds", type=float, default=3.0, help="time each slide shows in the GIF")
    args = ap.parse_args(argv)
    deck = args.deck or latest_deck(args.artifacts)
    record = render(deck, args.out, args.dpi, args.seconds)
    for name, info in record["images"].items():
        print(f"wrote {args.out / name} ({info['width']} x {info['height']}, {info['bytes']:,} bytes)")
    print(f"from {record['deck']} ({record['slides']} slides, sha256 {record['deck_sha256'][:8]}...) "
          f"with {record['renderer']}")


if __name__ == "__main__":
    main(sys.argv[1:])
