"""Rounds 281-290: Coverage report extensions and SIL-Kit bridge extensions."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def coverage_report(client):
    """Seed a coverage report into the store."""
    from opensdv.testing.coverage import get_store
    store = get_store()
    report = {
        "summary": {"total": 3, "passed": 2, "failed": 1, "skipped": 0},
        "requirements": [
            {"id": "REQ-001", "status": "pass", "tags": ["smoke"]},
            {"id": "REQ-002", "status": "fail", "tags": ["smoke", "diag"]},
            {"id": "REQ-003", "status": "pass", "tags": ["diag"]},
        ],
        "unknown": ["REQ-999"],
    }
    store.save(report, project_name="test")
    return report


@pytest.fixture
def bridge_id(client):
    """A SIL-Kit bridge injected into the manager."""
    from opensdv.protocols.silkit import manager, SilKitBridge
    import threading
    bridge = SilKitBridge(
        id="bridge_test",
        channel="vcan0",
        network="CAN1",
        registry_uri="silkit://localhost:8501",
        own_registry=False,
    )
    bridge._lock = threading.Lock()
    bridge._state = "stopped"
    bridge._error = ""
    bridge._registry_proc = None
    bridge._adapter_proc = None
    manager._bridges["bridge_test"] = bridge
    yield "bridge_test"
    manager._bridges.pop("bridge_test", None)


# ── Round 281: Coverage requirements list ─────────────────────────────────────

def test_coverage_requirements_no_report(client):
    r = client.get("/api/v1/coverage/requirements")
    assert r.status_code == 200
    data = r.get_json()
    assert "requirements" in data
    assert "count" in data


def test_coverage_requirements_with_report(client, coverage_report):
    r = client.get("/api/v1/coverage/requirements")
    assert r.status_code == 200
    assert r.get_json()["count"] == 3


def test_coverage_requirements_shape(client, coverage_report):
    r = client.get("/api/v1/coverage/requirements")
    reqs = r.get_json()["requirements"]
    assert all("id" in req and "status" in req for req in reqs)


# ── Round 282: Coverage failed requirements ───────────────────────────────────

def test_coverage_failed_no_report(client):
    r = client.get("/api/v1/coverage/failed")
    assert r.status_code == 200
    assert "failed" in r.get_json()


def test_coverage_failed_with_report(client, coverage_report):
    r = client.get("/api/v1/coverage/failed")
    data = r.get_json()
    assert data["count"] == 1
    assert data["failed"][0]["id"] == "REQ-002"


def test_coverage_failed_only_failed(client, coverage_report):
    r = client.get("/api/v1/coverage/failed")
    for req in r.get_json()["failed"]:
        assert req["status"] == "fail"


# ── Round 283: Coverage trends ────────────────────────────────────────────────

def test_coverage_trends_returns_200(client):
    r = client.get("/api/v1/coverage/trends")
    assert r.status_code == 200


def test_coverage_trends_shape(client):
    r = client.get("/api/v1/coverage/trends")
    data = r.get_json()
    assert "trends" in data
    assert "count" in data


def test_coverage_trends_invalid_limit(client):
    r = client.get("/api/v1/coverage/trends?limit=not_a_number")
    assert r.status_code == 400


def test_coverage_trends_with_data(client, coverage_report):
    r = client.get("/api/v1/coverage/trends")
    data = r.get_json()
    assert data["count"] >= 1
    assert "timestamp" in data["trends"][0]


# ── Round 284: Coverage unknown requirements ──────────────────────────────────

def test_coverage_unknown_no_report(client):
    r = client.get("/api/v1/coverage/unknown")
    assert r.status_code == 200
    assert "unknown" in r.get_json()


def test_coverage_unknown_with_report(client, coverage_report):
    r = client.get("/api/v1/coverage/unknown")
    data = r.get_json()
    assert "REQ-999" in data["unknown"]
    assert data["count"] == 1


# ── Round 285: Coverage single requirement ────────────────────────────────────

def test_coverage_req_get_no_report(client):
    r = client.get("/api/v1/coverage/requirements/REQ-001")
    assert r.status_code in (200, 404)


def test_coverage_req_get_unknown(client, coverage_report):
    r = client.get("/api/v1/coverage/requirements/REQ-NOTEXIST")
    assert r.status_code == 404


def test_coverage_req_get_returns_200(client, coverage_report):
    r = client.get("/api/v1/coverage/requirements/REQ-001")
    assert r.status_code == 200


def test_coverage_req_get_shape(client, coverage_report):
    r = client.get("/api/v1/coverage/requirements/REQ-001")
    data = r.get_json()
    assert data["id"] == "REQ-001"
    assert data["status"] == "pass"


# ── Round 286: SIL-Kit bridges summary ───────────────────────────────────────

def test_silkit_bridges_summary_returns_200(client):
    r = client.get("/api/v1/silkit/bridges/summary")
    assert r.status_code == 200


def test_silkit_bridges_summary_shape(client):
    r = client.get("/api/v1/silkit/bridges/summary")
    data = r.get_json()
    assert "count" in data
    assert "running" in data
    assert "stopped" in data


def test_silkit_bridges_summary_count(client, bridge_id):
    r = client.get("/api/v1/silkit/bridges/summary")
    assert r.get_json()["count"] >= 1


# ── Round 287: SIL-Kit vECU mappings summary ──────────────────────────────────

def test_silkit_vecu_mappings_summary_returns_200(client):
    r = client.get("/api/v1/silkit/vecu-mappings/summary")
    assert r.status_code == 200


def test_silkit_vecu_mappings_summary_shape(client):
    r = client.get("/api/v1/silkit/vecu-mappings/summary")
    data = r.get_json()
    assert "count" in data
    assert "auto_start" in data
    assert "mappings" in data


# ── Round 288: SIL-Kit bridge patch ──────────────────────────────────────────

def test_silkit_bridge_patch_unknown(client):
    r = client.patch("/api/v1/silkit/bridges/no_such",
                     json={"network": "CAN2"})
    assert r.status_code == 404


def test_silkit_bridge_patch_returns_200(client, bridge_id):
    r = client.patch(f"/api/v1/silkit/bridges/{bridge_id}",
                     json={"network": "CAN2"})
    assert r.status_code == 200


def test_silkit_bridge_patch_updates_network(client, bridge_id):
    client.patch(f"/api/v1/silkit/bridges/{bridge_id}", json={"network": "CAN3"})
    r = client.get(f"/api/v1/silkit/bridges/{bridge_id}")
    assert r.get_json()["network"] == "CAN3"


# ── Round 289: SIL-Kit summary ────────────────────────────────────────────────

def test_silkit_summary_returns_200(client):
    r = client.get("/api/v1/silkit/summary")
    assert r.status_code == 200


def test_silkit_summary_shape(client):
    r = client.get("/api/v1/silkit/summary")
    data = r.get_json()
    assert "available" in data
    assert "bridges" in data
    assert "vecu_mappings" in data


def test_silkit_summary_bridges_shape(client):
    r = client.get("/api/v1/silkit/summary")
    bridges = r.get_json()["bridges"]
    assert "total" in bridges
    assert "running" in bridges


# ── Round 290: SIL-Kit stats ──────────────────────────────────────────────────

def test_silkit_stats_returns_200(client):
    r = client.get("/api/v1/silkit/stats")
    assert r.status_code == 200


def test_silkit_stats_shape(client):
    r = client.get("/api/v1/silkit/stats")
    data = r.get_json()
    assert "total_bridges" in data
    assert "channels_in_use" in data
    assert "networks_in_use" in data
    assert "channel_count" in data
    assert "network_count" in data
