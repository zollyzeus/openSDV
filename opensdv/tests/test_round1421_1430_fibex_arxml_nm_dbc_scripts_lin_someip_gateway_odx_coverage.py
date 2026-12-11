"""Rounds 1421-1430: FIBEX frame byte length, ARXML frame signals names count, NM nodes snapshot count,
DBC message cycle time, script last-run timestamp, LDF frame signals names count,
SOME/IP minor version, gateway rules total count, ODX services names count, coverage failed req count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1421: FIBEX frame byte length condensed summary ────────────────────

def test_can_fibex_frame_byte_length_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1421/frame/MyFrame/byte-length/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1422: ARXML frame signals names count condensed summary ─────────────

def test_can_arxml_frame_signals_names_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1422/frame/MyFrame/signals/names/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1423: NM session nodes snapshot count condensed summary ─────────────

def test_can_nm_nodes_snapshot_count_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1423/nodes/snapshot/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1424: DBC message cycle time condensed summary ─────────────────────

def test_can_dbc_message_cycle_time_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1424/message/100/cycle-time/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1425: Script last run timestamp condensed summary ──────────────────

def test_can_scripts_last_run_timestamp_returns_200(client):
    r = client.get("/api/v1/can/scripts/no_such_1425/last-run/timestamp/summary")
    assert r.status_code == 200


def test_can_scripts_last_run_timestamp_shape(client):
    r = client.get("/api/v1/can/scripts/no_such_1425/last-run/timestamp/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "timestamp" in data


# ── Round 1426: LDF frame signals names count condensed summary ───────────────

def test_can_lin_frame_signals_names_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1426/frame/MyFrame/signals/names/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1427: SOME/IP minor version condensed summary ──────────────────────

def test_can_someip_minor_version_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1427/minor-version/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1428: Gateway rules total count condensed summary ──────────────────

def test_can_gateway_rules_total_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/total/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_total_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/total/count/summary")
    data = r.get_json()
    assert "total_rules" in data
    assert isinstance(data["total_rules"], int)


# ── Round 1429: ODX services names count condensed summary ───────────────────

def test_can_odx_services_names_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1429/services/names/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1430: Coverage latest requirements failed count condensed summary ───

def test_can_coverage_latest_requirements_failed_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/failed/count/summary")
    assert r.status_code == 200


def test_can_coverage_latest_requirements_failed_count_shape(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/failed/count/summary")
    data = r.get_json()
    assert "failed_count" in data
    assert "total" in data
    assert "run_id" in data
    assert isinstance(data["failed_count"], int)
