"""Rounds 1221-1230: ODX tables list, FIBEX frame CAN-ID, SOME/IP hosts list,
coverage history IDs, DBC extended count, scripts last name,
gateway map count, LDF signal subscribers, ARXML no-senders count, NM bus-active list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1221: ODX tables list condensed summary ────────────────────────────

def test_can_odx_tables_list_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_1221/tables/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1222: FIBEX frame CAN-ID condensed summary ─────────────────────────

def test_can_fibex_frame_can_id_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1222/frame/MyFrame/can-id/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1223: SOME/IP hosts list condensed summary ─────────────────────────

def test_can_someip_hosts_list_returns_200(client):
    r = client.get("/api/v1/can/someip/hosts/list/summary")
    assert r.status_code == 200


def test_can_someip_hosts_list_shape(client):
    r = client.get("/api/v1/can/someip/hosts/list/summary")
    data = r.get_json()
    assert "count" in data
    assert "hosts" in data
    assert isinstance(data["hosts"], list)


# ── Round 1224: Coverage history IDs list condensed summary ──────────────────

def test_can_coverage_history_ids_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/ids/list/summary")
    assert r.status_code == 200


def test_can_coverage_history_ids_shape(client):
    r = client.get("/api/v1/can/coverage/history/ids/list/summary")
    data = r.get_json()
    assert "count" in data
    assert "run_ids" in data
    assert isinstance(data["run_ids"], list)


# ── Round 1225: DBC extended-ID messages count condensed summary ──────────────

def test_can_dbc_messages_extended_count_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_1225/messages/extended/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1226: Scripts last run script-name condensed summary ────────────────

def test_can_scripts_last_name_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/last/name/summary")
    assert r.status_code == 200


def test_can_scripts_last_name_shape(client):
    r = client.get("/api/v1/can/scripts/runs/last/name/summary")
    data = r.get_json()
    assert "name" in data
    assert "run_id" in data


# ── Round 1227: Gateway rule map count condensed summary ─────────────────────

def test_can_gateway_map_count_unknown(client):
    r = client.get("/api/v1/can/gateway/no_such_1227/map/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1228: LDF signal subscribers condensed summary ─────────────────────

def test_can_lin_signal_subscribers_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1228/signal/MySig/subscribers/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1229: ARXML frames no-senders count condensed summary ──────────────

def test_can_arxml_no_senders_count_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_1229/frames/no-senders/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1230: NM session bus-active nodes list condensed summary ────────────

def test_can_nm_bus_active_list_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1230/nodes/bus-active/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
