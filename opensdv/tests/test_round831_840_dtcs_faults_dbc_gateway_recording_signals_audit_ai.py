"""Rounds 831-840: DTC count/by-source/snapshots, faults count, DBC filter count,
gateway enabled count, recording trigger list, forced signals list, audit event, AI history list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 831: DTC active count condensed summary ────────────────────────────

def test_dtcs_count_returns_200(client):
    r = client.get("/api/v1/can/dtcs/count/summary")
    assert r.status_code == 200


def test_dtcs_count_shape(client):
    r = client.get("/api/v1/can/dtcs/count/summary")
    data = r.get_json()
    assert "dtc_count" in data
    assert isinstance(data["dtc_count"], int)
    assert data["dtc_count"] >= 0


# ── Round 832: DTC by-source count condensed summary ─────────────────────────

def test_dtcs_by_source_count_returns_200(client):
    r = client.get("/api/v1/can/dtcs/by-source/count/summary")
    assert r.status_code == 200


def test_dtcs_by_source_count_shape(client):
    r = client.get("/api/v1/can/dtcs/by-source/count/summary")
    data = r.get_json()
    assert "total" in data
    assert "by_source" in data
    assert isinstance(data["total"], int)
    assert isinstance(data["by_source"], dict)


# ── Round 833: DTC code snapshots count condensed summary ────────────────────

def test_dtc_snapshots_count_unknown(client):
    r = client.get("/api/v1/can/dtcs/DEADBEEF/snapshots/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 834: Faults rules count condensed summary ──────────────────────────

def test_faults_count_returns_200(client):
    r = client.get("/api/v1/can/faults/count/summary")
    assert r.status_code == 200


def test_faults_count_shape(client):
    r = client.get("/api/v1/can/faults/count/summary")
    data = r.get_json()
    assert "rule_count" in data
    assert isinstance(data["rule_count"], int)
    assert data["rule_count"] >= 0


# ── Round 835: DBC filter count condensed summary ────────────────────────────

def test_dbc_filter_count_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_835/filter/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 836: Gateway rules enabled count condensed summary ─────────────────

def test_gateway_rules_enabled_count_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/enabled/count/summary")
    assert r.status_code == 200


def test_gateway_rules_enabled_count_shape(client):
    r = client.get("/api/v1/can/gateway/rules/enabled/count/summary")
    data = r.get_json()
    assert "total" in data
    assert "enabled" in data
    assert "disabled" in data
    assert isinstance(data["total"], int)
    assert data["enabled"] + data["disabled"] == data["total"]


# ── Round 837: Recording trigger list condensed summary ──────────────────────

def test_recording_trigger_list_returns_200(client):
    r = client.get("/api/v1/can/recording/trigger/list/summary")
    assert r.status_code == 200


def test_recording_trigger_list_shape(client):
    r = client.get("/api/v1/can/recording/trigger/list/summary")
    data = r.get_json()
    assert "trigger_count" in data
    assert "signals" in data
    assert isinstance(data["trigger_count"], int)
    assert isinstance(data["signals"], list)


# ── Round 838: Forced signals list condensed summary ─────────────────────────

def test_signals_forced_list_returns_200(client):
    r = client.get("/api/v1/can/signals/forced/list/summary")
    assert r.status_code == 200


def test_signals_forced_list_shape(client):
    r = client.get("/api/v1/can/signals/forced/list/summary")
    data = r.get_json()
    assert "forced_count" in data
    assert "signals" in data
    assert isinstance(data["forced_count"], int)
    assert isinstance(data["signals"], list)
    assert data["forced_count"] == len(data["signals"])


# ── Round 839: Audit event condensed summary ─────────────────────────────────

def test_audit_event_summary_unknown(client):
    r = client.get("/api/v1/audit/no_such_839/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 840: AI generate-test history list condensed summary ───────────────

def test_ai_history_list_returns_200(client):
    r = client.get("/api/v1/ai/generate-test/history/list/summary")
    assert r.status_code == 200


def test_ai_history_list_shape(client):
    r = client.get("/api/v1/ai/generate-test/history/list/summary")
    data = r.get_json()
    assert "generated_count" in data
    assert "names" in data
    assert isinstance(data["generated_count"], int)
    assert isinstance(data["names"], list)
    assert data["generated_count"] == len(data["names"])
