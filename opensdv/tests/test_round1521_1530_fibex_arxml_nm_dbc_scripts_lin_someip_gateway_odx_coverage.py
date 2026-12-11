"""Rounds 1521-1530: FIBEX frame signals all names list, ARXML frame senders names list, NM nodes names list,
DBC message byte length, script last run state, LDF signal width,
SOME/IP SD offer time, gateway rules transform list, ODX service SID, coverage history last run-id."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1521: FIBEX frame signals all names list condensed summary ──────────

def test_can_fibex_frame_signals_all_names_list_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1521/frame/MyFrame/signals/all/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1522: ARXML frame senders names list condensed summary ──────────────

def test_can_arxml_frame_senders_names_list_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1522/frame/MyFrame/senders/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1523: NM session nodes names list condensed summary ─────────────────

def test_can_nm_nodes_names_list_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1523/nodes/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1524: DBC message byte length condensed summary ────────────────────

def test_can_dbc_message_byte_length_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1524/message/100/byte-length/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1525: Script last run state condensed summary ──────────────────────

def test_can_scripts_last_run_state_returns_200(client):
    r = client.get("/api/v1/can/scripts/no_such_1525/last-run/state/summary")
    assert r.status_code == 200


def test_can_scripts_last_run_state_shape(client):
    r = client.get("/api/v1/can/scripts/no_such_1525/last-run/state/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "state" in data
    assert "run_id" in data


# ── Round 1526: LDF signal width condensed summary ───────────────────────────

def test_can_lin_signal_width_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1526/signal/MySig/width/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1527: SOME/IP SD offer time condensed summary ──────────────────────

def test_can_someip_sd_offer_time_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1527/sd/offer-time/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1528: Gateway rules transform list condensed summary ────────────────

def test_can_gateway_rules_transform_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/transform/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_transform_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/transform/list/summary")
    data = r.get_json()
    assert "transforms" in data
    assert "count" in data
    assert isinstance(data["transforms"], list)


# ── Round 1529: ODX service SID condensed summary ────────────────────────────

def test_can_odx_service_sid_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1529/service/MySvc/sid/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1530: Coverage history last run-id condensed summary ────────────────

def test_can_coverage_history_last_run_id_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/last/run-id/summary")
    assert r.status_code == 200


def test_can_coverage_history_last_run_id_shape(client):
    r = client.get("/api/v1/can/coverage/history/last/run-id/summary")
    data = r.get_json()
    assert "run_id" in data
    assert "total_runs" in data
