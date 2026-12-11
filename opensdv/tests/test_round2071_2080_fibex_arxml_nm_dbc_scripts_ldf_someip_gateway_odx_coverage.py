"""Tests for rounds 2071-2080 summary endpoints."""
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


# ── Round 2071: FIBEX codings count ────────────────────────────────────────────

def test_fibex_codings_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such/codings/count/summary")
    assert r.status_code == 404

def test_fibex_codings_ok(client):
    from opensdv.web import api_canoe as m
    class _C: pass
    class _F:
        codings = [_C(), _C(), _C(), _C()]
    fid = "__test_fibex_codings__"
    m._get_fibexes()[fid] = _F()
    r = client.get(f"/api/v1/can/fibex/{fid}/codings/count/summary")
    assert r.status_code == 200
    assert r.get_json()["coding_count"] == 4
    del m._get_fibexes()[fid]


# ── Round 2072: ARXML port-prototypes with-init-value count ───────────────────

def test_arxml_init_value_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such/port-prototypes/with-init-value/count/summary")
    assert r.status_code == 404

def test_arxml_init_value_ok(client):
    from opensdv.web import api_canoe as m
    class _NoXml:
        pass
    aid = "__test_arxml_initval__"
    m._arxml[aid] = _NoXml()
    r = client.get(f"/api/v1/can/arxml/{aid}/port-prototypes/with-init-value/count/summary")
    assert r.status_code == 200
    assert r.get_json()["port_prototypes_with_init_value_count"] == 0
    del m._arxml[aid]


# ── Round 2073: NM pnc-mappings count ──────────────────────────────────────────

def test_nm_pnc_mappings_unknown(client):
    r = client.get("/api/v1/can/nm/no_such/pnc-mappings/count/summary")
    assert r.status_code == 404


# ── Round 2074: DBC messages-with-no-receivers count ───────────────────────────

def test_dbc_no_receivers_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such/messages/no-receivers/count/summary")
    assert r.status_code == 404


# ── Round 2075: Scripts runs avg-duration-ms value ─────────────────────────────

def test_scripts_avg_duration_ms_ok(client):
    r = client.get("/api/v1/can/scripts/runs/avg-duration-ms/value/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "avg_duration_ms" in d
    assert "run_count" in d


# ── Round 2076: LIN nodes without-attributes count ─────────────────────────────

def test_lin_nodes_without_attributes_unknown(client):
    r = client.get("/api/v1/can/lin/no_such/nodes/without-attributes/count/summary")
    assert r.status_code == 404


# ── Round 2077: SOME/IP fields with-getter count ───────────────────────────────

def test_someip_fields_with_getter_unknown(client):
    r = client.get("/api/v1/can/someip/no_such/fields/with-getter/count/summary")
    assert r.status_code == 404

def test_someip_fields_with_getter_ok(client):
    from opensdv.web import api_canoe as m
    store = m._get_someip()
    sid = "__test_svc_getter__"
    store[sid] = {"fields": [{"has_getter": True}, {"has_getter": False}, {"has_getter": True}]}
    r = client.get(f"/api/v1/can/someip/{sid}/fields/with-getter/count/summary")
    assert r.status_code == 200
    assert r.get_json()["fields_with_getter_count"] == 2
    del store[sid]


# ── Round 2078: Gateway rules with-rate-limit count ────────────────────────────

def test_gateway_rate_limit_ok(client):
    r = client.get("/api/v1/can/gateway/rules/with-rate-limit/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "rules_with_rate_limit" in d
    assert "total_rules" in d


# ── Round 2079: ODX comparam-refs count ────────────────────────────────────────

def test_odx_comparam_refs_unknown(client):
    r = client.get("/api/v1/can/odx/no_such/comparam-refs/count/summary")
    assert r.status_code == 404


# ── Round 2080: Coverage history total-skipped value ───────────────────────────

def test_coverage_total_skipped_ok(client):
    r = client.get("/api/v1/can/coverage/history/total-skipped/value/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "total_skipped" in d
    assert "run_count" in d
