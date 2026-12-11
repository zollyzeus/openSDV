"""Rounds 1281-1290: FIBEX frame cluster, ARXML frame sender count, NM offline count,
DBC signal detail list, scripts last pid, LDF publishers count, SOME/IP instance detail,
gateway src by count, ODX service SID hex, coverage history count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1281: FIBEX frame cluster condensed summary ────────────────────────

def test_can_fibex_frame_cluster_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1281/frame/MyFrame/cluster/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1282: ARXML frame sender count condensed summary ───────────────────

def test_can_arxml_frame_senders_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1282/frame/MyFrame/senders/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1283: NM session offline nodes count condensed summary ──────────────

def test_can_nm_offline_count_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1283/nodes/offline/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1284: DBC message signal detail list condensed summary ──────────────

def test_can_dbc_signal_detail_list_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1284/message/100/signals/detail/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1285: Scripts last run PID condensed summary ───────────────────────

def test_can_scripts_last_pid_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/last/pid/summary")
    assert r.status_code == 200


def test_can_scripts_last_pid_shape(client):
    r = client.get("/api/v1/can/scripts/runs/last/pid/summary")
    data = r.get_json()
    assert "pid" in data
    assert "run_id" in data


# ── Round 1286: LDF publishers count condensed summary ───────────────────────

def test_can_lin_publishers_count_unknown(client):
    r = client.get("/api/v1/can/lin/no_such_1286/publishers/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1287: SOME/IP instance detail condensed summary ────────────────────

def test_can_someip_instance_detail_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1287/instance/detail/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1288: Gateway source by-count list condensed summary ───────────────

def test_can_gateway_src_by_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/src/list/by-count/summary")
    assert r.status_code == 200


def test_can_gateway_src_by_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/src/list/by-count/summary")
    data = r.get_json()
    assert "src_counts" in data
    assert "unique_count" in data
    assert isinstance(data["src_counts"], dict)


# ── Round 1289: ODX service SID hex condensed summary ────────────────────────

def test_can_odx_service_id_hex_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1289/service/MySvc/id/hex/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1290: Coverage history entry count condensed summary ────────────────

def test_can_coverage_history_entries_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/entries/count/summary")
    assert r.status_code == 200


def test_can_coverage_history_entries_count_shape(client):
    r = client.get("/api/v1/can/coverage/history/entries/count/summary")
    data = r.get_json()
    assert "count" in data
    assert isinstance(data["count"], int)
