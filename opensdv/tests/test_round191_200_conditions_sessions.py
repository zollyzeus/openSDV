"""Rounds 191-200: Signal conditions and recording session advanced ops."""
import time
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def session_id(client):
    """A fresh recording session for use in tests."""
    r = client.post("/api/v1/can/recording/sessions", json={"name": "testsess"})
    assert r.status_code == 201
    sid = r.get_json()["id"]
    client.post(f"/api/v1/can/recording/sessions/{sid}/stop")
    return sid


# ── Round 191: create signal condition ────────────────────────────────────────

def test_create_condition_returns_201(client):
    r = client.post("/api/v1/can/signals/conditions",
                    json={"signal": "RPM", "op": "gt", "threshold": 3000})
    assert r.status_code == 201


def test_create_condition_shape(client):
    r = client.post("/api/v1/can/signals/conditions",
                    json={"signal": "Speed", "op": "lt", "threshold": 100})
    data = r.get_json()
    for key in ("id", "signal", "op", "threshold", "created"):
        assert key in data, f"missing key: {key}"


def test_create_condition_missing_signal(client):
    r = client.post("/api/v1/can/signals/conditions",
                    json={"op": "gt", "threshold": 50})
    assert r.status_code == 400


def test_create_condition_invalid_op(client):
    r = client.post("/api/v1/can/signals/conditions",
                    json={"signal": "RPM", "op": "between", "threshold": 100})
    assert r.status_code == 400


def test_create_condition_missing_threshold(client):
    r = client.post("/api/v1/can/signals/conditions",
                    json={"signal": "RPM", "op": "gt"})
    assert r.status_code == 400


def test_create_condition_non_numeric_threshold(client):
    r = client.post("/api/v1/can/signals/conditions",
                    json={"signal": "RPM", "op": "gt", "threshold": "fast"})
    assert r.status_code == 400


# ── Round 192: list signal conditions ────────────────────────────────────────

def test_list_conditions_returns_200(client):
    r = client.get("/api/v1/can/signals/conditions")
    assert r.status_code == 200


def test_list_conditions_shape(client):
    r = client.get("/api/v1/can/signals/conditions")
    data = r.get_json()
    assert "conditions" in data
    assert "count" in data


def test_list_conditions_after_create(client):
    client.post("/api/v1/can/signals/conditions",
                json={"signal": "Temp", "op": "gte", "threshold": 90})
    r = client.get("/api/v1/can/signals/conditions")
    assert r.get_json()["count"] >= 1


def test_list_conditions_filter_by_signal(client):
    client.post("/api/v1/can/signals/conditions",
                json={"signal": "FilterSig", "op": "eq", "threshold": 1})
    r = client.get("/api/v1/can/signals/conditions?signal=FilterSig")
    results = r.get_json()["conditions"]
    assert all(c["signal"] == "FilterSig" for c in results)


# ── Round 193: delete signal condition ────────────────────────────────────────

def test_delete_condition_unknown(client):
    r = client.delete("/api/v1/can/signals/conditions/cond_nope")
    assert r.status_code == 404


def test_delete_condition_returns_200(client):
    r = client.post("/api/v1/can/signals/conditions",
                    json={"signal": "X", "op": "gt", "threshold": 0})
    cond_id = r.get_json()["id"]
    r2 = client.delete(f"/api/v1/can/signals/conditions/{cond_id}")
    assert r2.status_code == 200


def test_delete_condition_removes_it(client):
    r = client.post("/api/v1/can/signals/conditions",
                    json={"signal": "Y", "op": "lt", "threshold": 5})
    cond_id = r.get_json()["id"]
    client.delete(f"/api/v1/can/signals/conditions/{cond_id}")
    r2 = client.delete(f"/api/v1/can/signals/conditions/{cond_id}")
    assert r2.status_code == 404


# ── Round 194: evaluate signal condition ─────────────────────────────────────

def test_evaluate_condition_unknown(client):
    r = client.post("/api/v1/can/signals/conditions/cond_nope/evaluate")
    assert r.status_code == 404


def test_evaluate_condition_no_data(client):
    r = client.post("/api/v1/can/signals/conditions",
                    json={"signal": "NoDataSig", "op": "gt", "threshold": 0})
    cond_id = r.get_json()["id"]
    r2 = client.post(f"/api/v1/can/signals/conditions/{cond_id}/evaluate")
    assert r2.status_code == 200
    data = r2.get_json()
    assert data["triggered"] is False
    assert data["value"] is None


def test_evaluate_condition_with_data(client):
    # Inject signal value via bulk force endpoint (signals key)
    client.post("/api/v1/can/signals/force",
                json={"signals": {"EvalSig": 5000.0}})
    r = client.post("/api/v1/can/signals/conditions",
                    json={"signal": "EvalSig", "op": "gt", "threshold": 3000})
    cond_id = r.get_json()["id"]
    r2 = client.post(f"/api/v1/can/signals/conditions/{cond_id}/evaluate")
    assert r2.status_code == 200
    assert r2.get_json()["triggered"] is True


# ── Round 195: triggered conditions ──────────────────────────────────────────

def test_triggered_conditions_returns_200(client):
    r = client.get("/api/v1/can/signals/conditions/triggered")
    assert r.status_code == 200


def test_triggered_conditions_shape(client):
    r = client.get("/api/v1/can/signals/conditions/triggered")
    data = r.get_json()
    assert "triggered" in data
    assert "count" in data


def test_triggered_conditions_count(client):
    client.post("/api/v1/can/signals/force",
                json={"signals": {"TrigSig": 999.0}})
    client.post("/api/v1/can/signals/conditions",
                json={"signal": "TrigSig", "op": "gt", "threshold": 500})
    r = client.get("/api/v1/can/signals/conditions/triggered")
    assert r.get_json()["count"] >= 1


# ── Round 196: session CSV export ────────────────────────────────────────────

def test_session_export_csv_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/sess_nope/export.csv")
    assert r.status_code == 404


def test_session_export_csv_returns_200(client, session_id):
    r = client.get(f"/api/v1/can/recording/sessions/{session_id}/export.csv")
    assert r.status_code == 200


def test_session_export_csv_content_type(client, session_id):
    r = client.get(f"/api/v1/can/recording/sessions/{session_id}/export.csv")
    assert "text/csv" in r.content_type


# ── Round 197: session paginated frames ───────────────────────────────────────

def test_session_frames_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/sess_nope/frames")
    assert r.status_code == 404


def test_session_frames_returns_200(client, session_id):
    r = client.get(f"/api/v1/can/recording/sessions/{session_id}/frames")
    assert r.status_code == 200


def test_session_frames_shape(client, session_id):
    r = client.get(f"/api/v1/can/recording/sessions/{session_id}/frames")
    data = r.get_json()
    for key in ("session_id", "total", "offset", "limit", "frames"):
        assert key in data, f"missing key: {key}"


def test_session_frames_invalid_limit(client, session_id):
    r = client.get(f"/api/v1/can/recording/sessions/{session_id}/frames?limit=abc")
    assert r.status_code == 400


# ── Round 198: session trim ────────────────────────────────────────────────────

def test_session_trim_unknown(client):
    r = client.post("/api/v1/can/recording/sessions/sess_nope/trim",
                    json={"start_time": 0})
    assert r.status_code == 404


def test_session_trim_no_params(client, session_id):
    r = client.post(f"/api/v1/can/recording/sessions/{session_id}/trim", json={})
    assert r.status_code == 400


def test_session_trim_returns_200(client, session_id):
    now = time.time()
    r = client.post(f"/api/v1/can/recording/sessions/{session_id}/trim",
                    json={"start_time": now - 3600, "end_time": now + 3600})
    assert r.status_code == 200


def test_session_trim_shape(client, session_id):
    r = client.post(f"/api/v1/can/recording/sessions/{session_id}/trim",
                    json={"end_time": time.time() + 1000})
    data = r.get_json()
    assert "trimmed_to" in data


# ── Round 199: sessions export all ───────────────────────────────────────────

def test_sessions_export_all_returns_200(client):
    r = client.get("/api/v1/can/recording/sessions/export")
    assert r.status_code == 200


def test_sessions_export_all_shape(client):
    r = client.get("/api/v1/can/recording/sessions/export")
    data = r.get_json()
    assert "sessions" in data
    assert "count" in data


# ── Round 200: session duplicate ─────────────────────────────────────────────

def test_session_duplicate_unknown(client):
    r = client.post("/api/v1/can/recording/sessions/sess_nope/duplicate", json={})
    assert r.status_code == 404


def test_session_duplicate_returns_201(client, session_id):
    r = client.post(f"/api/v1/can/recording/sessions/{session_id}/duplicate", json={})
    assert r.status_code == 201


def test_session_duplicate_new_id(client, session_id):
    r = client.post(f"/api/v1/can/recording/sessions/{session_id}/duplicate", json={})
    assert r.get_json()["id"] != session_id


def test_session_duplicate_with_name(client, session_id):
    r = client.post(f"/api/v1/can/recording/sessions/{session_id}/duplicate",
                    json={"name": "my_copy"})
    assert r.status_code == 201
    assert r.get_json()["name"] == "my_copy"
