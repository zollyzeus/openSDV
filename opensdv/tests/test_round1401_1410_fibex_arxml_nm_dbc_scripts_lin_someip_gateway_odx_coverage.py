"""Rounds 1401-1410: FIBEX ECU channels list, ARXML all signal names list, NM nodes detail list,
DBC messages no-signals count, scripts running count, LDF signals publishers list,
SOME/IP all ports list, gateway src+dst pair count, ODX comparam names list, coverage req total count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1401: FIBEX ECU channels list condensed summary ────────────────────

def test_can_fibex_ecu_channels_list_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1401/ecu/MyEcu/channels/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1402: ARXML all signal names list condensed summary ─────────────────

def test_can_arxml_signals_names_list_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1402/signals/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1403: NM session nodes detail list condensed summary ───────────────

def test_can_nm_nodes_detail_list_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1403/nodes/detail/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1404: DBC messages no-signals count condensed summary ───────────────

def test_can_dbc_messages_no_signals_count_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1404/messages/no-signals/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1405: Scripts running count condensed summary ──────────────────────

def test_can_scripts_runs_running_count_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/running/count/summary")
    assert r.status_code == 200


def test_can_scripts_runs_running_count_shape(client):
    r = client.get("/api/v1/can/scripts/runs/running/count/summary")
    data = r.get_json()
    assert "running_count" in data
    assert "total" in data
    assert isinstance(data["running_count"], int)


# ── Round 1406: LDF signals publishers list condensed summary ────────────────

def test_can_lin_signals_publishers_list_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1406/signals/publishers/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1407: SOME/IP all ports list condensed summary ─────────────────────

def test_can_someip_all_ports_list_returns_200(client):
    r = client.get("/api/v1/can/someip/all/ports/list/summary")
    assert r.status_code == 200


def test_can_someip_all_ports_list_shape(client):
    r = client.get("/api/v1/can/someip/all/ports/list/summary")
    data = r.get_json()
    assert "ports" in data
    assert "count" in data
    assert isinstance(data["ports"], list)


# ── Round 1408: Gateway rules src+dst pair count condensed summary ────────────

def test_can_gateway_rules_src_dst_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/src/dst/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_src_dst_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/src/dst/count/summary")
    data = r.get_json()
    assert "unique_pair_count" in data
    assert "total_rules" in data
    assert isinstance(data["unique_pair_count"], int)


# ── Round 1409: ODX comparam names list condensed summary ────────────────────

def test_can_odx_comparams_names_list_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1409/comparams/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1410: Coverage latest total requirements count condensed summary ─────

def test_can_coverage_latest_requirements_total_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/total/count/summary")
    assert r.status_code == 200


def test_can_coverage_latest_requirements_total_count_shape(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/total/count/summary")
    data = r.get_json()
    assert "total" in data
    assert "run_id" in data
    assert isinstance(data["total"], int)
