"""Rounds 1411-1420: FIBEX ECU names list, ARXML frame first receiver, NM channel name,
DBC message is-FD flag, script last run ID, LDF frame publisher name,
SOME/IP major version, gateway map values list, ODX service request detail, coverage project name."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1411: FIBEX ECU names condensed summary ────────────────────────────

def test_can_fibex_ecus_names_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1411/ecus/names/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1412: ARXML frame first receiver condensed summary ──────────────────

def test_can_arxml_frame_receiver_first_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1412/frame/MyFrame/receiver/first/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1413: NM session channel name condensed summary ────────────────────

def test_can_nm_channel_name_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1413/channel/name/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1414: DBC message is-FD flag condensed summary ─────────────────────

def test_can_dbc_message_is_fd_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1414/message/100/is-fd/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1415: Script last run ID condensed summary ─────────────────────────

def test_can_scripts_last_run_id_returns_200(client):
    r = client.get("/api/v1/can/scripts/no_such_1415/last-run/id/summary")
    assert r.status_code == 200


def test_can_scripts_last_run_id_shape(client):
    r = client.get("/api/v1/can/scripts/no_such_1415/last-run/id/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "run_id" in data
    assert "status" in data


# ── Round 1416: LDF frame publisher name condensed summary ───────────────────

def test_can_lin_frame_publisher_name_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1416/frame/MyFrame/publisher/name/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1417: SOME/IP major version condensed summary ──────────────────────

def test_can_someip_major_version_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1417/major-version/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1418: Gateway map values list condensed summary ────────────────────

def test_can_gateway_rules_map_values_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/map/values/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_map_values_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/map/values/list/summary")
    data = r.get_json()
    assert "map_values" in data
    assert "total" in data
    assert isinstance(data["map_values"], list)


# ── Round 1419: ODX service request detail condensed summary ─────────────────

def test_can_odx_service_request_detail_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1419/service/MySvc/request/detail/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1420: Coverage latest project name condensed summary ────────────────

def test_can_coverage_latest_project_name_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/project/name/summary")
    assert r.status_code == 200


def test_can_coverage_latest_project_name_shape(client):
    r = client.get("/api/v1/can/coverage/latest/project/name/summary")
    data = r.get_json()
    assert "project" in data
    assert "run_id" in data
