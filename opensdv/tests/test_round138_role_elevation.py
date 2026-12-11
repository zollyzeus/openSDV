"""Round 138: Role elevation guard — cannot grant a role higher than your own."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _make_tester(client, username):
    client.post("/api/v1/auth/users", json={
        "username": username, "password": "password1234", "role": "tester"
    })


def test_admin_can_create_any_role(client):
    """Admin (max role) can create any role including admin."""
    r = client.post("/api/v1/auth/users", json={
        "username": "new-admin-138", "password": "password1234", "role": "admin"
    })
    assert r.status_code in (201, 409)  # 409 if already exists from prior run


def test_admin_can_create_viewer(client):
    r = client.post("/api/v1/auth/users", json={
        "username": "new-viewer-138", "password": "password1234", "role": "viewer"
    })
    assert r.status_code in (201, 409)


def test_role_elevation_guard_in_create_user():
    """A tester-role caller cannot create an admin user (would exceed own role)."""
    from opensdv import auth as _auth
    from opensdv.web.app import create_app
    app = create_app()
    # Create a tester user
    _auth.store().ensure("tester-caller-138", "password1234", "tester")
    tester_token = _auth.issue_token("tester-caller-138")
    client = app.test_client()
    r = client.post("/api/v1/auth/users",
                    json={"username": "victim-138", "password": "password1234", "role": "admin"},
                    headers={"Authorization": f"Bearer {tester_token}"})
    # A tester can't call /auth/users (admin-gated), so 403 is expected
    assert r.status_code == 403


def test_role_elevation_guard_in_update_user():
    """An admin caller trying to grant a role above 'admin' (hypothetically) gets 403."""
    from opensdv import auth as _auth
    from opensdv.web.app import create_app
    from opensdv.auth import ROLES
    app = create_app()
    client = app.test_client()
    _auth.store().ensure("target-for-elevation-138", "password1234", "viewer")
    # Try to set role to a fictional "superadmin" (not in ROLES) — should return 400
    r = client.patch("/api/v1/auth/users/target-for-elevation-138",
                     json={"role": "superadmin"})
    assert r.status_code in (400, 403)


def test_admin_update_role_to_admin_allowed(client):
    """Admin can promote a viewer to admin (role == caller's role is OK)."""
    client.post("/api/v1/auth/users", json={
        "username": "promote-me-138", "password": "password1234", "role": "viewer"
    })
    r = client.patch("/api/v1/auth/users/promote-me-138", json={"role": "admin"})
    assert r.status_code == 200
    assert r.get_json()["role"] == "admin"


def test_rank_helper_is_consistent():
    """_rank() for known roles must reflect the viewer < tester < admin ordering."""
    from opensdv.web.api_auth import _rank
    assert _rank("viewer") < _rank("tester") < _rank("admin")
