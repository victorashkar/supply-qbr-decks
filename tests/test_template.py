from pptx import Presentation
from pptx.oxml.ns import qn

from supply_qbr.template import (
    CONTENT_LAYOUT,
    MASTER_LABEL,
    MASTER_LABEL_NAME,
    SLIDE_H,
    SLIDE_W,
    content_layout,
    new_presentation,
)


def test_master_has_one_content_layout_and_is_16_by_9(tmp_path):
    prs = new_presentation()
    prs.slides.add_slide(content_layout(prs)).shapes.title.text = "Headline"
    path = tmp_path / "t.pptx"
    prs.save(path)
    again = Presentation(path)
    assert (again.slide_width, again.slide_height) == (SLIDE_W, SLIDE_H)
    assert len(again.slide_masters) == 1
    assert [layout.name for layout in again.slide_layouts] == [CONTENT_LAYOUT]
    assert again.slides[0].slide_layout.name == CONTENT_LAYOUT


def test_data_label_lives_on_the_master_not_on_slides():
    prs = new_presentation()
    slide = prs.slides.add_slide(content_layout(prs))
    labels = [s for s in prs.slide_master.shapes if s.name == MASTER_LABEL_NAME]
    assert len(labels) == 1 and labels[0].text_frame.text == MASTER_LABEL
    assert all(s.name != MASTER_LABEL_NAME for s in slide.shapes)


def test_master_shape_ids_are_unique():
    prs = new_presentation()
    ids = prs.slide_master.shapes._spTree.xpath(".//p:cNvPr/@id")
    assert len(ids) == len(set(ids))


def test_headline_style_is_left_aligned_bold():
    prs = new_presentation()
    lvl1 = (
        prs.slide_master._element.find(qn("p:txStyles"))
        .find(qn("p:titleStyle"))
        .find(qn("a:lvl1pPr"))
    )
    assert lvl1.get("algn") == "l"
    assert lvl1.find(qn("a:defRPr")).get("b") == "1"
