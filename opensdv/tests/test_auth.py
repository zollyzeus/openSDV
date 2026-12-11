"""REST auth (Phase 12.3): user store bootstrap, login, bearer-token role enforcement, expiry, logout, user admin.

These tests send no token by passing an empty Authorization header, which suppresses the default admin token
that conftest.py attaches to other tests. Every role-based assertion uses a real token from a real login.
"""
import json
import time
import uuid

import pytest

from opensdv import auth
from opensdv.web.app import create_app


@pytest.fixture(scope="module")
def client():
    return create_app().test_client()


NO_TOKEN = {"Authorization": ""}


def _unique(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


def _login(client, username, password):
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password}, headers=NO_TOKEN)
    assert r.status_code == 200, r.get_data(as_text=True)
    return r.get_json()["token"]


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


def _make_user(client, role):
    """Create a user through the admin-only endpoint (the admin token is attached by default) and log in."""
    username, password = _unique(role), "a-long-enough-pw"
    r = client.post("/api/v1/auth/users", json={"username": username, "password": password, "role": role})
    assert r.status_code == 201, r.get_data(as_text=True)
    return username, password, _login(client, username, password)


# ---- user store --------------------------------------------------------------------------------------------

def test_fresh_store_creates_default_admin_with_random_password(tmp_path, capsys):
    store = auth.UserStore(tmp_path / "users.json")
    password = store.bootstrap()
    assert password and len(password) >= 12
    assert password not in ("admin", "password", "password123")
    assert store.verify("admin", password) == "admin"
    assert store.verify("admin", "admin") is None
    assert store.bootstrap() is None  # a second bootstrap never rewrites or re-prints a password


def test_user_store_file_is_private_and_holds_only_hashes(tmp_path):
    store = auth.UserStore(tmp_path / "users.json")
    password = store.bootstrap()
    store.create("alice", "alice-secret-pw", "tester")
    raw = (tmp_path / "users.json").read_text()
    assert password not in raw and "alice-secret-pw" not in raw
    assert "scrypt:" in raw  # werkzeug's current default KDF, not plaintext
    assert (tmp_path / "users.json").stat().st_mode & 0o077 == 0


def test_create_rejects_bad_role_short_password_and_duplicates(tmp_path):
    store = auth.UserStore(tmp_path / "users.json")
    store.bootstrap()
    with pytest.raises(auth.AuthError):
        store.create("bob", "long-enough-pw", "superuser")
    with pytest.raises(auth.AuthError):
        store.create("bob", "short", "viewer")
    store.create("bob", "long-enough-pw", "viewer")
    with pytest.raises(auth.AuthError):
        store.create("bob", "long-enough-pw", "viewer")


# ---- login -------------------------------------------------------------------------------------------------

def test_login_with_wrong_password_is_rejected(client):
    r = client.post("/api/v1/auth/login", json={"username": "admin", "password": "definitely-wrong"},
                    headers=NO_TOKEN)
    assert r.status_code == 401
    assert "token" not in r.get_json()


def test_login_with_unknown_user_is_rejected_with_same_message(client):
    r = client.post("/api/v1/auth/login", json={"username": _unique("ghost"), "password": "whatever-pw"},
                    headers=NO_TOKEN)
    assert r.status_code == 401
    assert r.get_json()["error"] == "invalid username or password"


def test_login_with_right_password_returns_usable_token(client):
    username, password, token = _make_user(client, "tester")
    r = client.get("/api/v1/auth/me", headers=_bearer(token))
    assert r.status_code == 200
    assert r.get_json() == {"username": username, "role": "tester"}


# ---- role enforcement on gated endpoints --------------------------------------------------------------------

def test_gated_endpoint_rejects_missing_token_with_401(client):
    r = client.post("/api/v1/can/send", json={}, headers=NO_TOKEN)
    assert r.status_code == 401
    assert r.headers.get("WWW-Authenticate", "").startswith("Bearer")


def test_gated_endpoint_rejects_garbage_token_with_401(client):
    r = client.post("/api/v1/can/send", json={}, headers=_bearer("not-a-real-token"))
    assert r.status_code == 401


def test_tester_gate_rejects_viewer_with_403_and_accepts_tester(client):
    _, _, viewer_token = _make_user(client, "viewer")
    r = client.post("/api/v1/can/send", json={}, headers=_bearer(viewer_token))
    assert r.status_code == 403
    _, _, tester_token = _make_user(client, "tester")
    r = client.post("/api/v1/can/send", json={}, headers=_bearer(tester_token))
    # Past the gate: the handler itself rejects an empty body, so the status is not an auth failure.
    assert r.status_code not in (401, 403)


def test_admin_gate_rejects_tester_with_403(client):
    _, _, tester_token = _make_user(client, "tester")
    r = client.post("/api/v1/project/save", json={"name": ""}, headers=_bearer(tester_token))
    assert r.status_code == 403


def test_viewer_cannot_list_users_but_admin_can(client):
    _, _, viewer_token = _make_user(client, "viewer")
    assert client.get("/api/v1/auth/users", headers=_bearer(viewer_token)).status_code == 403
    r = client.get("/api/v1/auth/users")  # default admin token
    assert r.status_code == 200
    users = r.get_json()["users"]
    assert all("password_hash" not in u and "password" not in u for u in users)


def test_read_endpoint_requires_viewer_token(client):
    # All /api/v1/ routes now require at least a valid token (viewer-level). Unauthenticated reads get 401.
    assert client.get("/api/v1/vecu", headers=NO_TOKEN).status_code == 401
    # A valid token (any role) is enough to read. Use the conftest pytest-admin user.
    token = _login(client, "pytest-admin", "pytest-only-password")
    assert client.get("/api/v1/vecu", headers=_bearer(token)).status_code == 200


# ---- expiry and logout --------------------------------------------------------------------------------------

def test_expired_token_is_rejected(client, monkeypatch):
    monkeypatch.setattr(auth, "TOKEN_TTL_SECONDS", 1)
    _, _, token = _make_user(client, "tester")
    assert client.get("/api/v1/auth/me", headers=_bearer(token)).status_code == 200
    time.sleep(2.1)
    r = client.get("/api/v1/auth/me", headers=_bearer(token))
    assert r.status_code == 401
    assert "expired" in r.get_json()["error"]


def test_logout_revokes_this_token_only(client):
    _, _, token = _make_user(client, "tester")
    assert client.post("/api/v1/auth/logout", headers=_bearer(token)).status_code == 200
    r = client.post("/api/v1/can/send", json={}, headers=_bearer(token))
    assert r.status_code == 401
    assert "revoked" in r.get_json()["error"]


def test_role_change_applies_to_already_issued_token(client):
    username, _, token = _make_user(client, "viewer")
    assert client.post("/api/v1/can/send", json={}, headers=_bearer(token)).status_code == 403
    # Roles are read from the store on each request, so promoting the user takes effect immediately.
    store = auth.store()
    data = store._load()  # promote by rewriting the store file, as an operator would
    data[username]["role"] = "tester"
    store._save(data)
    r = client.post("/api/v1/can/send", json={}, headers=_bearer(token))
    assert r.status_code not in (401, 403)


# ---- end-to-end: admin creates a user, that user logs in, role enforced ------------------------------------

def test_end_to_end_admin_creates_user_who_logs_in_and_is_limited_to_role(client):
    username, password = _unique("e2e"), "e2e-password-1"
    r = client.post("/api/v1/auth/users", json={"username": username, "password": password, "role": "viewer"})
    assert r.status_code == 201
    dup = client.post("/api/v1/auth/users", json={"username": username, "password": password, "role": "viewer"})
    assert dup.status_code == 409
    token = _login(client, username, password)
    assert client.get("/api/v1/auth/me", headers=_bearer(token)).get_json()["role"] == "viewer"
    assert client.post("/api/v1/pipeline/run", json={}, headers=_bearer(token)).status_code == 403
    assert client.post("/api/v1/auth/users", json={"username": _unique("x"), "password": "xxxxxxxxxx",
                                                  "role": "admin"}, headers=_bearer(token)).status_code == 403


def test_non_admin_cannot_create_users_without_token_either(client):
    r = client.post("/api/v1/auth/users", json={"username": "z", "password": "zzzzzzzzzz", "role": "admin"},
                    headers=NO_TOKEN)
    assert r.status_code == 401


# ---- persistent token revocation (E) ----------------------------------------------------------------------

def test_revoked_token_is_rejected_after_restart(tmp_path):
    """A token revoked (logged out) survives a server restart: the revoked digest is persisted to disk
    and reloaded by init(), so it remains rejected in a fresh process that reloads the same file."""
    store_path = tmp_path / "users.json"
    revoked_path = tmp_path / "revoked.json"

    # Bootstrap a user store and signer
    auth.init(store_path=store_path, revoked_path=revoked_path)
    s = auth.UserStore(store_path)
    s.ensure("persistent_tester", "longenough!", "tester")
    token = auth.issue_token("persistent_tester")

    # Token is valid before logout
    username, _ = auth.authenticate_token(token)
    assert username == "persistent_tester"

    # Revoke it — should write to disk
    auth.revoke_token(token)
    assert revoked_path.exists()
    import json as _json
    digests = _json.loads(revoked_path.read_text())
    assert len(digests) == 1

    # Simulate restart: clear in-memory state and re-init from the same files
    import opensdv.auth as auth_mod
    old_revoked = auth_mod._revoked
    old_path = auth_mod._revoked_path
    try:
        auth_mod._revoked = set()   # wipe in-memory (simulates fresh process)
        auth_mod._revoked_path = None
        auth.init(store_path=store_path, revoked_path=revoked_path)
        import pytest as _pt
        with _pt.raises(Exception, match="revoked"):
            auth.authenticate_token(token)
    finally:
        auth_mod._revoked = old_revoked
        auth_mod._revoked_path = old_path


def test_revocation_file_is_written_atomically(tmp_path):
    """revoke_token() writes an atomic rename (tmp → final) so no partial JSON is ever visible."""
    store_path = tmp_path / "users.json"
    revoked_path = tmp_path / "revoked.json"
    auth.init(store_path=store_path, revoked_path=revoked_path)
    s = auth.UserStore(store_path)
    s.ensure("atomicer", "longenough2!", "tester")
    token = auth.issue_token("atomicer")
    auth.revoke_token(token)
    # No .tmp file should remain after the atomic replace
    assert not revoked_path.with_suffix(".tmp").exists()
    assert revoked_path.exists()


def test_login_throttle_blocks_after_five_failures(client):
    from opensdv.web import api_auth
    # Reset throttle state for the test IP (werkzeug test client uses 127.0.0.1).
    with api_auth._throttle_lock:
        api_auth._throttle.pop("127.0.0.1", None)
    bad = {"username": "nobody", "password": "wrongpass"}
    for _ in range(5):
        r = client.post("/api/v1/auth/login", json=bad, headers=NO_TOKEN)
        assert r.status_code == 401
    r = client.post("/api/v1/auth/login", json=bad, headers=NO_TOKEN)
    assert r.status_code == 429
    assert "too many" in r.get_json().get("error", "").lower()
    # Clean up so other tests aren't affected.
    with api_auth._throttle_lock:
        api_auth._throttle.pop("127.0.0.1", None)
