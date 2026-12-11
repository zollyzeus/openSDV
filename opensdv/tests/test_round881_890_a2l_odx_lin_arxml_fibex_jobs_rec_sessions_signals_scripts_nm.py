"""Rounds 881-890: A2L/ODX/LIN/ARXML/FIBEX list summaries, completed jobs list,
active recording sessions list, all signals list, script runs list, NM nodes list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 881: A2L databases list condensed summary ───────────────────────────

def test_a2l_list_returns_200(client):
    r = client.get("/api/v1/can/a2l/list/summary")
    assert r.status_code == 200


def test_a2l_list_shape(client):
    r = client.get("/api/v1/can/a2l/list/summary")
    data = r.get_json()
    assert "a2l_count" in data
    assert "a2l_ids" in data
    assert isinstance(data["a2l_count"], int)
    assert isinstance(data["a2l_ids"], list)


# ── Round 882: ODX databases list condensed summary ──────────────────────────

def test_odx_list_returns_200(client):
    r = client.get("/api/v1/can/odx/list/summary")
    assert r.status_code == 200


def test_odx_list_shape(client):
    r = client.get("/api/v1/can/odx/list/summary")
    data = r.get_json()
    assert "odx_count" in data
    assert "odx_ids" in data
    assert isinstance(data["odx_count"], int)
    assert isinstance(data["odx_ids"], list)


# ── Round 883: LDF databases list condensed summary ──────────────────────────

def test_lin_list_returns_200(client):
    r = client.get("/api/v1/can/lin/list/summary")
    assert r.status_code == 200


def test_lin_list_shape(client):
    r = client.get("/api/v1/can/lin/list/summary")
    data = r.get_json()
    assert "ldf_count" in data
    assert "ldf_ids" in data
    assert isinstance(data["ldf_count"], int)
    assert isinstance(data["ldf_ids"], list)


# ── Round 884: ARXML databases list condensed summary ────────────────────────

def test_arxml_list_returns_200(client):
    r = client.get("/api/v1/can/arxml/list/summary")
    assert r.status_code == 200


def test_arxml_list_shape(client):
    r = client.get("/api/v1/can/arxml/list/summary")
    data = r.get_json()
    assert "arxml_count" in data
    assert "arxml_ids" in data
    assert isinstance(data["arxml_count"], int)
    assert isinstance(data["arxml_ids"], list)


# ── Round 885: FIBEX databases list condensed summary ────────────────────────

def test_fibex_list_returns_200(client):
    r = client.get("/api/v1/can/fibex/list/summary")
    assert r.status_code == 200


def test_fibex_list_shape(client):
    r = client.get("/api/v1/can/fibex/list/summary")
    data = r.get_json()
    assert "fibex_count" in data
    assert "fibex_ids" in data
    assert isinstance(data["fibex_count"], int)
    assert isinstance(data["fibex_ids"], list)


# ── Round 886: Completed jobs list condensed summary ─────────────────────────

def test_jobs_completed_list_returns_200(client):
    r = client.get("/api/v1/can/jobs/completed/list/summary")
    assert r.status_code == 200


def test_jobs_completed_list_shape(client):
    r = client.get("/api/v1/can/jobs/completed/list/summary")
    data = r.get_json()
    assert "completed_count" in data
    assert "job_ids" in data
    assert isinstance(data["completed_count"], int)
    assert isinstance(data["job_ids"], list)


# ── Round 887: Active recording sessions list condensed summary ───────────────

def test_recording_sessions_active_list_returns_200(client):
    r = client.get("/api/v1/can/recording/sessions/active/list/summary")
    assert r.status_code == 200


def test_recording_sessions_active_list_shape(client):
    r = client.get("/api/v1/can/recording/sessions/active/list/summary")
    data = r.get_json()
    assert "active_count" in data
    assert "session_ids" in data
    assert isinstance(data["active_count"], int)
    assert isinstance(data["session_ids"], list)


# ── Round 888: All signals names list condensed summary ──────────────────────

def test_signals_all_list_returns_200(client):
    r = client.get("/api/v1/can/signals/all/list/summary")
    assert r.status_code == 200


def test_signals_all_list_shape(client):
    r = client.get("/api/v1/can/signals/all/list/summary")
    data = r.get_json()
    assert "signal_count" in data
    assert "signals" in data
    assert isinstance(data["signal_count"], int)
    assert isinstance(data["signals"], list)


# ── Round 889: Script runs list condensed summary ────────────────────────────

def test_scripts_runs_list_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/list/summary")
    assert r.status_code == 200


def test_scripts_runs_list_shape(client):
    r = client.get("/api/v1/can/scripts/runs/list/summary")
    data = r.get_json()
    assert "run_count" in data
    assert "run_ids" in data
    assert isinstance(data["run_count"], int)
    assert isinstance(data["run_ids"], list)


# ── Round 890: NM nodes list condensed summary ───────────────────────────────

def test_nm_nodes_list_returns_200(client):
    r = client.get("/api/v1/can/nm/nodes/list/summary")
    assert r.status_code == 200


def test_nm_nodes_list_shape(client):
    r = client.get("/api/v1/can/nm/nodes/list/summary")
    data = r.get_json()
    assert "node_count" in data
    assert "nodes" in data
    assert isinstance(data["node_count"], int)
    assert isinstance(data["nodes"], list)
