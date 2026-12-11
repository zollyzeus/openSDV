"""Tests for API rounds 2021-2030."""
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


# Round 2021 — FIBEX cluster channel names list
def test_fibex_cluster_channel_names_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_fibex/cluster/channel-names/list/summary")
    assert r.status_code == 404

def test_fibex_cluster_channel_names_ok(client):
    from opensdv.web.api_canoe import _get_fibexes
    fids = list(_get_fibexes().keys())
    if not fids:
        pytest.skip("no fibex")
    r = client.get(f"/api/v1/can/fibex/{fids[0]}/cluster/channel-names/list/summary")
    assert r.status_code == 200
    assert "channel_names" in r.get_json()


# Round 2022 — ARXML connectors count
def test_arxml_connectors_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such/connectors/count/summary")
    assert r.status_code == 404

def test_arxml_connectors_ok(client):
    from opensdv.web.api_canoe import _arxml
    aids = list(_arxml.keys())
    if not aids:
        pytest.skip("no arxml")
    r = client.get(f"/api/v1/can/arxml/{aids[0]}/connectors/count/summary")
    assert r.status_code == 200
    assert "connector_count" in r.get_json()


# Round 2023 — NM bus-master count
def test_nm_bus_master_unknown(client):
    r = client.get("/api/v1/can/nm/no_such/bus-master/count/summary")
    assert r.status_code == 404


# Round 2024 — DBC messages extended ID names list
def test_dbc_extended_id_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such/messages/extended-id/names/list/summary")
    assert r.status_code == 404

def test_dbc_extended_id_ok(client):
    from opensdv.web.api_canoe import dbcs
    dids = list(dbcs.databases.keys())
    if not dids:
        pytest.skip("no dbc")
    r = client.get(f"/api/v1/can/dbc/{dids[0]}/messages/extended-id/names/list/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "extended_id_message_names" in d
    assert "count" in d


# Round 2025 — Scripts latest run error code
def test_scripts_latest_error_code(client):
    r = client.get("/api/v1/can/scripts/runs/latest/error-code/value/summary")
    assert r.status_code == 200
    assert "latest_error_code" in r.get_json()


# Round 2026 — LDF nodes attribute names list
def test_ldf_nodes_attribute_unknown(client):
    r = client.get("/api/v1/can/ldf/no_such/nodes/attribute/names/list/summary")
    assert r.status_code == 404

def test_ldf_nodes_attribute_ok(client):
    from opensdv.web.api_canoe import _get_ldfs
    lids = list(_get_ldfs().keys())
    if not lids:
        pytest.skip("no ldf")
    r = client.get(f"/api/v1/can/ldf/{lids[0]}/nodes/attribute/names/list/summary")
    assert r.status_code == 200
    assert "attribute_names" in r.get_json()


# Round 2027 — SOME/IP error-handling mode
def test_someip_error_handling_unknown(client):
    r = client.get("/api/v1/can/someip/no_such/error-handling/mode/value/summary")
    assert r.status_code == 404


# Round 2028 — Gateway rules with ETH count
def test_gateway_rules_with_eth(client):
    r = client.get("/api/v1/can/gateway/rules/with-eth/count/summary")
    assert r.status_code == 200
    assert "rules_with_eth_count" in r.get_json()


# Round 2029 — ODX complex params count
def test_odx_params_complex_unknown(client):
    r = client.get("/api/v1/can/odx/no_such/params/complex/count/summary")
    assert r.status_code == 404

def test_odx_params_complex_ok(client):
    from opensdv.web.api_canoe import _odx_store
    oids = list(_odx_store().keys()) if hasattr(_odx_store(), "keys") else []
    if not oids:
        pytest.skip("no odx")
    r = client.get(f"/api/v1/can/odx/{oids[0]}/params/complex/count/summary")
    assert r.status_code == 200
    assert "complex_param_count" in r.get_json()


# Round 2030 — Coverage total-passed value
def test_coverage_total_passed(client):
    r = client.get("/api/v1/can/coverage/history/runs/total-passed/value/summary")
    assert r.status_code == 200
    assert "total_passed_all_runs" in r.get_json()
