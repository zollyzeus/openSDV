"""Round 81: edge detection rules + config bundle export/import."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── 81.1 Edge detection ────────────────────────────────────────────────────────

def test_create_edge_rule_201(client):
    r = client.post("/api/v1/can/signals/edges",
                    json={"signal": "RPM", "threshold": 3000, "direction": "rising"})
    assert r.status_code == 201


def test_create_edge_rule_fields(client):
    r = client.post("/api/v1/can/signals/edges",
                    json={"signal": "RPM", "threshold": 3000, "direction": "rising"})
    data = r.get_json()
    assert data["signal"] == "RPM"
    assert data["threshold"] == 3000.0
    assert data["direction"] == "rising"
    assert "id" in data


def test_create_edge_rule_falling(client):
    r = client.post("/api/v1/can/signals/edges",
                    json={"signal": "SPEED", "threshold": 50, "direction": "falling"})
    assert r.status_code == 201


def test_create_edge_rule_bad_direction_400(client):
    r = client.post("/api/v1/can/signals/edges",
                    json={"signal": "RPM", "threshold": 1000, "direction": "sideways"})
    assert r.status_code == 400


def test_create_edge_rule_missing_signal_400(client):
    r = client.post("/api/v1/can/signals/edges",
                    json={"threshold": 1000, "direction": "rising"})
    assert r.status_code == 400


def test_list_edge_rules_200(client):
    r = client.get("/api/v1/can/signals/edges")
    assert r.status_code == 200
    assert "rules" in r.get_json()


def test_delete_edge_rule_204(client):
    r = client.post("/api/v1/can/signals/edges",
                    json={"signal": "RPM", "threshold": 1000, "direction": "rising"})
    rule_id = r.get_json()["id"]
    r2 = client.delete(f"/api/v1/can/signals/edges/{rule_id}")
    assert r2.status_code == 204


def test_delete_edge_rule_unknown_404(client):
    r = client.delete("/api/v1/can/signals/edges/no_such_rule")
    assert r.status_code == 404


def test_edge_history_200(client):
    r = client.get("/api/v1/can/signals/edges/history")
    assert r.status_code == 200
    assert "events" in r.get_json()


def test_edge_fired_on_crossing():
    from opensdv.core.edge_detector import EdgeDetectorStore
    store = EdgeDetectorStore()
    store.add({"signal": "RPM", "threshold": 3000, "direction": "rising"})
    store.on_signal("RPM", 2900)
    store.on_signal("RPM", 3100)
    hist = store.get_history()
    assert len(hist) == 1
    assert hist[0]["signal"] == "RPM"
    assert hist[0]["direction"] == "rising"


def test_edge_not_fired_same_direction_no_crossing():
    from opensdv.core.edge_detector import EdgeDetectorStore
    store = EdgeDetectorStore()
    store.add({"signal": "RPM", "threshold": 3000, "direction": "rising"})
    store.on_signal("RPM", 3100)
    store.on_signal("RPM", 3200)  # already above, no crossing
    hist = store.get_history()
    assert len(hist) == 0


# ── 81.2 Config bundle export/import ─────────────────────────────────────────

def test_config_export_200(client):
    r = client.get("/api/v1/can/config/export")
    assert r.status_code == 200


def test_config_export_sections(client):
    data = client.get("/api/v1/can/config/export").get_json()
    for section in ("alert_rules", "signal_groups", "annotations", "derived_rules", "edge_rules"):
        assert section in data, f"missing section: {section}"


def test_config_export_includes_created_items(client):
    client.post("/api/v1/can/alerts/rules",
                json={"signal": "EXPORT_SIG", "max": 100})
    data = client.get("/api/v1/can/config/export").get_json()
    assert any(r["signal"] == "EXPORT_SIG" for r in data["alert_rules"])


def test_config_import_200(client):
    bundle = {
        "alert_rules": [{"signal": "IMPORT_SIG", "max": 50}],
        "signal_groups": [{"name": "import_grp", "signals": ["A", "B"]}],
        "annotations": [],
        "derived_rules": [],
        "edge_rules": [],
    }
    r = client.post("/api/v1/can/config/import", json=bundle)
    assert r.status_code == 200


def test_config_import_reports_counts(client):
    bundle = {
        "alert_rules": [{"signal": "IMPORT_SIG2", "max": 50}],
        "signal_groups": [],
    }
    data = client.post("/api/v1/can/config/import", json=bundle).get_json()
    assert "alert_rules" in data
    assert data["alert_rules"]["imported"] >= 1


def test_config_roundtrip(client):
    client.post("/api/v1/can/alerts/rules", json={"signal": "RT_SIG", "max": 9999})
    export = client.get("/api/v1/can/config/export").get_json()
    result = client.post("/api/v1/can/config/import", json=export).get_json()
    assert result["alert_rules"]["imported"] >= 1
