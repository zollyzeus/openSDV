"""Rounds 1771-1780: FIBEX cluster channels count, ARXML frames with PDU count,
NM nodes offline count, DBC signals with factor names list, scripts with error IDs,
LDF signals encoded types count, SOME/IP service minor version, gateway rules bidirectional count,
ODX env data descs count, coverage latest duration value."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1771: FIBEX cluster channels count ──────────────────────────────────

def test_can_fibex_cluster_channels_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1771/cluster/channels/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1772: ARXML frames with PDU count ───────────────────────────────────

def test_can_arxml_frames_with_pdu_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1772/frames/with-pdu/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1773: NM nodes offline count ───────────────────────────────────────

def test_can_nm_nodes_offline_count_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1773/nodes/offline/data/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1774: DBC signals with factor names list ────────────────────────────

def test_can_dbc_signals_with_factor_names_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1774/signals/with-factor/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1775: Scripts with error IDs list ───────────────────────────────────

def test_can_scripts_with_error_ids_returns_200(client):
    r = client.get("/api/v1/can/scripts/with-error/ids/list/summary")
    assert r.status_code == 200


def test_can_scripts_with_error_ids_shape(client):
    r = client.get("/api/v1/can/scripts/with-error/ids/list/summary")
    data = r.get_json()
    assert "scripts_with_error_ids" in data
    assert isinstance(data["scripts_with_error_ids"], list)


# ── Round 1776: LDF signals encoded types count ───────────────────────────────

def test_can_lin_signals_encoded_types_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1776/signals/encoded-types/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1777: SOME/IP service minor version value ───────────────────────────

def test_can_someip_service_minor_version_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1777/service/minor-version/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1778: Gateway rules bidirectional count ─────────────────────────────

def test_can_gateway_rules_bidirectional_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/bidirectional/all/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_bidirectional_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/bidirectional/all/count/summary")
    data = r.get_json()
    assert "bidirectional_rule_count" in data
    assert isinstance(data["bidirectional_rule_count"], int)


# ── Round 1779: ODX env data descs count ─────────────────────────────────────

def test_can_odx_env_data_descs_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1779/env-data-descs/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1780: Coverage latest duration value ────────────────────────────────

def test_can_coverage_latest_duration_value_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/duration/value/summary")
    assert r.status_code == 200


def test_can_coverage_latest_duration_value_shape(client):
    r = client.get("/api/v1/can/coverage/latest/duration/value/summary")
    data = r.get_json()
    assert "duration_ms" in data
