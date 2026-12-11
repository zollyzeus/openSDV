"""Rounds 271-280: FIBEX description extensions and report extensions."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def fibex_id(client):
    """A FIBEX description injected directly into the registry."""
    from opensdv.web.api_fibex import _fibexes
    from unittest.mock import MagicMock
    fib = MagicMock()
    fib.version = "4.1.2"
    fib.frames = {"Frame1": MagicMock(), "Frame2": MagicMock()}
    ecu1 = MagicMock()
    ecu1.tx_frames = ["Frame1"]
    ecu1.rx_frames = ["Frame2"]
    ecu2 = MagicMock()
    ecu2.tx_frames = ["Frame2"]
    ecu2.rx_frames = ["Frame1"]
    fib.ecus = {"ECU_A": ecu1, "ECU_B": ecu2}
    fib.clusters = {"CAN_Cluster": {"speed": 500000}}
    fib.flexray_clusters = {}
    fib.lin_clusters = {}
    fib.lin_frames = {}
    fib.flexray_frames = {}
    fib.summary.return_value = {
        "version": "4.1.2",
        "ecus": {"ECU_A": {"tx": ["Frame1"], "rx": ["Frame2"]},
                 "ECU_B": {"tx": ["Frame2"], "rx": ["Frame1"]}},
        "frames": [{"name": "Frame1"}, {"name": "Frame2"}],
        "clusters": {"CAN_Cluster": {"speed": 500000}},
        "lin_clusters": {},
        "lin_frames": [],
        "flexray_clusters": {},
        "flexray_frames": [],
    }
    fid = "fibex_test"
    _fibexes[fid] = fib
    yield fid
    _fibexes.pop(fid, None)


# ── Round 271: FIBEX list all ─────────────────────────────────────────────────

def test_fibex_list_returns_200(client):
    r = client.get("/api/v1/fibex")
    assert r.status_code == 200


def test_fibex_list_shape(client):
    r = client.get("/api/v1/fibex")
    data = r.get_json()
    assert "fibexes" in data
    assert "count" in data


def test_fibex_list_count(client, fibex_id):
    r = client.get("/api/v1/fibex")
    assert r.get_json()["count"] >= 1


# ── Round 272: FIBEX aggregate summary ───────────────────────────────────────

def test_fibex_summary_returns_200(client):
    r = client.get("/api/v1/fibex/summary")
    assert r.status_code == 200


def test_fibex_summary_shape(client):
    r = client.get("/api/v1/fibex/summary")
    data = r.get_json()
    assert "count" in data
    assert "total_frames" in data
    assert "total_ecus" in data


def test_fibex_summary_totals(client, fibex_id):
    r = client.get("/api/v1/fibex/summary")
    data = r.get_json()
    assert data["total_frames"] >= 2
    assert data["total_ecus"] >= 2


# ── Round 273: FIBEX get single description ───────────────────────────────────

def test_fibex_get_unknown(client):
    r = client.get("/api/v1/fibex/no_such")
    assert r.status_code == 404


def test_fibex_get_returns_200(client, fibex_id):
    r = client.get(f"/api/v1/fibex/{fibex_id}")
    assert r.status_code == 200


def test_fibex_get_shape(client, fibex_id):
    r = client.get(f"/api/v1/fibex/{fibex_id}")
    data = r.get_json()
    assert "id" in data
    assert "version" in data


# ── Round 274: FIBEX list ECUs ────────────────────────────────────────────────

def test_fibex_ecus_unknown(client):
    r = client.get("/api/v1/fibex/no_such/ecus")
    assert r.status_code == 404


def test_fibex_ecus_returns_200(client, fibex_id):
    r = client.get(f"/api/v1/fibex/{fibex_id}/ecus")
    assert r.status_code == 200


def test_fibex_ecus_shape(client, fibex_id):
    r = client.get(f"/api/v1/fibex/{fibex_id}/ecus")
    data = r.get_json()
    assert "ecus" in data
    assert "count" in data


def test_fibex_ecus_count(client, fibex_id):
    r = client.get(f"/api/v1/fibex/{fibex_id}/ecus")
    assert r.get_json()["count"] == 2


# ── Round 275: FIBEX delete ───────────────────────────────────────────────────

def test_fibex_delete_unknown(client):
    r = client.delete("/api/v1/fibex/no_such")
    assert r.status_code == 404


def test_fibex_delete_returns_200(client, fibex_id):
    r = client.delete(f"/api/v1/fibex/{fibex_id}")
    assert r.status_code == 200


def test_fibex_delete_removes_it(client, fibex_id):
    client.delete(f"/api/v1/fibex/{fibex_id}")
    r = client.get(f"/api/v1/fibex/{fibex_id}")
    assert r.status_code == 404


# ── Round 276: Report: node status ────────────────────────────────────────────

def test_report_nodes_returns_200(client):
    r = client.get("/api/v1/can/report/nodes")
    assert r.status_code == 200


def test_report_nodes_shape(client):
    r = client.get("/api/v1/can/report/nodes")
    data = r.get_json()
    assert "count" in data
    assert "running" in data
    assert "stopped" in data
    assert "nodes" in data


# ── Round 277: Report: signal snapshot ───────────────────────────────────────

def test_report_signals_returns_200(client):
    r = client.get("/api/v1/can/report/signals")
    assert r.status_code == 200


def test_report_signals_shape(client):
    r = client.get("/api/v1/can/report/signals")
    data = r.get_json()
    assert "count" in data
    assert "forced_count" in data
    assert "signals" in data


# ── Round 278: Report: recording sessions ─────────────────────────────────────

def test_report_sessions_returns_200(client):
    r = client.get("/api/v1/can/report/sessions")
    assert r.status_code == 200


def test_report_sessions_shape(client):
    r = client.get("/api/v1/can/report/sessions")
    data = r.get_json()
    assert "count" in data
    assert "active" in data
    assert "total_rows" in data
    assert "sessions" in data


# ── Round 279: Report: diagnostics ────────────────────────────────────────────

def test_report_diagnostics_returns_200(client):
    r = client.get("/api/v1/can/report/diagnostics")
    assert r.status_code == 200


def test_report_diagnostics_shape(client):
    r = client.get("/api/v1/can/report/diagnostics")
    data = r.get_json()
    assert "uds_servers" in data
    assert "total_dtcs" in data
    assert "servers" in data


# ── Round 280: Report: platform summary ───────────────────────────────────────

def test_report_platform_summary_returns_200(client):
    r = client.get("/api/v1/can/report/summary")
    assert r.status_code == 200


def test_report_platform_summary_shape(client):
    r = client.get("/api/v1/can/report/summary")
    data = r.get_json()
    for key in ("channels", "nodes", "signals", "recording", "protocols", "alerts"):
        assert key in data, f"missing key: {key}"


def test_report_platform_summary_nodes_shape(client):
    r = client.get("/api/v1/can/report/summary")
    nodes = r.get_json()["nodes"]
    assert "total" in nodes
    assert "running" in nodes
