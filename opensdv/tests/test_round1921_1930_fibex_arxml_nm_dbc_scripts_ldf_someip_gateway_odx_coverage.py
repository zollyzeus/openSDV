"""Tests for API rounds 1921-1930."""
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


# ── Round 1921 ────────────────────────────────────────────────────────────────

def test_fibex_channels_named_list_unknown(client):
    r = client.get("/api/v1/can/fibex/no-such/channels/named/list/summary")
    assert r.status_code == 404

def test_fibex_channels_named_list_ok(client):
    app = create_app()
    from opensdv.web import api_canoe as m
    fids = list(m._get_fibexes().keys())
    if not fids:
        pytest.skip("no fibex")
    r = client.get(f"/api/v1/can/fibex/{fids[0]}/channels/named/list/summary")
    assert r.status_code == 200
    assert "channel_names" in r.get_json()


# ── Round 1922 ────────────────────────────────────────────────────────────────

def test_arxml_swcs_with_multiple_ports_unknown(client):
    r = client.get("/api/v1/can/arxml/no-such/swcs/with-multiple-ports/count/summary")
    assert r.status_code == 404

def test_arxml_swcs_with_multiple_ports_ok(client):
    from opensdv.web import api_canoe as m
    aids = list(m._arxml.keys())
    if not aids:
        pytest.skip("no arxml")
    r = client.get(f"/api/v1/can/arxml/{aids[0]}/swcs/with-multiple-ports/count/summary")
    assert r.status_code == 200
    assert "swcs_with_multiple_ports" in r.get_json()


# ── Round 1923 ────────────────────────────────────────────────────────────────

def test_nm_nodes_with_nm_coord_unknown(client):
    r = client.get("/api/v1/can/nm/no-such/nodes/with-nm-coord/count/summary")
    assert r.status_code == 404

def test_nm_nodes_with_nm_coord_ok(client):
    from opensdv.web._nm_sessions import nm_sessions
    if not nm_sessions:
        pytest.skip("no nm")
    nm_id = next(iter(nm_sessions))
    r = client.get(f"/api/v1/can/nm/{nm_id}/nodes/with-nm-coord/count/summary")
    assert r.status_code == 200
    assert "nodes_with_nm_coord_count" in r.get_json()


# ── Round 1924 ────────────────────────────────────────────────────────────────

def test_dbc_signals_with_comment_unknown(client):
    r = client.get("/api/v1/can/dbc/no-such/signals/with-comment/count/summary")
    assert r.status_code == 404

def test_dbc_signals_with_comment_ok(client):
    from opensdv.web import api_canoe as m
    dids = list(m.dbcs.databases.keys()) if hasattr(m.dbcs, "databases") else []
    if not dids:
        pytest.skip("no dbc")
    r = client.get(f"/api/v1/can/dbc/{dids[0]}/signals/with-comment/count/summary")
    assert r.status_code == 200
    assert "signals_with_comment_count" in r.get_json()


# ── Round 1925 ────────────────────────────────────────────────────────────────

def test_scripts_runs_no_warning_count(client):
    r = client.get("/api/v1/can/scripts/runs/no-warning/count/summary")
    assert r.status_code == 200
    j = r.get_json()
    assert "no_warning_run_count" in j
    assert "total_runs" in j


# ── Round 1926 ────────────────────────────────────────────────────────────────

def test_ldf_frames_with_publisher_unknown(client):
    r = client.get("/api/v1/can/ldf/no-such/frames/with-publisher/count/summary")
    assert r.status_code == 404

def test_ldf_frames_with_publisher_ok(client):
    from opensdv.web import api_canoe as m
    lids = list(m._get_ldfs().keys())
    if not lids:
        pytest.skip("no ldf")
    r = client.get(f"/api/v1/can/ldf/{lids[0]}/frames/with-publisher/count/summary")
    assert r.status_code == 200
    assert "frames_with_publisher_count" in r.get_json()


# ── Round 1927 ────────────────────────────────────────────────────────────────

def test_someip_methods_reliable_list_unknown(client):
    r = client.get("/api/v1/can/someip/no-such/methods/reliable/list/summary")
    assert r.status_code == 404

def test_someip_methods_reliable_list_ok(client):
    from opensdv.web import api_canoe as m
    store = m._get_someip()
    sids = list(store.keys()) if hasattr(store, "keys") else []
    if not sids:
        pytest.skip("no someip")
    r = client.get(f"/api/v1/can/someip/{sids[0]}/methods/reliable/list/summary")
    assert r.status_code == 200
    assert "reliable_method_names" in r.get_json()


# ── Round 1928 ────────────────────────────────────────────────────────────────

def test_gateway_rules_with_transform_count(client):
    r = client.get("/api/v1/can/gateway/rules/with-transform/count/summary")
    assert r.status_code == 200
    j = r.get_json()
    assert "rules_with_transform_count" in j
    assert "total_rules" in j


# ── Round 1929 ────────────────────────────────────────────────────────────────

def test_odx_diag_services_count_unknown(client):
    r = client.get("/api/v1/can/odx/no-such/diag-services/count/summary")
    assert r.status_code == 404

def test_odx_diag_services_count_ok(client):
    from opensdv.web import api_canoe as m
    store = m._odx_store()
    oids = list(store.keys()) if hasattr(store, "keys") else []
    if not oids:
        pytest.skip("no odx")
    r = client.get(f"/api/v1/can/odx/{oids[0]}/diag-services/count/summary")
    assert r.status_code == 200
    assert "diag_service_count" in r.get_json()


# ── Round 1930 ────────────────────────────────────────────────────────────────

def test_coverage_history_runs_zero_pass_rate_count(client):
    r = client.get("/api/v1/can/coverage/history/runs/zero-pass-rate/count/summary")
    assert r.status_code == 200
    j = r.get_json()
    assert "zero_pass_rate_run_count" in j
    assert "total_runs" in j
