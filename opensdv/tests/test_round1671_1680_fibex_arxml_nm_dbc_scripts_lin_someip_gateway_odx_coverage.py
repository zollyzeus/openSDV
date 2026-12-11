"""Rounds 1671-1680: FIBEX PDU type, ARXML signal offset, NM nodes wakeup count,
DBC signal offset value, scripts last run exit code value, LDF slaves all count,
SOME/IP events all names list, gateway rules IDs list, ODX service description, coverage history runs elapsed list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1671: FIBEX PDU type condensed summary ─────────────────────────────

def test_can_fibex_pdu_type_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1671/pdu/MyPDU/type/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1672: ARXML signal offset condensed summary ────────────────────────

def test_can_arxml_signal_offset_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1672/signal/MySig/offset/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1673: NM session nodes wakeup count condensed summary ───────────────

def test_can_nm_nodes_wakeup_count_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1673/nodes/wakeup/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1674: DBC signal offset value condensed summary ────────────────────

def test_can_dbc_signal_offset_value_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1674/signal/MySig/offset/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1675: Scripts last run exit code value condensed summary ────────────

def test_can_scripts_script_last_run_exit_code_value_returns_200(client):
    r = client.get("/api/v1/can/scripts/any_id_1675/last-run/exit-code/value/summary")
    assert r.status_code == 200


def test_can_scripts_script_last_run_exit_code_value_shape(client):
    r = client.get("/api/v1/can/scripts/any_id_1675/last-run/exit-code/value/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "exit_code" in data
    assert "run_id" in data


# ── Round 1676: LDF slaves all count condensed summary ───────────────────────

def test_can_lin_slaves_all_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1676/slaves/all/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1677: SOME/IP events all names list condensed summary ───────────────

def test_can_someip_events_all_names_list_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1677/events/all/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1678: Gateway rules IDs list condensed summary ─────────────────────

def test_can_gateway_rules_ids_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/ids/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_ids_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/ids/list/summary")
    data = r.get_json()
    assert "rule_ids" in data
    assert "count" in data
    assert isinstance(data["rule_ids"], list)


# ── Round 1679: ODX service description condensed summary ────────────────────

def test_can_odx_service_description_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1679/service/MySvc/description/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1680: Coverage history runs elapsed list condensed summary ──────────

def test_can_coverage_history_runs_elapsed_list_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/runs/elapsed/list/summary")
    assert r.status_code == 200


def test_can_coverage_history_runs_elapsed_list_shape(client):
    r = client.get("/api/v1/can/coverage/history/runs/elapsed/list/summary")
    data = r.get_json()
    assert "runs" in data
    assert "count" in data
    assert isinstance(data["runs"], list)
