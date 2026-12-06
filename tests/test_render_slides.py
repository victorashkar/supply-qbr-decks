"""scripts/render_slides.py and the slide images it committed to docs/.

The LibreOffice render itself runs only where `soffice` and `pdftoppm` are on
PATH (CI's render job installs them); the other tests check the committed
images and the record of what they were drawn from.
"""

import hashlib
import importlib.util
import json
import os
import shutil

import pytest
from PIL import Image

from tests.conftest import FIXTURES

ROOT = FIXTURES.parents[1]
DOCS = ROOT / "docs"
ARTIFACTS = ROOT / "artifacts"

_spec = importlib.util.spec_from_file_location("render_slides", ROOT / "scripts" / "render_slides.py")
rs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rs)

RECORD = json.loads((DOCS / rs.RECORD_NAME).read_text())
SECTIONS = ["EXECUTIVE SUMMARY", "DEMAND", "INVENTORY", "FREIGHT",
            "SUPPLY CHAIN PRESSURE", "RISKS AND WATCH LIST", "METHOD AND SOURCES"]
NAVY, ACCENT = (0x1F, 0x2A, 0x44), (0xC0, 0x50, 0x1E)  # template.py colours


def _touch(folder, *names):
    for name in names:
        (folder / name).write_bytes(b"")


def test_latest_deck_orders_by_year_then_quarter(tmp_path):
    _touch(tmp_path, "supply-qbr-2025Q4.pptx", "supply-qbr-2026Q1.pptx", "supply-qbr-2021Q4.pptx",
           "supply-qbr-2027Q5.pptx", "notes.pptx", "supply-qbr-2030Q1.pdf")
    assert rs.latest_deck(tmp_path).name == "supply-qbr-2026Q1.pptx"


def test_latest_deck_without_a_deck_fails(tmp_path):
    _touch(tmp_path, "readme.txt")
    with pytest.raises(FileNotFoundError):
        rs.latest_deck(tmp_path)


def test_latest_committed_deck_is_2026q3():
    assert rs.latest_deck(ARTIFACTS).name == "supply-qbr-2026Q3.pptx"


def test_section_labels_of_the_committed_deck():
    assert rs.section_labels(ARTIFACTS / "supply-qbr-2026Q3.pptx") == SECTIONS


def test_slide_number_finds_exactly_one():
    assert rs.slide_number(SECTIONS, "EXECUTIVE SUMMARY") == 1
    assert rs.slide_number(SECTIONS, "INVENTORY") == 3
    with pytest.raises(ValueError):
        rs.slide_number(SECTIONS, "PRICES")
    with pytest.raises(ValueError):
        rs.slide_number(["INVENTORY", "INVENTORY"], "INVENTORY")


def test_page_order_is_numeric():
    names = [f"slide-{n:02d}.png" for n in (10, 2, 1, 9)]
    assert [p.name for p in rs.page_order(names)] == ["slide-01.png", "slide-02.png", "slide-09.png", "slide-10.png"]
    assert [p.name for p in rs.page_order(["slide-10.png", "slide-9.png"])] == ["slide-9.png", "slide-10.png"]


def test_make_gif_one_frame_per_png_in_order(tmp_path):
    colours = [(255, 0, 0), (0, 128, 0), (0, 0, 255)]
    pngs = []
    for i, colour in enumerate(colours, 1):
        path = tmp_path / f"slide-{i}.png"
        Image.new("RGB", (1600, 900), colour).save(path)
        pngs.append(path)
    rs.make_gif(pngs, tmp_path / "out.gif", seconds=2.5)
    with Image.open(tmp_path / "out.gif") as gif:
        assert gif.size == (960, 540)
        assert gif.n_frames == 3
        assert gif.info["loop"] == 0
        seen = []
        for frame in range(3):
            gif.seek(frame)
            assert gif.info["duration"] == 2500
            seen.append(gif.convert("RGB").getpixel((480, 270)))
    assert seen == colours


def test_record_names_the_committed_latest_deck():
    deck = ARTIFACTS / RECORD["deck"]
    assert deck == rs.latest_deck(ARTIFACTS)
    assert RECORD["deck_sha256"] == hashlib.sha256(deck.read_bytes()).hexdigest()
    assert RECORD["slides"] == len(SECTIONS)


def test_committed_stills_show_the_named_slides():
    labels = rs.section_labels(ARTIFACTS / RECORD["deck"])
    assert set(rs.STILLS) <= set(RECORD["images"])
    for name, section in rs.STILLS.items():
        info = RECORD["images"][name]
        assert info["section"] == section
        assert labels[info["slide"] - 1] == section
        with Image.open(DOCS / name) as im:
            assert im.format == "PNG"
            assert im.size == (info["width"], info["height"]) == (1600, 900)  # 13.333 x 7.5 in at 120 dpi
            colours = {rgb for _, rgb in im.convert("RGB").getcolors(1 << 24)}
        # Title text in navy and the section label in the accent colour of the master.
        assert NAVY in colours and ACCENT in colours
        assert (DOCS / name).stat().st_size == info["bytes"]


def test_committed_gif_steps_through_every_slide():
    info = RECORD["images"][rs.GIF_NAME]
    assert info["slides"] == list(range(1, len(SECTIONS) + 1))
    with Image.open(DOCS / rs.GIF_NAME) as gif:
        assert gif.n_frames == len(SECTIONS)
        assert gif.size == (info["width"], info["height"])
        assert gif.info["duration"] == info["seconds_per_slide"] * 1000


def test_readme_embeds_the_images():
    readme = (ROOT / "README.md").read_text()
    for name in [*rs.STILLS, rs.GIF_NAME]:
        assert f"](docs/{name})" in readme


def test_ci_render_job_runs_the_script_and_requires_the_render_test():
    import yaml

    job = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text())["jobs"]["render"]
    runs = "\n".join(step.get("run", "") for step in job["steps"])
    assert "scripts/render_slides.py" in runs
    assert "REQUIRE_RENDER=1" in runs and "tests/test_render_slides.py" in runs


# REQUIRE_RENDER=1 (set in CI's render job) turns a skip into a failure.
@pytest.mark.skipif(not (shutil.which("soffice") and shutil.which("pdftoppm")) and not os.environ.get("REQUIRE_RENDER"),
                    reason="needs LibreOffice and poppler (CI render job, docker/render.Dockerfile)")
def test_render_the_latest_deck(tmp_path):
    rs.main(["--artifacts", str(ARTIFACTS), "--out", str(tmp_path)])
    record = json.loads((tmp_path / rs.RECORD_NAME).read_text())
    assert record["deck_sha256"] == RECORD["deck_sha256"]
    assert record["images"]["slide-summary.png"]["slide"] == 1
    assert record["images"]["slide-inventory.png"]["slide"] == 3
    for name in rs.STILLS:
        with Image.open(tmp_path / name) as im:
            assert im.size == (1600, 900)
    with Image.open(tmp_path / rs.GIF_NAME) as gif:
        assert gif.n_frames == 7
