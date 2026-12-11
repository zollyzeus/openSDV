"""Phase 6 acceptance: one API call runs a V&V pipeline (nodes on the bus, fault injection, test
scripts, optional vECU boot) and produces a report bundle. Fault injection must make a dependent
test fail, which proves the verdict reflects the bus."""
import io
import json
import os
import threading
import urllib.request
import zipfile
from pathlib import Path

import pytest
from werkzeug.serving import make_server

from opensdv.config import find_renode
from opensdv.dbc_sample import TEXT as DBC_TEXT

requires_vcan = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")
SAMPLES = Path(__file__).resolve().parent.parent / "samples"


@pytest.fixture(scope="module")
def live_server():
    from opensdv.web.app import create_app
    from opensdv.runtime import dbcs, trace
    trace.start()
    dbcs.add("engine.dbc", DBC_TEXT)
    server = make_server("127.0.0.1", 0, create_app(), threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    trace.stop()


def _post(base, path, body):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def _get(base, path):
    req = urllib.request.Request(base + path)
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def _await_job(base, job_id, timeout=120):
    """Polls GET /api/v1/jobs/<id> until the job is finished, and returns the job."""
    import time
    deadline = time.time() + timeout
    while True:
        job = _get(base, f"/api/v1/jobs/{job_id}")
        if job["status"] in ("done", "failed", "cancelled"):
            return job
        if time.time() > deadline:
            raise TimeoutError(f"job {job_id} still {job['status']} after {timeout} s")
        time.sleep(0.2)


def _run_pipeline(base, body):
    """Submits a pipeline run as a job and waits for its report. Fails the test if the job did not finish as done."""
    job = _post(base, "/api/v1/pipeline/run", body)
    job = _await_job(base, job["id"])
    assert job["status"] == "done", job["error"]
    return job["result"]


def _upload_script(base, tmp_path, name, text):
    boundary = "----pipeline"
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\n"
            f"Content-Type: text/x-python\r\n\r\n").encode() + text.encode() + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(base + "/api/v1/scripts", data=body, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())["id"]


RPM_CHECK = ("from opensdv.testkit import bus, expect\n"
             "v = bus.wait_signal('RPM', lambda v: v > 1000, timeout=4)\n"
             "expect(v is not None, 'RPM never exceeded 1000 rpm')\n")
NODE = [{"name": "Engine_ECU", "role": "EUT",
         "tx_messages": [{"message": "Engine_Status", "period_ms": 20, "signals": {"RPM": 2000, "Temp": 90}}]}]


@requires_vcan
def test_pipeline_passes_and_bundles_artifacts(live_server, tmp_path):
    base = live_server
    sid = _upload_script(base, tmp_path, "rpm.py", RPM_CHECK)
    accepted = _post(base, "/api/v1/pipeline/run", {"name": "smoke", "can_nodes": NODE, "script_ids": [sid]})
    assert accepted["status"] in ("queued", "running") and accepted["poll"] == f"/api/v1/jobs/{accepted['id']}"
    report = _run_pipeline(base, {"name": "smoke", "can_nodes": NODE, "script_ids": [sid]})
    assert report["verdict"] == "pass", report["steps"]
    assert report["tests"][0]["status"] == "pass"
    with urllib.request.urlopen(urllib.request.Request(base + report["artifacts"]["bundle.zip"]), timeout=10) as r:
        names = set(zipfile.ZipFile(io.BytesIO(r.read())).namelist())
    assert {"report.json", "report.html", "report.pdf", "trace.asc", "logs.json"} <= names
    with urllib.request.urlopen(urllib.request.Request(base + report["artifacts"]["report.pdf"]), timeout=10) as r:
        assert r.read(5) == b"%PDF-"


@requires_vcan
def test_fault_injection_makes_dependent_test_fail(live_server, tmp_path):
    base = live_server
    sid = _upload_script(base, tmp_path, "rpm_fault.py", RPM_CHECK)
    faults = [{"action": "drop", "id": 0x123, "probability": 1.0}]
    report = _run_pipeline(base, {"name": "drop-engine-frames", "can_nodes": NODE, "script_ids": [sid], "faults": faults})
    assert report["verdict"] == "fail"
    assert report["tests"][0]["status"] == "fail"
    assert report["injector_stats"]["dropped"] > 0


@pytest.mark.skipif(find_renode() is None, reason="Renode not installed")
@requires_vcan
def test_pipeline_boots_mcu_and_checks_uart_marker(live_server):
    from opensdv.web.api_platform import manager
    binary = manager.store.add("stm32f4_hello.elf",
                               (SAMPLES / "stm32f4_hello" / "stm32f4_hello.elf").read_bytes())
    report = _run_pipeline(live_server, {
        "name": "mcu-boot",
        "vecu": {"name": "Engine_MCU", "platform": "MCU", "binary_id": binary["id"],
                 "expect_uart": "OPENSDV_VECU_BOOT_OK", "boot_timeout": 60}})
    boot = next(s for s in report["steps"] if s["name"] == "boot vECU")
    assert boot["status"] == "pass", boot["detail"]
    assert report["verdict"] == "pass"


@requires_vcan
def test_pipeline_job_can_be_cancelled(live_server, tmp_path):
    """Cancel is cooperative: the running test script finishes, then the job stops before the next step."""
    import time
    base = live_server
    slow = _upload_script(base, tmp_path, "slow.py", "import time\ntime.sleep(3)\n")
    after = _upload_script(base, tmp_path, "after.py", "print('should not run')\n")
    job = _post(base, "/api/v1/pipeline/run", {"name": "cancel-me", "can_nodes": NODE, "script_ids": [slow, after]})
    deadline = time.time() + 30
    while time.time() < deadline:  # wait until the first test script is running
        if "test script" in _get(base, f"/api/v1/jobs/{job['id']}")["stage"]:
            break
        time.sleep(0.1)
    req = urllib.request.Request(f"{base}/api/v1/jobs/{job['id']}/cancel", data=b"", method="POST")
    with urllib.request.urlopen(req, timeout=10) as r:
        assert r.status == 202
    final = _await_job(base, job["id"])
    assert final["status"] == "cancelled"
    assert final["result"] is None
