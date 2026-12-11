"""Round 100: Multi-channel signal routing."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _add_rule(client, src="vcan0", dst="vcan1", signal=None):
    body = {"src_channel": src, "dst_channel": dst}
    if signal:
        body["signal"] = signal
    r = client.post("/api/v1/can/routing/rules", json=body)
    assert r.status_code == 201
    return r.get_json()["id"]


# ── 100.1 POST /can/routing/rules ────────────────────────────────────────────

def test_routing_add_201(client):
    r = client.post("/api/v1/can/routing/rules",
                    json={"src_channel": "vcan0", "dst_channel": "vcan1"})
    assert r.status_code == 201


def test_routing_add_has_id(client):
    data = client.post("/api/v1/can/routing/rules",
                       json={"src_channel": "vcan0", "dst_channel": "vcan1"}).get_json()
    assert "id" in data
    assert data["id"].startswith("rt_")


def test_routing_add_missing_src_400(client):
    r = client.post("/api/v1/can/routing/rules", json={"dst_channel": "vcan1"})
    assert r.status_code == 400


def test_routing_add_same_channels_400(client):
    r = client.post("/api/v1/can/routing/rules",
                    json={"src_channel": "vcan0", "dst_channel": "vcan0"})
    assert r.status_code == 400


def test_routing_add_with_signal(client):
    data = client.post("/api/v1/can/routing/rules",
                       json={"src_channel": "vcan0", "dst_channel": "vcan1",
                             "signal": "RPM"}).get_json()
    assert data["signal"] == "RPM"


def test_routing_add_with_rename(client):
    data = client.post("/api/v1/can/routing/rules",
                       json={"src_channel": "vcan0", "dst_channel": "vcan1",
                             "signal": "RPM", "rename": "RPM_COPY"}).get_json()
    assert data["rename"] == "RPM_COPY"


# ── 100.2 GET /can/routing/rules ─────────────────────────────────────────────

def test_routing_list_200(client):
    r = client.get("/api/v1/can/routing/rules")
    assert r.status_code == 200
    assert "rules" in r.get_json()


def test_routing_list_count(client):
    _add_rule(client)
    data = client.get("/api/v1/can/routing/rules").get_json()
    assert data["count"] >= 1


# ── 100.3 GET /can/routing/rules/<id> ────────────────────────────────────────

def test_routing_get_200(client):
    rid = _add_rule(client)
    r = client.get(f"/api/v1/can/routing/rules/{rid}")
    assert r.status_code == 200


def test_routing_get_404(client):
    r = client.get("/api/v1/can/routing/rules/no_such")
    assert r.status_code == 404


# ── 100.4 PATCH /can/routing/rules/<id> ──────────────────────────────────────

def test_routing_patch_disable(client):
    rid = _add_rule(client)
    data = client.patch(f"/api/v1/can/routing/rules/{rid}",
                        json={"enabled": False}).get_json()
    assert data["enabled"] is False


def test_routing_patch_missing_enabled_400(client):
    rid = _add_rule(client)
    r = client.patch(f"/api/v1/can/routing/rules/{rid}", json={})
    assert r.status_code == 400


# ── 100.5 DELETE /can/routing/rules/<id> ─────────────────────────────────────

def test_routing_delete_204(client):
    rid = _add_rule(client)
    r = client.delete(f"/api/v1/can/routing/rules/{rid}")
    assert r.status_code == 204


def test_routing_delete_404(client):
    r = client.delete("/api/v1/can/routing/rules/no_such")
    assert r.status_code == 404
