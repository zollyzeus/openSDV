"""Tests for rounds 2081-2090 summary endpoints."""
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


# ── Round 2081: FIBEX data-types count ─────────────────────────────────────────

def test_fibex_data_types_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such/data-types/count/summary")
    assert r.status_code == 404

def test_fibex_data_types_ok(client):
    from opensdv.web import api_canoe as m
    class _T: pass
    class _F:
        data_types = [_T(), _T()]
    fid = "__test_fibex_dtypes__"
    m._get_fibexes()[fid] = _F()
    r = client.get(f"/api/v1/can/fibex/{fid}/data-types/count/summary")
    assert r.status_code == 200
    assert r.get_json()["data_type_count"] == 2
    del m._get_fibexes()[fid]


# ── Round 2082: ARXML calibration-parameter-values count ──────────────────────

def test_arxml_calib_param_values_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such/calibration-parameter-values/count/summary")
    assert r.status_code == 404

def test_arxml_calib_param_values_ok(client):
    from opensdv.web import api_canoe as m
    class _NoXml:
        pass
    aid = "__test_arxml_calib__"
    m._arxml[aid] = _NoXml()
    r = client.get(f"/api/v1/can/arxml/{aid}/calibration-parameter-values/count/summary")
    assert r.status_code == 200
    assert r.get_json()["calibration_parameter_value_count"] == 0
    del m._arxml[aid]


# ── Round 2083: NM coordinator-id value ────────────────────────────────────────

def test_nm_coordinator_id_unknown(client):
    r = client.get("/api/v1/can/nm/no_such/coordinator-id/value/summary")
    assert r.status_code == 404


# ── Round 2084: DBC messages with-send-type count ──────────────────────────────

def test_dbc_with_send_type_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such/messages/with-send-type/count/summary")
    assert r.status_code == 404


# ── Round 2085: Scripts runs with-breakpoint count ─────────────────────────────

def test_scripts_with_breakpoint_ok(client):
    r = client.get("/api/v1/can/scripts/runs/with-breakpoint/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "runs_with_breakpoint_count" in d
    assert "run_count" in d


# ── Round 2086: LIN signals encoding-types count ───────────────────────────────

def test_lin_encoding_types_unknown(client):
    r = client.get("/api/v1/can/lin/no_such/signals/encoding-types/count/summary")
    assert r.status_code == 404


# ── Round 2087: SOME/IP methods with-input-params count ────────────────────────

def test_someip_input_params_unknown(client):
    r = client.get("/api/v1/can/someip/no_such/methods/with-input-params/count/summary")
    assert r.status_code == 404

def test_someip_input_params_ok(client):
    from opensdv.web import api_canoe as m
    store = m._get_someip()
    sid = "__test_svc_inparams__"
    store[sid] = {"methods": [{"input_params": ["a"]}, {"input_params": []}]}
    r = client.get(f"/api/v1/can/someip/{sid}/methods/with-input-params/count/summary")
    assert r.status_code == 200
    assert r.get_json()["methods_with_input_params_count"] == 1
    del store[sid]


# ── Round 2088: Gateway rules last-triggered value ─────────────────────────────

def test_gateway_last_triggered_ok(client):
    r = client.get("/api/v1/can/gateway/rules/last-triggered/value/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "last_triggered" in d
    assert "total_rules" in d


# ── Round 2089: ODX diag-comm-refs count ───────────────────────────────────────

def test_odx_diag_comm_refs_unknown(client):
    r = client.get("/api/v1/can/odx/no_such/diag-comm-refs/count/summary")
    assert r.status_code == 404


# ── Round 2090: Coverage history max-pass-rate value ───────────────────────────

def test_coverage_max_pass_rate_ok(client):
    r = client.get("/api/v1/can/coverage/history/max-pass-rate/value/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "max_pass_rate" in d
    assert "run_count" in d
