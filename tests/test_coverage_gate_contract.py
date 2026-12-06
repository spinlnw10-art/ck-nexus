import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_dev_dependencies_include_coverage_tool():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    dev_dependencies = project["project"]["optional-dependencies"]["dev"]

    assert any(item.startswith("coverage>=7") for item in dev_dependencies)


def test_ci_measures_production_source_with_same_test_selection():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text()

    assert ".venv/bin/python -m coverage run" in workflow
    assert "--branch --source=creator_app,services,main" in workflow
    assert "--omit='*/tests/*,*/test_*.py,*/tests.py'" in workflow
    assert "--ignore=tests/test_agnes_execution_kernel_phase2.py" in workflow
    assert "--ignore=tests/test_agnes_execution_kernel_phase3.py" in workflow


def test_ci_enforces_measured_floor_and_publishes_xml_report():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text()

    assert "coverage report --skip-covered --fail-under=72" in workflow
    assert "coverage xml -o coverage.xml" in workflow
    assert "path: coverage.xml" in workflow
    assert "if: always()" in workflow
