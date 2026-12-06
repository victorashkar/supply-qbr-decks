"""The Dockerfile, .dockerignore and the CI docker job agree with the code.

These tests do not need Docker; CI's docker job builds and runs the image.
"""

import fnmatch
import json
import re
import shutil
from pathlib import PurePosixPath

import yaml

from supply_qbr.cli import main
from tests.conftest import FIXTURES

ROOT = FIXTURES.parents[1]
DOCKERFILE = (ROOT / "Dockerfile").read_text()


def _instructions(name: str) -> list[str]:
    return [line.split(None, 1)[1] for line in DOCKERFILE.splitlines()
            if line.split(None, 1)[:1] == [name]]


def _ignored(path: str) -> bool:
    patterns = [p.strip() for p in (ROOT / ".dockerignore").read_text().splitlines()
                if p.strip() and not p.startswith("#")]
    parts = PurePosixPath(path.rstrip("/")).parts
    prefixes = ["/".join(parts[: i + 1]) for i in range(len(parts))]
    return any(fnmatch.fnmatch(prefix, pat) for prefix in prefixes for pat in patterns)


def _workdir() -> str:
    [workdir] = _instructions("WORKDIR")
    return workdir


def test_every_copied_path_exists_and_is_not_ignored():
    copies = _instructions("COPY")
    assert len(copies) == 5
    for line in copies:
        src, _dest = line.split()
        assert (ROOT / src).exists(), src
        assert not _ignored(src), f"{src} is excluded by .dockerignore"


def test_dockerignore_keeps_local_state_out_of_the_image():
    for path in (".venv", "build/warehouse.duckdb", "data/raw/2026-12-06/AMTMNO.csv",
                 "artifacts/supply-qbr-2026Q3.pptx", "dbt/target/run_results.json", ".git"):
        assert _ignored(path), path
    for path in ("pyproject.toml", "src/supply_qbr/cli.py", "dbt/models/marts/quarterly.sql",
                 "data/extract/monthly.csv", "data/extract/provenance.json",
                 "docker/constraints.txt"):
        assert not _ignored(path), path


def test_dbt_project_lands_next_to_src_in_the_image():
    # dbt_build.DBT_PROJECT_DIR is parents[2] of the installed module, so the
    # editable install must copy src/ and dbt/ into the same folder.
    workdir = _workdir()
    module = PurePosixPath(workdir) / "src/supply_qbr/dbt_build.py"
    assert module.parents[2] / "dbt" == PurePosixPath("/app/dbt")
    copies = {line.split()[0]: line.split()[1] for line in _instructions("COPY")}
    assert copies["src/"] == "src/" and copies["dbt/"] == "dbt/"
    assert copies["data/extract/"] == "data/extract/"
    assert any("pip install" in r and "-e ." in r for r in _instructions("RUN"))


def test_every_runtime_dependency_is_pinned():
    # tomllib is not in Python 3.10, which the package still supports.
    block = re.search(r"^dependencies = \[(.*?)^\]", (ROOT / "pyproject.toml").read_text(),
                      re.S | re.M).group(1)
    deps = re.findall(r'"([^"]+)"', block)
    names = {re.split(r"[<>=!~ ]", d, 1)[0].lower() for d in deps}
    pins = {}
    for line in (ROOT / "docker/constraints.txt").read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            name, version = line.split("==")
            pins[name.lower()] = version
    assert names == {"python-pptx", "duckdb", "pandas", "dbt-core", "dbt-duckdb"}
    assert names <= set(pins)
    # The libraries that write the .pptx bytes are pinned too.
    assert {"xlsxwriter", "lxml"} <= set(pins)


def test_default_command_builds_and_verifies_the_latest_deck(tmp_path, monkeypatch, capsys):
    # Run the image's CMD with the synthetic fixture standing in for
    # data/extract and a temporary folder for /out.
    [entrypoint] = _instructions("ENTRYPOINT")
    [cmd] = _instructions("CMD")
    assert json.loads(entrypoint) == ["supply-qbr"]
    args = json.loads(cmd)
    assert args == ["build", "--quarter", "latest", "--out", "/out"]

    monkeypatch.chdir(tmp_path)
    data = tmp_path / "data" / "extract"
    data.mkdir(parents=True)
    shutil.copy(FIXTURES / "synthetic_full.csv", data / "monthly.csv")
    shutil.copy(FIXTURES / "provenance.json", data / "provenance.json")
    out = tmp_path / "out"
    args[args.index("/out")] = str(out)

    assert main(args) == 0
    printed = capsys.readouterr().out
    assert "dbt build: 3 of 3 models built, 26 of 26 dbt tests passed" in printed
    assert "verify: 167 of 167 figures match" in printed
    assert [p.name for p in out.iterdir()] == ["supply-qbr-2024Q4.pptx"]


def test_ci_runs_the_image_on_push_and_pull_request():
    ci = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
    # PyYAML reads the bare key `on` as the boolean True.
    triggers = ci.get("on", ci.get(True))
    assert {"push", "pull_request"} <= set(triggers)
    steps = " ".join(s.get("run", "") for s in ci["jobs"]["docker"]["steps"])
    assert "docker build -t supply-qbr ." in steps
    assert '-v "$PWD/out:/out" supply-qbr' in steps
    assert "26 of 26 dbt tests passed" in steps
