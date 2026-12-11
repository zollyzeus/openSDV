"""Rounds 1471-1480: FIBEX frames total count, ARXML frame is-PDU, NM bus sleep time,
DBC messages all names list, script runs count, LDF master node name,
SOME/IP methods detail list, gateway dst channels list, ODX services request params count, coverage avg pass rate."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1471: FIBEX frames total count condensed summary ───────────────────

def test_can_fibex_frames_total_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1471/frames/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1472: ARXML frame is-PDU flag condensed summary ────────────────────

def test_can_arxml_frame_is_pdu_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1472/frame/MyFrame/is-pdu/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1473: NM session bus sleep time condensed summary ──────────────────

def test_can_nm_bus_sleep_time_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1473/bus-sleep-time/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1474: DBC messages all names list condensed summary ─────────────────

def test_can_dbc_messages_all_names_list_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1474/messages/all/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1475: Script runs count condensed summary ──────────────────────────

def test_can_scripts_runs_count_returns_200(client):
    r = client.get("/api/v1/can/scripts/no_such_1475/runs/all/count/summary")
    assert r.status_code == 200


def test_can_scripts_runs_count_shape(client):
    r = client.get("/api/v1/can/scripts/no_such_1475/runs/all/count/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "run_count" in data
    assert isinstance(data["run_count"], int)


# ── Round 1476: LDF master node name condensed summary ───────────────────────

def test_can_lin_master_node_name_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1476/master/node/name/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1477: SOME/IP methods detail list condensed summary ────────────────

def test_can_someip_methods_detail_list_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1477/methods/detail/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1478: Gateway rules dst channel list condensed summary ──────────────

def test_can_gateway_rules_dst_channel_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/dst-channel/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_dst_channel_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/dst-channel/list/summary")
    data = r.get_json()
    assert "dst_channels" in data
    assert "count" in data
    assert isinstance(data["dst_channels"], list)


# ── Round 1479: ODX services request params count condensed summary ───────────

def test_can_odx_services_request_params_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1479/services/request-params/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1480: Coverage history avg pass rate condensed summary ──────────────

def test_can_coverage_history_avg_pass_rate_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/avg-pass-rate/summary")
    assert r.status_code == 200


def test_can_coverage_history_avg_pass_rate_shape(client):
    r = client.get("/api/v1/can/coverage/history/avg-pass-rate/summary")
    data = r.get_json()
    assert "avg_pass_rate" in data
    assert "run_count" in data
