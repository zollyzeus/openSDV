"""Rounds 1191-1200: ODX layers list, LDF frame length, FIBEX TX total count,
SOME/IP methods count, ARXML CAN IDs list, NM wants-bus count,
coverage fail count, DBC max DLC, scripts loaded, gateway disabled count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1191: ODX layers list condensed summary ────────────────────────────

def test_can_odx_layers_list_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_1191/layers/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1192: LDF frame length condensed summary ───────────────────────────

def test_can_lin_frame_length_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1192/frame/MyFrame/length/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1193: FIBEX ECUs total TX count condensed summary ──────────────────

def test_can_fibex_ecus_tx_total_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_1193/ecus/tx/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1194: SOME/IP methods count condensed summary ──────────────────────

def test_can_someip_methods_count_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1194/methods/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1195: ARXML CAN IDs list condensed summary ─────────────────────────

def test_can_arxml_can_ids_list_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_1195/frames/can-ids/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1196: NM nodes wants-bus count condensed summary ───────────────────

def test_can_nm_wants_bus_count_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1196/nodes/wants-bus/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1197: Coverage failed requirements count condensed summary ──────────

def test_can_coverage_fail_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/fail/count/summary")
    assert r.status_code == 200


def test_can_coverage_fail_count_shape(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/fail/count/summary")
    data = r.get_json()
    assert "fail_count" in data
    assert "total" in data
    assert "run_id" in data
    assert isinstance(data["fail_count"], int)


# ── Round 1198: DBC messages max DLC condensed summary ───────────────────────

def test_can_dbc_max_dlc_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_1198/messages/max-dlc/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1199: Script loaded flag condensed summary ─────────────────────────

def test_can_scripts_loaded_unknown(client):
    r = client.get("/api/v1/can/scripts/no_such_1199/loaded/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1200: Gateway disabled rules count condensed summary ────────────────

def test_can_gateway_disabled_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/disabled/count/summary")
    assert r.status_code == 200


def test_can_gateway_disabled_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/disabled/count/summary")
    data = r.get_json()
    assert "disabled_count" in data
    assert "total" in data
    assert isinstance(data["disabled_count"], int)
