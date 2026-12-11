"""Rounds 1461-1470: FIBEX channel ECU refs count, ARXML frames senders count, NM wakeup count,
DBC messages FD detail list, scripts all count, LDF signals subscriber count,
SOME/IP event groups count, gateway src channels list, ODX services detail list, coverage run error."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1461: FIBEX channel ECU refs count condensed summary ────────────────

def test_can_fibex_channel_ecu_refs_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1461/channel/MyChan/ecu-refs/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1462: ARXML frames senders count condensed summary ─────────────────

def test_can_arxml_frames_senders_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1462/frames/senders/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1463: NM session wakeup count condensed summary ────────────────────

def test_can_nm_wakeup_count_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1463/wakeup-count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1464: DBC messages FD detail list condensed summary ────────────────

def test_can_dbc_messages_fd_detail_list_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1464/messages/fd/detail/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1465: Scripts all count condensed summary ──────────────────────────

def test_can_scripts_all_count_returns_200(client):
    r = client.get("/api/v1/can/scripts/all/count/summary")
    assert r.status_code == 200


def test_can_scripts_all_count_shape(client):
    r = client.get("/api/v1/can/scripts/all/count/summary")
    data = r.get_json()
    assert "script_count" in data
    assert isinstance(data["script_count"], int)


# ── Round 1466: LDF signals subscriber count condensed summary ───────────────

def test_can_lin_signals_subscriber_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1466/signals/subscriber-count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1467: SOME/IP event groups count condensed summary ─────────────────

def test_can_someip_event_groups_count_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1467/event-groups/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1468: Gateway rules src channel list condensed summary ──────────────

def test_can_gateway_rules_src_channel_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/src-channel/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_src_channel_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/src-channel/list/summary")
    data = r.get_json()
    assert "src_channels" in data
    assert "count" in data
    assert isinstance(data["src_channels"], list)


# ── Round 1469: ODX services detail list condensed summary ───────────────────

def test_can_odx_services_detail_list_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1469/services/detail/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1470: Coverage latest run error condensed summary ──────────────────

def test_can_coverage_latest_run_error_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/run/error/summary")
    assert r.status_code == 200


def test_can_coverage_latest_run_error_shape(client):
    r = client.get("/api/v1/can/coverage/latest/run/error/summary")
    data = r.get_json()
    assert "error_message" in data
    assert "run_id" in data
