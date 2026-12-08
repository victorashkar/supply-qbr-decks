"""Layout checks on a saved slide, using the rules in layout.py.

Every shape, and the data label on the master, must lie inside the slide; no
two of them may overlap, with each table taken at the height it grows to
once its cells wrap; and the text of every text box must fit its box at its
font size, so a long headline fails instead of running over the chart in
PowerPoint.
"""

from __future__ import annotations

from ..layout import (
    DEFAULT_SIZE_PT,
    Box,
    Paragraph,
    bounds_problem,
    fit_problem,
    overlap_problems,
    table_height,
)
from ..template import MASTER_LABEL_NAME
from .reading import find_shape
from .report import SlideReport


def _box(shape, height: int | None = None) -> Box:
    name = "title" if shape.is_placeholder and shape.placeholder_format.idx == 0 else shape.name
    return Box(name, shape.left, shape.top, shape.width, shape.height if height is None else height)


def master_title_size(prs) -> float:
    """Font size of the headline in points, from the master's title style."""
    sz = prs.slide_master._element.xpath("./p:txStyles/p:titleStyle/a:lvl1pPr/a:defRPr/@sz")
    if not sz:
        raise ValueError("slide master has no title font size")
    return int(sz[0]) / 100


def _paragraphs(shape, default_size: float) -> list[Paragraph]:
    out = []
    for p in shape.text_frame.paragraphs:
        sizes = [r.font.size.pt for r in p.runs if r.font.size is not None]
        size = max(sizes) if sizes else default_size
        after = p.space_after.pt if p.space_after is not None else 0.0
        out.append(Paragraph(p.text, size, after))
    return out


def _grown_table_height(shape) -> int:
    table = shape.table
    rows, heights = [], []
    for row in table.rows:
        cells = []
        for c, cell in enumerate(row.cells):
            sizes = [r.font.size.pt for p in cell.text_frame.paragraphs for r in p.runs if r.font.size]
            size = max(sizes) if sizes else DEFAULT_SIZE_PT
            cells.append((cell.text, table.columns[c].width, size))
        rows.append(cells)
        heights.append(row.height)
    return table_height(rows, heights)


def check_layout(rep: SlideReport, slide, prs) -> None:
    """Shapes on the slide, apart from each other, and text inside its box."""
    title_size = master_title_size(prs)
    boxes = []
    for shape in slide.shapes:
        height = _grown_table_height(shape) if shape.has_table else None
        box = _box(shape, height)
        boxes.append(box)
        if shape.has_text_frame and shape.text_frame.text:
            default = title_size if box.name == "title" else DEFAULT_SIZE_PT
            problem = fit_problem(box.name, box, _paragraphs(shape, default))
            if problem:
                rep.errors.append(f"slide {rep.index}: {problem}")
    label = find_shape(prs.slide_master, MASTER_LABEL_NAME)
    if label is not None:
        boxes.append(_box(label))
    for box in boxes:
        problem = bounds_problem(box, prs.slide_width, prs.slide_height)
        if problem:
            rep.errors.append(f"slide {rep.index}: {problem}")
    for problem in overlap_problems(boxes):
        rep.errors.append(f"slide {rep.index}: {problem}")
