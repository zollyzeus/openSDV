"""Round 103: Audit log REST endpoints with actor filter and summary."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _seed_audit(client):
    """Trigger a mutating action so the audit log has something."""
    client.post("/api/v1/can/nodes",
                json={"name": "AuditTestNode", "channel": "vcan0", "role": "ECU"})


# ── 103.1 GET /api/v1/audit ──────────────────────────────────────────────────

def test_audit_list_200(client):
    r = client.get("/api/v1/audit")
    assert r.status_code == 200


def test_audit_list_has_entries(client):
    data = client.get("/api/v1/audit").get_json()
    assert "entries" in data
    assert isinstance(data["entries"], list)


def test_audit_list_count_matches(client):
    data = client.get("/api/v1/audit").get_json()
    assert data["count"] == len(data["entries"])


def test_audit_list_limit(client):
    data = client.get("/api/v1/audit?limit=5").get_json()
    assert len(data["entries"]) <= 5


def test_audit_list_actor_filter(client):
    data = client.get("/api/v1/audit?actor=no_such_actor_xyz").get_json()
    assert data["entries"] == []
    assert data["count"] == 0


def test_audit_list_action_filter(client):
    data = client.get("/api/v1/audit?action=node_create").get_json()
    # May be empty if no nodes were created yet; just assert structure
    assert "entries" in data


def test_audit_list_since_filter(client):
    import time
    future = time.time() + 9999
    data = client.get(f"/api/v1/audit?since={future}").get_json()
    assert data["entries"] == []


# ── 103.2 GET /api/v1/audit/summary ──────────────────────────────────────────

def test_audit_summary_200(client):
    r = client.get("/api/v1/audit/summary")
    assert r.status_code == 200


def test_audit_summary_has_fields(client):
    data = client.get("/api/v1/audit/summary").get_json()
    assert "total" in data
    assert "by_action" in data
    assert "unique_actors" in data


def test_audit_summary_by_action_is_dict(client):
    data = client.get("/api/v1/audit/summary").get_json()
    assert isinstance(data["by_action"], dict)


def test_audit_summary_unique_actors_is_list(client):
    data = client.get("/api/v1/audit/summary").get_json()
    assert isinstance(data["unique_actors"], list)


def test_audit_summary_total_nonneg(client):
    data = client.get("/api/v1/audit/summary").get_json()
    assert data["total"] >= 0
