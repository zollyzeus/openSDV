"""Rounds 1321-1330: FIBEX FD frames count, ARXML frame CAN-ID, NM nodes wants-bus list,
DBC avg DLC, scripts last duration, LDF frames publisher list, SOME/IP methods detail,
gateway dst unique count, ODX DTC display list, coverage history projects list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1321: FIBEX FD frames count condensed summary ──────────────────────

def test_can_fibex_frames_fd_count_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1321/frames/fd/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1322: ARXML frame CAN-ID condensed summary ─────────────────────────

def test_can_arxml_frame_can_id_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1322/frame/MyFrame/can-id/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1323: NM nodes wants-bus list condensed summary ────────────────────

def test_can_nm_nodes_wants_bus_list_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1323/nodes/wants-bus/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1324: DBC messages average DLC condensed summary ───────────────────

def test_can_dbc_messages_dlc_avg_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1324/messages/dlc/avg/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1325: Scripts last run duration condensed summary ──────────────────

def test_can_scripts_runs_last_duration_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/last/duration/summary")
    assert r.status_code == 200


def test_can_scripts_runs_last_duration_shape(client):
    r = client.get("/api/v1/can/scripts/runs/last/duration/summary")
    data = r.get_json()
    assert "duration" in data
    assert "run_id" in data
    assert "script_id" in data


# ── Round 1326: LDF frames publisher list condensed summary ──────────────────

def test_can_lin_frames_publisher_list_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1326/frames/publisher/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1327: SOME/IP methods detail condensed summary ─────────────────────

def test_can_someip_methods_detail_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1327/methods/detail/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1328: Gateway rules unique destination count condensed summary ───────

def test_can_gateway_rules_dst_unique_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/dst/unique/count/summary")
    assert r.status_code == 200


def test_can_gateway_rules_dst_unique_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/dst/unique/count/summary")
    data = r.get_json()
    assert "unique_dst_count" in data
    assert "total_rules" in data
    assert isinstance(data["unique_dst_count"], int)


# ── Round 1329: ODX DTC display list condensed summary ───────────────────────

def test_can_odx_dtcs_display_list_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1329/dtcs/display/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1330: Coverage history projects list condensed summary ───────────────

def test_can_coverage_history_projects_list_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/projects/list/summary")
    assert r.status_code == 200


def test_can_coverage_history_projects_list_shape(client):
    r = client.get("/api/v1/can/coverage/history/projects/list/summary")
    data = r.get_json()
    assert "projects" in data
    assert "count" in data
    assert isinstance(data["projects"], list)
