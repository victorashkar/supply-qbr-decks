"""Run the dbt project in dbt/ and report how many of its tests passed.

The quarterly rollup lives in dbt models (dbt/models) with schema tests in
dbt/models/schema.yml. `dbt build` reads the monthly extract, builds the
staging and quarterly tables into one DuckDB file and runs every test; the
deck builder then opens that file read-only (see warehouse.Warehouse).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

# The dbt project sits at the repository root next to src/. The package is
# installed in editable mode (pip install -e .), so this path resolves.
DBT_PROJECT_DIR = Path(__file__).resolve().parents[2] / "dbt"
DB_ENV = "SUPPLY_QBR_DUCKDB"


class DbtBuildError(RuntimeError):
    """Raised when dbt build fails or any dbt test fails."""


@dataclass(frozen=True)
class DbtSummary:
    models: int
    models_ok: int
    tests: int
    tests_passed: int
    failures: tuple[str, ...] = field(default=())

    @property
    def ok(self) -> bool:
        return not self.failures and self.models_ok == self.models and self.tests_passed == self.tests

    def summary_line(self) -> str:
        return (f"dbt build: {self.models_ok} of {self.models} models built, "
                f"{self.tests_passed} of {self.tests} dbt tests passed")


def summarize_run_results(path: Path) -> DbtSummary:
    """Count models and tests from a dbt target/run_results.json file."""
    results = json.loads(Path(path).read_text())["results"]
    models = models_ok = tests = tests_passed = 0
    failures: list[str] = []
    for r in results:
        kind = r["unique_id"].split(".", 1)[0]
        name = r["unique_id"].split(".")[2]
        if kind == "model":
            models += 1
            if r["status"] == "success":
                models_ok += 1
            else:
                failures.append(f"model {name}: {r['status']}")
        elif kind == "test":
            tests += 1
            if r["status"] == "pass":
                tests_passed += 1
            else:
                failures.append(f"test {name}: {r['status']} ({r.get('failures') or 0} rows)")
    return DbtSummary(models, models_ok, tests, tests_passed, tuple(failures))


def run_dbt_build(monthly_csv: Path, db_path: Path, project_dir: Path = DBT_PROJECT_DIR) -> DbtSummary:
    """Build the DuckDB file at db_path from monthly_csv and run all dbt tests.

    Raises DbtBuildError if a model fails or any test does not pass, so a deck
    is never built from data the schema tests reject.
    """
    monthly_csv = Path(monthly_csv).resolve()
    db_path = Path(db_path).resolve()
    if not monthly_csv.exists():
        raise DbtBuildError(f"monthly extract not found: {monthly_csv}")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    with tempfile.TemporaryDirectory(prefix="supply-qbr-dbt-") as work:
        args = [
            sys.executable, "-m", "dbt.cli.main", "build",
            "--project-dir", str(project_dir),
            "--profiles-dir", str(project_dir),
            "--target-path", str(Path(work) / "target"),
            "--log-path", str(Path(work) / "logs"),
            "--vars", json.dumps({"monthly_csv": monthly_csv.as_posix()}),
            "--no-use-colors",
        ]
        # A separate process, so dbt's DuckDB connection is closed when it
        # exits and the file can then be opened read-only.
        proc = subprocess.run(args, env={**os.environ, DB_ENV: str(db_path)},
                              capture_output=True, text=True)
        results = Path(work) / "target" / "run_results.json"
        if not results.exists():
            raise DbtBuildError(f"dbt build did not run (exit {proc.returncode}):\n{proc.stdout}{proc.stderr}")
        summary = summarize_run_results(results)
    if not summary.ok:
        raise DbtBuildError(summary.summary_line() + "; " + "; ".join(summary.failures))
    return summary
