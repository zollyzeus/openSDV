"""Tests for API rounds 2031-2040."""
import os
import pytest

os.environ.setdefault("OPENSDV_TEST_SETUP", "1")

from opensdv.web.app import create_app


@pytest.fixture(scope="module")
def client():
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


# ── Round 2031 ────────────────────────────────────────────────────────────────

def test_fibex_frames_max_can_id_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_fibex/frames/max-can-id/value/summary")
    assert r.status_code == 404

def test_fibex_frames_max_can_id_ok(client):
    from opensdv.web.api_canoe import _get_fibexes
    fids = list(_get_fibexes().keys())
    if not fids:
        pytest.skip("no fibex")
    r = client.get(f"/api/v1/can/fibex/{fids[0]}/frames/max-can-id/value/summary")
    assert r.status_code == 200
    assert "max_can_id" in r.get_json()


# ── Round 2032 ────────────────────────────────────────────────────────────────

def test_arxml_swcs_abstract_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such/swcs/abstract/count/summary")
    assert r.status_code == 404

def test_arxml_swcs_abstract_ok(client):
    from opensdv.web.api_canoe import _arxml
    aids = list(_arxml.keys())
    if not aids:
        pytest.skip("no arxml")
    r = client.get(f"/api/v1/can/arxml/{aids[0]}/swcs/abstract/count/summary")
    assert r.status_code == 200
    assert "abstract_swc_count" in r.get_json()


# ── Round 2033 ────────────────────────────────────────────────────────────────

def test_nm_coordinator_names_unknown(client):
    r = client.get("/api/v1/can/nm/no_such/coordinator/names/list/summary")
    assert r.status_code == 404


# ── Round 2034 ────────────────────────────────────────────────────────────────

def test_dbc_messages_dlc8_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such/messages/with-dlc-8/count/summary")
    assert r.status_code == 404

def test_dbc_messages_dlc8_ok(client):
    from opensdv.web.api_canoe import dbcs
    dids = list(dbcs.databases.keys()) if hasattr(dbcs, "databases") else []
    if not dids:
        pytest.skip("no dbc")
    r = client.get(f"/api/v1/can/dbc/{dids[0]}/messages/with-dlc-8/count/summary")
    assert r.status_code == 200
    assert "messages_with_dlc_8_count" in r.get_json()


# ── Round 2035 ────────────────────────────────────────────────────────────────

def test_scripts_runs_longest_id(client):
    r = client.get("/api/v1/can/scripts/runs/longest/id/value/summary")
    assert r.status_code == 200
    assert "longest_run_id" in r.get_json()


# ── Round 2036 ────────────────────────────────────────────────────────────────

def test_ldf_frames_data_length_1_unknown(client):
    r = client.get("/api/v1/can/ldf/no_such/frames/with-data-length-1/count/summary")
    assert r.status_code == 404

def test_ldf_frames_data_length_1_ok(client):
    from opensdv.web.api_canoe import _get_ldfs
    lids = list(_get_ldfs().keys())
    if not lids:
        pytest.skip("no ldf")
    r = client.get(f"/api/v1/can/ldf/{lids[0]}/frames/with-data-length-1/count/summary")
    assert r.status_code == 200
    assert "frames_with_length_1_count" in r.get_json()


# ── Round 2037 ────────────────────────────────────────────────────────────────

def test_someip_sessions_unknown(client):
    r = client.get("/api/v1/can/someip/no_such/sessions/count/summary")
    assert r.status_code == 404

def test_someip_sessions_ok(client):
    from opensdv.web.api_canoe import _get_someip
    store = _get_someip()
    sids = list(store.keys()) if hasattr(store, "keys") else []
    if not sids:
        pytest.skip("no someip")
    r = client.get(f"/api/v1/can/someip/{sids[0]}/sessions/count/summary")
    assert r.status_code == 200
    assert "session_count" in r.get_json()


# ── Round 2038 ────────────────────────────────────────────────────────────────

def test_gateway_rules_with_flexray(client):
    r = client.get("/api/v1/can/gateway/rules/with-flexray/count/summary")
    assert r.status_code == 200
    assert "rules_with_flexray_count" in r.get_json()


# ── Round 2039 ────────────────────────────────────────────────────────────────

def test_odx_params_coded_type_unknown(client):
    r = client.get("/api/v1/can/odx/no_such/params/coded-type/count/summary")
    assert r.status_code == 404

def test_odx_params_coded_type_ok(client):
    from opensdv.web.api_canoe import _odx_store
    store = _odx_store()
    oids = list(store.keys()) if hasattr(store, "keys") else []
    if not oids:
        pytest.skip("no odx")
    r = client.get(f"/api/v1/can/odx/{oids[0]}/params/coded-type/count/summary")
    assert r.status_code == 200
    assert "coded_type_param_count" in r.get_json()


# ── Round 2040 ────────────────────────────────────────────────────────────────

def test_coverage_oldest_run_id(client):
    r = client.get("/api/v1/can/coverage/history/runs/oldest/id/value/summary")
    assert r.status_code == 200
    assert "oldest_run_id" in r.get_json()
