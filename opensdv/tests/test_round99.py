"""Round 99: SIL-Kit connect and status endpoints."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _make_bridge(client):
    r = client.post("/api/v1/silkit/bridges",
                    json={"channel": "vcan0", "network": "CAN1"})
    assert r.status_code in (201, 200)
    return r.get_json()["id"]


# ── 99.1 Existing endpoints (verify still work) ───────────────────────────────

def test_silkit_list_200(client):
    r = client.get("/api/v1/silkit/bridges")
    assert r.status_code == 200
    assert "bridges" in r.get_json()


def test_silkit_create_has_id(client):
    data = client.post("/api/v1/silkit/bridges",
                       json={"channel": "vcan0"}).get_json()
    assert "id" in data
    assert data["id"].startswith("sk_")


def test_silkit_get_200(client):
    bid = _make_bridge(client)
    r = client.get(f"/api/v1/silkit/bridges/{bid}")
    assert r.status_code == 200


def test_silkit_get_404(client):
    r = client.get("/api/v1/silkit/bridges/no_such")
    assert r.status_code == 404


# ── 99.2 POST /silkit/bridges/<id>/connect ────────────────────────────────────

def test_silkit_connect_200(client):
    bid = _make_bridge(client)
    r = client.post(f"/api/v1/silkit/bridges/{bid}/connect",
                    json={"registry_uri": "silkit://localhost:8500"})
    assert r.status_code == 200


def test_silkit_connect_updates_uri(client):
    bid = _make_bridge(client)
    client.post(f"/api/v1/silkit/bridges/{bid}/connect",
                json={"registry_uri": "silkit://localhost:9999"})
    data = client.get(f"/api/v1/silkit/bridges/{bid}").get_json()
    assert data.get("registry_uri") == "silkit://localhost:9999"


def test_silkit_connect_missing_uri_400(client):
    bid = _make_bridge(client)
    r = client.post(f"/api/v1/silkit/bridges/{bid}/connect", json={})
    assert r.status_code == 400


def test_silkit_connect_404(client):
    r = client.post("/api/v1/silkit/bridges/no_such/connect",
                    json={"registry_uri": "silkit://localhost:8500"})
    assert r.status_code == 404


# ── 99.3 GET /silkit/bridges/<id>/status ─────────────────────────────────────

def test_silkit_status_200(client):
    bid = _make_bridge(client)
    r = client.get(f"/api/v1/silkit/bridges/{bid}/status")
    assert r.status_code == 200


def test_silkit_status_404(client):
    r = client.get("/api/v1/silkit/bridges/no_such/status")
    assert r.status_code == 404


# ── 99.4 DELETE /silkit/bridges/<id> ─────────────────────────────────────────

def test_silkit_delete_204(client):
    bid = _make_bridge(client)
    r = client.delete(f"/api/v1/silkit/bridges/{bid}")
    assert r.status_code == 204


def test_silkit_delete_404(client):
    r = client.delete("/api/v1/silkit/bridges/no_such")
    assert r.status_code == 404
