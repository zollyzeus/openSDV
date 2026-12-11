"""Rounds 411-420: audit export/recent, A2L char/var summaries, colour-rules,
channel summary, NM nodes, recording checkpoints, node report, WS events."""
import json
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def rec_session_id(client):
    r = client.post("/api/v1/can/recording/sessions", json={"name": "test_418"})
    if r.status_code != 201:
        pytest.skip(f"recording session creation failed: {r.get_data(as_text=True)}")
    return r.get_json()["id"]


# ── Round 411: Audit export JSON ─────────────────────────────────────────────

def test_audit_export_json_returns_200(client):
    r = client.get("/api/v1/audit/export.json")
    assert r.status_code == 200


def test_audit_export_json_content_type(client):
    r = client.get("/api/v1/audit/export.json")
    assert "application/json" in r.content_type


def test_audit_export_json_is_list(client):
    r = client.get("/api/v1/audit/export.json")
    data = json.loads(r.data)
    assert isinstance(data, list)


def test_audit_export_json_limit(client):
    r = client.get("/api/v1/audit/export.json?limit=5")
    assert r.status_code == 200
    data = json.loads(r.data)
    assert len(data) <= 5


# ── Round 412: A2L characteristics summary ───────────────────────────────────

def test_a2l_characteristics_summary_unknown(client):
    r = client.get("/api/v1/a2l/no_such_412/characteristics/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_a2l_characteristics_summary_shape(client):
    """If any A2L file is loaded, verify summary shape."""
    r = client.get("/api/v1/a2l")
    if r.status_code != 200:
        pytest.skip("A2L listing unavailable")
    files = r.get_json().get("files", r.get_json().get("a2l_files", []))
    if not files:
        pytest.skip("no A2L files loaded")
    aid = files[0]["id"]
    r2 = client.get(f"/api/v1/a2l/{aid}/characteristics/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "id" in data
    assert "characteristic_count" in data


# ── Round 413: A2L variables summary ─────────────────────────────────────────

def test_a2l_variables_summary_unknown(client):
    r = client.get("/api/v1/a2l/no_such_413/variables/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_a2l_variables_summary_shape(client):
    r = client.get("/api/v1/a2l")
    if r.status_code != 200:
        pytest.skip("A2L listing unavailable")
    files = r.get_json().get("files", r.get_json().get("a2l_files", []))
    if not files:
        pytest.skip("no A2L files loaded")
    aid = files[0]["id"]
    r2 = client.get(f"/api/v1/a2l/{aid}/variables/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "id" in data
    assert "variable_count" in data


# ── Round 414: Colour rules summary ──────────────────────────────────────────

def test_colour_rules_summary_returns_200(client):
    r = client.get("/api/v1/can/colour-rules/summary")
    assert r.status_code == 200


def test_colour_rules_summary_shape(client):
    r = client.get("/api/v1/can/colour-rules/summary")
    data = r.get_json()
    assert "rule_count" in data
    assert "by_field" in data


def test_colour_rules_summary_types(client):
    r = client.get("/api/v1/can/colour-rules/summary")
    data = r.get_json()
    assert isinstance(data["rule_count"], int)
    assert isinstance(data["by_field"], dict)


# ── Round 415: Per-channel traffic summary ───────────────────────────────────

def test_can_channel_summary_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_channel_415/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_can_channel_summary_shape(client):
    r = client.get("/api/v1/channels")
    if r.status_code != 200:
        pytest.skip("channels listing unavailable")
    ch_list = r.get_json().get("channels", [])
    if not ch_list:
        pytest.skip("no channels available")
    name = ch_list[0]["name"]
    r2 = client.get(f"/api/v1/can/channels/{name}/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "channel" in data
    assert "can_id_count" in data
    assert "fps_now" in data
    assert "total_frames" in data


# ── Round 416: NM instance nodes summary ─────────────────────────────────────

def test_nm_instance_nodes_summary_unknown(client):
    r = client.get("/api/v1/can/nm/instances/no_such_416/nodes/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_nm_instance_nodes_summary_shape(client):
    r = client.post("/api/v1/can/nm/instances",
                    json={"channel": "vcan0", "node_ids": []})
    if r.status_code != 201:
        pytest.skip(f"NM session creation failed: {r.get_data(as_text=True)}")
    sid = r.get_json()["id"]
    r2 = client.get(f"/api/v1/can/nm/instances/{sid}/nodes/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "session_id" in data
    assert "node_count" in data
    assert "awake" in data


# ── Round 417: Audit recent entries ──────────────────────────────────────────

def test_audit_recent_returns_200(client):
    r = client.get("/api/v1/audit/recent")
    assert r.status_code == 200


def test_audit_recent_shape(client):
    r = client.get("/api/v1/audit/recent")
    data = r.get_json()
    assert "entries" in data
    assert "count" in data


def test_audit_recent_limit(client):
    r = client.get("/api/v1/audit/recent?limit=3")
    data = r.get_json()
    assert data["count"] <= 3


def test_audit_recent_invalid_limit(client):
    r = client.get("/api/v1/audit/recent?limit=bad")
    assert r.status_code == 400


# ── Round 418: Recording session checkpoints summary ─────────────────────────

def test_recording_checkpoints_summary_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_418/checkpoints/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_recording_checkpoints_summary_shape(client, rec_session_id):
    r = client.get(f"/api/v1/can/recording/sessions/{rec_session_id}/checkpoints/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "session_id" in data
    assert "checkpoint_count" in data
    assert "latest_at" in data


def test_recording_checkpoints_summary_empty(client, rec_session_id):
    r = client.get(f"/api/v1/can/recording/sessions/{rec_session_id}/checkpoints/summary")
    data = r.get_json()
    assert data["checkpoint_count"] == 0
    assert data["latest_at"] is None


# ── Round 419: Node report summary ───────────────────────────────────────────

def test_report_nodes_summary_returns_200(client):
    r = client.get("/api/v1/can/report/nodes/summary")
    assert r.status_code == 200


def test_report_nodes_summary_shape(client):
    r = client.get("/api/v1/can/report/nodes/summary")
    data = r.get_json()
    assert "node_count" in data
    assert "by_role" in data


def test_report_nodes_summary_types(client):
    r = client.get("/api/v1/can/report/nodes/summary")
    data = r.get_json()
    assert isinstance(data["node_count"], int)
    assert isinstance(data["by_role"], dict)


# ── Round 420: WebSocket events summary ──────────────────────────────────────

def test_ws_events_summary_returns_200(client):
    r = client.get("/api/v1/ws/events/summary")
    assert r.status_code == 200


def test_ws_events_summary_shape(client):
    r = client.get("/api/v1/ws/events/summary")
    data = r.get_json()
    assert "event_type_count" in data
    assert "total_queued" in data
    assert "by_event" in data


def test_ws_events_summary_types(client):
    r = client.get("/api/v1/ws/events/summary")
    data = r.get_json()
    assert isinstance(data["event_type_count"], int)
    assert isinstance(data["total_queued"], int)
    assert isinstance(data["by_event"], dict)
