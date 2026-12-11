"""Rounds 1261-1270: FIBEX frame length, ARXML cluster names, NM cycle ms,
coverage fail list, DBC total signals, scripts max duration,
LDF signal init, SOME/IP method names, gateway rule IDs list, ODX DTC code."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1261: FIBEX frame length condensed summary ─────────────────────────

def test_can_fibex_frame_length_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1261/frame/MyFrame/length/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1262: ARXML cluster names list condensed summary ───────────────────

def test_can_arxml_clusters_names_list_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_1262/clusters/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1263: NM session cycle ms condensed summary ────────────────────────

def test_can_nm_cycle_ms_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1263/cycle/ms/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1264: Coverage failing requirements list condensed summary ──────────

def test_can_coverage_fail_list_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/fail/list/summary")
    assert r.status_code == 200


def test_can_coverage_fail_list_shape(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/fail/list/summary")
    data = r.get_json()
    assert "fail_ids" in data
    assert "count" in data
    assert "run_id" in data
    assert isinstance(data["fail_ids"], list)


# ── Round 1265: DBC total signals count condensed summary ────────────────────

def test_can_dbc_total_signals_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_1265/messages/signal/count/all/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1266: Scripts max run duration condensed summary ───────────────────

def test_can_scripts_max_duration_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/duration/max/summary")
    assert r.status_code == 200


def test_can_scripts_max_duration_shape(client):
    r = client.get("/api/v1/can/scripts/runs/duration/max/summary")
    data = r.get_json()
    assert "max_duration_s" in data
    assert "sample_count" in data


# ── Round 1267: LDF signal init value condensed summary ──────────────────────

def test_can_lin_signal_init_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1267/signal/MySig/init/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1268: SOME/IP method names list condensed summary ──────────────────

def test_can_someip_methods_names_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1268/methods/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1269: Gateway rule IDs list condensed summary ──────────────────────

def test_can_gateway_rule_ids_list_unknown(client):
    r = client.get("/api/v1/can/gateway/no_such_1269/ids/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1270: ODX DTC code condensed summary ───────────────────────────────

def test_can_odx_dtc_code_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1270/dtc/P0001/code/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
