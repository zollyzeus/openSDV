"""Rounds 1051-1060: ARXML interfaces count, recording signal names,
FIBEX messages count, jobs all count, channel present, NM active count,
script status, coverage latest project, LIN signals count, SOME/IP host."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1051: ARXML interfaces count condensed summary ─────────────────────

def test_can_arxml_interfaces_count_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_1051/interfaces/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1052: Recording signals names condensed summary ────────────────────

def test_can_recording_signals_names_unknown(client):
    r = client.get("/api/v1/can/recording/no_such_1052/signals/names/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1053: FIBEX messages count condensed summary ───────────────────────

def test_can_fibex_messages_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_1053/messages/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1054: Jobs all count condensed summary ─────────────────────────────

def test_can_jobs_all_count_returns_200(client):
    r = client.get("/api/v1/can/jobs/all/count/summary")
    assert r.status_code == 200


def test_can_jobs_all_count_shape(client):
    r = client.get("/api/v1/can/jobs/all/count/summary")
    data = r.get_json()
    assert "total" in data
    assert isinstance(data["total"], int)


# ── Round 1055: Channel present status condensed summary ─────────────────────

def test_can_channel_present_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_1055/present/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1056: NM active sessions count condensed summary ───────────────────

def test_can_nm_active_count_returns_200(client):
    r = client.get("/api/v1/can/nm/active/count/summary")
    assert r.status_code == 200


def test_can_nm_active_count_shape(client):
    r = client.get("/api/v1/can/nm/active/count/summary")
    data = r.get_json()
    assert "active_count" in data
    assert "total_count" in data
    assert isinstance(data["active_count"], int)
    assert isinstance(data["total_count"], int)


# ── Round 1057: Script last-run status condensed summary ─────────────────────

def test_can_scripts_status_unknown(client):
    r = client.get("/api/v1/can/scripts/no_such_1057/status/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1058: Coverage latest project condensed summary ────────────────────

def test_can_coverage_latest_project_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/project/summary")
    assert r.status_code == 200


def test_can_coverage_latest_project_shape(client):
    r = client.get("/api/v1/can/coverage/latest/project/summary")
    data = r.get_json()
    assert "project" in data
    assert "run_id" in data


# ── Round 1059: LDF signals count condensed summary ──────────────────────────

def test_can_lin_ldf_signals_count_unknown(client):
    r = client.get("/api/v1/can/lin/no_such_1059/signals/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1060: SOME/IP service host condensed summary ───────────────────────

def test_can_someip_service_host_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1060/host/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
