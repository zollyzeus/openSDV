"""Rounds 921-930: FIBEX count, SOME/IP count, force overrides list, routing stats,
NM state, all jobs list, ODX ECU list, webhook deliveries list, LIN schedule count, ARXML count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 921: FIBEX file count condensed summary ────────────────────────────

def test_can_fibex_count_returns_200(client):
    r = client.get("/api/v1/can/fibex/count/summary")
    assert r.status_code == 200


def test_can_fibex_count_shape(client):
    r = client.get("/api/v1/can/fibex/count/summary")
    data = r.get_json()
    assert "fibex_count" in data
    assert isinstance(data["fibex_count"], int)
    assert data["fibex_count"] >= 0


# ── Round 922: SOME/IP services count condensed summary ──────────────────────

def test_can_someip_count_returns_200(client):
    r = client.get("/api/v1/can/someip/count/summary")
    assert r.status_code == 200


def test_can_someip_count_shape(client):
    r = client.get("/api/v1/can/someip/count/summary")
    data = r.get_json()
    assert "service_count" in data
    assert isinstance(data["service_count"], int)
    assert data["service_count"] >= 0


# ── Round 923: Force overrides list condensed summary ────────────────────────

def test_signals_force_overrides_list_returns_200(client):
    r = client.get("/api/v1/can/signals/force-overrides/list/summary")
    assert r.status_code == 200


def test_signals_force_overrides_list_shape(client):
    r = client.get("/api/v1/can/signals/force-overrides/list/summary")
    data = r.get_json()
    assert "override_count" in data
    assert "signals" in data
    assert isinstance(data["override_count"], int)
    assert isinstance(data["signals"], list)


# ── Round 924: Routing stats condensed summary ───────────────────────────────

def test_routing_stats_returns_200(client):
    r = client.get("/api/v1/can/routing/stats/summary")
    assert r.status_code == 200


def test_routing_stats_shape(client):
    r = client.get("/api/v1/can/routing/stats/summary")
    data = r.get_json()
    assert "rule_count" in data
    assert "enabled" in data
    assert "disabled" in data
    assert isinstance(data["rule_count"], int)


# ── Round 925: NM state condensed summary ────────────────────────────────────

def test_nm_state_returns_200(client):
    r = client.get("/api/v1/can/nm/state/summary")
    assert r.status_code == 200


def test_nm_state_shape(client):
    r = client.get("/api/v1/can/nm/state/summary")
    data = r.get_json()
    assert "session_count" in data
    assert "by_state" in data
    assert isinstance(data["session_count"], int)
    assert isinstance(data["by_state"], dict)


# ── Round 926: All jobs list condensed summary ───────────────────────────────

def test_jobs_list_all_returns_200(client):
    r = client.get("/api/v1/can/jobs/list/all/summary")
    assert r.status_code == 200


def test_jobs_list_all_shape(client):
    r = client.get("/api/v1/can/jobs/list/all/summary")
    data = r.get_json()
    assert "job_count" in data
    assert "job_ids" in data
    assert isinstance(data["job_count"], int)
    assert isinstance(data["job_ids"], list)


# ── Round 927: ODX ECU list condensed summary ────────────────────────────────

def test_odx_ecu_list_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_927/ecu/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 928: Webhook deliveries list condensed summary ─────────────────────

def test_webhook_deliveries_list_unknown(client):
    r = client.get("/api/v1/can/webhooks/no_such_928/deliveries/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 929: LIN schedule count condensed summary ──────────────────────────

def test_lin_schedules_count_unknown(client):
    r = client.get("/api/v1/can/lin/no_such_929/schedules/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 930: ARXML count condensed summary ─────────────────────────────────

def test_can_arxml_count_returns_200(client):
    r = client.get("/api/v1/can/arxml/count/summary")
    assert r.status_code == 200


def test_can_arxml_count_shape(client):
    r = client.get("/api/v1/can/arxml/count/summary")
    data = r.get_json()
    assert "arxml_count" in data
    assert isinstance(data["arxml_count"], int)
    assert data["arxml_count"] >= 0
