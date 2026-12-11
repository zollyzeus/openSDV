"""Tests for rounds 1871-1880 summary endpoints."""
import os
import pytest

os.environ.setdefault("OPENSDV_TEST_SETUP", "1")


@pytest.fixture()
def client():
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# 1871 - FIBEX frames without PDU
def test_fibex_frames_without_pdu_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such/frames/without-pdu/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()

def test_fibex_frames_without_pdu_ok(client, monkeypatch):
    from opensdv.web import api_canoe
    class FakeFibex:
        frames = []
    monkeypatch.setattr(api_canoe, "_get_fibexes", lambda: {"fx1": FakeFibex()})
    r = client.get("/api/v1/can/fibex/fx1/frames/without-pdu/count/summary")
    assert r.status_code == 200
    assert "frames_without_pdu" in r.get_json()


# 1872 - ARXML SWCs with runnables
def test_arxml_swcs_with_runnables_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such/swcs/with-runnables/count/summary")
    assert r.status_code == 404

def test_arxml_swcs_with_runnables_ok(client, monkeypatch):
    from opensdv.web import api_canoe
    class FakeSwc:
        runnables = ["run1"]
    class FakeAr:
        swcs = [FakeSwc()]
    monkeypatch.setattr(api_canoe, "_arxml", {"ar1": FakeAr()})
    r = client.get("/api/v1/can/arxml/ar1/swcs/with-runnables/count/summary")
    assert r.status_code == 200
    assert r.get_json()["swcs_with_runnables"] == 1


# 1873 - NM nodes with PNC
def test_nm_nodes_with_pnc_unknown(client):
    r = client.get("/api/v1/can/nm/no_such/nodes/with-pnc/count/summary")
    assert r.status_code == 404


# 1874 - DBC signals with non-unit factor
def test_dbc_signals_with_factor_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such/signals/with-factor/count/summary")
    assert r.status_code == 404


# 1875 - Scripts total pass count
def test_scripts_total_pass_count(client):
    r = client.get("/api/v1/can/scripts/total-pass/count/summary")
    assert r.status_code == 200
    assert "total_pass_count" in r.get_json()


# 1876 - LIN node attributes
def test_lin_node_attributes_unknown(client):
    r = client.get("/api/v1/can/lin/no_such/node-attributes/count/summary")
    assert r.status_code == 404

def test_lin_node_attributes_ok(client, monkeypatch):
    from opensdv.web import api_canoe
    class FakeLdf:
        node_attributes = ["a", "b"]
    monkeypatch.setattr(api_canoe, "_get_ldfs", lambda: {"ldf1": FakeLdf()})
    r = client.get("/api/v1/can/lin/ldf1/node-attributes/count/summary")
    assert r.status_code == 200
    assert r.get_json()["node_attribute_count"] == 2


# 1877 - SOME/IP offered instances
def test_someip_offered_instances_unknown(client):
    r = client.get("/api/v1/can/someip/no_such/offered-instances/count/summary")
    assert r.status_code == 404


# 1878 - Gateway rules with logging list
def test_gateway_rules_with_logging_list(client):
    r = client.get("/api/v1/can/gateway/rules/with-logging/list/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "rules_with_logging" in d
    assert "count" in d


# 1879 - ODX param groups
def test_odx_param_groups_unknown(client):
    r = client.get("/api/v1/can/odx/no_such/param-groups/count/summary")
    assert r.status_code == 404


# 1880 - Coverage min failed
def test_coverage_min_failed_value(client):
    r = client.get("/api/v1/can/coverage/history/runs/min-failed/value/summary")
    assert r.status_code == 200
    assert "min_failed" in r.get_json()
