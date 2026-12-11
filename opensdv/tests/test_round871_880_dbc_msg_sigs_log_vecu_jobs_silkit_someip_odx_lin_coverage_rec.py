"""Rounds 871-880: DBC message signals list, log entries count, VECU list,
active jobs list, SIL-Kit bridges list, SOME/IP service methods list, ODX DTCs list,
LIN nodes list, coverage requirements list, recording session checkpoints list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 871: DBC message signals list condensed summary ─────────────────────

def test_dbc_message_signals_list_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_871/messages/1/signals/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 872: Log entries count condensed summary ───────────────────────────

def test_log_entries_count_returns_200(client):
    r = client.get("/api/v1/can/log/entries/count/summary")
    assert r.status_code == 200


def test_log_entries_count_shape(client):
    r = client.get("/api/v1/can/log/entries/count/summary")
    data = r.get_json()
    assert "entry_count" in data
    assert isinstance(data["entry_count"], int)
    assert data["entry_count"] >= 0


# ── Round 873: VECUs list condensed summary ───────────────────────────────────

def test_vecu_list_returns_200(client):
    r = client.get("/api/v1/can/vecu/list/summary")
    assert r.status_code == 200


def test_vecu_list_shape(client):
    r = client.get("/api/v1/can/vecu/list/summary")
    data = r.get_json()
    assert "vecu_count" in data
    assert "binary_ids" in data
    assert isinstance(data["vecu_count"], int)
    assert isinstance(data["binary_ids"], list)


# ── Round 874: Active jobs list condensed summary ────────────────────────────

def test_jobs_active_list_returns_200(client):
    r = client.get("/api/v1/can/jobs/active/list/summary")
    assert r.status_code == 200


def test_jobs_active_list_shape(client):
    r = client.get("/api/v1/can/jobs/active/list/summary")
    data = r.get_json()
    assert "active_count" in data
    assert "job_ids" in data
    assert isinstance(data["active_count"], int)
    assert isinstance(data["job_ids"], list)


# ── Round 875: SIL-Kit bridges list condensed summary ────────────────────────

def test_silkit_bridges_list_returns_200(client):
    r = client.get("/api/v1/can/silkit/bridges/list/summary")
    assert r.status_code == 200


def test_silkit_bridges_list_shape(client):
    r = client.get("/api/v1/can/silkit/bridges/list/summary")
    data = r.get_json()
    assert "bridge_count" in data
    assert "bridge_ids" in data
    assert isinstance(data["bridge_count"], int)
    assert isinstance(data["bridge_ids"], list)


# ── Round 876: SOME/IP service methods list condensed summary ─────────────────

def test_someip_service_methods_list_unknown(client):
    r = client.get("/api/v1/can/someip/services/no_such_876/methods/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 877: ODX DTCs list condensed summary ───────────────────────────────

def test_odx_dtcs_list_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_877/dtcs/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 878: LIN nodes list condensed summary ───────────────────────────────

def test_lin_nodes_list_unknown(client):
    r = client.get("/api/v1/can/lin/no_such_878/nodes/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 879: Coverage requirements list condensed summary ───────────────────

def test_coverage_requirements_list_returns_200(client):
    r = client.get("/api/v1/can/coverage/requirements/list/summary")
    assert r.status_code == 200


def test_coverage_requirements_list_shape(client):
    r = client.get("/api/v1/can/coverage/requirements/list/summary")
    data = r.get_json()
    assert "requirement_count" in data
    assert "requirements" in data
    assert isinstance(data["requirement_count"], int)
    assert isinstance(data["requirements"], list)


# ── Round 880: Recording session checkpoints list condensed summary ───────────

def test_recording_session_checkpoints_list_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_880/checkpoints/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
