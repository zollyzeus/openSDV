"""Rounds 1101-1110: ARXML has-mapping and receivers, SOME/IP running,
scripts last run, channel rx count, signal stale, DBC count,
gateway dst, FIBEX ECU tx count, jobs completed."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1101: ARXML has-mapping condensed summary ──────────────────────────

def test_can_arxml_has_mapping_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_1101/has-mapping/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1102: ARXML receiver list condensed summary ────────────────────────

def test_can_arxml_receiver_list_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_1102/receiver/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1103: SOME/IP running status condensed summary ─────────────────────

def test_can_someip_running_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1103/running/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1104: Scripts last run condensed summary ───────────────────────────

def test_can_scripts_last_run_returns_200(client):
    r = client.get("/api/v1/can/scripts/last/run/summary")
    assert r.status_code == 200


def test_can_scripts_last_run_shape(client):
    r = client.get("/api/v1/can/scripts/last/run/summary")
    data = r.get_json()
    assert "run" in data


# ── Round 1105: Channel rx count condensed summary ───────────────────────────

def test_can_channel_rx_count_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_1105/rx/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1106: Signal stale status condensed summary ────────────────────────

def test_can_signal_stale_unknown(client):
    r = client.get("/api/v1/can/signals/no_such_1106/stale/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1107: DBC count condensed summary ──────────────────────────────────

def test_can_dbc_count_returns_200(client):
    r = client.get("/api/v1/can/dbc/count/summary")
    assert r.status_code == 200


def test_can_dbc_count_shape(client):
    r = client.get("/api/v1/can/dbc/count/summary")
    data = r.get_json()
    assert "count" in data
    assert isinstance(data["count"], int)


# ── Round 1108: Gateway rule dst condensed summary ───────────────────────────

def test_can_gateway_dst_unknown(client):
    r = client.get("/api/v1/can/gateway/no_such_1108/dst/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1109: FIBEX ECU TX frame count condensed summary ───────────────────

def test_can_fibex_ecu_tx_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1109/ecu/ECU1/tx/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1110: Jobs completed count condensed summary ───────────────────────

def test_can_jobs_completed_count_returns_200(client):
    r = client.get("/api/v1/can/jobs/completed/count/summary")
    assert r.status_code == 200


def test_can_jobs_completed_count_shape(client):
    r = client.get("/api/v1/can/jobs/completed/count/summary")
    data = r.get_json()
    assert "completed_count" in data
    assert "total" in data
    assert isinstance(data["completed_count"], int)
