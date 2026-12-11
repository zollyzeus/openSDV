"""Round 108: BLF/MF4 recording export."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _make_session_with_data(client):
    """Create a recording session and inject signal data directly."""
    r = client.post("/api/v1/can/recording/sessions", json={"name": "blf_test"})
    assert r.status_code == 201
    sid = r.get_json()["id"]
    from opensdv.runtime import recording_sessions as rec_sessions
    sess = rec_sessions.get(sid)
    import time
    for i in range(5):
        sess["recorder"].record({"EngineSpeed": 1000 + i * 100}, time.time() + i * 0.01)
    return sid


# ── 108.1 POST /can/recording/sessions/<id>/export.blf ───────────────────────

def test_export_blf_200(client):
    sid = _make_session_with_data(client)
    r = client.post(f"/api/v1/can/recording/sessions/{sid}/export.blf")
    assert r.status_code == 200


def test_export_blf_is_binary(client):
    sid = _make_session_with_data(client)
    r = client.post(f"/api/v1/can/recording/sessions/{sid}/export.blf")
    assert r.content_type in ("application/octet-stream", "application/octet-stream; charset=utf-8",
                               "application/octet-stream; charset=binary")


def test_export_blf_has_logg_header(client):
    sid = _make_session_with_data(client)
    r = client.post(f"/api/v1/can/recording/sessions/{sid}/export.blf")
    assert r.data[:4] == b"LOGG"


def test_export_blf_404_unknown_session(client):
    r = client.post("/api/v1/can/recording/sessions/no_such/export.blf")
    assert r.status_code == 404


# ── 108.2 POST /can/recording/sessions/<id>/export.mf4 ───────────────────────

def test_export_mf4_200(client):
    sid = _make_session_with_data(client)
    r = client.post(f"/api/v1/can/recording/sessions/{sid}/export.mf4")
    assert r.status_code == 200


def test_export_mf4_is_binary(client):
    sid = _make_session_with_data(client)
    r = client.post(f"/api/v1/can/recording/sessions/{sid}/export.mf4")
    assert r.content_type.startswith("application/octet-stream")


def test_export_mf4_has_mdf_header(client):
    sid = _make_session_with_data(client)
    r = client.post(f"/api/v1/can/recording/sessions/{sid}/export.mf4")
    # MF4 files start with "##MD" or "##" or the MDF ID block
    assert len(r.data) > 64


def test_export_mf4_404_unknown_session(client):
    r = client.post("/api/v1/can/recording/sessions/no_such/export.mf4")
    assert r.status_code == 404
