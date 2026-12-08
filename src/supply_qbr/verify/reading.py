"""Reading things back out of a saved slide: shapes by name, their text,
a table's row labels, the number tokens in text, and the highlighted points
in chart XML."""

from __future__ import annotations

import re

from ..template import ACCENT

# Quarter labels ("Q3 2026") are names, not figures; dates are figures.
QUARTER_LABEL_RE = re.compile(r"\bQ[1-4] \d{4}\b")
NUMBER_RE = re.compile(r"\d{4}-\d{2}-\d{2}|\$?[+-]?\d+(?:\.\d+)?(?:bn|%)?")
# Words in fixed explanatory text that contain digits but are not data.
STATIC_TOKENS = {"2000", "100"}


def number_tokens(text: str) -> list[str]:
    stripped = QUARTER_LABEL_RE.sub(" ", text)
    return [t for t in NUMBER_RE.findall(stripped) if t not in STATIC_TOKENS]


def bare(token: str) -> str:
    """'+1.2%' and '1.2%' are the same figure written with or without sign."""
    return token.lstrip("+")


def find_shape(slide, name):
    for shape in slide.shapes:
        if shape.name == name:
            return shape
    return None


def text_of(slide, name) -> str | None:
    shape = find_shape(slide, name)
    return None if shape is None else shape.text_frame.text


def first_column(slide, name) -> list[str]:
    """Text of the first cell of every body row of the named table, or an
    empty list when the slide has no such table."""
    shape = find_shape(slide, name)
    if shape is None or not shape.has_table:
        return []
    table = shape.table
    return [table.cell(r, 0).text for r in range(1, len(table.rows))]


def accent_points(series) -> list[int]:
    """Indexes of the points the chart XML draws in the accent colour.

    A highlighted point is a <c:dPt> element under the series with its own
    fill (columns) or marker fill (lines); read it from the XML directly.
    """
    out = []
    for dpt in series._element.xpath("./c:dPt"):
        colours = dpt.xpath(".//a:srgbClr/@val")
        if str(ACCENT) in colours:
            out.append(int(dpt.xpath("./c:idx/@val")[0]))
    return sorted(out)
