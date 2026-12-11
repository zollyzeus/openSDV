"""Round 91: Recording session improvements (checkpoints, detail, checkpoint-sliced CSV)."""
import time
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _new_session(client, name="sess_91"):
    r = client.post("/api/v1/can/recording/sessions", json={"name": name})
    assert r.status_code == 201
    return r.get_json()["id"]


# ── 91.1 GET /can/recording/sessions/<id> detail ─────────────────────────────

def test_session_get_200(client):
    sid = _new_session(client)
    r = client.get(f"/api/v1/can/recording/sessions/{sid}")
    assert r.status_code == 200


def test_session_get_has_duration(client):
    sid = _new_session(client)
    data = client.get(f"/api/v1/can/recording/sessions/{sid}").get_json()
    assert "duration_s" in data


def test_session_get_has_signals(client):
    sid = _new_session(client)
    data = client.get(f"/api/v1/can/recording/sessions/{sid}").get_json()
    assert "signals" in data
    assert isinstance(data["signals"], list)


def test_session_get_404(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_91")
    assert r.status_code == 404


# ── 91.2 POST /can/recording/sessions/<id>/checkpoint ────────────────────────

def test_session_checkpoint_add_200(client):
    sid = _new_session(client, "chk_91")
    r = client.post(f"/api/v1/can/recording/sessions/{sid}/checkpoint",
                    json={"label": "phase_1"})
    assert r.status_code == 200


def test_session_checkpoint_missing_label_400(client):
    sid = _new_session(client, "chk2_91")
    r = client.post(f"/api/v1/can/recording/sessions/{sid}/checkpoint", json={})
    assert r.status_code == 400


def test_session_checkpoint_unknown_404(client):
    r = client.post("/api/v1/can/recording/sessions/no_such_91/checkpoint",
                    json={"label": "x"})
    assert r.status_code == 404


# ── 91.3 GET /can/recording/sessions/<id>/checkpoints ────────────────────────

def test_session_checkpoints_list_200(client):
    sid = _new_session(client, "cplist_91")
    client.post(f"/api/v1/can/recording/sessions/{sid}/checkpoint",
                json={"label": "start"})
    r = client.get(f"/api/v1/can/recording/sessions/{sid}/checkpoints")
    assert r.status_code == 200


def test_session_checkpoints_has_count(client):
    sid = _new_session(client, "cpcount_91")
    client.post(f"/api/v1/can/recording/sessions/{sid}/checkpoint",
                json={"label": "cp1"})
    data = client.get(f"/api/v1/can/recording/sessions/{sid}/checkpoints").get_json()
    assert data["count"] >= 1


def test_session_checkpoints_404(client):
    r = client.get("/api/v1/can/recording/sessions/no_such/checkpoints")
    assert r.status_code == 404


# ── 91.4 GET /can/recording/sessions/<id>/export.csv checkpoint slice ─────────

def test_session_export_csv_checkpoint_slice_200(client):
    from opensdv.runtime import recording_sessions as rs
    sid = _new_session(client, "slice_91")
    sess_entry = rs.get(sid)
    rec = sess_entry["recorder"]
    rec.add_checkpoint("A")
    time.sleep(0.01)
    rec.record_entry({"time": time.time(), "signals": {"X": 1.0}, "channel": "v", "data": ""})
    rec.add_checkpoint("B")
    r = client.get(f"/api/v1/can/recording/sessions/{sid}/export.csv"
                   "?from_checkpoint=A&to_checkpoint=B")
    assert r.status_code == 200


def test_session_export_csv_200(client):
    sid = _new_session(client, "plain_91")
    r = client.get(f"/api/v1/can/recording/sessions/{sid}/export.csv")
    assert r.status_code == 200
