"""Round 85: CAN Gateway REST surface."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── 85.1 POST /can/gateway/rules ─────────────────────────────────────────────

def test_gateway_add_201(client):
    r = client.post("/api/v1/can/gateway/rules",
                    json={"src": "vcan0", "dst": "vcan1"})
    assert r.status_code == 201


def test_gateway_add_has_id(client):
    data = client.post("/api/v1/can/gateway/rules",
                       json={"src": "vcan0", "dst": "vcan1"}).get_json()
    assert "id" in data
    assert data["id"].startswith("gw_")


def test_gateway_add_missing_src_400(client):
    r = client.post("/api/v1/can/gateway/rules", json={"dst": "vcan1"})
    assert r.status_code == 400


def test_gateway_add_same_src_dst_400(client):
    r = client.post("/api/v1/can/gateway/rules",
                    json={"src": "vcan0", "dst": "vcan0"})
    assert r.status_code == 400


def test_gateway_add_with_ids(client):
    data = client.post("/api/v1/can/gateway/rules",
                       json={"src": "vcan0", "dst": "vcan1", "ids": [0x100, 0x200]}).get_json()
    assert data["ids"] == [0x100, 0x200]


def test_gateway_add_with_transform(client):
    data = client.post("/api/v1/can/gateway/rules",
                       json={"src": "vcan0", "dst": "vcan1",
                             "transform": [{"offset": 0, "mask": 0xF0, "value": 0x0A}]}).get_json()
    assert len(data["transform"]) == 1


# ── 85.2 GET /can/gateway/rules ──────────────────────────────────────────────

def test_gateway_list_200(client):
    r = client.get("/api/v1/can/gateway/rules")
    assert r.status_code == 200
    assert "rules" in r.get_json()


def test_gateway_list_count(client):
    client.post("/api/v1/can/gateway/rules", json={"src": "vcan0", "dst": "vcan1"})
    data = client.get("/api/v1/can/gateway/rules").get_json()
    assert data["count"] >= 1


# ── 85.3 GET /can/gateway/rules/<id> ─────────────────────────────────────────

def test_gateway_get_200(client):
    gw_id = client.post("/api/v1/can/gateway/rules",
                        json={"src": "vcan0", "dst": "vcan1"}).get_json()["id"]
    r = client.get(f"/api/v1/can/gateway/rules/{gw_id}")
    assert r.status_code == 200


def test_gateway_get_404(client):
    r = client.get("/api/v1/can/gateway/rules/no_such")
    assert r.status_code == 404


# ── 85.4 DELETE /can/gateway/rules/<id> ──────────────────────────────────────

def test_gateway_delete_204(client):
    gw_id = client.post("/api/v1/can/gateway/rules",
                        json={"src": "vcan0", "dst": "vcan1"}).get_json()["id"]
    r = client.delete(f"/api/v1/can/gateway/rules/{gw_id}")
    assert r.status_code == 204


def test_gateway_delete_404(client):
    r = client.delete("/api/v1/can/gateway/rules/no_such")
    assert r.status_code == 404


# ── 85.5 PATCH /can/gateway/rules/<id> ───────────────────────────────────────

def test_gateway_patch_disable(client):
    gw_id = client.post("/api/v1/can/gateway/rules",
                        json={"src": "vcan0", "dst": "vcan1"}).get_json()["id"]
    data = client.patch(f"/api/v1/can/gateway/rules/{gw_id}",
                        json={"enabled": False}).get_json()
    assert data["enabled"] is False


def test_gateway_patch_missing_enabled_400(client):
    gw_id = client.post("/api/v1/can/gateway/rules",
                        json={"src": "vcan0", "dst": "vcan1"}).get_json()["id"]
    r = client.patch(f"/api/v1/can/gateway/rules/{gw_id}", json={})
    assert r.status_code == 400


# ── 85.6 POST /can/gateway/rules/<id>/test ───────────────────────────────────

def test_gateway_test_transform(client):
    gw_id = client.post("/api/v1/can/gateway/rules",
                        json={"src": "vcan0", "dst": "vcan1",
                              "transform": [{"offset": 0, "mask": 0x0F, "value": 0xA0}]}).get_json()["id"]
    data = client.post(f"/api/v1/can/gateway/rules/{gw_id}/test",
                       json={"data": "DEADBEEF"}).get_json()
    assert "output" in data
    assert "input" in data


def test_gateway_test_no_data_400(client):
    gw_id = client.post("/api/v1/can/gateway/rules",
                        json={"src": "vcan0", "dst": "vcan1"}).get_json()["id"]
    r = client.post(f"/api/v1/can/gateway/rules/{gw_id}/test", json={})
    assert r.status_code == 400


def test_gateway_test_404(client):
    r = client.post("/api/v1/can/gateway/rules/no_such/test", json={"data": "00"})
    assert r.status_code == 404
