"""Rounds 331-340: CAN alert rule, fault, stimulus, preset, NM, derived, conditions, edges extensions."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def alert_rule_id(client):
    """Create an alert rule and return its id."""
    r = client.post("/api/v1/can/alerts/rules",
                    json={"signal": "Speed", "max": 200.0, "label": "SpeedHigh"})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


# ── Round 331: Alert rule get ─────────────────────────────────────────────────

def test_alert_rule_get_unknown(client):
    r = client.get("/api/v1/can/alerts/rules/no_such")
    assert r.status_code == 404


def test_alert_rule_get_returns_200(client, alert_rule_id):
    r = client.get(f"/api/v1/can/alerts/rules/{alert_rule_id}")
    assert r.status_code == 200


def test_alert_rule_get_shape(client, alert_rule_id):
    r = client.get(f"/api/v1/can/alerts/rules/{alert_rule_id}")
    data = r.get_json()
    assert "id" in data
    assert "signal" in data


# ── Round 332: Alerts summary ─────────────────────────────────────────────────

def test_alerts_summary_returns_200(client):
    r = client.get("/api/v1/can/alerts/summary")
    assert r.status_code == 200


def test_alerts_summary_shape(client):
    r = client.get("/api/v1/can/alerts/summary")
    data = r.get_json()
    assert "rule_count" in data
    assert "enabled_rules" in data
    assert "active_count" in data


def test_alerts_summary_count(client, alert_rule_id):
    r = client.get("/api/v1/can/alerts/summary")
    assert r.get_json()["rule_count"] >= 1


# ── Round 333: Faults summary ─────────────────────────────────────────────────

def test_faults_summary_returns_200(client):
    r = client.get("/api/v1/can/faults/summary")
    assert r.status_code == 200


def test_faults_summary_shape(client):
    r = client.get("/api/v1/can/faults/summary")
    data = r.get_json()
    assert "count" in data
    assert "by_action" in data
    assert "stats" in data


# ── Round 334: Stimulus summary ───────────────────────────────────────────────

def test_stimulus_summary_returns_200(client):
    r = client.get("/api/v1/can/stimulus/summary")
    assert r.status_code == 200


def test_stimulus_summary_shape(client):
    r = client.get("/api/v1/can/stimulus/summary")
    data = r.get_json()
    assert "count" in data
    assert "by_state" in data


# ── Round 335: Presets summary ────────────────────────────────────────────────

def test_presets_summary_returns_200(client):
    r = client.get("/api/v1/can/presets/summary")
    assert r.status_code == 200


def test_presets_summary_shape(client):
    r = client.get("/api/v1/can/presets/summary")
    data = r.get_json()
    assert "count" in data
    assert "names" in data


# ── Round 336: NM instances summary ──────────────────────────────────────────

def test_nm_instances_summary_returns_200(client):
    r = client.get("/api/v1/can/nm/instances/summary")
    assert r.status_code == 200


def test_nm_instances_summary_shape(client):
    r = client.get("/api/v1/can/nm/instances/summary")
    data = r.get_json()
    assert "count" in data
    assert "by_state" in data


# ── Round 337: Derived signals summary ────────────────────────────────────────

def test_derived_signals_summary_returns_200(client):
    r = client.get("/api/v1/can/signals/derived/summary")
    assert r.status_code == 200


def test_derived_signals_summary_shape(client):
    r = client.get("/api/v1/can/signals/derived/summary")
    data = r.get_json()
    assert "count" in data
    assert "enabled" in data
    assert "disabled" in data


# ── Round 338: Signal conditions summary ──────────────────────────────────────

def test_signal_conditions_summary_returns_200(client):
    r = client.get("/api/v1/can/signals/conditions/summary")
    assert r.status_code == 200


def test_signal_conditions_summary_shape(client):
    r = client.get("/api/v1/can/signals/conditions/summary")
    data = r.get_json()
    assert "count" in data
    assert "triggered" in data
    assert "untriggered" in data


# ── Round 339: Edge detectors summary ────────────────────────────────────────

def test_edge_detectors_summary_returns_200(client):
    r = client.get("/api/v1/can/signals/edges/summary")
    assert r.status_code == 200


def test_edge_detectors_summary_shape(client):
    r = client.get("/api/v1/can/signals/edges/summary")
    data = r.get_json()
    assert "rule_count" in data
    assert "event_count" in data


# ── Round 340: Faults history summary ────────────────────────────────────────

def test_faults_history_summary_returns_200(client):
    r = client.get("/api/v1/can/faults/history/summary")
    assert r.status_code == 200


def test_faults_history_summary_shape(client):
    r = client.get("/api/v1/can/faults/history/summary")
    data = r.get_json()
    assert "event_count" in data
    assert "by_action" in data


def test_faults_history_summary_count(client):
    r = client.get("/api/v1/can/faults/history/summary")
    assert isinstance(r.get_json()["event_count"], int)
