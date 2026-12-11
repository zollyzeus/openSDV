"""Tests for rounds 1941-1950 summary endpoints."""
import os
import pytest

os.environ.setdefault("OPENSDV_TEST_SETUP", "1")

from opensdv.web.app import create_app


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


# ── Round 1941: FIBEX coding groups count ─────────────────────────────────────

def test_fibex_coding_groups_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_fibex/coding-groups/count/summary")
    assert r.status_code == 404

def test_fibex_coding_groups_count_ok(client):
    app = create_app()
    with app.app_context():
        from opensdv.web.api_canoe import _get_fibexes
        fibexes = _get_fibexes()
    if not fibexes:
        pytest.skip("no fibex data")
    fid = next(iter(fibexes))
    r = client.get(f"/api/v1/can/fibex/{fid}/coding-groups/count/summary")
    assert r.status_code == 200
    assert "coding_group_count" in r.get_json()


# ── Round 1942: ARXML inter-runnable variables count ──────────────────────────

def test_arxml_inter_runnable_variables_count_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such/inter-runnable-variables/count/summary")
    assert r.status_code == 404

def test_arxml_inter_runnable_variables_count_ok(client):
    app = create_app()
    with app.app_context():
        from opensdv.web.api_canoe import _arxml
        arxml_map = _arxml
    if not arxml_map:
        pytest.skip("no arxml data")
    aid = next(iter(arxml_map))
    r = client.get(f"/api/v1/can/arxml/{aid}/inter-runnable-variables/count/summary")
    assert r.status_code == 200
    assert "inter_runnable_variable_count" in r.get_json()


# ── Round 1943: NM gateway nodes count ───────────────────────────────────────

def test_nm_gateway_nodes_count_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_nm/gateway-nodes/count/summary")
    assert r.status_code == 404

def test_nm_gateway_nodes_count_ok(client):
    from opensdv.web._nm_sessions import nm_sessions
    if not nm_sessions:
        pytest.skip("no nm sessions")
    nm_id = next(iter(nm_sessions))
    r = client.get(f"/api/v1/can/nm/{nm_id}/gateway-nodes/count/summary")
    assert r.status_code == 200
    assert "gateway_node_count" in r.get_json()


# ── Round 1944: DBC signals max bit-length value ──────────────────────────────

def test_dbc_signals_max_length_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_dbc/signals/max-length/value/summary")
    assert r.status_code == 404

def test_dbc_signals_max_length_ok(client):
    app = create_app()
    with app.app_context():
        from opensdv.web.api_canoe import dbcs
        dbs = dbcs.databases
    if not dbs:
        pytest.skip("no dbc data")
    dbc_id = next(iter(dbs))
    r = client.get(f"/api/v1/can/dbc/{dbc_id}/signals/max-length/value/summary")
    assert r.status_code == 200
    assert "max_signal_length_bits" in r.get_json()


# ── Round 1945: Scripts runs with errors count ────────────────────────────────

def test_scripts_runs_with_errors_count(client):
    r = client.get("/api/v1/can/scripts/runs/with-errors/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "runs_with_errors_count" in data
    assert "total_runs" in data


# ── Round 1946: LDF schedules count ──────────────────────────────────────────

def test_ldf_schedules_count_unknown(client):
    r = client.get("/api/v1/can/ldf/no_such_ldf/schedules/count/summary")
    assert r.status_code == 404

def test_ldf_schedules_count_ok(client):
    app = create_app()
    with app.app_context():
        from opensdv.web.api_canoe import _get_ldfs
        ldfs = _get_ldfs()
    if not ldfs:
        pytest.skip("no ldf data")
    ldf_id = next(iter(ldfs))
    r = client.get(f"/api/v1/can/ldf/{ldf_id}/schedules/count/summary")
    assert r.status_code == 200
    assert "schedule_count" in r.get_json()


# ── Round 1947: SOME/IP configurations count ─────────────────────────────────

def test_someip_configurations_count_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_sid/configurations/count/summary")
    assert r.status_code == 404


# ── Round 1948: Gateway rules with repack count ───────────────────────────────

def test_gateway_rules_with_repack_count(client):
    r = client.get("/api/v1/can/gateway/rules/with-repack/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "rules_with_repack_count" in data
    assert "total_rules" in data


# ── Round 1949: ODX inherited params count ───────────────────────────────────

def test_odx_inherited_params_count_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_odx/inherited-params/count/summary")
    assert r.status_code == 404


# ── Round 1950: Coverage history first run ID ────────────────────────────────

def test_coverage_history_first_run_id(client):
    r = client.get("/api/v1/can/coverage/history/runs/first/id/value/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "first_run_id" in data
    assert "run_count" in data
