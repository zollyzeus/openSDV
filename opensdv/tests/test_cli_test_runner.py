"""`python3 -m opensdv test`: verdicts printed, exit codes, JUnit XML. Runs the real CLI as a subprocess,
which starts the platform on a free local port and runs each test unit in its own process."""
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from opensdv import PROJECT_ROOT
from opensdv.testing.junit import build_junit_xml

PASS_UNIT = """\
from opensdv.testing.units import testcase
from opensdv.testkit import bus

@testcase("arithmetic works", group="Math")
def arithmetic():
    assert 1 + 1 == 2

@testcase("bus reachable", group="Bus")
def reachable():
    bus.signals()
"""

FAIL_UNIT = """\
from opensdv.testing.units import testcase
from opensdv.testkit import expect

@testcase("rpm rises", group="Engine")
def rpm():
    expect(False, "no RPM seen")

@testcase("crash", group="Engine")
def crash():
    raise KeyError("boom")
"""

NO_CASES = "def on_start():\n    pass\n"


def _write_project(tmp_path, units, name="ci-demo"):
    doc = {"format": "opensdv-project", "version": 1, "name": name, "saved": "2026-10-16T00:00:00",
           "dbcs": [], "binaries": [], "vecus": [], "can_nodes": [], "eut": None, "faults": [],
           "scripts": [{"name": n, "text": t} for n, t in units.items()]}
    path = tmp_path / f"{name}.opensdv.json"
    path.write_text(json.dumps(doc))
    return path


def _cli(*args, runtime):
    # The CLI replaces the runtime's saved DBCs and scripts on import, so it gets its own runtime dir.
    env = {**os.environ, "PYTHONPATH": str(PROJECT_ROOT), "OPENSDV_RUNTIME": str(runtime)}
    return subprocess.run([sys.executable, "-m", "opensdv", "test", *map(str, args)], capture_output=True,
                          text=True, timeout=300, cwd=str(PROJECT_ROOT), env=env)


def test_all_pass_exits_zero_and_writes_clean_junit(tmp_path):
    project = _write_project(tmp_path, {"pass_unit.py": PASS_UNIT, "no_cases.py": NO_CASES})
    junit = tmp_path / "out.xml"
    r = _cli(project, "--junit", junit, runtime=tmp_path / "runtime")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "PASS   Math / arithmetic works" in r.stdout
    assert "PASS   Bus / bus reachable" in r.stdout
    assert "SKIP   no test cases in this file" in r.stdout
    assert "Summary: 2 passed, 0 failed, 0 errors" in r.stdout
    root = ET.parse(junit).getroot()
    assert root.tag == "testsuites"
    assert root.get("failures") == "0" and root.get("errors") == "0"
    assert root.get("tests") == "3"
    cases = {(c.get("classname"), c.get("name")): c for c in root.iter("testcase")}
    assert ("pass_unit.py.Math", "arithmetic works") in cases
    assert all(c.find("failure") is None and c.find("error") is None for c in cases.values())


def test_failure_and_error_exit_one_and_appear_in_junit(tmp_path):
    project = _write_project(tmp_path, {"pass_unit.py": PASS_UNIT, "fail_unit.py": FAIL_UNIT})
    junit = tmp_path / "out.xml"
    r = _cli(project, "--junit", junit, runtime=tmp_path / "runtime")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "FAIL   Engine / rpm rises" in r.stdout
    assert "ERROR  Engine / crash" in r.stdout
    assert "Summary: 2 passed, 1 failed, 1 errors" in r.stdout
    root = ET.parse(junit).getroot()
    assert root.get("failures") == "1" and root.get("errors") == "1"
    failure = next(root.iter("failure"))
    assert failure.get("message") == "no RPM seen"
    error = next(root.iter("error"))
    assert error.get("message") == "KeyError: 'boom'"


def test_unit_filter_runs_only_the_named_file(tmp_path):
    project = _write_project(tmp_path, {"pass_unit.py": PASS_UNIT, "fail_unit.py": FAIL_UNIT})
    r = _cli(project, "--unit", "pass_unit", runtime=tmp_path / "runtime")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "fail_unit" not in r.stdout
    assert "Summary: 2 passed, 0 failed, 0 errors" in r.stdout


def test_unknown_unit_and_unknown_project_exit_two(tmp_path):
    project = _write_project(tmp_path, {"pass_unit.py": PASS_UNIT})
    r = _cli(project, "--unit", "missing", runtime=tmp_path / "runtime")
    assert r.returncode == 2
    assert "no test unit named 'missing'" in r.stderr
    r = _cli(tmp_path / "nowhere.opensdv.json", runtime=tmp_path / "runtime")
    assert r.returncode == 2
    assert "cannot load project" in r.stderr


def test_no_test_cases_at_all_exits_one(tmp_path):
    project = _write_project(tmp_path, {"no_cases.py": NO_CASES})
    r = _cli(project, runtime=tmp_path / "runtime")
    assert r.returncode == 1
    assert "No test cases ran" in r.stdout


def test_junit_builder_maps_load_error_and_skipped_units():
    xml = build_junit_xml([
        {"name": "broken.py", "results": [], "load_error": "SyntaxError: bad"},
        {"name": "empty.py", "results": []},
    ])
    root = ET.fromstring(xml)
    assert root.get("tests") == "2" and root.get("errors") == "1" and root.get("skipped") == "1"
    assert next(root.iter("error")).get("message") == "SyntaxError: bad"
    assert next(root.iter("skipped")) is not None


REQ_UNIT = """\
from opensdv.testing.units import testcase

@testcase("covered passes", requirement="REQ-A")
def covered():
    pass

@testcase("failing req", requirement="REQ-B")
def failing():
    assert False, "always fails"

@testcase("no req attached")
def no_req():
    pass
"""


def test_coverage_flag_prints_requirement_summary(tmp_path):
    project = _write_project(tmp_path, {"req_unit.py": REQ_UNIT})
    r = _cli(project, "--coverage", runtime=tmp_path / "runtime")
    assert r.returncode == 1, r.stdout + r.stderr  # failing test → exit 1
    assert "Coverage:" in r.stdout
    assert "OK       REQ-A" in r.stdout
    assert "FAIL     REQ-B" in r.stdout


def test_coverage_flag_writes_json_file(tmp_path):
    project = _write_project(tmp_path, {"req_unit.py": REQ_UNIT})
    cov_path = tmp_path / "coverage.json"
    r = _cli(project, "--coverage", str(cov_path), runtime=tmp_path / "runtime")
    assert cov_path.exists()
    cov = json.loads(cov_path.read_text())
    assert cov["summary"]["total"] == 2
    by_id = {row["id"]: row["status"] for row in cov["requirements"]}
    assert by_id["REQ-A"] == "covered" and by_id["REQ-B"] == "failing"


def test_reqs_csv_shows_untested_requirements(tmp_path):
    """--reqs CSV includes requirements not referenced by any test so they appear as UNTESTED."""
    reqs_csv = tmp_path / "reqs.csv"
    reqs_csv.write_text("id,title\nREQ-A,Arithmetic\nREQ-B,Engine\nREQ-C,Untested requirement\n")
    project = _write_project(tmp_path, {"req_unit.py": REQ_UNIT})
    r = _cli(project, "--coverage", "--reqs", str(reqs_csv), runtime=tmp_path / "runtime")
    assert "OK       REQ-A" in r.stdout
    assert "FAIL     REQ-B" in r.stdout
    assert "UNTESTED REQ-C" in r.stdout
    assert r.returncode == 1  # failing test


def test_reqs_csv_no_header_uses_first_column(tmp_path):
    """A CSV without an 'id' header falls back to column 0 for requirement IDs."""
    from opensdv.testing.coverage import load_requirements_csv
    reqs_csv = tmp_path / "reqs.csv"
    reqs_csv.write_text("REQ-X\nREQ-Y\nREQ-Z\n")
    ids = load_requirements_csv(str(reqs_csv))
    assert ids == ["REQ-X", "REQ-Y", "REQ-Z"]


def test_coverage_auto_persists_to_store(tmp_path):
    """Running with --coverage saves to the store so latest() returns the report."""
    from opensdv.testing.coverage import CoverageStore
    store = CoverageStore(store_dir=tmp_path / "coverage_store")
    project = _write_project(tmp_path, {"req_unit.py": REQ_UNIT})
    env = {**os.environ, "PYTHONPATH": str(PROJECT_ROOT),
           "OPENSDV_RUNTIME": str(tmp_path / "runtime")}
    # Run directly via run_project so we can inject a custom store
    import threading
    from opensdv.testing.project_tests import run_project
    import opensdv.testing.coverage as cov_mod
    old_store = cov_mod._store
    cov_mod._store = store
    try:
        out_lines = []
        run_project(str(project), coverage="-", out=out_lines.append)
    finally:
        cov_mod._store = old_store
    latest = store.latest()
    assert latest is not None
    assert latest["summary"]["total"] == 2
    history = store.history()
    assert len(history) == 1


def test_coverage_history_appends_across_runs(tmp_path):
    """Each run appends a new entry; history() returns newest first."""
    from opensdv.testing.coverage import CoverageStore, build_coverage
    store = CoverageStore(store_dir=tmp_path / "cov")
    report = build_coverage([])
    store.save(report, project_name="proj1")
    store.save(report, project_name="proj2")
    h = store.history()
    assert len(h) == 2
    assert h[0]["project"] == "proj2"  # newest first
    assert h[1]["project"] == "proj1"


def test_parallel_flag_runs_all_units_and_all_pass(tmp_path):
    """--parallel runs multiple test unit files concurrently; all verdicts are collected."""
    project = _write_project(tmp_path, {"pass_unit.py": PASS_UNIT, "pass_unit2.py": PASS_UNIT})
    r = _cli(project, "--parallel", runtime=tmp_path / "runtime")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "parallel" in r.stdout
    assert "Summary: 4 passed" in r.stdout


def test_parallel_flag_with_failure_exits_one(tmp_path):
    """--parallel exits 1 when any unit has a failing case."""
    project = _write_project(tmp_path, {"pass_unit.py": PASS_UNIT, "fail_unit.py": FAIL_UNIT})
    r = _cli(project, "--parallel", runtime=tmp_path / "runtime")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "PASS" in r.stdout and "FAIL" in r.stdout


def test_parallel_flag_with_single_unit_runs_sequentially(tmp_path):
    """With only one unit --parallel degrades to sequential (same result, no harm)."""
    project = _write_project(tmp_path, {"pass_unit.py": PASS_UNIT})
    r = _cli(project, "--parallel", runtime=tmp_path / "runtime")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Summary: 2 passed" in r.stdout
