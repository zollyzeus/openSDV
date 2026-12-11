"""Round 78: alert rule labels + recording JSON export + checkpoint-sliced CSV + recording label."""
import json
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── 78.1 Alert rule label field ───────────────────────────────────────────────

def test_alert_rule_stores_label(client):
    r = client.post("/api/v1/can/alerts/rules",
                    json={"signal": "RPM", "max": 5000, "label": "High RPM"})
    assert r.status_code == 201
    assert r.get_json()["label"] == "High RPM"


def test_alert_rule_label_optional(client):
    r = client.post("/api/v1/can/alerts/rules",
                    json={"signal": "RPM", "max": 5000})
    assert r.status_code == 201
    assert r.get_json()["label"] is None


def test_alert_rule_label_stripped(client):
    r = client.post("/api/v1/can/alerts/rules",
                    json={"signal": "RPM", "max": 5000, "label": "  hi  "})
    assert r.get_json()["label"] == "hi"


def test_alert_rule_label_empty_becomes_none(client):
    r = client.post("/api/v1/can/alerts/rules",
                    json={"signal": "RPM", "max": 5000, "label": ""})
    assert r.get_json()["label"] is None


def test_alert_rule_label_in_list(client):
    client.post("/api/v1/can/alerts/rules",
                json={"signal": "SPEED", "max": 200, "label": "Overspeed"})
    rules = client.get("/api/v1/can/alerts/rules").get_json()["rules"]
    tagged = [r for r in rules if r.get("label") == "Overspeed"]
    assert len(tagged) >= 1


# ── 78.2 Recording JSON export ────────────────────────────────────────────────

def test_recording_json_export_200(client):
    r = client.get("/api/v1/can/recording/export.json")
    assert r.status_code == 200


def test_recording_json_export_content_type(client):
    r = client.get("/api/v1/can/recording/export.json")
    assert "application/json" in r.content_type


def test_recording_json_export_structure(client):
    data = json.loads(client.get("/api/v1/can/recording/export.json").data)
    assert "rows" in data
    assert "row_count" in data
    assert isinstance(data["rows"], list)


def test_recording_json_export_rows_empty_when_idle(client):
    data = json.loads(client.get("/api/v1/can/recording/export.json").data)
    assert data["row_count"] == 0
    assert data["rows"] == []


def test_recording_json_row_fields(client):
    import opensdv.runtime as rt
    client.post("/api/v1/can/recording/start", json={})
    rt.recording.record_entry({"signals": {"RPM": 1000.0}, "time": 1.0, "channel": "vcan0"})
    data = json.loads(client.get("/api/v1/can/recording/export.json").data)
    assert data["row_count"] == 1
    row = data["rows"][0]
    assert row["signal"] == "RPM"
    assert row["value"] == 1000.0
    assert "t" in row


# ── 78.3 Checkpoint-sliced CSV ────────────────────────────────────────────────

def test_checkpoint_csv_no_params_returns_all(client):
    r = client.get("/api/v1/can/recording/export.csv")
    assert r.status_code == 200
    assert "text/csv" in r.content_type


def test_checkpoint_csv_unknown_from_400(client):
    r = client.get("/api/v1/can/recording/export.csv?from_checkpoint=no_such")
    assert r.status_code == 400


def test_checkpoint_csv_slices_correctly(client):
    import time
    import opensdv.runtime as rt
    client.post("/api/v1/can/recording/start", json={})
    # inject row BEFORE the first checkpoint
    rt.recording.record_entry({"signals": {"A": 1.0}, "time": time.time(), "channel": "vcan0"})
    client.post("/api/v1/can/recording/checkpoint", json={"label": "start78"})
    # inject row AFTER first checkpoint, BEFORE second
    rt.recording.record_entry({"signals": {"A": 2.0}, "time": time.time(), "channel": "vcan0"})
    client.post("/api/v1/can/recording/checkpoint", json={"label": "end78"})
    # inject row after second checkpoint
    rt.recording.record_entry({"signals": {"A": 3.0}, "time": time.time(), "channel": "vcan0"})
    r = client.get("/api/v1/can/recording/export.csv?from_checkpoint=start78&to_checkpoint=end78")
    assert r.status_code == 200
    lines = [l for l in r.data.decode().strip().split("\n") if l.strip()]
    assert len(lines) == 2  # header + one row (A=2.0 between checkpoints)


# ── 78.4 Recording label ──────────────────────────────────────────────────────

def test_recording_label_set_200(client):
    r = client.put("/api/v1/can/recording/label", json={"label": "Test session"})
    assert r.status_code == 200


def test_recording_label_returned(client):
    r = client.put("/api/v1/can/recording/label", json={"label": "My session"})
    assert r.get_json()["label"] == "My session"


def test_recording_label_in_status(client):
    client.put("/api/v1/can/recording/label", json={"label": "labelled"})
    status = client.get("/api/v1/can/recording/status").get_json()
    assert status["label"] == "labelled"


def test_recording_label_cleared_on_start(client):
    client.put("/api/v1/can/recording/label", json={"label": "before"})
    client.post("/api/v1/can/recording/start", json={})
    status = client.get("/api/v1/can/recording/status").get_json()
    assert status["label"] is None
