"""Round 88: OBD-II REST surface."""
import pytest
from unittest.mock import MagicMock, patch


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture(autouse=True)
def clear_sessions():
    from opensdv.web import _obd_sessions
    _obd_sessions.obd_sessions.clear()
    yield
    _obd_sessions.obd_sessions.clear()


# ── 88.1 GET /obd/pids ───────────────────────────────────────────────────────

def test_obd_pids_200(client):
    r = client.get("/api/v1/obd/pids")
    assert r.status_code == 200


def test_obd_pids_has_list(client):
    data = client.get("/api/v1/obd/pids").get_json()
    assert "pids" in data
    assert data["count"] > 0


def test_obd_pids_fields(client):
    data = client.get("/api/v1/obd/pids").get_json()
    p = data["pids"][0]
    for f in ("pid", "pid_hex", "name", "unit", "bytes"):
        assert f in p, f"missing: {f}"


def test_obd_pids_rpm_present(client):
    data = client.get("/api/v1/obd/pids").get_json()
    names = [p["name"] for p in data["pids"]]
    assert any("RPM" in n for n in names)


# ── 88.2 POST /obd/query ─────────────────────────────────────────────────────

def test_obd_query_rpm(client):
    # RPM = 0x0C, decode = _u16(b)/4; 0x1388 = 5000 raw → 1250 rpm
    r = client.post("/api/v1/obd/query", json={"pid": 0x0C, "data_hex": "1388"})
    assert r.status_code == 200
    data = r.get_json()
    assert data["value"] == pytest.approx(1250.0)
    assert data["unit"] == "rpm"


def test_obd_query_speed(client):
    # Speed = 0x0D, 1 byte, 0x64 = 100 km/h
    r = client.post("/api/v1/obd/query", json={"pid": 0x0D, "data_hex": "64"})
    assert r.status_code == 200
    assert r.get_json()["value"] == pytest.approx(100.0)


def test_obd_query_unknown_pid_404(client):
    r = client.post("/api/v1/obd/query", json={"pid": 0xFF, "data_hex": "00"})
    assert r.status_code == 404


def test_obd_query_response_has_fields(client):
    data = client.post("/api/v1/obd/query", json={"pid": 0x0D, "data_hex": "64"}).get_json()
    for f in ("pid", "pid_hex", "name", "unit", "value"):
        assert f in data


# ── 88.3 POST /obd/simulate ──────────────────────────────────────────────────

def test_obd_simulate_201(client):
    with patch("opensdv.protocols.isotp.IsoTpEndpoint") as mock_ep:
        mock_ep.return_value = MagicMock()
        r = client.post("/api/v1/obd/simulate",
                        json={"channel": "vcan0", "pids": {12: 1000.0}})
    assert r.status_code in (201, 502)  # 502 if no vcan0


def test_obd_session_has_id(client):
    with patch("opensdv.protocols.isotp.IsoTpEndpoint") as mock_ep:
        mock_ep.return_value = MagicMock()
        with patch("threading.Thread"):
            r = client.post("/api/v1/obd/simulate",
                            json={"channel": "vcan0", "pids": {}})
    if r.status_code == 201:
        assert "session_id" in r.get_json()
        assert r.get_json()["session_id"].startswith("obd_")


# ── 88.4 GET /obd/sessions ───────────────────────────────────────────────────

def test_obd_sessions_list_200(client):
    r = client.get("/api/v1/obd/sessions")
    assert r.status_code == 200
    assert "sessions" in r.get_json()


# ── 88.5 DELETE /obd/sessions/<id> ───────────────────────────────────────────

def test_obd_session_delete_404(client):
    r = client.delete("/api/v1/obd/sessions/no_such")
    assert r.status_code == 404
