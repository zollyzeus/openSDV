"""Round 113/114/115: Trace filter REST, signal replay PATCH, replay progress."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── 113: Trace filter REST ─────────────────────────────────────────────────────

def test_trace_filter_200(client):
    r = client.post("/api/v1/can/trace/filter", json={"expr": "id == 0x100"})
    assert r.status_code == 200


def test_trace_filter_valid_expr(client):
    data = client.post("/api/v1/can/trace/filter", json={"expr": "id == 0x100"}).get_json()
    assert data["valid"] is True


def test_trace_filter_has_matched(client):
    data = client.post("/api/v1/can/trace/filter", json={"expr": "id == 0x100"}).get_json()
    assert "matched" in data
    assert "total" in data


def test_trace_filter_invalid_expr_400(client):
    r = client.post("/api/v1/can/trace/filter", json={"expr": "bad expression here !!!"})
    assert r.status_code == 400


def test_trace_filter_empty_expr_matches_all(client):
    data = client.post("/api/v1/can/trace/filter", json={"expr": ""}).get_json()
    assert data["valid"] is True
    assert data["matched"] == data["total"]


# ── 114: Signal replay PATCH ───────────────────────────────────────────────────

def test_patch_signal_replay_200(client):
    r = client.patch("/api/v1/can/signals/replay", json={"speed": 2.0})
    assert r.status_code == 200


def test_patch_signal_replay_returns_status(client):
    data = client.patch("/api/v1/can/signals/replay", json={"speed": 1.5}).get_json()
    assert "status" in data


def test_patch_signal_replay_invalid_speed_400(client):
    r = client.patch("/api/v1/can/signals/replay", json={"speed": -1.0})
    assert r.status_code == 400


# ── 115: Replay session progress ──────────────────────────────────────────────

def test_replay_progress_404_unknown(client):
    r = client.get("/api/v1/can/replay/no_such/progress")
    assert r.status_code == 404
