"""Rounds 1091-1100: LDF slaves count, ODX service names, SIL Kit network,
replay filename, DBC loaded, alert signal, script path, NM timeout,
coverage history list, DBC message sender."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1091: LDF slaves count condensed summary ───────────────────────────

def test_can_lin_slaves_count_unknown(client):
    r = client.get("/api/v1/can/lin/no_such_1091/slaves/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1092: ODX service names condensed summary ──────────────────────────

def test_can_odx_services_names_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_1092/services/names/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1093: SIL Kit bridge network condensed summary ─────────────────────

def test_can_silkit_bridge_network_unknown(client):
    r = client.get("/api/v1/can/silkit/no_such_1093/network/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1094: Replay filename condensed summary ────────────────────────────

def test_can_replay_filename_unknown(client):
    r = client.get("/api/v1/can/replay/no_such_1094/filename/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1095: DBC loaded timestamp condensed summary ───────────────────────

def test_can_dbc_loaded_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_1095/loaded/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1096: Alert rule signal condensed summary ──────────────────────────

def test_can_alerts_rule_signal_unknown(client):
    r = client.get("/api/v1/can/alerts/no_such_1096/signal/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1097: Script file path condensed summary ───────────────────────────

def test_can_script_path_unknown(client):
    r = client.get("/api/v1/can/scripts/no_such_1097/path/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1098: NM session timeout condensed summary ─────────────────────────

def test_can_nm_timeout_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1098/timeout/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1099: Coverage history list condensed summary ──────────────────────

def test_can_coverage_history_summary_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/summary")
    assert r.status_code == 200


def test_can_coverage_history_summary_shape(client):
    r = client.get("/api/v1/can/coverage/history/summary")
    data = r.get_json()
    assert "count" in data
    assert "entries" in data
    assert isinstance(data["count"], int)
    assert isinstance(data["entries"], list)


# ── Round 1100: DBC message sender condensed summary ─────────────────────────

def test_can_dbc_message_sender_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1100/message/1/sender/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
