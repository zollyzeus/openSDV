"""Round 111/112: Plugin registry REST and security algorithm plugins."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── 111.1 GET /plugins ─────────────────────────────────────────────────────────

def test_list_plugins_200(client):
    r = client.get("/api/v1/plugins")
    assert r.status_code == 200


def test_list_plugins_has_extension_points(client):
    data = client.get("/api/v1/plugins").get_json()
    assert "extension_points" in data


# ── 111.2 GET /plugins/<extension_point> ──────────────────────────────────────

def test_list_security_algorithms_200(client):
    r = client.get("/api/v1/plugins/security_algorithm")
    assert r.status_code == 200


def test_list_security_algorithms_has_list(client):
    data = client.get("/api/v1/plugins/security_algorithm").get_json()
    assert "algorithms" in data or "plugins" in data


def test_list_security_algorithms_includes_demo(client):
    data = client.get("/api/v1/plugins/security_algorithm").get_json()
    alg_list = data.get("algorithms") or data.get("plugins") or []
    assert "xor-demo" in alg_list


# ── 111.3 DELETE /plugins/<extension_point>/<name> ────────────────────────────

def test_unregister_plugin_404_unknown(client):
    r = client.delete("/api/v1/plugins/no_such_point/no_such_name")
    assert r.status_code == 404


# ── 112: Security algorithm plugins REST ──────────────────────────────────────

def test_register_security_algorithm_201(client):
    r = client.post("/api/v1/plugins/security_algorithm",
                    json={"name": "test-algo", "xor_mask": "0xBEEF"})
    assert r.status_code == 201


def test_register_security_algorithm_appears_in_list(client):
    client.post("/api/v1/plugins/security_algorithm",
                json={"name": "test-algo2", "xor_mask": "0x1234"})
    data = client.get("/api/v1/plugins/security_algorithm").get_json()
    alg_list = data.get("algorithms") or data.get("plugins") or []
    assert "test-algo2" in alg_list


def test_register_security_algorithm_missing_name_400(client):
    r = client.post("/api/v1/plugins/security_algorithm", json={"xor_mask": "0x1234"})
    assert r.status_code == 400


def test_unregister_security_algorithm_200(client):
    client.post("/api/v1/plugins/security_algorithm",
                json={"name": "to-remove", "xor_mask": "0xABCD"})
    r = client.delete("/api/v1/plugins/security_algorithm/to-remove")
    assert r.status_code == 200


def test_unregistered_algorithm_removed_from_list(client):
    client.post("/api/v1/plugins/security_algorithm",
                json={"name": "temp-algo", "xor_mask": "0x0001"})
    client.delete("/api/v1/plugins/security_algorithm/temp-algo")
    data = client.get("/api/v1/plugins/security_algorithm").get_json()
    alg_list = data.get("algorithms") or data.get("plugins") or []
    assert "temp-algo" not in alg_list


def test_registered_algorithm_computes_correct_key(client):
    client.post("/api/v1/plugins/security_algorithm",
                json={"name": "test-xor-ff", "xor_mask": "0x00FF"})
    from opensdv.protocols import security as sec
    key_fn = sec.get("test-xor-ff")
    assert key_fn(0x0000) == 0x00FF
