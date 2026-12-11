"""Tests for SOVD (C1): SovdServer unit tests and REST endpoints."""
import json
import os
import socket
import threading
import time
import urllib.request

import pytest

os.environ.setdefault("OPENSDV_TEST_SETUP", "1")

from opensdv.web.app import create_app


@pytest.fixture(scope="module")
def client():
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


# ---- REST endpoint tests (no live UDS) -------------------------------------

def test_sovd_status_initially_not_running(client):
    r = client.get("/api/v1/sovd/status")
    assert r.status_code == 200
    assert r.get_json()["running"] is False


def test_sovd_start_requires_uds_server(client):
    """POST /sovd/start returns 409 when no UDS server is active."""
    from opensdv.web import api_protocols as _m
    _m._uds.clear()
    r = client.post("/api/v1/sovd/start", json={})
    assert r.status_code == 409


def test_sovd_stop_when_not_running_returns_stopped_false(client):
    r = client.post("/api/v1/sovd/stop")
    assert r.status_code == 200
    assert r.get_json()["stopped"] is False


# ---- SovdServer unit tests (mocked UDS client) -----------------------------

class _FakeUdsClient:
    """Mimics the UdsClient interface for SOVD unit tests."""

    DIDS = {0xF190: b"OPENSDVVIN0000001", 0xF18C: b"SN-0001"}
    DTCS = [(0x123401, 0x09), (0x234502, 0x08)]

    def expect_positive(self, payload):
        sid = payload[0]
        if sid == 0x22:  # ReadDataByIdentifier
            did = (payload[1] << 8) | payload[2]
            data = self.DIDS.get(did)
            if data is None:
                raise AssertionError(f"unknown DID 0x{did:04X}")
            return bytes([0x62, payload[1], payload[2]]) + data
        if sid == 0x2E:  # WriteDataByIdentifier
            did = (payload[1] << 8) | payload[2]
            self.DIDS[did] = payload[3:]
            return bytes([0x6E, payload[1], payload[2]])
        if sid == 0x19:  # ReadDTC
            out = bytes([0x59, 0x02, 0x00])
            for code, status in self.DTCS:
                out += code.to_bytes(3, "big") + bytes([status])
            return out
        if sid == 0x14:  # ClearDTC
            self.DTCS.clear()
            return bytes([0x54])
        raise AssertionError(f"unsupported SID 0x{sid:02X}")

    def close(self):
        pass


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _http(method, url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read())


@pytest.fixture(scope="module")
def sovd_server():
    from opensdv.protocols.sovd import SovdServer
    client = _FakeUdsClient()
    port = _free_port()
    srv = SovdServer(lambda: client, host="127.0.0.1", port=port, known_dids=[0xF190, 0xF18C])
    srv.start()
    time.sleep(0.1)
    yield f"http://127.0.0.1:{port}", client
    srv.stop()


def test_sovd_capabilities(sovd_server):
    base, _ = sovd_server
    r = _http("GET", f"{base}/sovd/v1/capabilities")
    names = {s["name"] for s in r["subcategories"]}
    assert "data-oriented-services" in names
    assert "faults" in names


def test_sovd_list_data_items(sovd_server):
    base, _ = sovd_server
    r = _http("GET", f"{base}/sovd/v1/data-oriented-services")
    ids = {item["id"] for item in r["items"]}
    assert "0xF190" in ids
    assert "0xF18C" in ids


def test_sovd_read_vin(sovd_server):
    base, _ = sovd_server
    r = _http("GET", f"{base}/sovd/v1/data-oriented-services/0xF190")
    assert r["id"] == "0xF190"
    assert bytes.fromhex(r["value"]) == b"OPENSDVVIN0000001"


def test_sovd_write_did(sovd_server):
    base, uds_client = sovd_server
    _http("POST", f"{base}/sovd/v1/data-oriented-services/0xF18C", {"value": "4142"})
    r = _http("GET", f"{base}/sovd/v1/data-oriented-services/0xF18C")
    assert bytes.fromhex(r["value"]) == b"AB"


def test_sovd_read_faults(sovd_server):
    base, _ = sovd_server
    r = _http("GET", f"{base}/sovd/v1/faults")
    codes = {f["code"] for f in r["faults"]}
    assert "0x123401" in codes


def test_sovd_clear_faults(sovd_server):
    base, uds_client = sovd_server
    _http("DELETE", f"{base}/sovd/v1/faults")
    r = _http("GET", f"{base}/sovd/v1/faults")
    assert r["faults"] == []


def test_sovd_unknown_path_returns_404(sovd_server):
    base, _ = sovd_server
    req = urllib.request.Request(f"{base}/sovd/v1/no-such-resource", method="GET")
    try:
        urllib.request.urlopen(req, timeout=5)
        assert False, "expected 404"
    except urllib.error.HTTPError as e:
        assert e.code == 404
