"""Tests for rounds 2001-2010 summary endpoints."""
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


# ── Round 2001: FIBEX frames with triggering names list ───────────────────────

def test_fibex_frames_with_triggering_names_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_fibex/frames/with-triggering/names/list/summary")
    assert r.status_code == 404

def test_fibex_frames_with_triggering_names_ok(client):
    from opensdv.web.api_canoe import _get_fibexes
    fibexes = _get_fibexes()
    if not fibexes:
        pytest.skip("no fibex data")
    fid = next(iter(fibexes))
    r = client.get(f"/api/v1/can/fibex/{fid}/frames/with-triggering/names/list/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "frame_triggering_names" in d
    assert "count" in d


# ── Round 2002: ARXML implementation data types count ─────────────────────────

def test_arxml_impl_data_types_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_arxml/implementation-data-types/count/summary")
    assert r.status_code == 404

def test_arxml_impl_data_types_ok(client):
    from opensdv.web.api_canoe import _arxml
    if not _arxml:
        pytest.skip("no arxml data")
    aid = next(iter(_arxml))
    r = client.get(f"/api/v1/can/arxml/{aid}/implementation-data-types/count/summary")
    assert r.status_code == 200
    assert "implementation_data_type_count" in r.get_json()


# ── Round 2003: NM nodes with busoff count ────────────────────────────────────

def test_nm_nodes_busoff_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_nm/nodes/with-busoff/count/summary")
    assert r.status_code == 404

def test_nm_nodes_busoff_ok(client):
    from opensdv.web._nm_sessions import nm_sessions
    if not nm_sessions:
        pytest.skip("no nm data")
    nm_id = next(iter(nm_sessions))
    r = client.get(f"/api/v1/can/nm/{nm_id}/nodes/with-busoff/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "nodes_with_busoff_count" in d


# ── Round 2004: DBC messages with PGN count ───────────────────────────────────

def test_dbc_messages_with_pgn_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_dbc/messages/with-pgn/count/summary")
    assert r.status_code == 404

def test_dbc_messages_with_pgn_ok(client):
    from opensdv.web.api_canoe import dbcs
    if not dbcs.databases:
        pytest.skip("no dbc data")
    dbc_id = next(iter(dbcs.databases))
    r = client.get(f"/api/v1/can/dbc/{dbc_id}/messages/with-pgn/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "messages_with_pgn_count" in d
    assert "total_messages" in d


# ── Round 2005: Scripts runs with steps count ─────────────────────────────────

def test_scripts_runs_with_steps_ok(client):
    r = client.get("/api/v1/can/scripts/runs/with-steps/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "runs_with_steps_count" in d
    assert "total_runs" in d


# ── Round 2006: LDF master frame time value ───────────────────────────────────

def test_ldf_master_frame_time_unknown(client):
    r = client.get("/api/v1/can/ldf/no_such_ldf/master/frame-time/value/summary")
    assert r.status_code == 404

def test_ldf_master_frame_time_ok(client):
    from opensdv.web.api_canoe import _get_ldfs
    ldfs = _get_ldfs()
    if not ldfs:
        pytest.skip("no ldf data")
    ldf_id = next(iter(ldfs))
    r = client.get(f"/api/v1/can/ldf/{ldf_id}/master/frame-time/value/summary")
    assert r.status_code == 200
    assert "frame_time_ms" in r.get_json()


# ── Round 2007: SOME/IP methods notifications count ───────────────────────────

def test_someip_notifications_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_svc/methods/notifications/count/summary")
    assert r.status_code == 404

def test_someip_notifications_ok(client):
    from opensdv.web.api_canoe import _get_someip
    store = _get_someip()
    if not store:
        pytest.skip("no someip data")
    sid = next(iter(store)) if hasattr(store, "__iter__") else None
    if sid is None:
        pytest.skip("no someip services")
    r = client.get(f"/api/v1/can/someip/{sid}/methods/notifications/count/summary")
    assert r.status_code == 200
    assert "notification_method_count" in r.get_json()


# ── Round 2008: Gateway rules with LIN destination count ─────────────────────

def test_gateway_rules_lin_dest_ok(client):
    r = client.get("/api/v1/can/gateway/rules/with-lin-dest/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "rules_with_lin_dest_count" in d
    assert "total_rules" in d


# ── Round 2009: ODX input params count ───────────────────────────────────────

def test_odx_input_params_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_odx/input-params/count/summary")
    assert r.status_code == 404

def test_odx_input_params_ok(client):
    from opensdv.web.api_canoe import _odx_store
    store = _odx_store()
    if not store:
        pytest.skip("no odx data")
    odx_id = next(iter(store)) if hasattr(store, "__iter__") else None
    if odx_id is None:
        pytest.skip("no odx entries")
    r = client.get(f"/api/v1/can/odx/{odx_id}/input-params/count/summary")
    assert r.status_code == 200
    assert "input_param_count" in r.get_json()


# ── Round 2010: Coverage history total failures sum ───────────────────────────

def test_coverage_total_failures_sum_ok(client):
    r = client.get("/api/v1/can/coverage/history/total-failures/sum/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "total_failures_sum" in d
    assert "run_count" in d
