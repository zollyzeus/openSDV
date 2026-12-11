"""Rounds 361-370: LIN/UDS/OBD/CANFD/ISO-TP/WebSocket/SOME-IP summaries."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def uds_sid(client):
    """Create a UDS server and return its id."""
    r = client.post("/api/v1/uds/servers",
                    json={"req_id": "0x7E0", "resp_id": "0x7E8"})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


@pytest.fixture
def node_id(client):
    """Create a CAN node and return its id."""
    r = client.post("/api/v1/can/nodes",
                    json={"name": "ECU_361", "role": "ECU", "tx_messages": []})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


# ── Round 361: LIN overview summary ──────────────────────────────────────────

def test_lin_summary_returns_200(client):
    r = client.get("/api/v1/lin/summary")
    assert r.status_code == 200


def test_lin_summary_shape(client):
    r = client.get("/api/v1/lin/summary")
    data = r.get_json()
    assert "ldf_count" in data
    assert "active_slave" in data
    assert "active_master" in data


def test_lin_summary_types(client):
    r = client.get("/api/v1/lin/summary")
    data = r.get_json()
    assert isinstance(data["ldf_count"], int)
    assert isinstance(data["active_slave"], bool)


# ── Round 362: LDF file summary ───────────────────────────────────────────────

def test_ldf_summary_unknown(client):
    r = client.get("/api/v1/lin/ldf/no_such/summary")
    assert r.status_code == 404


def test_ldf_summary_shape_requires_upload(client):
    """Without a real LDF upload we just verify the 404 path and structure contract."""
    r = client.get("/api/v1/lin/ldf/no_such_ldf_id/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 363: LIN slaves status ─────────────────────────────────────────────

def test_lin_slaves_returns_200(client):
    r = client.get("/api/v1/lin/slaves")
    assert r.status_code == 200


def test_lin_slaves_shape(client):
    r = client.get("/api/v1/lin/slaves")
    data = r.get_json()
    assert "active" in data
    assert "frame_count" in data


def test_lin_slaves_initially_inactive(client):
    r = client.get("/api/v1/lin/slaves")
    assert r.get_json()["active"] is False


# ── Round 364: LIN schedules status ──────────────────────────────────────────

def test_lin_schedules_returns_200(client):
    r = client.get("/api/v1/lin/schedules")
    assert r.status_code == 200


def test_lin_schedules_shape(client):
    r = client.get("/api/v1/lin/schedules")
    data = r.get_json()
    assert "active" in data
    assert "slot_count" in data


def test_lin_schedules_initially_inactive(client):
    r = client.get("/api/v1/lin/schedules")
    assert r.get_json()["active"] is False


# ── Round 365: UDS server summary ────────────────────────────────────────────

def test_uds_server_summary_unknown(client):
    r = client.get("/api/v1/uds/servers/no_such/summary")
    assert r.status_code == 404


def test_uds_server_summary_returns_200(client, uds_sid):
    r = client.get(f"/api/v1/uds/servers/{uds_sid}/summary")
    assert r.status_code == 200


def test_uds_server_summary_shape(client, uds_sid):
    r = client.get(f"/api/v1/uds/servers/{uds_sid}/summary")
    data = r.get_json()
    assert "id" in data
    assert "req_id" in data
    assert "requests" in data
    assert "unlocked" in data


# ── Round 366: OBD servers summary ───────────────────────────────────────────

def test_obd_servers_summary_returns_200(client):
    r = client.get("/api/v1/obd/servers/summary")
    assert r.status_code == 200


def test_obd_servers_summary_shape(client):
    r = client.get("/api/v1/obd/servers/summary")
    data = r.get_json()
    assert "server_count" in data
    assert "total_requests" in data
    assert "total_dtcs" in data


def test_obd_servers_summary_zero_initially(client):
    r = client.get("/api/v1/obd/servers/summary")
    assert r.get_json()["server_count"] == 0


# ── Round 367: CANFD summary ──────────────────────────────────────────────────

def test_canfd_summary_returns_200(client):
    r = client.get("/api/v1/can/canfd/summary")
    assert r.status_code == 200


def test_canfd_summary_shape(client):
    r = client.get("/api/v1/can/canfd/summary")
    data = r.get_json()
    assert "fd_node_count" in data
    assert "fd_channel_count" in data


def test_canfd_summary_types(client):
    r = client.get("/api/v1/can/canfd/summary")
    data = r.get_json()
    assert isinstance(data["fd_node_count"], int)
    assert isinstance(data["fd_channel_count"], int)


# ── Round 368: DoIP connection summary ────────────────────────────────────────

def test_doip_summary_returns_200(client):
    r = client.get("/api/v1/doip/summary")
    assert r.status_code == 200


def test_doip_summary_shape(client):
    r = client.get("/api/v1/doip/summary")
    data = r.get_json()
    assert "connection_count" in data


def test_doip_summary_zero_initially(client):
    r = client.get("/api/v1/doip/summary")
    assert r.get_json()["connection_count"] == 0


# ── Round 369: WebSocket summary ─────────────────────────────────────────────

def test_ws_summary_returns_200(client):
    r = client.get("/api/v1/ws/summary")
    assert r.status_code == 200


def test_ws_summary_shape(client):
    r = client.get("/api/v1/ws/summary")
    data = r.get_json()
    assert "backlog_depth" in data
    assert "by_event" in data


def test_ws_summary_types(client):
    r = client.get("/api/v1/ws/summary")
    data = r.get_json()
    assert isinstance(data["backlog_depth"], int)
    assert isinstance(data["by_event"], dict)


# ── Round 370: SOME/IP services summary ───────────────────────────────────────

def test_someip_summary_returns_200(client):
    r = client.get("/api/v1/someip/summary")
    assert r.status_code == 200


def test_someip_summary_shape(client):
    r = client.get("/api/v1/someip/summary")
    data = r.get_json()
    assert "service_count" in data


def test_someip_summary_zero_initially(client):
    r = client.get("/api/v1/someip/summary")
    assert r.get_json()["service_count"] == 0
