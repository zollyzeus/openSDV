"""Round 106: UDS security access REST — algorithm listing and unlock."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── 106.1 GET /can/security/algorithms ────────────────────────────────────────

def test_security_algorithms_200(client):
    r = client.get("/api/v1/can/security/algorithms")
    assert r.status_code == 200


def test_security_algorithms_has_list(client):
    data = client.get("/api/v1/can/security/algorithms").get_json()
    assert "algorithms" in data
    assert isinstance(data["algorithms"], list)


def test_security_algorithms_includes_demo(client):
    data = client.get("/api/v1/can/security/algorithms").get_json()
    assert "xor-demo" in data["algorithms"]


# ── 106.2 POST /uds/servers/<id>/security/unlock ──────────────────────────────

def _create_uds_server(client):
    r = client.post("/api/v1/uds/servers",
                    json={"channel": "vcan0", "req_id": "0x7E0", "resp_id": "0x7E8"})
    assert r.status_code == 201
    return r.get_json()["id"]


def test_security_unlock_200(client):
    sid = _create_uds_server(client)
    r = client.post(f"/api/v1/uds/servers/{sid}/security/unlock",
                    json={"algorithm": "xor-demo", "seed": "0x1234"})
    assert r.status_code == 200


def test_security_unlock_has_key(client):
    sid = _create_uds_server(client)
    data = client.post(f"/api/v1/uds/servers/{sid}/security/unlock",
                       json={"algorithm": "xor-demo", "seed": "0x1234"}).get_json()
    assert "key" in data
    assert "key_hex" in data


def test_security_unlock_xor_demo_correct(client):
    sid = _create_uds_server(client)
    data = client.post(f"/api/v1/uds/servers/{sid}/security/unlock",
                       json={"algorithm": "xor-demo", "seed": 0x0000}).get_json()
    assert data["key"] == 0x5A3C


def test_security_unlock_unknown_algo_404(client):
    sid = _create_uds_server(client)
    r = client.post(f"/api/v1/uds/servers/{sid}/security/unlock",
                    json={"algorithm": "no-such-algo", "seed": "0x1234"})
    assert r.status_code == 404


def test_security_unlock_missing_seed_400(client):
    sid = _create_uds_server(client)
    r = client.post(f"/api/v1/uds/servers/{sid}/security/unlock",
                    json={"algorithm": "xor-demo"})
    assert r.status_code == 400


def test_security_unlock_unknown_server_404(client):
    r = client.post("/api/v1/uds/servers/no_such/security/unlock",
                    json={"algorithm": "xor-demo", "seed": "0x1234"})
    assert r.status_code == 404
