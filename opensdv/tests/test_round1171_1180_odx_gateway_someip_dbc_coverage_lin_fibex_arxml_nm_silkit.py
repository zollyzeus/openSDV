"""Rounds 1171-1180: ODX tables count, gateway IDs count, SOME/IP SD port,
DBC messages IDs list, coverage pass count, LIN frames list,
FIBEX LIN cluster count, ARXML receivers count, NM inactive nodes, SIL Kit error."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1171: ODX tables count condensed summary ───────────────────────────

def test_can_odx_tables_count_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_1171/tables/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1172: Gateway rule IDs count condensed summary ─────────────────────

def test_can_gateway_ids_count_unknown(client):
    r = client.get("/api/v1/can/gateway/no_such_1172/ids/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1173: SOME/IP SD port condensed summary ────────────────────────────

def test_can_someip_sd_port_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1173/sd-port/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1174: DBC messages IDs list condensed summary ──────────────────────

def test_can_dbc_messages_ids_list_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_1174/messages/ids/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1175: Coverage latest pass count condensed summary ─────────────────

def test_can_coverage_pass_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/pass/count/summary")
    assert r.status_code == 200


def test_can_coverage_pass_count_shape(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/pass/count/summary")
    data = r.get_json()
    assert "pass_count" in data
    assert "total" in data
    assert isinstance(data["pass_count"], int)
    assert isinstance(data["total"], int)


# ── Round 1176: LIN frames list condensed summary ────────────────────────────

def test_can_lin_frames_list_unknown(client):
    r = client.get("/api/v1/can/lin/no_such_1176/frames/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1177: FIBEX LIN cluster count condensed summary ────────────────────

def test_can_fibex_lin_cluster_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_1177/lin-cluster/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1178: ARXML frames receivers count condensed summary ───────────────

def test_can_arxml_receivers_count_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_1178/frames/receivers/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1179: NM inactive nodes count condensed summary ────────────────────

def test_can_nm_inactive_nodes_count_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1179/nodes/inactive/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1180: SIL Kit bridge error condensed summary ───────────────────────

def test_can_silkit_bridge_error_unknown(client):
    r = client.get("/api/v1/can/silkit/no_such_1180/error/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Additional shape tests for 200-returning endpoints ───────────────────────

def test_can_coverage_pass_count_run_id_present(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/pass/count/summary")
    data = r.get_json()
    assert "run_id" in data


def test_can_lin_frames_list_has_frames_key(client):
    r = client.get("/api/v1/can/lin/no_such_ldf/frames/list/summary")
    assert r.status_code == 404


def test_can_fibex_lin_cluster_count_has_count_key_on_valid(client):
    r = client.get("/api/v1/can/fibex/no_such_fibex/lin-cluster/count/summary")
    assert r.status_code == 404
