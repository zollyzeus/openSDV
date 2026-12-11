"""Rounds 241-250: SOME/IP service extensions and LIN LDF extensions."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def someip_id(client):
    """A SOME/IP service injected directly into the registry (no real socket)."""
    from opensdv.web.api_protocols import _someip
    from unittest.mock import MagicMock
    svc = MagicMock()
    svc.service_id = 0x1234
    svc.instance_id = 1
    svc.host = "127.0.0.1"
    svc.port = 30509
    svc.sd_port = None
    svc._running = True
    svc.handlers = {0x0001: lambda p: p, 0x0002: lambda p: p}
    sid = "someip_test"
    _someip[sid] = svc
    yield sid
    _someip.pop(sid, None)


LDF_TEXT = """\
LIN_description_file;
LIN_protocol_version = "2.2";
LIN_language_version = "2.2";
LIN_speed = 19.2 kbps;

Nodes {
  Master: Master, 5 ms, 0.1 ms;
  Slaves: Slave1;
}

Signals {
  MotorSpeed: 8, 0, Master, Slave1;
}

Frames {
  Frame1: 0x10, Master, 2 {
    MotorSpeed, 0;
  }
}

Schedule_tables {
  MainTable {
    Frame1 delay 10 ms;
  }
}
"""


@pytest.fixture
def ldf_id(client):
    """Upload a minimal LDF and return its id."""
    import io
    r = client.post("/api/v1/lin/ldf",
                    data={"file": (io.BytesIO(LDF_TEXT.encode()), "test.ldf")},
                    content_type="multipart/form-data")
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


# ── Round 241: SOME/IP services summary ───────────────────────────────────────

def test_someip_summary_returns_200(client):
    r = client.get("/api/v1/someip/services/summary")
    assert r.status_code == 200


def test_someip_summary_shape(client):
    r = client.get("/api/v1/someip/services/summary")
    data = r.get_json()
    assert "count" in data
    assert "by_service_id" in data
    assert "services" in data


def test_someip_summary_count(client, someip_id):
    r = client.get("/api/v1/someip/services/summary")
    assert r.get_json()["count"] >= 1


# ── Round 242: SOME/IP get single service ─────────────────────────────────────

def test_someip_get_unknown(client):
    r = client.get("/api/v1/someip/services/no_such")
    assert r.status_code == 404


def test_someip_get_returns_200(client, someip_id):
    r = client.get(f"/api/v1/someip/services/{someip_id}")
    assert r.status_code == 200


def test_someip_get_shape(client, someip_id):
    r = client.get(f"/api/v1/someip/services/{someip_id}")
    data = r.get_json()
    assert "id" in data
    assert "service_id" in data
    assert "host" in data
    assert "port" in data
    assert "running" in data


# ── Round 243: SOME/IP service status ────────────────────────────────────────

def test_someip_status_unknown(client):
    r = client.get("/api/v1/someip/services/no_such/status")
    assert r.status_code == 404


def test_someip_status_returns_200(client, someip_id):
    r = client.get(f"/api/v1/someip/services/{someip_id}/status")
    assert r.status_code == 200


def test_someip_status_shape(client, someip_id):
    r = client.get(f"/api/v1/someip/services/{someip_id}/status")
    data = r.get_json()
    assert "service_id" in data
    assert "instance_id" in data
    assert "host" in data
    assert "port" in data
    assert "running" in data


# ── Round 244: SOME/IP service methods ───────────────────────────────────────

def test_someip_methods_unknown(client):
    r = client.get("/api/v1/someip/services/no_such/methods")
    assert r.status_code == 404


def test_someip_methods_returns_200(client, someip_id):
    r = client.get(f"/api/v1/someip/services/{someip_id}/methods")
    assert r.status_code == 200


def test_someip_methods_shape(client, someip_id):
    r = client.get(f"/api/v1/someip/services/{someip_id}/methods")
    data = r.get_json()
    assert "methods" in data
    assert "count" in data


def test_someip_methods_count(client, someip_id):
    r = client.get(f"/api/v1/someip/services/{someip_id}/methods")
    assert r.get_json()["count"] == 2


# ── Round 245: SOME/IP service restart ────────────────────────────────────────

def test_someip_restart_unknown(client):
    r = client.post("/api/v1/someip/services/no_such/restart")
    assert r.status_code == 404


def test_someip_restart_returns_200(client, someip_id):
    r = client.post(f"/api/v1/someip/services/{someip_id}/restart")
    assert r.status_code == 200


def test_someip_restart_service_still_in_registry(client, someip_id):
    client.post(f"/api/v1/someip/services/{someip_id}/restart")
    r = client.get(f"/api/v1/someip/services/{someip_id}")
    assert r.status_code == 200


# ── Round 246: LDF aggregate summary ─────────────────────────────────────────

def test_ldf_aggregate_summary_returns_200(client):
    r = client.get("/api/v1/lin/ldf/summary")
    assert r.status_code == 200


def test_ldf_aggregate_summary_shape(client):
    r = client.get("/api/v1/lin/ldf/summary")
    data = r.get_json()
    assert "count" in data
    assert "total_signals" in data
    assert "total_frames" in data
    assert "total_schedules" in data


def test_ldf_aggregate_summary_count(client, ldf_id):
    r = client.get("/api/v1/lin/ldf/summary")
    assert r.get_json()["count"] >= 1


# ── Round 247: LDF list schedule tables ───────────────────────────────────────

def test_ldf_schedules_unknown(client):
    r = client.get("/api/v1/lin/ldf/no_such/schedules")
    assert r.status_code == 404


def test_ldf_schedules_returns_200(client, ldf_id):
    r = client.get(f"/api/v1/lin/ldf/{ldf_id}/schedules")
    assert r.status_code == 200


def test_ldf_schedules_shape(client, ldf_id):
    r = client.get(f"/api/v1/lin/ldf/{ldf_id}/schedules")
    data = r.get_json()
    assert "schedules" in data
    assert "count" in data


def test_ldf_schedules_lists_main_table(client, ldf_id):
    r = client.get(f"/api/v1/lin/ldf/{ldf_id}/schedules")
    names = [s["name"] for s in r.get_json()["schedules"]]
    assert "MainTable" in names


# ── Round 248: LDF list nodes ─────────────────────────────────────────────────

def test_ldf_nodes_unknown(client):
    r = client.get("/api/v1/lin/ldf/no_such/nodes")
    assert r.status_code == 404


def test_ldf_nodes_returns_200(client, ldf_id):
    r = client.get(f"/api/v1/lin/ldf/{ldf_id}/nodes")
    assert r.status_code == 200


def test_ldf_nodes_shape(client, ldf_id):
    r = client.get(f"/api/v1/lin/ldf/{ldf_id}/nodes")
    data = r.get_json()
    assert "nodes" in data
    assert "count" in data


def test_ldf_nodes_has_master(client, ldf_id):
    r = client.get(f"/api/v1/lin/ldf/{ldf_id}/nodes")
    roles = [n["role"] for n in r.get_json()["nodes"]]
    assert "master" in roles


# ── Round 249: LDF patch label ────────────────────────────────────────────────

def test_ldf_patch_unknown(client):
    r = client.patch("/api/v1/lin/ldf/no_such", json={"label": "test"})
    assert r.status_code == 404


def test_ldf_patch_missing_label(client, ldf_id):
    r = client.patch(f"/api/v1/lin/ldf/{ldf_id}", json={})
    assert r.status_code == 400


def test_ldf_patch_returns_200(client, ldf_id):
    r = client.patch(f"/api/v1/lin/ldf/{ldf_id}", json={"label": "My LDF"})
    assert r.status_code == 200


def test_ldf_patch_sets_label(client, ldf_id):
    client.patch(f"/api/v1/lin/ldf/{ldf_id}", json={"label": "Engine LDF"})
    r = client.patch(f"/api/v1/lin/ldf/{ldf_id}", json={"label": "Engine LDF"})
    assert r.get_json()["label"] == "Engine LDF"


# ── Round 250: LDF per-file stats ─────────────────────────────────────────────

def test_ldf_stats_unknown(client):
    r = client.get("/api/v1/lin/ldf/no_such/stats")
    assert r.status_code == 404


def test_ldf_stats_returns_200(client, ldf_id):
    r = client.get(f"/api/v1/lin/ldf/{ldf_id}/stats")
    assert r.status_code == 200


def test_ldf_stats_shape(client, ldf_id):
    r = client.get(f"/api/v1/lin/ldf/{ldf_id}/stats")
    data = r.get_json()
    for key in ("id", "signals", "frames", "schedules", "nodes", "master", "slaves"):
        assert key in data, f"missing key: {key}"


def test_ldf_stats_counts(client, ldf_id):
    r = client.get(f"/api/v1/lin/ldf/{ldf_id}/stats")
    data = r.get_json()
    assert data["signals"] == 1
    assert data["frames"] == 1
    assert data["schedules"] == 1
    assert data["nodes"] == 2  # 1 master + 1 slave
