"""Round 116/117/118: User management REST, token revocation, role-based audit."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _get_admin_token(client):
    from opensdv.tests.conftest import ADMIN_TOKEN
    return ADMIN_TOKEN


# ── 116.1 PATCH /auth/users/<username> ────────────────────────────────────────

def test_patch_user_role_200(client):
    from opensdv import auth
    auth.store().create("patchme", "password123", "viewer")
    r = client.patch("/api/v1/auth/users/patchme", json={"role": "tester"})
    assert r.status_code == 200


def test_patch_user_role_updated(client):
    from opensdv import auth
    auth.store().create("patchme2", "password123", "viewer")
    client.patch("/api/v1/auth/users/patchme2", json={"role": "tester"})
    assert auth.store().role_of("patchme2") == "tester"


def test_patch_user_invalid_role_400(client):
    from opensdv import auth
    auth.store().create("patchme3", "password123", "viewer")
    r = client.patch("/api/v1/auth/users/patchme3", json={"role": "superuser"})
    assert r.status_code == 400


def test_patch_user_404_unknown(client):
    r = client.patch("/api/v1/auth/users/no_such_user_xyz", json={"role": "viewer"})
    assert r.status_code == 404


# ── 116.2 DELETE /auth/users/<username> ───────────────────────────────────────

def test_delete_user_200(client):
    from opensdv import auth
    auth.store().create("deleteme", "password123", "viewer")
    r = client.delete("/api/v1/auth/users/deleteme")
    assert r.status_code == 200


def test_delete_user_removed(client):
    from opensdv import auth
    auth.store().create("deleteme2", "password123", "viewer")
    client.delete("/api/v1/auth/users/deleteme2")
    users = [u["username"] for u in auth.store().list_users()]
    assert "deleteme2" not in users


def test_delete_user_404_unknown(client):
    r = client.delete("/api/v1/auth/users/no_such_user_xyz2")
    assert r.status_code == 404


# ── 116.3 POST /auth/users/<username>/rotate-password ─────────────────────────

def test_rotate_password_200(client):
    from opensdv import auth
    auth.store().create("rotateme", "password123", "viewer")
    r = client.post("/api/v1/auth/users/rotateme/rotate-password",
                    json={"password": "newpassword456"})
    assert r.status_code == 200


def test_rotate_password_works(client):
    from opensdv import auth
    auth.store().create("rotateme2", "password123", "viewer")
    client.post("/api/v1/auth/users/rotateme2/rotate-password",
                json={"password": "newpassword789"})
    assert auth.store().verify("rotateme2", "newpassword789") is not None


def test_rotate_password_auto_generates(client):
    from opensdv import auth
    auth.store().create("rotateme3", "password123", "viewer")
    data = client.post("/api/v1/auth/users/rotateme3/rotate-password", json={}).get_json()
    assert "new_password" in data


def test_rotate_password_404_unknown(client):
    r = client.post("/api/v1/auth/users/no_such_user_xyz3/rotate-password",
                    json={"password": "newpassword123"})
    assert r.status_code == 404


# ── 117: Token revocation ─────────────────────────────────────────────────────

def test_revoke_token_200(client):
    from opensdv import auth
    auth.store().create("revoke_test_user", "password123", "viewer")
    token = auth.issue_token("revoke_test_user")
    r = client.post("/api/v1/auth/tokens/revoke", json={"token": token})
    assert r.status_code == 200


def test_revoke_token_returns_revoked(client):
    from opensdv import auth
    auth.store().create("revoke_test_user2", "password123", "viewer")
    token = auth.issue_token("revoke_test_user2")
    data = client.post("/api/v1/auth/tokens/revoke", json={"token": token}).get_json()
    assert data.get("revoked") is True
