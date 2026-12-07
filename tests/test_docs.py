"""The README architecture diagram and module table, and the flow in
docs/HOW_IT_WORKS.md, must name what the code actually has."""
from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
HOW = (ROOT / "docs" / "HOW_IT_WORKS.md").read_text(encoding="utf-8")


def _mermaid() -> str:
    blocks = re.findall(r"```mermaid\n(.*?)```", README, re.S)
    assert len(blocks) == 1, "README should have exactly one mermaid diagram"
    return blocks[0]


def _module_table() -> list[str]:
    section = README.split("## Architecture", 1)[1].split("\n## ", 1)[0]
    return [line for line in section.splitlines() if line.startswith("| `")]


def _slide_builders() -> list[str]:
    """Names of the functions build_content calls to make the slide list."""
    tree = ast.parse((ROOT / "src/supply_qbr/content.py").read_text(encoding="utf-8"))
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "build_content")
    slides = next(
        n.value for n in ast.walk(fn)
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) == "slides"
    )
    return [call.func.id for call in slides.elts]


def test_build_content_has_seven_slide_builders():
    assert _slide_builders() == [
        "summary_slide", "demand_slide", "inventory_slide", "freight_slide",
        "pressure_slide", "watch_slide", "method_slide",
    ]


def test_every_module_in_src_is_in_the_table():
    rows = "\n".join(_module_table())
    modules = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "src").rglob("*.py"))
    assert len(modules) == 20
    missing = [m for m in modules if f"`{m}`" not in rows]
    assert missing == []


def test_every_dbt_model_and_script_is_in_the_table():
    rows = "\n".join(_module_table())
    paths = [p.relative_to(ROOT).as_posix() for p in (ROOT / "dbt/models").rglob("*.sql")]
    paths += [p.relative_to(ROOT).as_posix() for p in (ROOT / "scripts").glob("*.py")]
    assert len(paths) == 6
    assert [p for p in paths if f"`{p}`" not in rows] == []
    for other in ("dbt/tests/generic/*.sql", "Dockerfile", "docker/render.Dockerfile",
                  "docs/verify-report.schema.json", "benchmarks/bench.py"):
        assert f"`{other}`" in rows


def test_table_rows_point_at_files_that_exist():
    for row in _module_table():
        for name in re.findall(r"`([^`]+)`", row.split("|")[1]):
            assert list(ROOT.glob(name)), f"{name} in the README table does not exist"


def test_diagram_shows_dbt_models_slides_json_report_and_docker():
    diagram = _mermaid()
    for name in ("stg_monthly", "quarterly", "quarter_coverage", "26 schema and custom tests",
                 "verify-report.schema.json", "--json", "Dockerfile", "docker/constraints.txt"):
        assert name in diagram, name
    for builder in _slide_builders():
        assert builder in diagram, builder


def test_diagram_syntax_github_can_render():
    """Rules that keep GitHub's mermaid parser happy: every node and edge
    label is quoted (parentheses, slashes and dots inside an unquoted label
    break it) and every subgraph is closed."""
    lines = [ln.strip() for ln in _mermaid().splitlines() if ln.strip()]
    assert lines[0] == "flowchart LR"
    assert sum(ln.startswith("subgraph ") for ln in lines) == sum(ln == "end" for ln in lines)
    body = "\n".join(lines[1:])
    # A node shape opens with [ or [( and must be followed by a quote.
    for m in re.finditer(r"\b\w+(\[\(|\[)", body):
        assert body[m.end()] == '"', body[m.start():m.start() + 40]
    for label in re.findall(r"\|([^|]*)\|", body):
        assert label.startswith('"') and label.endswith('"'), label
    # Each quoted string closes on the same line.
    for ln in lines:
        assert ln.count('"') % 2 == 0, ln


def test_how_it_works_flow_names_every_step():
    flow = HOW.split("## The whole path", 1)[1].split("\n## ", 1)[0]
    for name in ("stg_monthly", "quarterly", "quarter_coverage", "verify-report.schema.json",
                 "--json", "Docker"):
        assert name in flow, name
    for builder in _slide_builders():
        assert builder in flow, builder


def test_verify_claim_names_the_independent_checks_the_code_has():
    """The README must not say more about verify than verify.py does: it names
    the two sources (the content, and values worked out without content.py)
    and the functions behind the second exist."""
    flat = re.sub(r"\s+", " ", README)
    assert "Text, every table cell and every chart point are compared with the data" not in flat
    assert "without `content.py`" in flat
    assert "which sentence it sits in is checked against step 4 only" in flat
    code = (ROOT / "src/supply_qbr/verify.py").read_text(encoding="utf-8")
    for name in ("independent_cells", "independent_text_figures", "data_figures"):
        assert f"def {name}(" in code
    how = re.sub(r"\s+", " ", HOW)
    assert "Why check twice?" in how
