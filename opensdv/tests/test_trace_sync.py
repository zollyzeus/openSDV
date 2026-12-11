"""Tests for POST/DELETE/GET /can/trace/sync — trace SYNC point (B3)."""
import os
import pytest

os.environ.setdefault("OPENSDV_TEST_SETUP", "1")

from opensdv.web.app import create_app


@pytest.fixture(scope="module")
def client():
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


@pytest.fixture(autouse=True)
def reset_sync(client):
    """Clear any sync point before each test."""
    client.delete("/api/v1/can/trace/sync")
    yield
    client.delete("/api/v1/can/trace/sync")


def test_get_sync_initially_not_set(client):
    r = client.get("/api/v1/can/trace/sync")
    assert r.status_code == 200
    assert r.get_json()["sync"]["set"] is False


def test_post_sync_sets_point(client):
    r = client.post("/api/v1/can/trace/sync")
    assert r.status_code == 200
    body = r.get_json()
    assert body["sync"]["set"] is True
    assert isinstance(body["sync"]["at"], float)


def test_get_sync_after_set_returns_at(client):
    client.post("/api/v1/can/trace/sync")
    r = client.get("/api/v1/can/trace/sync")
    assert r.status_code == 200
    body = r.get_json()
    assert body["sync"]["set"] is True
    assert "at" in body["sync"]


def test_delete_sync_clears_point(client):
    client.post("/api/v1/can/trace/sync")
    r = client.delete("/api/v1/can/trace/sync")
    assert r.status_code == 200
    assert r.get_json()["sync"]["set"] is False
    r2 = client.get("/api/v1/can/trace/sync")
    assert r2.get_json()["sync"]["set"] is False


def test_trace_response_includes_sync_field(client):
    r = client.get("/api/v1/can/trace?limit=1")
    assert r.status_code == 200
    body = r.get_json()
    assert "sync" in body


def test_trace_sync_field_set_after_post(client):
    client.post("/api/v1/can/trace/sync")
    r = client.get("/api/v1/can/trace?limit=1")
    body = r.get_json()
    assert body["sync"]["set"] is True
