"""Will the text fit, and do the shapes stay apart and on the slide?

python-pptx saves whatever text it is given. A long headline is not an
error in the file: PowerPoint simply lets it run out of its box and over the
chart below. These checks estimate, from the font size and the box size,
how much text a box can hold, and flag a box whose text needs more room.

The estimate is deliberately simple so it can be checked by hand:

  * one character is taken as half the font size wide (CHAR_WIDTH_EM). For
    Calibri that is a little wider than an average lower-case letter and
    about the width of a digit, so mixed text is slightly over-counted;
  * one line is 1.2 times the font size tall (LINE_HEIGHT_EM), PowerPoint's
    single line spacing;
  * the usable area is the box less its inner margins, 0.1 inch left and
    right and 0.05 inch top and bottom (the PowerPoint defaults);
  * text is wrapped word by word, so a box holds
    chars_per_line x lines_available characters at most (its character
    budget), and fewer when a word does not fit at the end of a line.

All lengths here are EMU (914,400 per inch, 12,700 per point) unless the
name says points.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

EMU_PER_INCH = 914_400
EMU_PER_PT = 12_700
CHAR_WIDTH_EM = 0.5
LINE_HEIGHT_EM = 1.2
INSET_X = 91_440  # 0.1 inch
INSET_Y = 45_720  # 0.05 inch
# Size PowerPoint uses for a run that sets none (the deck's default text
# style, a:defRPr sz="1800"), e.g. a table cell retyped by hand.
DEFAULT_SIZE_PT = 18.0


@dataclass(frozen=True)
class Box:
    """A rectangle on the slide, in EMU."""

    name: str
    left: int
    top: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height

    def inside(self, width: int, height: int) -> bool:
        """True when the whole box lies on a slide of this size."""
        return self.left >= 0 and self.top >= 0 and self.right <= width and self.bottom <= height

    def overlaps(self, other: "Box") -> bool:
        """True when the two boxes share some area (touching edges is fine)."""
        return (
            self.left < other.right
            and other.left < self.right
            and self.top < other.bottom
            and other.top < self.bottom
        )


def inches(emu: int) -> float:
    return emu / EMU_PER_INCH


def chars_per_line(width: int, size_pt: float) -> int:
    """Characters that fit on one line of a box `width` EMU wide."""
    usable_pt = (width - 2 * INSET_X) / EMU_PER_PT
    return max(0, math.floor(usable_pt / (CHAR_WIDTH_EM * size_pt)))


def lines_available(height: int, size_pt: float) -> int:
    """Lines of text that fit in a box `height` EMU tall."""
    usable_pt = (height - 2 * INSET_Y) / EMU_PER_PT
    return max(0, math.floor(usable_pt / (LINE_HEIGHT_EM * size_pt)))


def char_budget(width: int, height: int, size_pt: float) -> int:
    """Most characters a box can hold at this font size."""
    return chars_per_line(width, size_pt) * lines_available(height, size_pt)


def wrapped_lines(text: str, per_line: int) -> int:
    """Lines one paragraph takes when wrapped word by word at `per_line`.

    A word longer than a line is broken across as many lines as it needs.
    An empty paragraph still takes one line. A box too narrow for even one
    character is treated as holding one per line.
    """
    per_line = max(1, per_line)
    lines, used = 1, 0
    for word in text.split():
        n = len(word)
        if used == 0:
            if n > per_line:
                extra = math.ceil(n / per_line) - 1
                lines += extra
                used = n - extra * per_line
            else:
                used = n
        elif used + 1 + n <= per_line:
            used += 1 + n
        else:
            lines += 1
            used = 0
            if n > per_line:
                extra = math.ceil(n / per_line) - 1
                lines += extra
                used = n - extra * per_line
            else:
                used = n
    return lines


@dataclass(frozen=True)
class Paragraph:
    text: str
    size_pt: float
    space_after_pt: float = 0.0


def text_height(paragraphs: list[Paragraph], width: int) -> int:
    """EMU of height the paragraphs need in a box `width` EMU wide, margins included.

    Space after the last paragraph is not counted: nothing follows it.
    """
    total_pt = 0.0
    for i, p in enumerate(paragraphs):
        total_pt += wrapped_lines(p.text, chars_per_line(width, p.size_pt)) * LINE_HEIGHT_EM * p.size_pt
        if i < len(paragraphs) - 1:
            total_pt += p.space_after_pt
    return round(total_pt * EMU_PER_PT) + 2 * INSET_Y


def fit_problem(name: str, box: Box, paragraphs: list[Paragraph]) -> str | None:
    """None when the text fits its box, else a sentence saying by how much it does not."""
    need = text_height(paragraphs, box.width)
    if need <= box.height:
        return None
    sizes = sorted({p.size_pt for p in paragraphs})
    size = sizes[0] if len(sizes) == 1 else None
    chars = sum(len(p.text) for p in paragraphs)
    detail = f"{chars} characters"
    if size is not None:
        detail += f", budget {char_budget(box.width, box.height, size)} at {size:g} pt"
    return (
        f"{name} text overflows its box: needs {inches(need):.2f} in of "
        f"{inches(box.height):.2f} in ({detail})"
    )


def table_height(rows: list[list[tuple[str, int, float]]], row_heights: list[int]) -> int:
    """EMU a table grows to once each row is tall enough for its wrapped cells.

    `rows` holds (text, column width in EMU, font size in points) per cell.
    A row is never shorter than its set height; PowerPoint only grows rows.
    """
    total = 0
    for cells, set_height in zip(rows, row_heights):
        need = max(
            (text_height([Paragraph(text, size)], width) for text, width, size in cells),
            default=0,
        )
        total += max(set_height, need)
    return total


def overlap_problems(boxes: list[Box]) -> list[str]:
    """One sentence for each pair of boxes that share some area."""
    out = []
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            if a.overlaps(b):
                out.append(f"{a.name} overlaps {b.name}")
    return out


def bounds_problem(box: Box, width: int, height: int) -> str | None:
    if box.inside(width, height):
        return None
    return (
        f"{box.name} is not on the slide: left {inches(box.left):.2f}, top {inches(box.top):.2f}, "
        f"right {inches(box.right):.2f}, bottom {inches(box.bottom):.2f} in on a "
        f"{inches(width):.2f} x {inches(height):.2f} in slide"
    )
