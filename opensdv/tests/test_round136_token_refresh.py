"""Round 136: Token refresh endpoint — POST /auth/tokens/refresh."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_token_refresh_returns_new_token(client):
    r = client.post("/api/v1/auth/tokens/refresh")
    assert r.status_code == 200
    data = r.get_json()
    assert "token" in data
    assert "username" in data
    assert "role" in data
    assert "expires_in" in data


def test_token_refresh_requires_auth(client):
    r = client.post("/api/v1/auth/tokens/refresh",
                    headers={"Authorization": ""})
    assert r.status_code == 401


def test_token_refresh_does_not_revoke_old_token(client):
    """Refresh issues a new token; the old one stays valid until expiry or explicit logout."""
    r1 = client.post("/api/v1/auth/tokens/refresh")
    assert r1.status_code == 200
    new_token = r1.get_json()["token"]
    # Old conftest token (still valid — refresh doesn't revoke it)
    r2 = client.post("/api/v1/auth/tokens/refresh")
    assert r2.status_code == 200  # conftest token still accepted


def test_token_refresh_username_preserved(client):
    r = client.post("/api/v1/auth/tokens/refresh")
    assert r.get_json()["username"] == "pytest-admin"
