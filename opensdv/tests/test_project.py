"""Project save and re-load: a full configuration (vECU, CAN nodes with DBC signals, EUT, script,
fault rule, binary, DBC) survives export -> wipe -> import with the same content, and a loaded vECU
still boots."""
import json
import os
import threading
import urllib.request
from pathlib import Path

import pytest
from werkzeug.serving import make_server

from opensdv.config import find_renode
from opensdv.dbc_sample import TEXT as DBC_TEXT

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
requires_vcan = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")


def _req(base, method, path, body=None, raw=None, headers=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(base + path, data=data, method=method,
                                 headers=headers or {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read() or b"{}")


def _multipart(name, filename, content, boundary="----proj"):
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"; filename=\"{filename}\"\r\n"
            f"Content-Type: application/octet-stream\r\n\r\n").encode() + content + f"\r\n--{boundary}--\r\n".encode()
    return body, {"Content-Type": f"multipart/form-data; boundary={boundary}"}


@pytest.fixture(scope="module")
def base():
    from opensdv.web.app import create_app
    from opensdv.runtime import trace
    trace.start()
    server = make_server("127.0.0.1", 0, create_app(), threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    trace.stop()


def _canonical(doc):
    """The parts of a project that must survive a round trip (saved timestamp and name excluded)."""
    return {k: doc[k] for k in ("dbcs", "binaries", "vecus", "can_nodes", "eut", "scripts", "faults")}


EMPTY = {"format": "opensdv-project", "version": 1, "name": "empty", "dbcs": [], "binaries": [],
         "vecus": [], "can_nodes": [], "scripts": [], "faults": []}


def _reset(base):
    """Start each test from an empty platform; other tests leave state behind in the shared service."""
    _req(base, "POST", "/api/v1/project/import", EMPTY)


def _build_configuration(base):
    _reset(base)
    body, headers = _multipart("file", "engine.dbc", DBC_TEXT.encode())
    _req(base, "POST", "/api/v1/dbc", raw=body, headers=headers)
    body, headers = _multipart("file", "stm32f4_hello.elf",
                               (SAMPLES / "stm32f4_hello" / "stm32f4_hello.elf").read_bytes())
    binary = _req(base, "POST", "/api/v1/binaries", raw=body, headers=headers)
    _req(base, "POST", "/api/v1/vecu", {"name": "Engine_MCU", "platform": "MCU", "binary_id": binary["id"]})
    _req(base, "POST", "/api/v1/can/nodes", {"name": "Engine_ECU", "role": "EUT", "tx_messages": [
        {"message": "Engine_Status", "period_ms": 20, "signals": {"RPM": 2000, "Temp": 90}}]})
    _req(base, "POST", "/api/v1/can/nodes", {"name": "Brake_ECU", "role": "ECU", "tx_messages": [
        {"id": 0x456, "data": "0102", "period_ms": 50}]})
    script = b"from opensdv.testkit import bus, expect\nexpect(bus.signal('RPM') is not None, 'no RPM')\n"
    body, headers = _multipart("file", "rpm_present.py", script)
    _req(base, "POST", "/api/v1/scripts", raw=body, headers=headers)
    _req(base, "PUT", "/api/v1/faults", {"rules": [{"action": "delay", "id": 0x456, "delay_ms": 5}]})


@requires_vcan
def test_project_export_wipe_import_round_trip(base):
    _build_configuration(base)
    original = _req(base, "GET", "/api/v1/project?name=Round%20Trip")
    assert original["name"] == "Round Trip" and len(original["vecus"]) == 1 and len(original["can_nodes"]) == 2

    _req(base, "POST", "/api/v1/project/import", EMPTY)
    empty = _req(base, "GET", "/api/v1/project?name=empty")
    assert empty["vecus"] == [] and empty["can_nodes"] == [] and empty["dbcs"] == []

    _req(base, "POST", "/api/v1/project/import", original)
    restored = _req(base, "GET", "/api/v1/project?name=Round%20Trip")
    assert _canonical(restored) == _canonical(original)


@requires_vcan
def test_project_file_is_self_contained_and_checked(base):
    _build_configuration(base)
    doc = _req(base, "GET", "/api/v1/project?name=Portable")
    assert doc["binaries"][0]["data"]  # firmware is embedded, so the file works on another machine
    assert doc["dbcs"][0]["text"].startswith("VERSION") or "BO_" in doc["dbcs"][0]["text"]
    bad = dict(doc, version=99)
    req = urllib.request.Request(base + "/api/v1/project/import", data=json.dumps(bad).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with pytest.raises(urllib.error.HTTPError) as err:
        urllib.request.urlopen(req, timeout=10)
    assert err.value.code == 400


@requires_vcan
def test_named_save_on_platform_and_reload(base):
    _build_configuration(base)
    saved = _req(base, "POST", "/api/v1/project/save", {"name": "Bench 1"})
    assert saved["file"] == "Bench_1.opensdv.json"
    before = _canonical(_req(base, "GET", "/api/v1/project?name=x"))
    _req(base, "POST", "/api/v1/project/import", EMPTY)
    listed = _req(base, "GET", "/api/v1/project/saved")["projects"]
    assert any(p["file"] == "Bench_1.opensdv.json" for p in listed)
    _req(base, "POST", "/api/v1/project/saved/Bench_1.opensdv.json/load")
    assert _canonical(_req(base, "GET", "/api/v1/project?name=x")) == before


# ---------------------------------------------------------------------------
# B: ODX databases survive project export → wipe → import (no vcan0 needed)
# ---------------------------------------------------------------------------

SAMPLE_ODX = Path(__file__).resolve().parent.parent / "samples" / "odx" / "somersault.pdx"


def test_odx_databases_survive_project_round_trip():
    """An imported ODX database is embedded in the project JSON and reloaded on import."""
    import io
    from opensdv.web.app import create_app
    from opensdv.web.api_protocols import _odx
    client = create_app().test_client()

    # Start from a clean ODX store so prior test runs don't pollute the count
    _odx.clear()

    # Import the somersault PDX
    r = client.post("/api/v1/odx",
                    data={"file": (io.BytesIO(SAMPLE_ODX.read_bytes()), "somersault.pdx")},
                    content_type="multipart/form-data")
    assert r.status_code in (200, 201)
    oid_before = r.get_json()["id"]

    # Export the project (no vECUs or nodes needed — just the ODX database)
    r2 = client.get("/api/v1/project?name=odx-test")
    assert r2.status_code == 200
    doc = r2.get_json()
    assert len(doc["odx_databases"]) == 1
    assert doc["odx_databases"][0]["filename"] == "somersault.pdx"
    assert doc["odx_databases"][0]["data"]  # base64 bytes present

    # Wipe everything
    client.post("/api/v1/project/import",
                json={"format": "opensdv-project", "version": 1, "name": "empty",
                      "dbcs": [], "binaries": [], "vecus": [], "can_nodes": [],
                      "scripts": [], "faults": [], "odx_databases": []},
                content_type="application/json")

    # The ODX database should be gone
    r3 = client.get(f"/api/v1/odx/{oid_before}")
    assert r3.status_code == 404

    # Reload from the saved project
    r4 = client.post("/api/v1/project/import", json=doc, content_type="application/json")
    assert r4.status_code == 200
    summary = r4.get_json()["imported"]
    assert summary["odx_databases"] == 1

    # The ODX database with the same ID should be back
    r5 = client.get(f"/api/v1/odx/{oid_before}")
    assert r5.status_code == 200
    assert r5.get_json()["services"] == 9


def test_project_without_odx_key_imports_cleanly():
    """Older project documents that have no 'odx_databases' key import without error."""
    from opensdv.web.app import create_app
    client = create_app().test_client()
    doc = {"format": "opensdv-project", "version": 1, "name": "legacy",
           "dbcs": [], "binaries": [], "vecus": [], "can_nodes": [], "scripts": [], "faults": []}
    r = client.post("/api/v1/project/import", json=doc, content_type="application/json")
    assert r.status_code == 200


@pytest.mark.skipif(find_renode() is None, reason="Renode not installed")
@requires_vcan
def test_loaded_vecu_still_boots(base):
    _build_configuration(base)
    doc = _req(base, "GET", "/api/v1/project?name=Boot")
    _req(base, "POST", "/api/v1/project/import", doc)
    ecu = _req(base, "GET", "/api/v1/vecu")["vecus"][0]
    _req(base, "POST", f"/api/v1/vecu/{ecu['id']}/start")
    import time
    try:
        end = time.time() + 30
        text = ""
        while time.time() < end and "OPENSDV_VECU_BOOT_OK" not in text:
            text = "\n".join(l["text"] for l in _req(base, "GET", f"/api/v1/vecu/{ecu['id']}/uart")["lines"])
            time.sleep(0.5)
        assert "OPENSDV_VECU_BOOT_OK" in text
    finally:
        _req(base, "POST", f"/api/v1/vecu/{ecu['id']}/stop")
