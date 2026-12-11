"""Tests for API rounds 1911-1920."""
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


# ── Round 1911: FIBEX PDUs with signal instances count ───────────────────────

def test_fibex_pdus_with_signal_instances_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such/pdus/with-signal-instances/count/summary")
    assert r.status_code == 404

def test_fibex_pdus_with_signal_instances_ok(client):
    from opensdv.web.api_canoe import _get_fibexes
    fxs = _get_fibexes()
    if not fxs:
        pytest.skip("no fibex data")
    fid = next(iter(fxs))
    r = client.get(f"/api/v1/can/fibex/{fid}/pdus/with-signal-instances/count/summary")
    assert r.status_code == 200
    assert "pdus_with_signal_instances" in r.get_json()


# ── Round 1912: ARXML SWCs with P-ports count ────────────────────────────────

def test_arxml_swcs_with_p_ports_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such/swcs/with-p-ports/count/summary")
    assert r.status_code == 404

def test_arxml_swcs_with_p_ports_ok(client):
    from opensdv.web.api_canoe import _arxml
    if not _arxml:
        pytest.skip("no arxml data")
    aid = next(iter(_arxml))
    r = client.get(f"/api/v1/can/arxml/{aid}/swcs/with-p-ports/count/summary")
    assert r.status_code == 200
    assert "swcs_with_p_ports" in r.get_json()


# ── Round 1913: NM nodes wakeup-capable count ────────────────────────────────

def test_nm_nodes_wakeup_capable_unknown(client):
    r = client.get("/api/v1/can/nm/no_such/nodes/wakeup-capable/count/summary")
    assert r.status_code == 404

def test_nm_nodes_wakeup_capable_ok(client):
    from opensdv.web._nm_sessions import nm_sessions as _nm_sess
    if not _nm_sess:
        pytest.skip("no nm data")
    nid = next(iter(_nm_sess))
    r = client.get(f"/api/v1/can/nm/{nid}/nodes/wakeup-capable/count/summary")
    assert r.status_code == 200
    assert "wakeup_capable_node_count" in r.get_json()


# ── Round 1914: DBC signals with offset count ────────────────────────────────

def test_dbc_signals_with_offset_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such/signals/with-offset/count/summary")
    assert r.status_code == 404

def test_dbc_signals_with_offset_ok(client):
    from opensdv.web.api_canoe import dbcs
    if not dbcs.databases:
        pytest.skip("no dbc data")
    did = next(iter(dbcs.databases))
    r = client.get(f"/api/v1/can/dbc/{did}/signals/with-offset/count/summary")
    assert r.status_code == 200
    assert "signals_with_nonzero_offset" in r.get_json()


# ── Round 1915: Scripts runs with warnings count ─────────────────────────────

def test_scripts_runs_with_warnings(client):
    r = client.get("/api/v1/can/scripts/runs/with-warnings/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "runs_with_warnings" in data
    assert "total_runs" in data


# ── Round 1916: LDF event-triggered frame names list ─────────────────────────

def test_ldf_event_triggered_frame_names_unknown(client):
    r = client.get("/api/v1/can/ldf/no_such/frames/event-triggered/names/list/summary")
    assert r.status_code == 404

def test_ldf_event_triggered_frame_names_ok(client):
    from opensdv.web.api_canoe import _get_ldfs
    ldfs = _get_ldfs()
    if not ldfs:
        pytest.skip("no ldf data")
    lid = next(iter(ldfs))
    r = client.get(f"/api/v1/can/ldf/{lid}/frames/event-triggered/names/list/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "event_triggered_frame_names" in data
    assert "count" in data


# ── Round 1917: SOME/IP methods UDP-only count ───────────────────────────────

def test_someip_udp_only_methods_unknown(client):
    r = client.get("/api/v1/can/someip/no_such/methods/udp-only/count/summary")
    assert r.status_code == 404

def test_someip_udp_only_methods_ok(client):
    from opensdv.web.api_canoe import _get_someip
    store = _get_someip()
    sids = list(store.keys()) if hasattr(store, "keys") else []
    if not sids:
        pytest.skip("no someip data")
    r = client.get(f"/api/v1/can/someip/{sids[0]}/methods/udp-only/count/summary")
    assert r.status_code == 200
    assert "udp_only_method_count" in r.get_json()


# ── Round 1918: Gateway rules without filter total count ─────────────────────

def test_gateway_rules_without_filter_total(client):
    r = client.get("/api/v1/can/gateway/rules/without-filter/total/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "rules_without_filter_count" in data
    assert "total_rules" in data


# ── Round 1919: ODX services request-params names list ───────────────────────

def test_odx_services_request_params_names_unknown(client):
    r = client.get("/api/v1/can/odx/no_such/services/request-params/names/list/summary")
    assert r.status_code == 404

def test_odx_services_request_params_names_ok(client):
    from opensdv.web.api_canoe import _odx_store
    store = _odx_store()
    ids = list(store.keys()) if hasattr(store, "keys") else []
    if not ids:
        pytest.skip("no odx data")
    r = client.get(f"/api/v1/can/odx/{ids[0]}/services/request-params/names/list/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "request_param_names" in data
    assert "count" in data


# ── Round 1920: Coverage history stddev pass-rate ────────────────────────────

def test_coverage_stddev_pass_rate(client):
    r = client.get("/api/v1/can/coverage/history/runs/stddev-pass-rate/value/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "stddev_pass_rate" in data
    assert "run_count" in data
