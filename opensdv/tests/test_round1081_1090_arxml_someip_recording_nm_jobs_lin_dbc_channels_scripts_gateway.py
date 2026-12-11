"""Rounds 1081-1090: ARXML ECU list, SOME/IP port, recording created,
NM nodes count, job finished, LDF baudrate, DBC max DLC, channel FD,
script name, gateway total count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1081: ARXML ECU list condensed summary ─────────────────────────────

def test_can_arxml_ecus_list_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_1081/ecus/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1082: SOME/IP port condensed summary ───────────────────────────────

def test_can_someip_port_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1082/port/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1083: Recording created timestamp condensed summary ────────────────

def test_can_recording_created_unknown(client):
    r = client.get("/api/v1/can/recording/no_such_1083/created/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1084: NM nodes count condensed summary ─────────────────────────────

def test_can_nm_nodes_count_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1084/nodes/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1085: Job finished timestamp condensed summary ─────────────────────

def test_can_job_finished_unknown(client):
    r = client.get("/api/v1/can/jobs/no_such_1085/finished/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1086: LDF baudrate condensed summary ───────────────────────────────

def test_can_lin_baudrate_unknown(client):
    r = client.get("/api/v1/can/lin/no_such_1086/baudrate/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1087: DBC max DLC condensed summary ────────────────────────────────

def test_can_dbc_dlc_max_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_1087/messages/dlc/max/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1088: Channel CAN FD status condensed summary ──────────────────────

def test_can_channel_fd_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_1088/fd/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1089: Script name condensed summary ────────────────────────────────

def test_can_script_name_unknown(client):
    r = client.get("/api/v1/can/scripts/no_such_1089/name/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1090: Gateway total count condensed summary ────────────────────────

def test_can_gateway_total_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/total/count/summary")
    assert r.status_code == 200


def test_can_gateway_total_count_shape(client):
    r = client.get("/api/v1/can/gateway/total/count/summary")
    data = r.get_json()
    assert "total_count" in data
    assert isinstance(data["total_count"], int)
