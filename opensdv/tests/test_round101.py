"""Round 101: Webhook delivery history and test endpoint."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _add_hook(client, url="http://example.com/hook"):
    r = client.post("/api/v1/can/webhooks",
                    json={"url": url, "events": ["alert"]})
    assert r.status_code == 201
    return r.get_json()["webhook"]["id"]


# ── 101.1 POST /can/webhooks — max_retries / retry_delay_ms ──────────────────

def test_webhook_add_with_retry_config(client):
    r = client.post("/api/v1/can/webhooks",
                    json={"url": "http://example.com/hook", "events": ["*"],
                          "max_retries": 5, "retry_delay_ms": 500})
    assert r.status_code == 201
    data = r.get_json()["webhook"]
    assert data["max_retries"] == 5
    assert data["retry_delay_ms"] == 500


def test_webhook_add_defaults_retry(client):
    data = client.post("/api/v1/can/webhooks",
                       json={"url": "http://example.com/hook", "events": ["*"]}
                       ).get_json()["webhook"]
    assert data["max_retries"] == 3
    assert data["retry_delay_ms"] == 1000


# ── 101.2 GET /can/webhooks/<id>/deliveries ───────────────────────────────────

def test_webhook_deliveries_200(client):
    hid = _add_hook(client)
    r = client.get(f"/api/v1/can/webhooks/{hid}/deliveries")
    assert r.status_code == 200


def test_webhook_deliveries_has_list(client):
    hid = _add_hook(client)
    data = client.get(f"/api/v1/can/webhooks/{hid}/deliveries").get_json()
    assert "deliveries" in data
    assert isinstance(data["deliveries"], list)


def test_webhook_deliveries_404(client):
    r = client.get("/api/v1/can/webhooks/no_such/deliveries")
    assert r.status_code == 404


def test_webhook_deliveries_limit(client):
    hid = _add_hook(client)
    r = client.get(f"/api/v1/can/webhooks/{hid}/deliveries?limit=10")
    assert r.status_code == 200
    data = r.get_json()
    assert len(data["deliveries"]) <= 10


def test_webhook_deliveries_count_matches(client):
    hid = _add_hook(client)
    data = client.get(f"/api/v1/can/webhooks/{hid}/deliveries").get_json()
    assert data["count"] == len(data["deliveries"])


# ── 101.3 POST /can/webhooks/<id>/test ───────────────────────────────────────

def test_webhook_test_404(client):
    r = client.post("/api/v1/can/webhooks/no_such/test")
    assert r.status_code == 404


def test_webhook_test_returns_record(client):
    hid = _add_hook(client)
    r = client.post(f"/api/v1/can/webhooks/{hid}/test")
    # Will fail delivery (no real server), but returns a delivery record
    assert r.status_code == 200
    data = r.get_json()
    assert "id" in data
    assert "event" in data
    assert data["event"] == "test"


def test_webhook_test_record_has_success_field(client):
    hid = _add_hook(client)
    data = client.post(f"/api/v1/can/webhooks/{hid}/test").get_json()
    assert "success" in data


def test_webhook_test_record_has_latency(client):
    hid = _add_hook(client)
    data = client.post(f"/api/v1/can/webhooks/{hid}/test").get_json()
    assert "latency_ms" in data


def test_webhook_test_appears_in_deliveries(client):
    hid = _add_hook(client)
    client.post(f"/api/v1/can/webhooks/{hid}/test")
    data = client.get(f"/api/v1/can/webhooks/{hid}/deliveries").get_json()
    assert data["count"] >= 1
    events = [d["event"] for d in data["deliveries"]]
    assert "test" in events
