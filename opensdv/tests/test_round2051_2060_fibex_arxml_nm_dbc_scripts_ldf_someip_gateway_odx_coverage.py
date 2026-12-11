"""Tests for rounds 2051-2060 summary endpoints."""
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


# ── Round 2051: FIBEX all signals total count ─────────────────────────────────

def test_fibex_signals_all_total_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such/signals/all/total-count/summary")
    assert r.status_code == 404

def test_fibex_signals_all_total_count_ok(client):
    from opensdv.web import api_canoe as m
    class _Sig: pass
    class _F:
        signals = [_Sig(), _Sig(), _Sig()]
    fid = "__test_fibex_sig_total__"
    m._get_fibexes()[fid] = _F()
    r = client.get(f"/api/v1/can/fibex/{fid}/signals/all/total-count/summary")
    assert r.status_code == 200
    assert r.get_json()["total_signal_count"] == 3
    del m._get_fibexes()[fid]


# ── Round 2052: ARXML data-constraints count ──────────────────────────────────

def test_arxml_data_constraints_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such/data-constraints/count/summary")
    assert r.status_code == 404

def test_arxml_data_constraints_ok(client):
    from opensdv.web import api_canoe as m
    # Use a mock object that is not None but has no findall → returns 0
    class _NoXml:
        pass
    aid = "__test_arxml_dc__"
    m._arxml[aid] = _NoXml()
    r = client.get(f"/api/v1/can/arxml/{aid}/data-constraints/count/summary")
    assert r.status_code == 200
    assert r.get_json()["data_constraint_count"] == 0
    del m._arxml[aid]


# ── Round 2053: NM nodes sleep-ready count ────────────────────────────────────

def test_nm_sleep_ready_unknown(client):
    r = client.get("/api/v1/can/nm/no_such/nodes/sleep-ready/count/summary")
    assert r.status_code == 404


# ── Round 2054: DBC signals signed count ─────────────────────────────────────

def test_dbc_signals_signed_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such/signals/signed/count/summary")
    assert r.status_code == 404


# ── Round 2055: Scripts runs avg step-count ───────────────────────────────────

def test_scripts_avg_step_count_ok(client):
    r = client.get("/api/v1/can/scripts/runs/avg-step-count/value/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "avg_step_count" in d
    assert "run_count" in d


# ── Round 2056: LDF unconditional frames publisher names list ─────────────────

def test_ldf_unconditional_publisher_names_unknown(client):
    r = client.get("/api/v1/can/ldf/no_such/unconditional-frames/publisher/names/list/summary")
    assert r.status_code == 404


# ── Round 2057: SOME/IP serialization technology value ───────────────────────

def test_someip_serialization_unknown(client):
    r = client.get("/api/v1/can/someip/no_such/serialization/technology/value/summary")
    assert r.status_code == 404

def test_someip_serialization_ok(client):
    from opensdv.web import api_canoe as m
    store = m._get_someip()
    sid = "__test_svc_serial__"
    store[sid] = {"serialization": "SOME/IP-SD"}
    r = client.get(f"/api/v1/can/someip/{sid}/serialization/technology/value/summary")
    assert r.status_code == 200
    assert r.get_json()["serialization_technology"] == "SOME/IP-SD"
    del store[sid]


# ── Round 2058: Gateway rules with-ip-filter count ───────────────────────────

def test_gateway_ip_filter_count_ok(client):
    r = client.get("/api/v1/can/gateway/rules/with-ip-filter/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "rules_with_ip_filter" in d
    assert "total_rules" in d


# ── Round 2059: ODX muxed-params count ───────────────────────────────────────

def test_odx_muxed_params_unknown(client):
    r = client.get("/api/v1/can/odx/no_such/muxed-params/count/summary")
    assert r.status_code == 404


# ── Round 2060: Coverage history runs all total count ────────────────────────

def test_coverage_all_total_count_ok(client):
    r = client.get("/api/v1/can/coverage/history/runs/all/total-count/summary")
    assert r.status_code == 200
    assert "total_run_count" in r.get_json()
