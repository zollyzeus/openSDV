"""Rounds 1851-1860: FIBEX frames total byte count, ARXML SWC internal behaviors,
NM coordinator-capable count, DBC messages with cycle-time, scripts with no warnings,
LIN sporadic frames, SOME/IP service instances, gateway rules with schedule,
ODX unit groups, coverage history total runs."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1851: FIBEX frames total byte count ─────────────────────────────────

def test_fibex_frames_total_byte_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_1851/frames/total-byte-count/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1852: ARXML SWC internal behaviors count ───────────────────────────

def test_arxml_swcs_internal_behaviors_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_1852/swcs/internal-behaviors/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1853: NM nodes coordinator capable count ───────────────────────────

def test_nm_coordinator_capable_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1853/nodes/coordinator-capable/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1854: DBC messages with cycle-time count ───────────────────────────

def test_dbc_messages_with_cycle_time_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_1854/messages/with-cycle-time/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1855: Scripts with no warnings count ───────────────────────────────

def test_scripts_no_warnings_ok(client):
    r = client.get("/api/v1/can/scripts/with-no-warnings/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "scripts_with_no_warnings" in data
    assert "total_scripts" in data
    assert data["scripts_with_no_warnings"] >= 0


# ── Round 1856: LIN sporadic frames count ────────────────────────────────────

def test_lin_sporadic_frames_unknown(client):
    r = client.get("/api/v1/can/lin/no_such_1856/sporadic-frames/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1857: SOME/IP service instance count ───────────────────────────────

def test_someip_service_instances_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1857/service/instances/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1858: Gateway rules with schedule count ────────────────────────────

def test_gateway_rules_with_schedule_ok(client):
    r = client.get("/api/v1/can/gateway/rules/with-schedule/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "rules_with_schedule" in data
    assert "total_rules" in data
    assert data["rules_with_schedule"] >= 0


# ── Round 1859: ODX unit groups count ────────────────────────────────────────

def test_odx_unit_groups_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_1859/unit-groups/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1860: Coverage history total runs count ────────────────────────────

def test_coverage_history_runs_total_ok(client):
    r = client.get("/api/v1/can/coverage/history/runs/total/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "total_run_count" in data
    assert data["total_run_count"] >= 0
