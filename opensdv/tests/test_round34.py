"""Round 34: structured test assertions + JUnit XML export."""
import pytest
import xml.etree.ElementTree as ET

import opensdv.testkit as testkit
from opensdv.testkit import ExpectationFailed
from opensdv.testing.junit import pipeline_report_to_junit, build_junit_xml


# ---- 34.1 expect_frame -------------------------------------------------------

def test_expect_frame_success(monkeypatch):
    frame = {"id": 0x100, "data": "deadbeef", "seq": 1}
    monkeypatch.setattr(testkit.bus, "wait_frame", lambda can_id, timeout: frame)
    result = testkit.expect_frame(0x100, timeout_ms=200)
    assert result == frame


def test_expect_frame_timeout(monkeypatch):
    monkeypatch.setattr(testkit.bus, "wait_frame", lambda can_id, timeout: None)
    with pytest.raises(ExpectationFailed, match="0x100"):
        testkit.expect_frame(0x100, timeout_ms=100)


def test_expect_frame_timeout_message_includes_ms(monkeypatch):
    monkeypatch.setattr(testkit.bus, "wait_frame", lambda can_id, timeout: None)
    with pytest.raises(ExpectationFailed, match="250"):
        testkit.expect_frame(0x1FF, timeout_ms=250)


def test_expect_frame_passes_timeout_in_seconds(monkeypatch):
    called_with = {}

    def fake_wait(can_id, timeout):
        called_with["timeout"] = timeout
        return {"id": can_id}

    monkeypatch.setattr(testkit.bus, "wait_frame", fake_wait)
    testkit.expect_frame(0x200, timeout_ms=750)
    assert abs(called_with["timeout"] - 0.75) < 1e-9


# ---- 34.2 expect_signal ------------------------------------------------------

def test_expect_signal_success(monkeypatch):
    monkeypatch.setattr(testkit.bus, "wait_signal", lambda name, pred, timeout: 42.0)
    result = testkit.expect_signal("RPM", 42.0)
    assert result == 42.0


def test_expect_signal_timeout(monkeypatch):
    monkeypatch.setattr(testkit.bus, "wait_signal", lambda name, pred, timeout: None)
    with pytest.raises(ExpectationFailed, match="RPM"):
        testkit.expect_signal("RPM", 1000.0)


def test_expect_signal_timeout_message_shows_value(monkeypatch):
    monkeypatch.setattr(testkit.bus, "wait_signal", lambda name, pred, timeout: None)
    with pytest.raises(ExpectationFailed, match="500"):
        testkit.expect_signal("SPEED", 500.0, tolerance=1.0)


def test_expect_signal_tolerance_predicate(monkeypatch):
    """The predicate passed to wait_signal should accept values within tolerance."""
    captured = {}

    def fake_wait(name, pred, timeout):
        captured["pred"] = pred
        return 10.5

    monkeypatch.setattr(testkit.bus, "wait_signal", fake_wait)
    testkit.expect_signal("TEMP", 10.0, tolerance=1.0)
    assert captured["pred"](10.5) is True
    assert captured["pred"](11.1) is False


def test_expect_signal_passes_timeout_in_seconds(monkeypatch):
    called_with = {}

    def fake_wait(name, pred, timeout):
        called_with["timeout"] = timeout
        return 0.0

    monkeypatch.setattr(testkit.bus, "wait_signal", fake_wait)
    testkit.expect_signal("V", 0.0, timeout_ms=2000)
    assert abs(called_with["timeout"] - 2.0) < 1e-9


# ---- 34.3 pipeline_report_to_junit -------------------------------------------

_SAMPLE_REPORT = {
    "run_id": "abc123",
    "name": "Smoke Test",
    "started": 1700000000.0,
    "duration_s": 3.5,
    "verdict": "pass",
    "steps": [
        {"name": "start CAN nodes", "status": "pass", "detail": "2 node(s) started", "duration_s": 0.1},
        {"name": "fault injection",  "status": "pass", "detail": "0 fault rule(s) active", "duration_s": 0.0},
        {"name": "test script ping", "status": "pass", "detail": "OK",                     "duration_s": 1.2},
    ],
    "tests": [],
    "faults": [],
    "injector_stats": {},
}


def test_pipeline_report_to_junit_returns_one_unit():
    units = pipeline_report_to_junit(_SAMPLE_REPORT)
    assert len(units) == 1
    assert units[0]["name"] == "Smoke Test"


def test_pipeline_report_to_junit_result_count():
    units = pipeline_report_to_junit(_SAMPLE_REPORT)
    assert len(units[0]["results"]) == 3


def test_pipeline_report_to_junit_pass_verdict():
    units = pipeline_report_to_junit(_SAMPLE_REPORT)
    for r in units[0]["results"]:
        assert r["verdict"] == "pass"


def test_pipeline_report_to_junit_error_maps_to_fail():
    report = {
        "name": "err run",
        "steps": [{"name": "boot vECU", "status": "error", "detail": "TimeoutError: boot marker not seen", "duration_s": 30.0}],
    }
    units = pipeline_report_to_junit(report)
    assert units[0]["results"][0]["verdict"] == "fail"
    assert "TimeoutError" in units[0]["results"][0]["message"]


def test_pipeline_report_to_junit_duration_preserved():
    units = pipeline_report_to_junit(_SAMPLE_REPORT)
    assert units[0]["results"][2]["duration_s"] == 1.2


def test_pipeline_report_to_junit_group_is_pipeline():
    units = pipeline_report_to_junit(_SAMPLE_REPORT)
    for r in units[0]["results"]:
        assert r["group"] == "Pipeline"


def test_pipeline_report_to_junit_empty_steps():
    units = pipeline_report_to_junit({"name": "empty", "steps": []})
    xml = build_junit_xml(units)
    root = ET.fromstring(xml)
    suite = root.find("testsuite")
    assert int(suite.attrib["tests"]) == 1  # one "no test cases" skipped entry


# ---- 34.4 build_junit_xml round-trip -----------------------------------------

def test_build_junit_xml_from_pipeline_report_valid_xml():
    units = pipeline_report_to_junit(_SAMPLE_REPORT)
    xml = build_junit_xml(units, suite_name="Smoke Test")
    root = ET.fromstring(xml)
    assert root.tag == "testsuites"
    assert root.attrib["tests"] == "3"
    assert root.attrib["failures"] == "0"


def test_build_junit_xml_from_pipeline_report_failure_count():
    report = {
        "name": "mixed",
        "steps": [
            {"name": "s1", "status": "pass",  "detail": "ok",  "duration_s": 0.1},
            {"name": "s2", "status": "error", "detail": "err", "duration_s": 0.2},
        ],
    }
    units = pipeline_report_to_junit(report)
    xml = build_junit_xml(units)
    root = ET.fromstring(xml)
    assert root.attrib["failures"] == "1"


# ---- 34.5 REST endpoint ------------------------------------------------------

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_junit_endpoint_unknown_run(client):
    r = client.get("/api/v1/reports/does_not_exist/junit.xml")
    assert r.status_code == 404


def test_junit_endpoint_returns_xml_for_known_run(client, tmp_path, monkeypatch):
    import json, pathlib
    import opensdv.testing.reports as reports_mod

    report_data = dict(_SAMPLE_REPORT)
    report_dir = tmp_path / "abc123"
    report_dir.mkdir()
    (report_dir / "report.json").write_text(json.dumps(report_data), encoding="utf-8")

    def fake_load(run_id, artifact):
        if run_id == "abc123" and artifact == "report.json":
            return report_dir / "report.json"
        return None

    monkeypatch.setattr(reports_mod, "load", fake_load)
    r = client.get("/api/v1/reports/abc123/junit.xml")
    assert r.status_code == 200
    assert b"testsuites" in r.data
    assert b"Smoke Test" in r.data


def test_junit_endpoint_content_type(client, tmp_path, monkeypatch):
    import json
    import opensdv.testing.reports as reports_mod

    report_dir = tmp_path / "xyz"
    report_dir.mkdir()
    (report_dir / "report.json").write_text(json.dumps(_SAMPLE_REPORT), encoding="utf-8")
    monkeypatch.setattr(reports_mod, "load",
                        lambda run_id, art: (report_dir / "report.json") if run_id == "xyz" and art == "report.json" else None)
    r = client.get("/api/v1/reports/xyz/junit.xml")
    assert "xml" in r.content_type
