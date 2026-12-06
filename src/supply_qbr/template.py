"""The single slide master every deck is built on.

python-pptx ships a 4:3 default template with eleven layouts. We turn it into
a 16:9 master with one content layout, a left-aligned takeaway headline style
and a fixed "public data, not company data" label that sits on the master, so
it appears on every slide and cannot be forgotten or edited away on one slide.

All slide regions (section label, headline, chart, table, source footer) are
defined once here as REGIONS, so every slide places them in the same spot.
"""

from __future__ import annotations

import copy

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)

CONTENT_LAYOUT = "QBR Content"
MASTER_LABEL = "Public data, not company data"
MASTER_LABEL_NAME = "Data label"

# Colours: dark navy text, one accent for the highlighted quarter, grey notes.
NAVY = RGBColor(0x1F, 0x2A, 0x44)
ACCENT = RGBColor(0xC0, 0x50, 0x1E)
GREY = RGBColor(0x6B, 0x72, 0x80)
SERIES_COLOURS = [NAVY, RGBColor(0x5B, 0x8D, 0xB8), RGBColor(0x9A, 0xA5, 0xB1)]
FONT = "Calibri"
TITLE_SIZE_PT = 26

# (left, top, width, height) in inches.
REGIONS = {
    "section": (0.5, 0.3, 9.0, 0.35),
    "title": (0.5, 0.65, 12.33, 1.0),
    "chart": (0.5, 1.85, 7.6, 4.75),
    "table": (8.35, 1.95, 4.48, 2.6),
    "body": (8.35, 4.7, 4.48, 1.9),
    "side": (8.35, 1.85, 4.48, 4.75),
    # Reference layout (method and sources): full-width table, text band below.
    "wide": (0.5, 1.85, 12.33, 2.6),
    "steps": (0.5, 4.6, 12.33, 2.15),
    "source": (0.5, 6.85, 9.0, 0.45),
    "label": (9.6, 6.85, 3.23, 0.45),
}


def region(name: str) -> tuple[Emu, Emu, Emu, Emu]:
    left, top, width, height = REGIONS[name]
    return Inches(left), Inches(top), Inches(width), Inches(height)


def _set_xfrm(shape, name: str) -> None:
    shape.left, shape.top, shape.width, shape.height = region(name)


def _style_title(master) -> None:
    """Left-aligned bold navy headline, set once in the master text styles."""
    lvl1 = master._element.find(qn("p:txStyles")).find(qn("p:titleStyle")).find(qn("a:lvl1pPr"))
    lvl1.set("algn", "l")
    rpr = lvl1.find(qn("a:defRPr"))
    rpr.set("sz", str(TITLE_SIZE_PT * 100))
    rpr.set("b", "1")
    for child in list(rpr):
        rpr.remove(child)
    fill = etree.SubElement(rpr, qn("a:solidFill"))
    etree.SubElement(fill, qn("a:srgbClr")).set("val", str(NAVY))
    etree.SubElement(rpr, qn("a:latin")).set("typeface", FONT)


def _remove(shape) -> None:
    el = shape._element
    el.getparent().remove(el)


def _add_master_label(master) -> None:
    """Put the data label on the master itself.

    python-pptx cannot add a text box to a master directly, so the box is
    drawn on a scratch slide and its XML element is copied into the master's
    shape tree with a fresh shape id.
    """
    scratch = Presentation()
    slide = scratch.slides.add_slide(scratch.slide_layouts[6])
    left, top, width, height = region("label")
    box = slide.shapes.add_textbox(left, top, width, height)
    box.name = MASTER_LABEL_NAME
    p = box.text_frame.paragraphs[0]
    p.alignment = PP_ALIGN.RIGHT
    run = p.add_run()
    run.text = MASTER_LABEL
    run.font.size = Pt(10)
    run.font.italic = True
    run.font.name = FONT
    run.font.color.rgb = GREY
    element = copy.deepcopy(box._element)
    tree = master.shapes._spTree
    used = [int(x) for x in tree.xpath(".//p:cNvPr/@id")]
    element.xpath("./p:nvSpPr/p:cNvPr")[0].set("id", str(max(used, default=1) + 1))
    tree.append(element)


def new_presentation():
    """Return an empty Presentation with the QBR master and one layout."""
    prs = Presentation()
    prs.slide_width, prs.slide_height = SLIDE_W, SLIDE_H
    master = prs.slide_master

    keep = None
    for layout in list(prs.slide_layouts):
        if layout.name == "Title Only":
            keep = layout
        else:
            prs.slide_layouts.remove(layout)
    keep._element.cSld.set("name", CONTENT_LAYOUT)

    # Master: title in the headline region; drop date, footer, slide number
    # and body placeholders - every slide's footer is the source line instead.
    for ph in list(master.placeholders):
        if ph.placeholder_format.idx == 0 or ph.name.startswith("Title"):
            _set_xfrm(ph, "title")
        else:
            _remove(ph)
    for ph in list(keep.placeholders):
        if ph.placeholder_format.idx == 0:
            _set_xfrm(ph, "title")
        else:
            _remove(ph)

    _style_title(master)
    _add_master_label(master)
    return prs


def content_layout(prs):
    for layout in prs.slide_layouts:
        if layout.name == CONTENT_LAYOUT:
            return layout
    raise KeyError(CONTENT_LAYOUT)
