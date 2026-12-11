"""Rounds 1061-1070: FIBEX version, ARXML senders, job kind, recording signal
count, alert label, scripts count, ODX layers, gateway src, SIL Kit bridges,
signal latest value."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1061: FIBEX version condensed summary ───────────────────────────────

def test_can_fibex_version_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_1061/version/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1062: ARXML senders list condensed summary ─────────────────────────

def test_can_arxml_senders_list_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_1062/senders/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1063: Job kind condensed summary ────────────────────────────────────

def test_can_job_kind_unknown(client):
    r = client.get("/api/v1/can/jobs/no_such_1063/kind/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1064: Recording signals count condensed summary ────────────────────

def test_can_recording_signals_count_unknown(client):
    r = client.get("/api/v1/can/recording/no_such_1064/signals/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1065: Alert rule label condensed summary ───────────────────────────

def test_can_alerts_rule_label_unknown(client):
    r = client.get("/api/v1/can/alerts/no_such_1065/label/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1066: Scripts total count condensed summary ────────────────────────

def test_can_scripts_total_count_returns_200(client):
    r = client.get("/api/v1/can/scripts/total/count/summary")
    assert r.status_code == 200


def test_can_scripts_total_count_shape(client):
    r = client.get("/api/v1/can/scripts/total/count/summary")
    data = r.get_json()
    assert "total" in data
    assert isinstance(data["total"], int)


# ── Round 1067: ODX layers count condensed summary ───────────────────────────

def test_can_odx_layers_count_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_1067/layers/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1068: Gateway rule source channel condensed summary ────────────────

def test_can_gateway_rule_src_unknown(client):
    r = client.get("/api/v1/can/gateway/no_such_1068/src/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1069: SIL Kit bridges count condensed summary ──────────────────────

def test_can_silkit_bridges_count_returns_200(client):
    r = client.get("/api/v1/can/silkit/bridges/count/summary")
    assert r.status_code == 200


def test_can_silkit_bridges_count_shape(client):
    r = client.get("/api/v1/can/silkit/bridges/count/summary")
    data = r.get_json()
    assert "bridge_count" in data
    assert isinstance(data["bridge_count"], int)


# ── Round 1070: Signal latest value condensed summary ────────────────────────

def test_can_signal_latest_value_unknown(client):
    r = client.get("/api/v1/can/signals/no_such_1070/latest/value/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
