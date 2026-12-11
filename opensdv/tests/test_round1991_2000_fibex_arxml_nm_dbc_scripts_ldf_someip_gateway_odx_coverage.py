"""Tests for rounds 1991-2000 summary endpoints."""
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


# ── Round 1991: FIBEX gateway signals count ───────────────────────────────────

def test_fibex_gateway_signals_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no-such/gateway-signals/count/summary")
    assert r.status_code == 404

def test_fibex_gateway_signals_count_ok(client):
    app = create_app()
    with app.test_client() as c:
        from opensdv.web import api_canoe as m
        fibexes = m._get_fibexes()
        if not fibexes:
            pytest.skip("no fibex data")
        fid = next(iter(fibexes))
        r = c.get(f"/api/v1/can/fibex/{fid}/gateway-signals/count/summary")
        assert r.status_code == 200
        assert "gateway_signal_count" in r.get_json()


# ── Round 1992: ARXML mode-switch interfaces count ────────────────────────────

def test_arxml_mode_switch_interfaces_count_unknown(client):
    r = client.get("/api/v1/can/arxml/no-such/mode-switch-interfaces/count/summary")
    assert r.status_code == 404

def test_arxml_mode_switch_interfaces_count_ok(client):
    from opensdv.web import api_canoe as m
    if not m._arxml:
        pytest.skip("no arxml data")
    aid = next(iter(m._arxml))
    r = client.get(f"/api/v1/can/arxml/{aid}/mode-switch-interfaces/count/summary")
    assert r.status_code == 200
    assert "mode_switch_interface_count" in r.get_json()


# ── Round 1993: NM user-data length value ────────────────────────────────────

def test_nm_user_data_length_unknown(client):
    r = client.get("/api/v1/can/nm/no-such/user-data/length/value/summary")
    assert r.status_code == 404


# ── Round 1994: DBC signal groups count ──────────────────────────────────────

def test_dbc_signal_groups_count_unknown(client):
    r = client.get("/api/v1/can/dbc/no-such/signal-groups/count/summary")
    assert r.status_code == 404

def test_dbc_signal_groups_count_ok(client):
    from opensdv.web import api_canoe as m
    if not m.dbcs.databases:
        pytest.skip("no dbc data")
    dbc_id = next(iter(m.dbcs.databases))
    r = client.get(f"/api/v1/can/dbc/{dbc_id}/signal-groups/count/summary")
    assert r.status_code == 200
    assert "signal_group_count" in r.get_json()


# ── Round 1995: Scripts runs with warning count ───────────────────────────────

def test_scripts_runs_with_warning_count_ok(client):
    r = client.get("/api/v1/can/scripts/runs/with-warning/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "runs_with_warning_count" in data
    assert "total_runs" in data


# ── Round 1996: LDF event-triggered frame names list ─────────────────────────

def test_ldf_event_triggered_frames_names_unknown(client):
    r = client.get("/api/v1/can/ldf/no-such/event-triggered-frames/names/list/summary")
    assert r.status_code == 404

def test_ldf_event_triggered_frames_names_ok(client):
    from opensdv.web import api_canoe as m
    ldfs = m._get_ldfs()
    if not ldfs:
        pytest.skip("no ldf data")
    lid = next(iter(ldfs))
    r = client.get(f"/api/v1/can/ldf/{lid}/event-triggered-frames/names/list/summary")
    assert r.status_code == 200
    assert "event_triggered_frame_names" in r.get_json()


# ── Round 1997: SOME/IP error handlers count ─────────────────────────────────

def test_someip_error_handlers_count_unknown(client):
    r = client.get("/api/v1/can/someip/no-such/error-handlers/count/summary")
    assert r.status_code == 404


# ── Round 1998: Gateway rules with CAN source count ──────────────────────────

def test_gateway_rules_with_can_source_count_ok(client):
    r = client.get("/api/v1/can/gateway/rules/with-can-source/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "rules_with_can_source_count" in data
    assert "total_rules" in data


# ── Round 1999: ODX mux params count ─────────────────────────────────────────

def test_odx_mux_params_count_unknown(client):
    r = client.get("/api/v1/can/odx/no-such/mux-params/count/summary")
    assert r.status_code == 404

def test_odx_mux_params_count_ok(client):
    from opensdv.web import api_canoe as m
    store = m._odx_store()
    if not store:
        pytest.skip("no odx data")
    odx_id = next(iter(store))
    r = client.get(f"/api/v1/can/odx/{odx_id}/mux-params/count/summary")
    assert r.status_code == 200
    assert "mux_param_count" in r.get_json()


# ── Round 2000: Coverage perfect-runs count ───────────────────────────────────

def test_coverage_perfect_runs_count_ok(client):
    r = client.get("/api/v1/can/coverage/history/runs/perfect/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "perfect_run_count" in data
    assert "total_runs" in data
