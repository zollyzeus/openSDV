"""Rounds 1561-1570: FIBEX channels names list, ARXML frames all detail names list, NM bus sleep indication,
DBC messages all IDs list, scripts enabled count, LDF slaves all names list,
SOME/IP events all count, gateway rules with-filter count, ODX services all names list, coverage passed req total count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1561: FIBEX channels names list condensed summary ──────────────────

def test_can_fibex_channels_names_list_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1561/channels/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1562: ARXML frames all detail names list condensed summary ──────────

def test_can_arxml_frames_all_detail_names_list_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1562/frames/all/detail/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1563: NM session bus sleep indication condensed summary ─────────────

def test_can_nm_bus_sleep_indication_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1563/bus-sleep-indication/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1564: DBC messages all IDs list condensed summary ──────────────────

def test_can_dbc_messages_all_ids_list_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1564/messages/all/ids/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1565: Scripts enabled count condensed summary ──────────────────────

def test_can_scripts_enabled_count_returns_200(client):
    r = client.get("/api/v1/can/scripts/enabled/count/summary")
    assert r.status_code == 200


def test_can_scripts_enabled_count_shape(client):
    r = client.get("/api/v1/can/scripts/enabled/count/summary")
    data = r.get_json()
    assert "enabled_count" in data
    assert "total" in data
    assert isinstance(data["enabled_count"], int)


# ── Round 1566: LDF slaves all names list condensed summary ──────────────────

def test_can_lin_slaves_all_names_list_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1566/slaves/all/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1567: SOME/IP events all count condensed summary ───────────────────

def test_can_someip_events_all_count_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1567/events/all/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1568: Gateway rules with-filter count condensed summary ─────────────

def test_can_gateway_rules_with_filter_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/with-filter/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_with_filter_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/with-filter/count/summary")
    data = r.get_json()
    assert "with_filter_count" in data
    assert "total" in data
    assert isinstance(data["with_filter_count"], int)


# ── Round 1569: ODX services all names list condensed summary ────────────────

def test_can_odx_services_all_names_list_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1569/services/all/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1570: Coverage latest requirements passed total count condensed summary

def test_can_coverage_latest_requirements_passed_total_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/passed/total/count/summary")
    assert r.status_code == 200


def test_can_coverage_latest_requirements_passed_total_count_shape(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/passed/total/count/summary")
    data = r.get_json()
    assert "passed_count" in data
    assert "total" in data
    assert "run_id" in data
