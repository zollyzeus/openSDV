"""Round 137: Self-service password change — POST /auth/me/password."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_change_own_password_returns_200(client):
    r = client.post("/api/v1/auth/me/password",
                    json={"password": "new-password-123"})
    assert r.status_code == 200
    data = r.get_json()
    assert data.get("changed") is True


def test_change_own_password_requires_auth(client):
    r = client.post("/api/v1/auth/me/password",
                    json={"password": "new-password-456"},
                    headers={"Authorization": ""})
    assert r.status_code == 401


def test_change_own_password_requires_password_field(client):
    r = client.post("/api/v1/auth/me/password", json={})
    assert r.status_code == 400


def test_change_own_password_min_length_enforced(client):
    r = client.post("/api/v1/auth/me/password",
                    json={"password": "short"})
    assert r.status_code == 400
    assert "password" in r.get_json().get("error", "").lower()


def test_change_own_password_identifies_correct_user(client):
    r = client.post("/api/v1/auth/me/password",
                    json={"password": "another-password-xyz"})
    assert r.status_code == 200
    assert r.get_json()["username"] == "pytest-admin"
