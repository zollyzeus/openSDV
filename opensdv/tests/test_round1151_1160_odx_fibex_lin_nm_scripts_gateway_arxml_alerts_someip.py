"""Rounds 1151-1160: ODX state-chart count, FIBEX cluster detail, LIN signal,
NM all list, scripts pending, gateway src list, scripts success count,
ARXML cluster detail, alert min, SOME/IP service-id."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1151: ODX state-chart count condensed summary ──────────────────────

def test_can_odx_state_chart_count_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_1151/state-chart/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1152: FIBEX cluster detail condensed summary ───────────────────────

def test_can_fibex_cluster_detail_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1152/cluster/CAN_Cluster/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1153: LDF signal detail condensed summary ──────────────────────────

def test_can_lin_signal_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1153/signal/MySig/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1154: NM all sessions list condensed summary ───────────────────────

def test_can_nm_all_list_returns_200(client):
    r = client.get("/api/v1/can/nm/all/list/summary")
    assert r.status_code == 200


def test_can_nm_all_list_shape(client):
    r = client.get("/api/v1/can/nm/all/list/summary")
    data = r.get_json()
    assert "count" in data
    assert "sessions" in data
    assert isinstance(data["sessions"], list)


# ── Round 1155: Scripts pending count condensed summary ──────────────────────

def test_can_scripts_pending_count_returns_200(client):
    r = client.get("/api/v1/can/scripts/pending/count/summary")
    assert r.status_code == 200


def test_can_scripts_pending_count_shape(client):
    r = client.get("/api/v1/can/scripts/pending/count/summary")
    data = r.get_json()
    assert "pending_count" in data
    assert isinstance(data["pending_count"], int)


# ── Round 1156: Gateway src list condensed summary ───────────────────────────

def test_can_gateway_src_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/src/list/summary")
    assert r.status_code == 200


def test_can_gateway_src_list_shape(client):
    r = client.get("/api/v1/can/gateway/src/list/summary")
    data = r.get_json()
    assert "count" in data
    assert "srcs" in data
    assert isinstance(data["srcs"], list)


# ── Round 1157: Scripts success count condensed summary ──────────────────────

def test_can_scripts_success_count_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/success/count/summary")
    assert r.status_code == 200


def test_can_scripts_success_count_shape(client):
    r = client.get("/api/v1/can/scripts/runs/success/count/summary")
    data = r.get_json()
    assert "success_count" in data
    assert isinstance(data["success_count"], int)


# ── Round 1158: ARXML cluster detail condensed summary ───────────────────────

def test_can_arxml_cluster_detail_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1158/cluster/ClusterA/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1159: Alert rule min threshold condensed summary ───────────────────

def test_can_alerts_min_unknown(client):
    r = client.get("/api/v1/can/alerts/no_such_1159/min/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1160: SOME/IP service-id hex condensed summary ─────────────────────

def test_can_someip_service_id_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1160/service-id/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
