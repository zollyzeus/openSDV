"""Rounds 231-240: ISO-TP session extensions and UDS server extensions."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def isotp_id(client):
    """A pre-populated ISO-TP session injected directly into the registry."""
    from opensdv.web.api_protocols import _isotp_sessions
    from unittest.mock import MagicMock
    ep = MagicMock()
    ep.timeout = 2.0
    ep.sock = MagicMock()
    sid = "isotp_test"
    _isotp_sessions[sid] = {"id": sid, "channel": "vcan0", "tx_id": "0x700",
                             "rx_id": "0x708", "ep": ep}
    yield sid
    _isotp_sessions.pop(sid, None)


@pytest.fixture
def uds_id(client):
    """A pre-populated UDS server injected directly into the registry."""
    from opensdv.web.api_protocols import _uds
    from unittest.mock import MagicMock
    srv = MagicMock()
    srv.req_id = 0x7E0
    srv.resp_id = 0x7E8
    srv.unlocked = False
    srv.session = 0x01
    srv.requests = 5
    srv.dtcs = {0x01E300: 0x09, 0x02A400: 0x01}
    sid = "uds_test"
    _uds[sid] = {"id": sid, "req_id": 0x7E0, "resp_id": 0x7E8, "server": srv, "vecu_id": None}
    yield sid
    _uds.pop(sid, None)


# ── Round 231: ISO-TP summary ─────────────────────────────────────────────────

def test_isotp_summary_returns_200(client):
    r = client.get("/api/v1/can/isotp/sessions/summary")
    assert r.status_code == 200


def test_isotp_summary_shape(client):
    r = client.get("/api/v1/can/isotp/sessions/summary")
    data = r.get_json()
    assert "count" in data
    assert "by_channel" in data
    assert "sessions" in data


def test_isotp_summary_count(client, isotp_id):
    r = client.get("/api/v1/can/isotp/sessions/summary")
    assert r.get_json()["count"] >= 1


# ── Round 232: ISO-TP get single session ──────────────────────────────────────

def test_isotp_get_unknown(client):
    r = client.get("/api/v1/can/isotp/sessions/no_such")
    assert r.status_code == 404


def test_isotp_get_returns_200(client, isotp_id):
    r = client.get(f"/api/v1/can/isotp/sessions/{isotp_id}")
    assert r.status_code == 200


def test_isotp_get_shape(client, isotp_id):
    r = client.get(f"/api/v1/can/isotp/sessions/{isotp_id}")
    data = r.get_json()
    assert "id" in data
    assert "channel" in data
    assert "tx_id" in data
    assert "rx_id" in data
    assert "timeout" in data


# ── Round 233: ISO-TP update timeout ─────────────────────────────────────────

def test_isotp_patch_unknown(client):
    r = client.patch("/api/v1/can/isotp/sessions/no_such", json={"timeout": 3.0})
    assert r.status_code == 404


def test_isotp_patch_missing_timeout(client, isotp_id):
    r = client.patch(f"/api/v1/can/isotp/sessions/{isotp_id}", json={})
    assert r.status_code == 400


def test_isotp_patch_invalid_timeout(client, isotp_id):
    r = client.patch(f"/api/v1/can/isotp/sessions/{isotp_id}", json={"timeout": "fast"})
    assert r.status_code == 400


def test_isotp_patch_zero_timeout(client, isotp_id):
    r = client.patch(f"/api/v1/can/isotp/sessions/{isotp_id}", json={"timeout": 0})
    assert r.status_code == 400


def test_isotp_patch_returns_200(client, isotp_id):
    r = client.patch(f"/api/v1/can/isotp/sessions/{isotp_id}", json={"timeout": 5.0})
    assert r.status_code == 200


def test_isotp_patch_updates_timeout(client, isotp_id):
    client.patch(f"/api/v1/can/isotp/sessions/{isotp_id}", json={"timeout": 7.5})
    r = client.get(f"/api/v1/can/isotp/sessions/{isotp_id}")
    assert r.get_json()["timeout"] == 7.5


# ── Round 234: ISO-TP session config ─────────────────────────────────────────

def test_isotp_config_unknown(client):
    r = client.get("/api/v1/can/isotp/sessions/no_such/config")
    assert r.status_code == 404


def test_isotp_config_returns_200(client, isotp_id):
    r = client.get(f"/api/v1/can/isotp/sessions/{isotp_id}/config")
    assert r.status_code == 200


def test_isotp_config_shape(client, isotp_id):
    r = client.get(f"/api/v1/can/isotp/sessions/{isotp_id}/config")
    data = r.get_json()
    assert "id" in data
    assert "channel" in data
    assert "tx_id" in data
    assert "rx_id" in data
    assert "timeout" in data
    assert "socket_open" in data


# ── Round 235: ISO-TP session reconnect ───────────────────────────────────────

def test_isotp_reconnect_unknown(client):
    r = client.post("/api/v1/can/isotp/sessions/no_such/reconnect")
    assert r.status_code == 404


def test_isotp_reconnect_fails_without_vcan(client, isotp_id):
    # reconnect tries to open a real CAN socket; no vcan0 in CI → 502
    r = client.post(f"/api/v1/can/isotp/sessions/{isotp_id}/reconnect")
    assert r.status_code in (200, 502)


# ── Round 236: UDS servers summary ───────────────────────────────────────────

def test_uds_summary_returns_200(client):
    r = client.get("/api/v1/uds/servers/summary")
    assert r.status_code == 200


def test_uds_summary_shape(client):
    r = client.get("/api/v1/uds/servers/summary")
    data = r.get_json()
    assert "count" in data
    assert "unlocked" in data
    assert "total_requests" in data
    assert "servers" in data


def test_uds_summary_count(client, uds_id):
    r = client.get("/api/v1/uds/servers/summary")
    assert r.get_json()["count"] >= 1


def test_uds_summary_total_requests(client, uds_id):
    r = client.get("/api/v1/uds/servers/summary")
    assert r.get_json()["total_requests"] >= 5


# ── Round 237: UDS get single server ─────────────────────────────────────────

def test_uds_get_unknown(client):
    r = client.get("/api/v1/uds/servers/no_such")
    assert r.status_code == 404


def test_uds_get_returns_200(client, uds_id):
    r = client.get(f"/api/v1/uds/servers/{uds_id}")
    assert r.status_code == 200


def test_uds_get_shape(client, uds_id):
    r = client.get(f"/api/v1/uds/servers/{uds_id}")
    data = r.get_json()
    assert "id" in data
    assert "req_id" in data
    assert "resp_id" in data
    assert "session" in data
    assert "requests" in data


# ── Round 238: UDS update session type ───────────────────────────────────────

def test_uds_patch_unknown(client):
    r = client.patch("/api/v1/uds/servers/no_such", json={"session": 1})
    assert r.status_code == 404


def test_uds_patch_missing_session(client, uds_id):
    r = client.patch(f"/api/v1/uds/servers/{uds_id}", json={})
    assert r.status_code == 400


def test_uds_patch_invalid_session(client, uds_id):
    r = client.patch(f"/api/v1/uds/servers/{uds_id}", json={"session": 0xFF})
    assert r.status_code == 400


def test_uds_patch_returns_200(client, uds_id):
    r = client.patch(f"/api/v1/uds/servers/{uds_id}", json={"session": 2})
    assert r.status_code == 200


def test_uds_patch_updates_session(client, uds_id):
    client.patch(f"/api/v1/uds/servers/{uds_id}", json={"session": 3})
    r = client.get(f"/api/v1/uds/servers/{uds_id}")
    assert r.get_json()["session"] == "0x03"


# ── Round 239: UDS list DTCs ──────────────────────────────────────────────────

def test_uds_list_dtcs_unknown(client):
    r = client.get("/api/v1/uds/servers/no_such/dtcs")
    assert r.status_code == 404


def test_uds_list_dtcs_returns_200(client, uds_id):
    r = client.get(f"/api/v1/uds/servers/{uds_id}/dtcs")
    assert r.status_code == 200


def test_uds_list_dtcs_shape(client, uds_id):
    r = client.get(f"/api/v1/uds/servers/{uds_id}/dtcs")
    data = r.get_json()
    assert "count" in data
    assert "dtcs" in data


def test_uds_list_dtcs_count(client, uds_id):
    r = client.get(f"/api/v1/uds/servers/{uds_id}/dtcs")
    assert r.get_json()["count"] == 2


# ── Round 240: UDS clear DTCs ─────────────────────────────────────────────────

def test_uds_clear_dtcs_unknown(client):
    r = client.delete("/api/v1/uds/servers/no_such/dtcs")
    assert r.status_code == 404


def test_uds_clear_dtcs_returns_200(client, uds_id):
    r = client.delete(f"/api/v1/uds/servers/{uds_id}/dtcs")
    assert r.status_code == 200


def test_uds_clear_dtcs_shape(client, uds_id):
    r = client.delete(f"/api/v1/uds/servers/{uds_id}/dtcs")
    assert "cleared" in r.get_json()


def test_uds_clear_dtcs_count(client, uds_id):
    r = client.delete(f"/api/v1/uds/servers/{uds_id}/dtcs")
    assert r.get_json()["cleared"] == 2


def test_uds_clear_dtcs_empties_list(client, uds_id):
    client.delete(f"/api/v1/uds/servers/{uds_id}/dtcs")
    r = client.get(f"/api/v1/uds/servers/{uds_id}/dtcs")
    assert r.get_json()["count"] == 0
