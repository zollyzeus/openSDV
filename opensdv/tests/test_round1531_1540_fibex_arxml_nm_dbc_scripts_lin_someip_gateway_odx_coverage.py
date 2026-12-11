"""Rounds 1531-1540: FIBEX channel name detail, ARXML signal bit length, NM nodes all NM-IDs list,
DBC signals max length, script last-run exit code, LDF signal init value,
SOME/IP SD subscribe time, gateway rules priority max, ODX service response detail, coverage not-run req count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1531: FIBEX channel name condensed summary ─────────────────────────

def test_can_fibex_channel_name_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1531/channel/MyChan/name/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1532: ARXML signal bit length condensed summary ────────────────────

def test_can_arxml_signal_bit_length_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1532/signal/MySig/bit-length/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1533: NM session nodes all NM-IDs list condensed summary ────────────

def test_can_nm_nodes_all_nm_ids_list_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1533/nodes/all/nm-ids/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1534: DBC signals max bit length condensed summary ─────────────────

def test_can_dbc_signals_max_length_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1534/signals/max-length/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1535: Script last run exit code condensed summary ──────────────────

def test_can_scripts_last_run_exit_code_returns_200(client):
    r = client.get("/api/v1/can/scripts/no_such_1535/last-run/exit-code/summary")
    assert r.status_code == 200


def test_can_scripts_last_run_exit_code_shape(client):
    r = client.get("/api/v1/can/scripts/no_such_1535/last-run/exit-code/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "exit_code" in data
    assert "run_id" in data


# ── Round 1536: LDF signal init value condensed summary ──────────────────────

def test_can_lin_signal_init_value_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1536/signal/MySig/init-value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1537: SOME/IP SD subscribe time condensed summary ──────────────────

def test_can_someip_sd_subscribe_time_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1537/sd/subscribe-time/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1538: Gateway rules priority max condensed summary ─────────────────

def test_can_gateway_rules_priority_max_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/priority/max/summary")
    assert r.status_code == 200


def test_can_gateway_rules_priority_max_shape(client):
    r = client.get("/api/v1/can/gateway/rules/priority/max/summary")
    data = r.get_json()
    assert "max_priority" in data
    assert "total_rules" in data


# ── Round 1539: ODX service response detail condensed summary ────────────────

def test_can_odx_service_response_detail_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1539/service/MySvc/response/detail/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1540: Coverage latest requirements not-run count condensed summary ──

def test_can_coverage_latest_requirements_not_run_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/not-run/count/summary")
    assert r.status_code == 200


def test_can_coverage_latest_requirements_not_run_count_shape(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/not-run/count/summary")
    data = r.get_json()
    assert "not_run_count" in data
    assert "total" in data
    assert "run_id" in data
    assert isinstance(data["not_run_count"], int)
