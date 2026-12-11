"""Rounds 1581-1590: FIBEX frame PDU name, ARXML ECU com-ports count, NM ready sleep time,
DBC message comment, scripts failed count, LDF signal publisher name,
SOME/IP fields count, gateway rules source channels list, ODX service request params count, coverage skipped req count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1581: FIBEX frame PDU name condensed summary ───────────────────────

def test_can_fibex_frame_pdu_name_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1581/frame/MyFrame/pdu/name/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1582: ARXML ECU com-ports count condensed summary ──────────────────

def test_can_arxml_ecu_com_ports_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1582/ecu/MyECU/com-ports/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1583: NM session ready sleep time condensed summary ─────────────────

def test_can_nm_ready_sleep_time_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1583/ready-sleep-time/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1584: DBC message comment condensed summary ────────────────────────

def test_can_dbc_message_comment_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1584/message/100/comment/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1585: Scripts failed count condensed summary ───────────────────────

def test_can_scripts_failed_count_returns_200(client):
    r = client.get("/api/v1/can/scripts/failed/count/summary")
    assert r.status_code == 200


def test_can_scripts_failed_count_shape(client):
    r = client.get("/api/v1/can/scripts/failed/count/summary")
    data = r.get_json()
    assert "failed_count" in data
    assert "total" in data
    assert isinstance(data["failed_count"], int)


# ── Round 1586: LDF signal publisher name condensed summary ──────────────────

def test_can_lin_signal_publisher_name_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1586/signal/MySig/publisher/name/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1587: SOME/IP fields count condensed summary ───────────────────────

def test_can_someip_fields_count_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1587/fields/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1588: Gateway rules source channels list condensed summary ──────────

def test_can_gateway_rules_source_channels_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/source-channels/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_source_channels_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/source-channels/list/summary")
    data = r.get_json()
    assert "source_channels" in data
    assert "total" in data
    assert isinstance(data["source_channels"], list)


# ── Round 1589: ODX service request params count condensed summary ────────────

def test_can_odx_service_request_params_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1589/service/MySvc/request/params/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1590: Coverage latest requirements skipped count condensed summary ──

def test_can_coverage_latest_requirements_skipped_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/skipped/count/summary")
    assert r.status_code == 200


def test_can_coverage_latest_requirements_skipped_count_shape(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/skipped/count/summary")
    data = r.get_json()
    assert "skipped_count" in data
    assert "total" in data
    assert "run_id" in data
