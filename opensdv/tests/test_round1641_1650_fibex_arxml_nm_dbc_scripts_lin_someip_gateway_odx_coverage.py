"""Rounds 1641-1650: FIBEX PDU length, ARXML signal data type, NM remote sleep indication,
DBC signal min value, scripts description, LDF signal bit-size,
SOME/IP protocol version, gateway rules type list, ODX service functional class, coverage history last pass rate."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1641: FIBEX PDU length condensed summary ───────────────────────────

def test_can_fibex_pdu_length_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1641/pdu/MyPDU/length/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1642: ARXML signal data type condensed summary ─────────────────────

def test_can_arxml_signal_data_type_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1642/signal/MySig/data-type/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1643: NM session remote sleep indication condensed summary ──────────

def test_can_nm_remote_sleep_indication_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1643/remote-sleep-indication/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1644: DBC signal min value condensed summary ───────────────────────

def test_can_dbc_signal_min_value_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1644/signal/MySig/min-value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1645: Scripts description condensed summary ────────────────────────

def test_can_scripts_script_description_returns_200(client):
    r = client.get("/api/v1/can/scripts/any_id_1645/description/summary")
    assert r.status_code == 200


def test_can_scripts_script_description_shape(client):
    r = client.get("/api/v1/can/scripts/any_id_1645/description/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "description" in data


# ── Round 1646: LDF signal bit-size condensed summary ────────────────────────

def test_can_lin_signal_bit_size_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1646/signal/MySig/bit-size/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1647: SOME/IP protocol version condensed summary ───────────────────

def test_can_someip_protocol_version_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1647/protocol-version/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1648: Gateway rules type list condensed summary ────────────────────

def test_can_gateway_rules_type_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/type/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_type_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/type/list/summary")
    data = r.get_json()
    assert "types" in data
    assert "total" in data
    assert isinstance(data["types"], list)


# ── Round 1649: ODX service functional class condensed summary ────────────────

def test_can_odx_service_functional_class_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1649/service/MySvc/functional-class/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1650: Coverage history last pass rate condensed summary ─────────────

def test_can_coverage_history_last_pass_rate_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/last/pass-rate/summary")
    assert r.status_code == 200


def test_can_coverage_history_last_pass_rate_shape(client):
    r = client.get("/api/v1/can/coverage/history/last/pass-rate/summary")
    data = r.get_json()
    assert "pass_rate" in data
    assert "run_id" in data
