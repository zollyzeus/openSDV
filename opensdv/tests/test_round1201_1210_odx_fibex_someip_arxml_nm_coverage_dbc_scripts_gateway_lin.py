"""Rounds 1201-1210: ODX DOPs list, FIBEX ECUs RX total, SOME/IP events list,
ARXML cluster baud, NM NM-ID, coverage total count, DBC signal factor,
scripts avg duration, gateway src channel count, LDF signal names list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1201: ODX DOPs list condensed summary ───────────────────────────────

def test_can_odx_dops_list_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_1201/dops/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1202: FIBEX ECUs RX total count condensed summary ──────────────────

def test_can_fibex_ecus_rx_total_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_1202/ecus/rx/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1203: SOME/IP events list condensed summary ────────────────────────

def test_can_someip_events_list_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1203/events/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1204: ARXML cluster baud condensed summary ─────────────────────────

def test_can_arxml_cluster_baud_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1204/cluster/CAN1/baud/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1205: NM session NM-ID condensed summary ───────────────────────────

def test_can_nm_nm_id_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1205/nm-id/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1206: Coverage summary total condensed summary ─────────────────────

def test_can_coverage_summary_total_returns_200(client):
    r = client.get("/api/v1/can/coverage/summary/total/summary")
    assert r.status_code == 200


def test_can_coverage_summary_total_shape(client):
    r = client.get("/api/v1/can/coverage/summary/total/summary")
    data = r.get_json()
    assert "total" in data
    assert "run_id" in data


# ── Round 1207: DBC signal factor condensed summary ──────────────────────────

def test_can_dbc_signal_factor_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1207/signal/MySig/factor/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1208: Scripts average run duration condensed summary ───────────────

def test_can_scripts_duration_avg_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/duration/avg/summary")
    assert r.status_code == 200


def test_can_scripts_duration_avg_shape(client):
    r = client.get("/api/v1/can/scripts/runs/duration/avg/summary")
    data = r.get_json()
    assert "avg_duration_s" in data
    assert "sample_count" in data
    assert isinstance(data["sample_count"], int)


# ── Round 1209: Gateway source channel count condensed summary ───────────────

def test_can_gateway_src_channel_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/src/channel/count/summary")
    assert r.status_code == 200


def test_can_gateway_src_channel_count_shape(client):
    r = client.get("/api/v1/can/gateway/src/channel/count/summary")
    data = r.get_json()
    assert "src_channel_count" in data
    assert isinstance(data["src_channel_count"], int)


# ── Round 1210: LDF signal names list condensed summary ──────────────────────

def test_can_lin_signals_names_list_unknown(client):
    r = client.get("/api/v1/can/lin/no_such_1210/signals/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
