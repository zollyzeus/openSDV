"""Round 54: JUnit XML test report — GET /api/v1/can/jobs/<id>/report.xml."""
import xml.etree.ElementTree as ET
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── helpers ───────────────────────────────────────────────────────────────────

def _make_job(status="done", steps=None, name="Test Suite", verdict="pass", error=None):
    """Inject a synthetic finished job into the runtime job queue."""
    import secrets
    import opensdv.runtime as rt
    from opensdv.testing.jobs import Job

    job = Job(id=secrets.token_hex(6), kind="v_and_v")
    job.status = status
    job.result = {
        "name": name,
        "verdict": verdict,
        "duration_s": 1.23,
        "steps": steps or [],
    }
    job.error = error
    with rt.jobs._lock:
        rt.jobs._jobs[job.id] = job
    return job


def _xml(client, job_id):
    r = client.get(f"/api/v1/can/jobs/{job_id}/report.xml")
    return r, ET.fromstring(r.data)


# ── 54.1 response shape ───────────────────────────────────────────────────────

def test_report_returns_200(client):
    job = _make_job()
    r = client.get(f"/api/v1/can/jobs/{job.id}/report.xml")
    assert r.status_code == 200


def test_report_content_type(client):
    job = _make_job()
    r = client.get(f"/api/v1/can/jobs/{job.id}/report.xml")
    assert "xml" in r.content_type


def test_report_not_found(client):
    r = client.get("/api/v1/can/jobs/bad_id/report.xml")
    assert r.status_code == 404


def test_report_running_job_409(client):
    import secrets
    import opensdv.runtime as rt
    from opensdv.testing.jobs import Job
    job = Job(id=secrets.token_hex(6), kind="v_and_v")
    job.status = "running"
    with rt.jobs._lock:
        rt.jobs._jobs[job.id] = job
    r = client.get(f"/api/v1/can/jobs/{job.id}/report.xml")
    assert r.status_code == 409


# ── 54.2 XML structure ────────────────────────────────────────────────────────

def test_report_root_is_testsuite(client):
    job = _make_job()
    _, root = _xml(client, job.id)
    assert root.tag == "testsuite"


def test_report_suite_name(client):
    job = _make_job(name="My Integration Suite")
    _, root = _xml(client, job.id)
    assert root.attrib["name"] == "My Integration Suite"


def test_report_suite_time(client):
    job = _make_job()
    _, root = _xml(client, job.id)
    assert float(root.attrib["time"]) == pytest.approx(1.23)


def test_report_suite_id(client):
    job = _make_job()
    _, root = _xml(client, job.id)
    assert root.attrib["id"] == job.id


# ── 54.3 test cases ───────────────────────────────────────────────────────────

def test_report_steps_become_testcases(client):
    steps = [
        {"name": "boot ECU", "status": "pass", "detail": "", "duration_s": 0.5},
        {"name": "check signal", "status": "pass", "detail": "", "duration_s": 0.3},
    ]
    job = _make_job(steps=steps)
    _, root = _xml(client, job.id)
    cases = root.findall("testcase")
    assert len(cases) == 2


def test_report_testcase_name(client):
    steps = [{"name": "boot ECU", "status": "pass", "detail": "", "duration_s": 0.5}]
    job = _make_job(steps=steps)
    _, root = _xml(client, job.id)
    assert root.find("testcase").attrib["name"] == "boot ECU"


def test_report_testcase_time(client):
    steps = [{"name": "s", "status": "pass", "detail": "", "duration_s": 0.75}]
    job = _make_job(steps=steps)
    _, root = _xml(client, job.id)
    assert float(root.find("testcase").attrib["time"]) == pytest.approx(0.75)


def test_report_passing_step_no_failure_element(client):
    steps = [{"name": "s", "status": "pass", "detail": "", "duration_s": 0.1}]
    job = _make_job(steps=steps)
    _, root = _xml(client, job.id)
    tc = root.find("testcase")
    assert tc.find("failure") is None


def test_report_failing_step_has_failure_element(client):
    steps = [{"name": "check RPM", "status": "fail",
              "detail": "expected 3000, got 0", "duration_s": 0.1}]
    job = _make_job(steps=steps, verdict="fail")
    _, root = _xml(client, job.id)
    tc = root.find("testcase")
    assert tc.find("failure") is not None


def test_report_failure_message_attr(client):
    steps = [{"name": "s", "status": "fail", "detail": "bad value", "duration_s": 0.1}]
    job = _make_job(steps=steps, verdict="fail")
    _, root = _xml(client, job.id)
    fail_el = root.find("testcase/failure")
    assert "bad value" in fail_el.attrib["message"]


# ── 54.4 suite-level counts ───────────────────────────────────────────────────

def test_report_tests_count(client):
    steps = [{"name": f"s{i}", "status": "pass", "detail": "", "duration_s": 0.1}
             for i in range(3)]
    job = _make_job(steps=steps)
    _, root = _xml(client, job.id)
    assert int(root.attrib["tests"]) == 3


def test_report_failures_count(client):
    steps = [
        {"name": "a", "status": "pass", "detail": "", "duration_s": 0.1},
        {"name": "b", "status": "fail", "detail": "oops", "duration_s": 0.1},
    ]
    job = _make_job(steps=steps, verdict="fail")
    _, root = _xml(client, job.id)
    assert int(root.attrib["failures"]) == 1


def test_report_xml_declaration(client):
    job = _make_job()
    r = client.get(f"/api/v1/can/jobs/{job.id}/report.xml")
    assert r.data.startswith(b"<?xml")
