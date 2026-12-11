"""Rounds 1571-1580: FIBEX ECUs all count, ARXML signals all total count, NM network timeout,
DBC signals all count, scripts runs total count, LDF frames all count,
SOME/IP event groups all count, gateway rules with-map total count, ODX DTCs all names list, coverage history runs count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1571: FIBEX ECUs all count condensed summary ───────────────────────

def test_can_fibex_ecus_all_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1571/ecus/all/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1572: ARXML signals all total count condensed summary ───────────────

def test_can_arxml_signals_all_total_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1572/signals/all/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1573: NM session network timeout condensed summary ──────────────────

def test_can_nm_network_timeout_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1573/network-timeout/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1574: DBC signals all count condensed summary ──────────────────────

def test_can_dbc_signals_all_count_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1574/signals/all/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1575: Scripts runs total count condensed summary ───────────────────

def test_can_scripts_runs_total_count_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/total/count/summary")
    assert r.status_code == 200


def test_can_scripts_runs_total_count_shape(client):
    r = client.get("/api/v1/can/scripts/runs/total/count/summary")
    data = r.get_json()
    assert "total_runs" in data
    assert isinstance(data["total_runs"], int)


# ── Round 1576: LDF frames all count condensed summary ───────────────────────

def test_can_lin_frames_all_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1576/frames/all/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1577: SOME/IP event groups all count condensed summary ──────────────

def test_can_someip_event_groups_all_count_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1577/event-groups/all/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1578: Gateway rules with-map total count condensed summary ──────────

def test_can_gateway_rules_with_map_total_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/with-map/total/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_with_map_total_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/with-map/total/count/summary")
    data = r.get_json()
    assert "with_map_count" in data
    assert "total" in data
    assert isinstance(data["with_map_count"], int)


# ── Round 1579: ODX DTCs all names list condensed summary ────────────────────

def test_can_odx_dtcs_all_names_list_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1579/dtcs/all/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1580: Coverage history runs count condensed summary ─────────────────

def test_can_coverage_history_runs_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/runs/count/summary")
    assert r.status_code == 200


def test_can_coverage_history_runs_count_shape(client):
    r = client.get("/api/v1/can/coverage/history/runs/count/summary")
    data = r.get_json()
    assert "run_count" in data
    assert isinstance(data["run_count"], int)
