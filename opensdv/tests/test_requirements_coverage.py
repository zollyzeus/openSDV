"""Requirement IDs on test cases: decorator, run results, JUnit properties, coverage report and REST."""
import io
import time
import xml.etree.ElementTree as ET

import pytest

from opensdv.testing import units
from opensdv.testing.coverage import build_coverage
from opensdv.testing.junit import build_junit_xml

UNIT = '''
from opensdv.testing.units import testcase

@testcase("torque limit holds", group="Torque", requirement="REQ-101")
def torque():
    assert True

@testcase("both paths", group="Torque", requirement=["REQ-102", "REQ-103"])
def both():
    assert True

@testcase("brake lamp fails", group="Brake", requirement="REQ-104")
def lamp():
    assert False, "lamp off"

@testcase("no requirement")
def plain():
    assert True
'''


def test_decorator_stores_requirements_and_run_reports_them(tmp_path):
    f = tmp_path / "req_unit.py"
    f.write_text(UNIT)
    out = units.run(str(f))
    by_name = {r["name"]: r for r in out["results"]}
    assert by_name["torque limit holds"]["requirements"] == ["REQ-101"]
    assert by_name["both paths"]["requirements"] == ["REQ-102", "REQ-103"]
    assert by_name["no requirement"]["requirements"] == []
    assert by_name["brake lamp fails"]["verdict"] == "fail"


def test_bad_requirement_type_is_rejected_at_declaration():
    with pytest.raises(TypeError):
        units.testcase(requirement=[""])(lambda: None)
    with pytest.raises(TypeError):
        units.testcase(requirement=42)(lambda: None)


def test_junit_carries_requirement_properties(tmp_path):
    f = tmp_path / "req_unit.py"
    f.write_text(UNIT)
    xml = build_junit_xml([{"name": "req_unit.py", **units.run(str(f))}])
    root = ET.fromstring(xml)
    cases = {c.get("name"): c for c in root.iter("testcase")}
    props = [(p.get("name"), p.get("value")) for p in cases["both paths"].iter("property")]
    assert props == [("requirement", "REQ-102"), ("requirement", "REQ-103")]
    assert cases["torque limit holds"].find("properties") is not None
    assert cases["no requirement"].find("properties") is None          # no empty block
    assert cases["brake lamp fails"].find("failure") is not None       # verdicts unchanged


UNITS = [
    {"name": "a.py", "results": [
        {"name": "t1", "verdict": "pass", "requirements": ["REQ-1"]},
        {"name": "t2", "verdict": "fail", "requirements": ["REQ-2", "REQ-1"]},
        {"name": "t3", "verdict": "pass", "requirements": []}]},
    {"name": "b.py", "results": [{"name": "t4", "verdict": "error", "requirements": ["REQ-2"]}]},
]


def test_coverage_status_per_requirement():
    cov = build_coverage(UNITS)
    status = {r["id"]: r["status"] for r in cov["requirements"]}
    assert status == {"REQ-1": "covered", "REQ-2": "failing"}
    assert cov["summary"] == {"covered": 1, "failing": 1, "untested": 0, "total": 2}
    assert cov["unknown"] == []


def test_coverage_with_fixed_list_marks_untested_and_unknown():
    cov = build_coverage(UNITS, ["REQ-1", "REQ-9", "REQ-2"])
    status = {r["id"]: r["status"] for r in cov["requirements"]}
    assert status == {"REQ-1": "covered", "REQ-9": "untested", "REQ-2": "failing"}
    assert cov["summary"]["untested"] == 1 and cov["unknown"] == []
    cov = build_coverage(UNITS, ["REQ-1"])
    assert cov["unknown"] == ["REQ-2"]


def test_load_error_units_contribute_nothing():
    cov = build_coverage([{"name": "broken.py", "load_error": "SyntaxError", "results": []}])
    assert cov["requirements"] == [] and cov["summary"]["total"] == 0


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _upload(client, name, text):
    r = client.post("/api/v1/scripts", data={"file": (io.BytesIO(text.encode()), name)},
                    content_type="multipart/form-data")
    return r.get_json()["id"]


def _wait_run(client, sid, timeout_s=60):
    resp = client.post(f"/api/v1/testunits/{sid}/run", json={"timeout_s": timeout_s})
    assert resp.status_code == 202, resp.get_json()
    job_id = resp.get_json()["id"]
    deadline = time.time() + timeout_s + 10
    while time.time() < deadline:
        job = client.get(f"/api/v1/jobs/{job_id}").get_json()
        if job["status"] in ("done", "failed", "cancelled"):
            return job.get("result") or {}
        time.sleep(0.1)
    raise TimeoutError(f"test unit job {job_id} did not finish")


def test_rest_run_then_coverage_report(client):
    sid = _upload(client, "cov_rest.py", UNIT)
    run = _wait_run(client, sid)
    assert run["summary"]["total"] == 4, run
    cov = client.get("/api/v1/testunits/coverage").get_json()
    status = {r["id"]: r["status"] for r in cov["requirements"]}
    assert status["REQ-101"] == "covered" and status["REQ-104"] == "failing"
    cov = client.get("/api/v1/testunits/coverage?requirements=REQ-101,REQ-999").get_json()
    assert {r["id"]: r["status"] for r in cov["requirements"]} == {"REQ-101": "covered", "REQ-999": "untested"}
    assert "cov_rest.py" in cov["units"]


def test_coverage_latest_returns_404_when_no_run_yet(client, tmp_path, monkeypatch):
    """GET /api/v1/coverage/latest returns 404 when no CLI run has saved a report."""
    import opensdv.testing.coverage as cov_mod
    from opensdv.testing.coverage import CoverageStore
    monkeypatch.setattr(cov_mod, "_store", CoverageStore(store_dir=tmp_path / "empty_store"))
    r = client.get("/api/v1/coverage/latest")
    assert r.status_code == 404


def test_coverage_latest_returns_last_saved_report(client, tmp_path, monkeypatch):
    """GET /api/v1/coverage/latest returns the report saved by the CLI runner."""
    import opensdv.testing.coverage as cov_mod
    from opensdv.testing.coverage import CoverageStore, build_coverage
    store = CoverageStore(store_dir=tmp_path / "store")
    monkeypatch.setattr(cov_mod, "_store", store)
    report = build_coverage(UNITS)
    store.save(report, project_name="myproject")
    r = client.get("/api/v1/coverage/latest")
    assert r.status_code == 200
    body = r.get_json()
    assert body["project"] == "myproject"
    assert body["summary"]["covered"] == 1


def test_coverage_history_returns_entries_newest_first(client, tmp_path, monkeypatch):
    """GET /api/v1/coverage/history returns a list of saved reports."""
    import opensdv.testing.coverage as cov_mod
    from opensdv.testing.coverage import CoverageStore, build_coverage
    store = CoverageStore(store_dir=tmp_path / "store2")
    monkeypatch.setattr(cov_mod, "_store", store)
    r1 = build_coverage(UNITS)
    store.save(r1, project_name="run-1")
    store.save(r1, project_name="run-2")
    r = client.get("/api/v1/coverage/history")
    assert r.status_code == 200
    entries = r.get_json()["history"]
    assert len(entries) == 2
    assert entries[0]["project"] == "run-2"  # newest first


# ---------------------------------------------------------------------------
# Round 19 B: REST unit run auto-persists coverage; fallback to store on restart
# ---------------------------------------------------------------------------

def test_rest_run_persists_coverage_to_store(tmp_path, monkeypatch):
    """A test-unit run via REST that has requirement IDs auto-saves to CoverageStore."""
    import opensdv.testing.coverage as cov_mod
    from opensdv.testing.coverage import CoverageStore
    store = CoverageStore(store_dir=tmp_path / "persist_store")
    monkeypatch.setattr(cov_mod, "_store", store)

    from opensdv.web.app import create_app
    client = create_app().test_client()
    sid = _upload(client, "persist_cov.py", UNIT)
    _wait_run(client, sid)

    latest = store.latest()
    assert latest is not None, "CoverageStore should have a report after the unit run"
    ids = {r["id"]: r["status"] for r in latest["requirements"]}
    assert any(s == "covered" for s in ids.values()), "at least one requirement should be covered"
    assert any(s == "failing" for s in ids.values()), "at least one requirement should be failing"


def test_coverage_endpoint_falls_back_to_store_when_no_memory_runs(tmp_path, monkeypatch):
    """GET /testunits/coverage returns store data when _unit_runs is empty (e.g. after restart)."""
    import opensdv.testing.coverage as cov_mod
    from opensdv.testing.coverage import CoverageStore, build_coverage
    import opensdv.web.api_scripting as scripting_mod

    store = CoverageStore(store_dir=tmp_path / "fallback_store")
    store.save(build_coverage(UNITS), project_name="prior-run")
    monkeypatch.setattr(cov_mod, "_store", store)
    # Simulate restart: clear in-memory runs
    saved = list(scripting_mod._unit_runs)
    scripting_mod._unit_runs.clear()

    from opensdv.web.app import create_app
    client = create_app().test_client()
    try:
        r = client.get("/api/v1/testunits/coverage")
        assert r.status_code == 200
        body = r.get_json()
        assert body["source"] == "store"
        ids = {row["id"]: row["status"] for row in body["requirements"]}
        assert ids.get("REQ-1") == "covered"
    finally:
        scripting_mod._unit_runs.extend(saved)
