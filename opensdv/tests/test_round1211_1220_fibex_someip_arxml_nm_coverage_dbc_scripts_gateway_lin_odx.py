"""Rounds 1211-1220: FIBEX cluster baud, SOME/IP subscriptions list, ARXML frame length,
NM NM-IDs list, coverage pass list, DBC signal offset, scripts last output,
gateway dst channel count, LDF frame layout, ODX state-charts list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1211: FIBEX CAN cluster baud condensed summary ─────────────────────

def test_can_fibex_cluster_baud_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1211/cluster/CAN1/baud/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1212: SOME/IP subscriptions list condensed summary ─────────────────

def test_can_someip_subscriptions_list_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1212/subscriptions/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1213: ARXML frame length condensed summary ─────────────────────────

def test_can_arxml_frame_length_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1213/frame/MyFrame/length/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1214: NM session node NM-IDs list condensed summary ────────────────

def test_can_nm_nm_ids_list_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1214/nodes/nm-ids/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1215: Coverage passing requirements list condensed summary ──────────

def test_can_coverage_pass_list_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/pass/list/summary")
    assert r.status_code == 200


def test_can_coverage_pass_list_shape(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/pass/list/summary")
    data = r.get_json()
    assert "pass_ids" in data
    assert "count" in data
    assert "run_id" in data
    assert isinstance(data["pass_ids"], list)


# ── Round 1216: DBC signal offset condensed summary ──────────────────────────

def test_can_dbc_signal_offset_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1216/signal/MySig/offset/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1217: Scripts last run output condensed summary ────────────────────

def test_can_scripts_last_output_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/last/output/summary")
    assert r.status_code == 200


def test_can_scripts_last_output_shape(client):
    r = client.get("/api/v1/can/scripts/runs/last/output/summary")
    data = r.get_json()
    assert "output" in data
    assert "run_id" in data


# ── Round 1218: Gateway destination channel count condensed summary ───────────

def test_can_gateway_dst_channel_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/dst/channel/count/summary")
    assert r.status_code == 200


def test_can_gateway_dst_channel_count_shape(client):
    r = client.get("/api/v1/can/gateway/dst/channel/count/summary")
    data = r.get_json()
    assert "dst_channel_count" in data
    assert isinstance(data["dst_channel_count"], int)


# ── Round 1219: LDF frame layout condensed summary ───────────────────────────

def test_can_lin_frame_layout_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1219/frame/MyFrame/layout/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1220: ODX state-charts list condensed summary ──────────────────────

def test_can_odx_state_charts_list_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_1220/state-charts/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
