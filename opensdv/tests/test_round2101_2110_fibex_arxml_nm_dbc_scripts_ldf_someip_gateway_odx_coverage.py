"""Tests for rounds 2101-2110 summary endpoints."""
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


# ── Round 2101: FIBEX controllers count ────────────────────────────────────────

def test_fibex_controllers_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such/controllers/count/summary")
    assert r.status_code == 404

def test_fibex_controllers_ok(client):
    from opensdv.web import api_canoe as m
    class _Ctl: pass
    class _F:
        controllers = [_Ctl(), _Ctl(), _Ctl()]
    fid = "__test_fibex_ctl__"
    m._get_fibexes()[fid] = _F()
    r = client.get(f"/api/v1/can/fibex/{fid}/controllers/count/summary")
    assert r.status_code == 200
    assert r.get_json()["controller_count"] == 3
    del m._get_fibexes()[fid]


# ── Round 2102: ARXML compu-scales count ───────────────────────────────────────

def test_arxml_compu_scales_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such/compu-scales/count/summary")
    assert r.status_code == 404

def test_arxml_compu_scales_ok(client):
    from opensdv.web import api_canoe as m
    class _NoXml:
        pass
    aid = "__test_arxml_cscale__"
    m._arxml[aid] = _NoXml()
    r = client.get(f"/api/v1/can/arxml/{aid}/compu-scales/count/summary")
    assert r.status_code == 200
    assert r.get_json()["compu_scale_count"] == 0
    del m._arxml[aid]


# ── Round 2103: NM nodes tx-enabled count ──────────────────────────────────────

def test_nm_tx_enabled_unknown(client):
    r = client.get("/api/v1/can/nm/no_such/nodes/tx-enabled/count/summary")
    assert r.status_code == 404


# ── Round 2104: DBC messages with-j1939-pgn count ──────────────────────────────

def test_dbc_j1939_pgn_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such/messages/with-j1939-pgn/count/summary")
    assert r.status_code == 404


# ── Round 2105: Scripts runs with-assertion-failures count ────────────────────

def test_scripts_assertion_failures_ok(client):
    r = client.get("/api/v1/can/scripts/runs/with-assertion-failures/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "runs_with_assertion_failures_count" in d
    assert "run_count" in d


# ── Round 2106: LIN signals ascii-encoded count ────────────────────────────────

def test_lin_ascii_encoded_unknown(client):
    r = client.get("/api/v1/can/lin/no_such/signals/ascii-encoded/count/summary")
    assert r.status_code == 404


# ── Round 2107: SOME/IP events with-field count ────────────────────────────────

def test_someip_field_events_unknown(client):
    r = client.get("/api/v1/can/someip/no_such/events/with-field/count/summary")
    assert r.status_code == 404

def test_someip_field_events_ok(client):
    from opensdv.web import api_canoe as m
    store = m._get_someip()
    sid = "__test_svc_fieldevt__"
    store[sid] = {"events": [{"is_field": True}, {"is_field": False}]}
    r = client.get(f"/api/v1/can/someip/{sid}/events/with-field/count/summary")
    assert r.status_code == 200
    assert r.get_json()["field_backed_event_count"] == 1
    del store[sid]


# ── Round 2108: Gateway rules with-ethernet-dest count ─────────────────────────

def test_gateway_ethernet_dest_ok(client):
    r = client.get("/api/v1/can/gateway/rules/with-ethernet-dest/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "rules_with_ethernet_dest" in d
    assert "total_rules" in d


# ── Round 2109: ODX ecu-variant-patterns count ─────────────────────────────────

def test_odx_variant_patterns_unknown(client):
    r = client.get("/api/v1/can/odx/no_such/ecu-variant-patterns/count/summary")
    assert r.status_code == 404


# ── Round 2110: Coverage history total-aborted value ───────────────────────────

def test_coverage_total_aborted_ok(client):
    r = client.get("/api/v1/can/coverage/history/total-aborted/value/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "total_aborted" in d
    assert "run_count" in d
