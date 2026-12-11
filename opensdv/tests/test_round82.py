"""Round 82: audit log + pagination + alert webhook per rule."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── 82.1 Audit log ────────────────────────────────────────────────────────────

def test_audit_200(client):
    r = client.get("/api/v1/audit")
    assert r.status_code == 200


def test_audit_structure(client):
    data = client.get("/api/v1/audit").get_json()
    assert "entries" in data
    assert "count" in data
    assert isinstance(data["entries"], list)


def test_audit_record_and_query():
    from opensdv.core.audit import AuditLog
    log = AuditLog()
    log.record("node_create", actor="admin", details={"node_id": "abc"})
    entries = log.query()
    assert len(entries) == 1
    assert entries[0]["action"] == "node_create"
    assert entries[0]["actor"] == "admin"
    assert entries[0]["details"]["node_id"] == "abc"


def test_audit_query_limit():
    from opensdv.core.audit import AuditLog
    log = AuditLog()
    for i in range(10):
        log.record(f"action_{i}")
    entries = log.query(limit=3)
    assert len(entries) == 3


def test_audit_query_newest_first():
    from opensdv.core.audit import AuditLog
    log = AuditLog()
    log.record("first")
    log.record("second")
    entries = log.query()
    assert entries[0]["action"] == "second"
    assert entries[1]["action"] == "first"


def test_audit_query_filter_action():
    from opensdv.core.audit import AuditLog
    log = AuditLog()
    log.record("node_create")
    log.record("alert_add")
    log.record("node_delete")
    entries = log.query(action="node")
    assert all("node" in e["action"] for e in entries)
    assert len(entries) == 2


def test_audit_endpoint_limit_param(client):
    import opensdv.runtime as rt
    for i in range(5):
        rt.audit.record(f"test_action_{i}")
    data = client.get("/api/v1/audit?limit=2").get_json()
    assert len(data["entries"]) <= 2


def test_audit_entry_fields():
    from opensdv.core.audit import AuditLog
    log = AuditLog()
    e = log.record("test", actor="user1", details={"key": "val"})
    assert "id" in e
    assert "time" in e
    assert e["action"] == "test"


# ── 82.2 Pagination ───────────────────────────────────────────────────────────

def test_annotations_pagination(client):
    for i in range(5):
        client.put(f"/api/v1/can/signals/SIG_PAG_{i}/annotation",
                   json={"description": f"signal {i}"})
    data = client.get("/api/v1/can/signals/annotations?limit=2&offset=0").get_json()
    assert "total" in data
    assert "offset" in data
    assert len(data["annotations"]) <= 2


def test_annotations_total_field(client):
    data = client.get("/api/v1/can/signals/annotations").get_json()
    assert "total" in data
    assert data["total"] >= 0


def test_alert_history_pagination(client):
    data = client.get("/api/v1/can/alerts/history?limit=5&offset=0").get_json()
    assert "offset" in data
    assert len(data["alerts"]) <= 5


def test_alert_history_offset_field(client):
    data = client.get("/api/v1/can/alerts/history?offset=0").get_json()
    assert data["offset"] == 0


# ── 82.3 Alert webhook per rule ───────────────────────────────────────────────

def test_alert_rule_webhook_url_field(client):
    r = client.post("/api/v1/can/alerts/rules",
                    json={"signal": "RPM", "max": 5000, "webhook_url": "http://example.com/hook"})
    assert r.status_code == 201
    assert r.get_json()["webhook_url"] == "http://example.com/hook"


def test_alert_rule_webhook_none_by_default(client):
    r = client.post("/api/v1/can/alerts/rules",
                    json={"signal": "RPM", "max": 5000})
    assert r.get_json()["webhook_url"] is None


def test_patch_alert_rule_webhook(client):
    r = client.post("/api/v1/can/alerts/rules",
                    json={"signal": "RPM", "max": 5000})
    rule_id = r.get_json()["id"]
    r2 = client.patch(f"/api/v1/can/alerts/rules/{rule_id}",
                      json={"webhook_url": "http://example.com/hook2"})
    assert r2.status_code == 200
    assert r2.get_json()["webhook_url"] == "http://example.com/hook2"


def test_patch_alert_rule_clear_webhook(client):
    r = client.post("/api/v1/can/alerts/rules",
                    json={"signal": "RPM", "max": 5000, "webhook_url": "http://example.com"})
    rule_id = r.get_json()["id"]
    r2 = client.patch(f"/api/v1/can/alerts/rules/{rule_id}",
                      json={"webhook_url": ""})
    assert r2.get_json()["webhook_url"] is None


def test_patch_alert_rule_enabled_and_webhook(client):
    r = client.post("/api/v1/can/alerts/rules",
                    json={"signal": "RPM", "max": 5000})
    rule_id = r.get_json()["id"]
    r2 = client.patch(f"/api/v1/can/alerts/rules/{rule_id}",
                      json={"enabled": False, "webhook_url": "http://example.com"})
    assert r2.status_code == 200
    data = r2.get_json()
    assert data["enabled"] is False
    assert data["webhook_url"] == "http://example.com"
