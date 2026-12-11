"""Rounds 1391-1400: FIBEX FlexRay frames count, ARXML frames no-receivers count, NM session names list,
DBC messages with signals count, scripts last error detail, LDF frame length detail,
SOME/IP all hosts list, gateway rules max IDs count, ODX named DTC detail, coverage req unknown count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1391: FIBEX FlexRay frames count condensed summary ─────────────────

def test_can_fibex_flexray_frames_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1391/flexray-frames/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1392: ARXML frames no-receivers count condensed summary ─────────────

def test_can_arxml_frames_no_receivers_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1392/frames/no-receivers/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1393: NM session names list condensed summary ──────────────────────

def test_can_nm_sessions_names_list_returns_200(client):
    r = client.get("/api/v1/can/nm/sessions/names/list/summary")
    assert r.status_code == 200


def test_can_nm_sessions_names_list_shape(client):
    r = client.get("/api/v1/can/nm/sessions/names/list/summary")
    data = r.get_json()
    assert "session_ids" in data
    assert "count" in data
    assert isinstance(data["session_ids"], list)


# ── Round 1394: DBC messages with signals count condensed summary ─────────────

def test_can_dbc_messages_with_signals_count_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1394/messages/with-signals/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1395: Scripts last run error detail condensed summary ───────────────

def test_can_scripts_runs_last_error_detail_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/last/error/detail/summary")
    assert r.status_code == 200


def test_can_scripts_runs_last_error_detail_shape(client):
    r = client.get("/api/v1/can/scripts/runs/last/error/detail/summary")
    data = r.get_json()
    assert "error_detail" in data
    assert "run_id" in data
    assert "script_id" in data


# ── Round 1396: LDF frame length detail condensed summary ────────────────────

def test_can_lin_frame_length_detail_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1396/frame/MyFrame/length/detail/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1397: SOME/IP all hosts list condensed summary ─────────────────────

def test_can_someip_all_hosts_list_returns_200(client):
    r = client.get("/api/v1/can/someip/all/hosts/list/summary")
    assert r.status_code == 200


def test_can_someip_all_hosts_list_shape(client):
    r = client.get("/api/v1/can/someip/all/hosts/list/summary")
    data = r.get_json()
    assert "hosts" in data
    assert "count" in data
    assert isinstance(data["hosts"], list)


# ── Round 1398: Gateway rules max IDs count condensed summary ─────────────────

def test_can_gateway_rules_ids_max_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/ids/max/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_ids_max_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/ids/max/count/summary")
    data = r.get_json()
    assert "max_id_count" in data
    assert isinstance(data["max_id_count"], int)


# ── Round 1399: ODX named DTC detail condensed summary ───────────────────────

def test_can_odx_dtc_named_detail_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1399/dtc/MyDtc/detail/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1400: Coverage requirements unknown count condensed summary ──────────

def test_can_coverage_latest_requirements_unknown_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/unknown/count/summary")
    assert r.status_code == 200


def test_can_coverage_latest_requirements_unknown_count_shape(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/unknown/count/summary")
    data = r.get_json()
    assert "unknown_count" in data
    assert "total" in data
    assert "run_id" in data
