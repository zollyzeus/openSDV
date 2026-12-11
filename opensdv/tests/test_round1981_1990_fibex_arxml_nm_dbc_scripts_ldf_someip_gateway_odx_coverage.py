"""Tests for API rounds 1981-1990."""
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


# 1981 — FIBEX frames with timeout count
def test_fibex_frames_with_timeout_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such/frames/with-timeout/count/summary")
    assert r.status_code == 404

def test_fibex_frames_with_timeout_known(client):
    from opensdv.web.api_canoe import _get_fibexes
    fibexes = _get_fibexes()
    if not fibexes:
        pytest.skip("no fibex data")
    fid = next(iter(fibexes))
    r = client.get(f"/api/v1/can/fibex/{fid}/frames/with-timeout/count/summary")
    assert r.status_code == 200
    assert "frames_with_timeout_count" in r.get_json()


# 1982 — ARXML SWCs with data-receive-error handler count
def test_arxml_swcs_data_receive_error_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such/swcs/with-data-receive-error/count/summary")
    assert r.status_code == 404

def test_arxml_swcs_data_receive_error_known(client):
    from opensdv.web.api_canoe import _arxml
    if not _arxml:
        pytest.skip("no arxml data")
    aid = next(iter(_arxml))
    r = client.get(f"/api/v1/can/arxml/{aid}/swcs/with-data-receive-error/count/summary")
    assert r.status_code == 200
    assert "swcs_with_data_receive_error_count" in r.get_json()


# 1983 — NM wakeup-capable nodes count
def test_nm_wakeup_nodes_unknown(client):
    r = client.get("/api/v1/can/nm/no_such/nodes/wakeup/count/summary")
    assert r.status_code == 404

def test_nm_wakeup_nodes_known(client):
    from opensdv.web._nm_sessions import nm_sessions
    if not nm_sessions:
        pytest.skip("no nm data")
    nid = next(iter(nm_sessions))
    r = client.get(f"/api/v1/can/nm/{nid}/nodes/wakeup/count/summary")
    assert r.status_code == 200
    assert "wakeup_capable_node_count" in r.get_json()


# 1984 — DBC signals with value table count
def test_dbc_signals_value_table_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such/signals/with-value-table/count/summary")
    assert r.status_code == 404

def test_dbc_signals_value_table_known(client):
    from opensdv.web.api_canoe import dbcs
    if not dbcs.databases:
        pytest.skip("no dbc data")
    did = next(iter(dbcs.databases))
    r = client.get(f"/api/v1/can/dbc/{did}/signals/with-value-table/count/summary")
    assert r.status_code == 200
    assert "signals_with_value_table_count" in r.get_json()


# 1985 — Scripts latest run status value
def test_scripts_latest_status(client):
    r = client.get("/api/v1/can/scripts/runs/latest/status/value/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "latest_status" in data
    assert "run_count" in data


# 1986 — LDF slaves with fault-state count
def test_ldf_slaves_fault_state_unknown(client):
    r = client.get("/api/v1/can/ldf/no_such/slaves/with-fault-state/count/summary")
    assert r.status_code == 404

def test_ldf_slaves_fault_state_known(client):
    from opensdv.web.api_canoe import _get_ldfs
    ldfs = _get_ldfs()
    if not ldfs:
        pytest.skip("no ldf data")
    lid = next(iter(ldfs))
    r = client.get(f"/api/v1/can/ldf/{lid}/slaves/with-fault-state/count/summary")
    assert r.status_code == 200
    assert "slaves_with_fault_state_count" in r.get_json()


# 1987 — SOME/IP methods with fire-and-forget count
def test_someip_fire_forget_unknown(client):
    r = client.get("/api/v1/can/someip/no_such/methods/with-fire-forget/count/summary")
    assert r.status_code == 404

def test_someip_fire_forget_known(client):
    from opensdv.web.api_canoe import _get_someip
    store = _get_someip()
    if not store or not hasattr(store, "list") or not list(store.list() if callable(getattr(store, "list", None)) else []):
        pytest.skip("no someip data")
    sids = list(store.list()) if hasattr(store, "list") else []
    if not sids:
        pytest.skip("no someip services")
    r = client.get(f"/api/v1/can/someip/{sids[0]}/methods/with-fire-forget/count/summary")
    assert r.status_code == 200
    assert "methods_with_fire_forget_count" in r.get_json()


# 1988 — Gateway rules with VLAN count
def test_gateway_rules_with_vlan(client):
    r = client.get("/api/v1/can/gateway/rules/with-vlan/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "rules_with_vlan_count" in data
    assert "total_rules" in data


# 1989 — ODX services with subfunction count
def test_odx_services_with_subfunction_unknown(client):
    r = client.get("/api/v1/can/odx/no_such/services/with-subfunction/count/summary")
    assert r.status_code == 404

def test_odx_services_with_subfunction_known(client):
    from opensdv.web.api_canoe import _odx_store
    store = _odx_store()
    ids = list(store.list_ids()) if hasattr(store, "list_ids") else []
    if not ids:
        pytest.skip("no odx data")
    r = client.get(f"/api/v1/can/odx/{ids[0]}/services/with-subfunction/count/summary")
    assert r.status_code == 200
    assert "services_with_subfunction_count" in r.get_json()


# 1990 — Coverage latest run failed tests count
def test_coverage_latest_failed_tests(client):
    r = client.get("/api/v1/can/coverage/history/runs/latest/failed-tests/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "latest_failed_count" in data
    assert "run_count" in data
