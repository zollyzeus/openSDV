"""Rounds 1501-1510: FIBEX clusters count, ARXML frame category, NM network handle,
DBC messages base count, scripts runs success list, LDF frame checksum,
SOME/IP multicast address, gateway rules IDs all list, ODX services with request count, coverage run end time."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1501: FIBEX clusters count condensed summary ───────────────────────

def test_can_fibex_clusters_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1501/clusters/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1502: ARXML frame category condensed summary ───────────────────────

def test_can_arxml_frame_category_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1502/frame/MyFrame/category/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1503: NM session network handle condensed summary ──────────────────

def test_can_nm_network_handle_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1503/network-handle/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1504: DBC messages base count condensed summary ────────────────────

def test_can_dbc_messages_base_count_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1504/messages/base/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1505: Scripts runs success list condensed summary ──────────────────

def test_can_scripts_runs_success_list_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/success/list/summary")
    assert r.status_code == 200


def test_can_scripts_runs_success_list_shape(client):
    r = client.get("/api/v1/can/scripts/runs/success/list/summary")
    data = r.get_json()
    assert "success_runs" in data
    assert "count" in data
    assert isinstance(data["success_runs"], list)


# ── Round 1506: LDF frame checksum condensed summary ─────────────────────────

def test_can_lin_frame_checksum_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1506/frame/MyFrame/checksum/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1507: SOME/IP multicast address condensed summary ──────────────────

def test_can_someip_multicast_address_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1507/multicast/address/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1508: Gateway rules IDs all list condensed summary ─────────────────

def test_can_gateway_rules_ids_all_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/ids/all/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_ids_all_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/ids/all/list/summary")
    data = r.get_json()
    assert "ids" in data
    assert "total" in data
    assert isinstance(data["ids"], list)


# ── Round 1509: ODX services with request count condensed summary ─────────────

def test_can_odx_services_with_request_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1509/services/with-request/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1510: Coverage latest run end time condensed summary ────────────────

def test_can_coverage_latest_run_end_time_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/run/end-time/summary")
    assert r.status_code == 200


def test_can_coverage_latest_run_end_time_shape(client):
    r = client.get("/api/v1/can/coverage/latest/run/end-time/summary")
    data = r.get_json()
    assert "finished_at" in data
    assert "run_id" in data
