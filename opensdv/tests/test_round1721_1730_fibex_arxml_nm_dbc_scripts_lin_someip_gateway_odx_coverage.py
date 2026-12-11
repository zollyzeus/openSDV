"""Rounds 1721-1730: FIBEX ECUs total count, ARXML ECU RX frames count, NM nodes active all count,
DBC message signals all count, scripts last run status value, LDF encoding types all names list,
SOME/IP client-server methods count, gateway rules target channels all list, ODX functional classes count, coverage latest uncovered count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1721: FIBEX ECUs total count condensed summary ──────────────────────

def test_can_fibex_ecus_total_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1721/ecus/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1722: ARXML ECU RX frames count condensed summary ───────────────────

def test_can_arxml_ecu_rx_frames_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1722/ecu/MyECU/rx-frames/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1723: NM session nodes active all count condensed summary ───────────

def test_can_nm_nodes_active_all_count_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1723/nodes/active/all/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1724: DBC message signals all count condensed summary ───────────────

def test_can_dbc_message_signals_all_count_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1724/message/0x123/signals/all/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1725: Scripts last run status value condensed summary ───────────────

def test_can_scripts_script_last_run_status_value_returns_200(client):
    r = client.get("/api/v1/can/scripts/any_id_1725/last-run/status/value/summary")
    assert r.status_code == 200


def test_can_scripts_script_last_run_status_value_shape(client):
    r = client.get("/api/v1/can/scripts/any_id_1725/last-run/status/value/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "status" in data
    assert "run_id" in data


# ── Round 1726: LDF encoding types all names list condensed summary ───────────

def test_can_lin_encoding_types_all_names_list_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1726/encoding-types/all/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1727: SOME/IP client-server methods count condensed summary ─────────

def test_can_someip_client_server_methods_count_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1727/client-server/methods/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1728: Gateway rules target channels all list condensed summary ───────

def test_can_gateway_rules_target_channels_all_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/target-channels/all/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_target_channels_all_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/target-channels/all/list/summary")
    data = r.get_json()
    assert "target_channels" in data
    assert "count" in data
    assert isinstance(data["target_channels"], list)


# ── Round 1729: ODX functional classes count condensed summary ────────────────

def test_can_odx_functional_classes_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1729/functional-classes/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1730: Coverage latest uncovered count condensed summary ─────────────

def test_can_coverage_latest_uncovered_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/uncovered/count/summary")
    assert r.status_code == 200


def test_can_coverage_latest_uncovered_count_shape(client):
    r = client.get("/api/v1/can/coverage/latest/uncovered/count/summary")
    data = r.get_json()
    assert "uncovered_count" in data
    assert "total" in data
