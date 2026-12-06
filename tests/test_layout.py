"""Layout arithmetic, checked by hand.

1 inch = 914,400 EMU = 72 pt; 1 pt = 12,700 EMU. Inner margins are 0.1 in
left and right (7.2 pt each) and 0.05 in top and bottom (3.6 pt each).
"""

from pptx.util import Inches, Pt

from supply_qbr.content import title_fits
from supply_qbr.layout import (
    Box,
    Paragraph,
    bounds_problem,
    char_budget,
    chars_per_line,
    fit_problem,
    lines_available,
    overlap_problems,
    table_height,
    text_height,
    wrapped_lines,
)
from supply_qbr.template import REGIONS, SLIDE_H, SLIDE_W, TITLE_SIZE_PT, region


def test_headline_budget_is_two_lines_of_67_characters():
    # Title region 12.33 x 1.0 in at 26 pt.
    # Width: 12.33 x 72 = 887.76 pt - 14.4 margins = 873.36 pt; one character
    # = 13 pt, so 67 per line (67.18 rounded down).
    # Height: 72 - 7.2 = 64.8 pt; one line = 31.2 pt, so 2 lines (2.08).
    left, top, width, height = region("title")
    assert TITLE_SIZE_PT == 26
    assert chars_per_line(width, 26) == 67
    assert lines_available(height, 26) == 2
    assert char_budget(width, height, 26) == 134


def test_source_line_budget():
    # Source region 9.0 x 0.45 in at 9 pt: (648 - 14.4) / 4.5 = 140.8 -> 140
    # per line; (32.4 - 7.2) / 10.8 = 2.33 -> 2 lines; 280 characters.
    _, _, width, height = region("source")
    assert char_budget(width, height, 9) == 280


def test_wrapping_is_word_by_word():
    assert wrapped_lines("", 10) == 1
    assert wrapped_lines("aaa bbb", 7) == 1          # exactly 7
    assert wrapped_lines("aaa bbb ccc", 7) == 2      # "aaa bbb" / "ccc"
    assert wrapped_lines("aaaa bbbb", 7) == 2        # 9 > 7, no partial word
    assert wrapped_lines("abcdefghij", 4) == 3       # long word broken: 4 + 4 + 2
    assert wrapped_lines("ab abcdefghij", 4) == 4    # "ab" / "abcd" / "efgh" / "ij"


def test_text_height_counts_lines_space_between_and_margins():
    wide = Inches(10)
    # Two one-line paragraphs at 10 pt with 6 pt after each: 12 + 6 + 12 =
    # 30 pt (no space after the last), plus 7.2 pt margins = 37.2 pt.
    paras = [Paragraph("one", 10, 6), Paragraph("two", 10, 6)]
    assert text_height(paras, wide) == Pt(37.2)


def test_fit_problem_reports_need_and_budget():
    box = Box("title", *region("title"))
    assert fit_problem("title", box, [Paragraph("x" * 60, 26)]) is None
    # 3 lines at 26 pt: 93.6 + 7.2 = 100.8 pt = 1.40 in, box is 1.00 in.
    words = " ".join(["word"] * 30)  # 149 characters, 13 words per line
    msg = fit_problem("title", box, [Paragraph(words, 26)])
    assert msg == "title text overflows its box: needs 1.40 in of 1.00 in (149 characters, budget 134 at 26 pt)"


def test_title_fits_matches_the_budget():
    # 67 + 1 space + 66 = 134 characters on exactly two lines fits; one more
    # character in the second word pushes it to a third line.
    assert title_fits("a" * 67 + " " + "b" * 67)
    assert not title_fits("a" * 67 + " " + "b" * 68)


def test_table_rows_grow_to_fit_wrapped_cells():
    # Column 1 in wide holds (72 - 14.4) / 5 = 11 characters at 10 pt.
    w = Inches(1)
    set_h = Pt(26)
    short = [[("short", w, 10)]]
    assert table_height(short, [set_h]) == set_h
    # 23 characters -> 3 lines: 36 pt + 7.2 pt = 43.2 pt > 26 pt.
    tall = [[("aaaaaaaaa bbbbbbbbb ccc", w, 10)]]
    assert table_height(tall, [set_h]) == Pt(43.2)


def test_boxes_overlap_only_when_they_share_area():
    a = Box("a", 0, 0, 100, 100)
    assert not a.overlaps(Box("b", 100, 0, 50, 50))   # touching edge
    # c spans x 99-109, y 40-50: one unit into a, nine into b.
    assert a.overlaps(Box("c", 99, 40, 10, 10))
    assert overlap_problems([a, Box("b", 100, 0, 50, 50), Box("c", 99, 40, 10, 10)]) == [
        "a overlaps c",
        "b overlaps c",
    ]


def test_bounds():
    assert bounds_problem(Box("x", 0, 0, SLIDE_W, SLIDE_H), SLIDE_W, SLIDE_H) is None
    msg = bounds_problem(Box("Chart", Inches(6), Inches(1), Inches(8), Inches(2)), SLIDE_W, SLIDE_H)
    assert msg.startswith("Chart is not on the slide: left 6.00, top 1.00, right 14.00")


def test_regions_used_together_do_not_overlap_and_lie_on_the_slide():
    # The layouts in render.py: chart slides, the table-only watch slide, the
    # text-only watch slide and the reference (method) slide.
    layouts = [
        ["section", "title", "chart", "table", "body", "source", "label"],
        ["section", "title", "chart", "side", "source", "label"],
        ["section", "title", "chart", "source", "label"],
        ["section", "title", "wide", "steps", "source", "label"],
    ]
    for names in layouts:
        boxes = [Box(n, *region(n)) for n in names]
        assert overlap_problems(boxes) == [], names
        for b in boxes:
            assert bounds_problem(b, SLIDE_W, SLIDE_H) is None, b
    assert set(n for layout in layouts for n in layout) == set(REGIONS)
