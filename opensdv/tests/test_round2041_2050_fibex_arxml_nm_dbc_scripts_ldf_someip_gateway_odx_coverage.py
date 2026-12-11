"""Tests for API rounds 2041-2050."""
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


def test_fibex_pdus_coding_refs_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such/pdus/coding-refs/count/summary")
    assert r.status_code == 404

def test_fibex_pdus_coding_refs_ok(client):
    from opensdv.web.api_canoe import _get_fibexes
    fibexes = _get_fibexes()
    if not fibexes:
        pytest.skip("no fibex data")
    fid = next(iter(fibexes))
    r = client.get(f"/api/v1/can/fibex/{fid}/pdus/coding-refs/count/summary")
    assert r.status_code == 200
    assert "pdus_with_coding_ref_count" in r.get_json()

def test_arxml_port_interfaces_with_data_elements_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such/port-interfaces/with-data-elements/count/summary")
    assert r.status_code == 404

def test_arxml_port_interfaces_with_data_elements_ok(client):
    from opensdv.web.api_canoe import _arxml
    if not _arxml:
        pytest.skip("no arxml data")
    aid = next(iter(_arxml))
    r = client.get(f"/api/v1/can/arxml/{aid}/port-interfaces/with-data-elements/count/summary")
    assert r.status_code == 200
    assert "port_interfaces_with_data_elements_count" in r.get_json()

def test_nm_nodes_coord_cluster_unknown(client):
    r = client.get("/api/v1/can/nm/no_such/nodes/coord-cluster/count/summary")
    assert r.status_code == 404

def test_nm_nodes_coord_cluster_ok(client):
    from opensdv.web._nm_sessions import nm_sessions as _nm_sess
    if not _nm_sess:
        pytest.skip("no nm data")
    nid = next(iter(_nm_sess))
    r = client.get(f"/api/v1/can/nm/{nid}/nodes/coord-cluster/count/summary")
    assert r.status_code == 200
    assert "coord_cluster_node_count" in r.get_json()

def test_dbc_signals_byte_order_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such/signals/byte-order/value/summary")
    assert r.status_code == 404

def test_dbc_signals_byte_order_ok(client):
    from opensdv.web.api_canoe import dbcs
    if not dbcs.databases:
        pytest.skip("no dbc data")
    did = next(iter(dbcs.databases))
    r = client.get(f"/api/v1/can/dbc/{did}/signals/byte-order/value/summary")
    assert r.status_code == 200
    assert "byte_order_counts" in r.get_json()

def test_scripts_runs_recent_ids(client):
    r = client.get("/api/v1/can/scripts/runs/recent/ids/list/summary")
    assert r.status_code == 200
    j = r.get_json()
    assert "recent_run_ids" in j
    assert "count" in j

def test_ldf_signals_encoding_unknown(client):
    r = client.get("/api/v1/can/ldf/no_such/signals/encoding/count/summary")
    assert r.status_code == 404

def test_ldf_signals_encoding_ok(client):
    from opensdv.web.api_canoe import _get_ldfs
    ldfs = _get_ldfs()
    if not ldfs:
        pytest.skip("no ldf data")
    lid = next(iter(ldfs))
    r = client.get(f"/api/v1/can/ldf/{lid}/signals/encoding/count/summary")
    assert r.status_code == 200
    assert "signals_with_encoding_count" in r.get_json()

def test_someip_transports_unknown(client):
    r = client.get("/api/v1/can/someip/no_such/transports/count/summary")
    assert r.status_code == 404

def test_someip_transports_ok(client):
    from opensdv.web.api_canoe import _get_someip
    store = _get_someip()
    if not (hasattr(store, "get") and store):
        pytest.skip("no someip data")
    try:
        sid = next(iter(store))
    except (StopIteration, TypeError):
        pytest.skip("no someip data")
    r = client.get(f"/api/v1/can/someip/{sid}/transports/count/summary")
    assert r.status_code == 200
    assert "transport_count" in r.get_json()

def test_gateway_rules_all_list(client):
    r = client.get("/api/v1/can/gateway/rules/all/list/summary")
    assert r.status_code == 200
    j = r.get_json()
    assert "rules" in j
    assert "count" in j

def test_odx_unit_spec_unknown(client):
    r = client.get("/api/v1/can/odx/no_such/unit-spec/count/summary")
    assert r.status_code == 404

def test_odx_unit_spec_ok(client):
    from opensdv.web.api_canoe import _odx_store
    store = _odx_store()
    if not store:
        pytest.skip("no odx data")
    try:
        oid = next(iter(store))
    except (StopIteration, TypeError):
        pytest.skip("no odx data")
    r = client.get(f"/api/v1/can/odx/{oid}/unit-spec/count/summary")
    assert r.status_code == 200
    assert "unit_count" in r.get_json()

def test_coverage_history_newest_id(client):
    r = client.get("/api/v1/can/coverage/history/runs/newest/id/value/summary")
    assert r.status_code == 200
    j = r.get_json()
    assert "newest_run_id" in j
    assert "run_count" in j
