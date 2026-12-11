"""Rounds 1711-1720: FIBEX channels all names list, ARXML ECUs all names list, NM session bus load,
DBC signals total count, scripts run count, LDF frames total count,
SOME/IP event groups total count, gateway rules source channels all list, ODX ECU variants count, coverage latest requirements covered count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1711: FIBEX channels all names list condensed summary ───────────────

def test_can_fibex_channels_all_names_list_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1711/channels/all/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1712: ARXML ECUs all names list condensed summary ───────────────────

def test_can_arxml_ecus_all_names_list_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1712/ecus/all/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1713: NM session bus load condensed summary ─────────────────────────

def test_can_nm_session_bus_load_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1713/bus-load/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1714: DBC signals total count condensed summary ─────────────────────

def test_can_dbc_signals_total_count_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1714/signals/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1715: Scripts run count condensed summary ──────────────────────────

def test_can_scripts_script_run_count_returns_200(client):
    r = client.get("/api/v1/can/scripts/any_id_1715/run-count/summary")
    assert r.status_code == 200


def test_can_scripts_script_run_count_shape(client):
    r = client.get("/api/v1/can/scripts/any_id_1715/run-count/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "run_count" in data
    assert isinstance(data["run_count"], int)


# ── Round 1716: LDF frames total count condensed summary ─────────────────────

def test_can_lin_frames_total_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1716/frames/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1717: SOME/IP event groups total count condensed summary ────────────

def test_can_someip_event_groups_total_count_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1717/event-groups/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1718: Gateway rules source channels all list condensed summary ───────

def test_can_gateway_rules_source_channels_all_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/source-channels/all/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_source_channels_all_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/source-channels/all/list/summary")
    data = r.get_json()
    assert "source_channels" in data
    assert "count" in data
    assert isinstance(data["source_channels"], list)


# ── Round 1719: ODX ECU variants count condensed summary ─────────────────────

def test_can_odx_ecu_variants_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1719/ecu-variants/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1720: Coverage latest requirements covered count condensed summary ───

def test_can_coverage_latest_requirements_covered_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/covered/count/summary")
    assert r.status_code == 200


def test_can_coverage_latest_requirements_covered_count_shape(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/covered/count/summary")
    data = r.get_json()
    assert "covered_count" in data
    assert "total" in data
