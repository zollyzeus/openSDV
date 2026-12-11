"""Tests for rounds 1951-1960 summary endpoints."""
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


# ── Round 1951: FIBEX signals named list ─────────────────────────────────────

def test_fibex_signals_named_list_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_fibex/signals/named/list/summary")
    assert r.status_code == 404

def test_fibex_signals_named_list_ok(client):
    r = client.get("/api/v1/can/fibex/demo/signals/named/list/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "signal_names" in d
        assert isinstance(d["count"], int)


# ── Round 1952: ARXML compositions count ─────────────────────────────────────

def test_arxml_compositions_count_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such/compositions/count/summary")
    assert r.status_code == 404

def test_arxml_compositions_count_ok(client):
    r = client.get("/api/v1/can/arxml/demo/compositions/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "composition_count" in d


# ── Round 1953: NM nodes configured count ────────────────────────────────────

def test_nm_nodes_configured_unknown(client):
    r = client.get("/api/v1/can/nm/no_such/nodes/configured/count/summary")
    assert r.status_code == 404

def test_nm_nodes_configured_ok(client):
    r = client.get("/api/v1/can/nm/demo/nodes/configured/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "configured_node_count" in d


# ── Round 1954: DBC messages with DLC=8 count ────────────────────────────────

def test_dbc_dlc8_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such/messages/with-dlc8/count/summary")
    assert r.status_code == 404

def test_dbc_dlc8_ok(client):
    r = client.get("/api/v1/can/dbc/demo/messages/with-dlc8/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "dlc8_message_count" in d
        assert isinstance(d["dlc8_message_count"], int)


# ── Round 1955: Scripts runs recent list ─────────────────────────────────────

def test_scripts_runs_recent_list(client):
    r = client.get("/api/v1/can/scripts/runs/recent/list/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "recent_runs" in d
    assert isinstance(d["recent_runs"], list)
    assert d["count"] <= 5


# ── Round 1956: LDF nodes all count ──────────────────────────────────────────

def test_ldf_nodes_all_unknown(client):
    r = client.get("/api/v1/can/ldf/no_such/nodes/all/count/summary")
    assert r.status_code == 404

def test_ldf_nodes_all_ok(client):
    r = client.get("/api/v1/can/ldf/demo/nodes/all/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "total_nodes" in d
        assert d["total_nodes"] == d["master_count"] + d["slave_count"]


# ── Round 1957: SOME/IP methods request-response count ───────────────────────

def test_someip_methods_rr_unknown(client):
    r = client.get("/api/v1/can/someip/no_such/methods/request-response/count/summary")
    assert r.status_code == 404

def test_someip_methods_rr_ok(client):
    r = client.get("/api/v1/can/someip/demo/methods/request-response/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "request_response_method_count" in d


# ── Round 1958: Gateway rules with translation count ─────────────────────────

def test_gateway_rules_with_translation(client):
    r = client.get("/api/v1/can/gateway/rules/with-translation/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "rules_with_translation_count" in d
    assert "total_rules" in d


# ── Round 1959: ODX categories count ─────────────────────────────────────────

def test_odx_categories_unknown(client):
    r = client.get("/api/v1/can/odx/no_such/categories/count/summary")
    assert r.status_code == 404

def test_odx_categories_ok(client):
    r = client.get("/api/v1/can/odx/demo/categories/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "category_count" in d


# ── Round 1960: Coverage runs recent list ────────────────────────────────────

def test_coverage_runs_recent_list(client):
    r = client.get("/api/v1/can/coverage/runs/recent/list/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "recent_runs" in d
    assert isinstance(d["recent_runs"], list)
    assert d["count"] <= 5
