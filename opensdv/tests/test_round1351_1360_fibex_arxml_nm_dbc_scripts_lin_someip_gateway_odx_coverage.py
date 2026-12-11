"""Rounds 1351-1360: FIBEX ECU total channels count, ARXML clusters baud list, NM timeout seconds,
DBC all signal names list, scripts error count, LDF total signals count, SOME/IP is-running,
gateway src-dst pairs, ODX service count, coverage history run IDs list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1351: FIBEX ECU total channels count condensed summary ──────────────

def test_can_fibex_ecus_channels_total_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1351/ecus/channels/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1352: ARXML clusters baud rate list condensed summary ───────────────

def test_can_arxml_clusters_baud_list_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1352/clusters/baud/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1353: NM session timeout seconds condensed summary ─────────────────

def test_can_nm_timeout_seconds_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1353/timeout/seconds/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1354: DBC all signal names list condensed summary ──────────────────

def test_can_dbc_signals_names_list_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1354/signals/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1355: Scripts error run count condensed summary ────────────────────

def test_can_scripts_runs_error_count_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/error/count/summary")
    assert r.status_code == 200


def test_can_scripts_runs_error_count_shape(client):
    r = client.get("/api/v1/can/scripts/runs/error/count/summary")
    data = r.get_json()
    assert "error_count" in data
    assert "total" in data
    assert isinstance(data["error_count"], int)


# ── Round 1356: LDF total signals count condensed summary ────────────────────

def test_can_lin_total_signals_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1356/total/signals/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1357: SOME/IP is-running flag condensed summary ────────────────────

def test_can_someip_is_running_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1357/is-running/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1358: Gateway src-dst pairs condensed summary ──────────────────────

def test_can_gateway_rules_src_dst_pairs_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/src/dst/pairs/summary")
    assert r.status_code == 200


def test_can_gateway_rules_src_dst_pairs_shape(client):
    r = client.get("/api/v1/can/gateway/rules/src/dst/pairs/summary")
    data = r.get_json()
    assert "pairs" in data
    assert "count" in data
    assert isinstance(data["pairs"], list)


# ── Round 1359: ODX service count condensed summary ──────────────────────────

def test_can_odx_service_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1359/service/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1360: Coverage history run IDs list condensed summary ───────────────

def test_can_coverage_history_run_ids_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/run-ids/list/summary")
    assert r.status_code == 200


def test_can_coverage_history_run_ids_shape(client):
    r = client.get("/api/v1/can/coverage/history/run-ids/list/summary")
    data = r.get_json()
    assert "run_ids" in data
    assert "count" in data
    assert isinstance(data["run_ids"], list)
