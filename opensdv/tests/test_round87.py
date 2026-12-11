"""Round 87: XCP calibration REST surface (stub-based, no real socket)."""
import pytest
from unittest.mock import MagicMock, patch


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture(autouse=True)
def clear_sessions():
    from opensdv.web import _xcp_sessions
    _xcp_sessions.xcp_sessions.clear()
    yield
    _xcp_sessions.xcp_sessions.clear()


def _mock_master():
    m = MagicMock()
    m.connect.return_value = None
    m.short_upload.return_value = bytes([0xDE, 0xAD])
    m.short_download.return_value = None
    m.disconnect.return_value = None
    return m


# ── 87.1 GET /xcp/sessions ───────────────────────────────────────────────────

def test_xcp_sessions_list_200(client):
    r = client.get("/api/v1/xcp/sessions")
    assert r.status_code == 200
    assert "sessions" in r.get_json()


def test_xcp_sessions_list_empty(client):
    data = client.get("/api/v1/xcp/sessions").get_json()
    assert data["sessions"] == []
    assert data["count"] == 0


# ── 87.2 POST /xcp/sessions ──────────────────────────────────────────────────

def test_xcp_session_create_201(client):
    with patch("opensdv.protocols.xcp.XcpMaster", return_value=_mock_master()):
        r = client.post("/api/v1/xcp/sessions", json={"host": "127.0.0.1", "port": 9999})
    assert r.status_code == 201


def test_xcp_session_has_id(client):
    with patch("opensdv.protocols.xcp.XcpMaster", return_value=_mock_master()):
        data = client.post("/api/v1/xcp/sessions", json={"host": "127.0.0.1", "port": 9999}).get_json()
    assert "session_id" in data
    assert data["session_id"].startswith("xcp_")


def test_xcp_session_appears_in_list(client):
    with patch("opensdv.protocols.xcp.XcpMaster", return_value=_mock_master()):
        sid = client.post("/api/v1/xcp/sessions", json={"host": "127.0.0.1", "port": 9999}).get_json()["session_id"]
    data = client.get("/api/v1/xcp/sessions").get_json()
    assert any(s["session_id"] == sid for s in data["sessions"])


# ── 87.3 POST /xcp/sessions/<id>/read ────────────────────────────────────────

def test_xcp_read_200(client):
    with patch("opensdv.protocols.xcp.XcpMaster", return_value=_mock_master()):
        sid = client.post("/api/v1/xcp/sessions", json={"host": "127.0.0.1", "port": 9999}).get_json()["session_id"]
    r = client.post(f"/api/v1/xcp/sessions/{sid}/read",
                    json={"address": 0x1000, "length": 2})
    assert r.status_code == 200
    assert "data" in r.get_json()


def test_xcp_read_404(client):
    r = client.post("/api/v1/xcp/sessions/no_such/read", json={"address": 0, "length": 1})
    assert r.status_code == 404


# ── 87.4 POST /xcp/sessions/<id>/write ───────────────────────────────────────

def test_xcp_write_200(client):
    with patch("opensdv.protocols.xcp.XcpMaster", return_value=_mock_master()):
        sid = client.post("/api/v1/xcp/sessions", json={"host": "127.0.0.1", "port": 9999}).get_json()["session_id"]
    r = client.post(f"/api/v1/xcp/sessions/{sid}/write",
                    json={"address": 0x2000, "data": "AABB"})
    assert r.status_code == 200
    assert r.get_json()["written"] == 2


def test_xcp_write_404(client):
    r = client.post("/api/v1/xcp/sessions/no_such/write", json={"address": 0, "data": "00"})
    assert r.status_code == 404


# ── 87.5 DELETE /xcp/sessions/<id> ───────────────────────────────────────────

def test_xcp_delete_204(client):
    with patch("opensdv.protocols.xcp.XcpMaster", return_value=_mock_master()):
        sid = client.post("/api/v1/xcp/sessions", json={"host": "127.0.0.1", "port": 9999}).get_json()["session_id"]
    r = client.delete(f"/api/v1/xcp/sessions/{sid}")
    assert r.status_code == 204


def test_xcp_delete_404(client):
    r = client.delete("/api/v1/xcp/sessions/no_such")
    assert r.status_code == 404


def test_xcp_delete_removes_session(client):
    with patch("opensdv.protocols.xcp.XcpMaster", return_value=_mock_master()):
        sid = client.post("/api/v1/xcp/sessions", json={"host": "127.0.0.1", "port": 9999}).get_json()["session_id"]
    client.delete(f"/api/v1/xcp/sessions/{sid}")
    data = client.get("/api/v1/xcp/sessions").get_json()
    assert not any(s["session_id"] == sid for s in data["sessions"])
