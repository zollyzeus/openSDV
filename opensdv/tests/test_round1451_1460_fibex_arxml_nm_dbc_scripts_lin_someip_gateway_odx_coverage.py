"""Rounds 1451-1460: FIBEX bus couplings count, ARXML frame DLC, NM session gateway flag,
DBC message senders list, scripts last output detail, LDF schedule detail,
SOME/IP method groups count, gateway rules filter count, ODX comparams detail list, coverage run duration."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1451: FIBEX bus couplings count condensed summary ──────────────────

def test_can_fibex_bus_couplings_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1451/bus-couplings/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1452: ARXML frame DLC condensed summary ────────────────────────────

def test_can_arxml_frame_dlc_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1452/frame/MyFrame/dlc/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1453: NM session gateway flag condensed summary ────────────────────

def test_can_nm_gateway_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1453/gateway/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1454: DBC message senders list condensed summary ───────────────────

def test_can_dbc_message_senders_list_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1454/message/100/senders/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1455: Scripts last output detail condensed summary ─────────────────

def test_can_scripts_runs_last_output_detail_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/last/output/detail/summary")
    assert r.status_code == 200


def test_can_scripts_runs_last_output_detail_shape(client):
    r = client.get("/api/v1/can/scripts/runs/last/output/detail/summary")
    data = r.get_json()
    assert "output" in data
    assert "run_id" in data
    assert "script_id" in data


# ── Round 1456: LDF schedule detail condensed summary ────────────────────────

def test_can_lin_schedule_detail_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1456/schedule/MySched/detail/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1457: SOME/IP method groups count condensed summary ────────────────

def test_can_someip_method_groups_count_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1457/method-groups/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1458: Gateway rules filter count condensed summary ─────────────────

def test_can_gateway_rules_filter_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/filter/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_filter_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/filter/count/summary")
    data = r.get_json()
    assert "filter_count" in data
    assert "total_rules" in data
    assert isinstance(data["filter_count"], int)


# ── Round 1459: ODX comparams detail list condensed summary ──────────────────

def test_can_odx_comparams_detail_list_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1459/comparams/detail/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1460: Coverage latest run duration condensed summary ────────────────

def test_can_coverage_latest_run_duration_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/run/duration/summary")
    assert r.status_code == 200


def test_can_coverage_latest_run_duration_shape(client):
    r = client.get("/api/v1/can/coverage/latest/run/duration/summary")
    data = r.get_json()
    assert "duration" in data
    assert "run_id" in data
