"""Rounds 911-920: Audit by-type count, VECU count, channel message rate,
LIN count, ARXML signals list, FIBEX ECUs/signals list, replay loop count,
recording session bytes, SOME/IP service events list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 911: Audit events count by-type condensed summary ──────────────────

def test_audit_count_by_type_returns_200(client):
    r = client.get("/api/v1/can/audit/count/by-type/summary")
    assert r.status_code == 200


def test_audit_count_by_type_shape(client):
    r = client.get("/api/v1/can/audit/count/by-type/summary")
    data = r.get_json()
    assert "total" in data
    assert "by_type" in data
    assert isinstance(data["total"], int)
    assert isinstance(data["by_type"], dict)


# ── Round 912: VECU binaries count condensed summary ────────────────────────

def test_can_vecu_count_returns_200(client):
    r = client.get("/api/v1/can/vecu/count/summary")
    assert r.status_code == 200


def test_can_vecu_count_shape(client):
    r = client.get("/api/v1/can/vecu/count/summary")
    data = r.get_json()
    assert "vecu_count" in data
    assert isinstance(data["vecu_count"], int)
    assert data["vecu_count"] >= 0


# ── Round 913: Channel message rate condensed summary ────────────────────────

def test_channel_message_rate_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_913/message/rate/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 914: LIN databases count condensed summary ─────────────────────────

def test_can_lin_count_returns_200(client):
    r = client.get("/api/v1/can/lin/count/summary")
    assert r.status_code == 200


def test_can_lin_count_shape(client):
    r = client.get("/api/v1/can/lin/count/summary")
    data = r.get_json()
    assert "ldf_count" in data
    assert isinstance(data["ldf_count"], int)
    assert data["ldf_count"] >= 0


# ── Round 915: ARXML signals list condensed summary ──────────────────────────

def test_can_arxml_signals_list_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_915/signals/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 916: FIBEX ECUs list condensed summary ─────────────────────────────

def test_fibex_ecus_list_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_916/ecus/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 917: FIBEX signals list condensed summary ──────────────────────────

def test_fibex_signals_list_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_917/signals/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 918: Replay session loop count condensed summary ───────────────────

def test_replay_session_loop_count_unknown(client):
    r = client.get("/api/v1/can/replay/no_such_918/loop/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 919: Recording session byte count condensed summary ─────────────────

def test_recording_session_bytes_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_919/bytes/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 920: SOME/IP service events list condensed summary ─────────────────

def test_someip_service_events_list_unknown(client):
    r = client.get("/api/v1/can/someip/services/no_such_920/events/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
