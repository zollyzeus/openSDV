"""Round 105: ISO-TP sessions REST."""
import pytest
from unittest.mock import MagicMock, patch


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _mock_isotp():
    ep = MagicMock()
    ep.send = MagicMock()
    ep.recv = MagicMock(return_value=bytes.fromhex("5001"))
    ep.close = MagicMock()
    return ep


# ── 105.1 POST /can/isotp/sessions ────────────────────────────────────────────

def test_isotp_create_201(client):
    with patch("opensdv.protocols.isotp.IsoTpEndpoint", return_value=_mock_isotp()):
        r = client.post("/api/v1/can/isotp/sessions",
                        json={"tx_id": "0x7E0", "rx_id": "0x7E8", "channel": "vcan0"})
    assert r.status_code == 201


def test_isotp_create_has_id(client):
    with patch("opensdv.protocols.isotp.IsoTpEndpoint", return_value=_mock_isotp()):
        r = client.post("/api/v1/can/isotp/sessions",
                        json={"tx_id": "0x7E0", "rx_id": "0x7E8"})
    data = r.get_json()
    assert "id" in data


def test_isotp_create_missing_ids_400(client):
    r = client.post("/api/v1/can/isotp/sessions", json={"channel": "vcan0"})
    assert r.status_code == 400


# ── 105.2 GET /can/isotp/sessions ─────────────────────────────────────────────

def test_isotp_list_200(client):
    r = client.get("/api/v1/can/isotp/sessions")
    assert r.status_code == 200


def test_isotp_list_includes_created(client):
    with patch("opensdv.protocols.isotp.IsoTpEndpoint", return_value=_mock_isotp()):
        sid = client.post("/api/v1/can/isotp/sessions",
                          json={"tx_id": "0x7E0", "rx_id": "0x7E8"}).get_json()["id"]
    ids = [s["id"] for s in client.get("/api/v1/can/isotp/sessions").get_json()["sessions"]]
    assert sid in ids


# ── 105.3 POST /can/isotp/sessions/<id>/send ──────────────────────────────────

def test_isotp_send_200(client):
    ep = _mock_isotp()
    with patch("opensdv.protocols.isotp.IsoTpEndpoint", return_value=ep):
        sid = client.post("/api/v1/can/isotp/sessions",
                          json={"tx_id": "0x7E0", "rx_id": "0x7E8"}).get_json()["id"]
    r = client.post(f"/api/v1/can/isotp/sessions/{sid}/send",
                    json={"payload_hex": "1003"})
    assert r.status_code == 200


def test_isotp_send_invalid_hex_400(client):
    ep = _mock_isotp()
    with patch("opensdv.protocols.isotp.IsoTpEndpoint", return_value=ep):
        sid = client.post("/api/v1/can/isotp/sessions",
                          json={"tx_id": "0x7E0", "rx_id": "0x7E8"}).get_json()["id"]
    r = client.post(f"/api/v1/can/isotp/sessions/{sid}/send",
                    json={"payload_hex": "ZZZZ"})
    assert r.status_code == 400


def test_isotp_send_404_unknown(client):
    r = client.post("/api/v1/can/isotp/sessions/no_such/send",
                    json={"payload_hex": "1003"})
    assert r.status_code == 404


# ── 105.4 GET /can/isotp/sessions/<id>/recv ───────────────────────────────────

def test_isotp_recv_200(client):
    ep = _mock_isotp()
    with patch("opensdv.protocols.isotp.IsoTpEndpoint", return_value=ep):
        sid = client.post("/api/v1/can/isotp/sessions",
                          json={"tx_id": "0x7E0", "rx_id": "0x7E8"}).get_json()["id"]
    r = client.get(f"/api/v1/can/isotp/sessions/{sid}/recv")
    assert r.status_code == 200


def test_isotp_recv_has_payload(client):
    ep = _mock_isotp()
    with patch("opensdv.protocols.isotp.IsoTpEndpoint", return_value=ep):
        sid = client.post("/api/v1/can/isotp/sessions",
                          json={"tx_id": "0x7E0", "rx_id": "0x7E8"}).get_json()["id"]
    data = client.get(f"/api/v1/can/isotp/sessions/{sid}/recv").get_json()
    assert "payload_hex" in data


def test_isotp_recv_404_unknown(client):
    r = client.get("/api/v1/can/isotp/sessions/no_such/recv")
    assert r.status_code == 404


# ── 105.5 DELETE /can/isotp/sessions/<id> ─────────────────────────────────────

def test_isotp_delete_200(client):
    ep = _mock_isotp()
    with patch("opensdv.protocols.isotp.IsoTpEndpoint", return_value=ep):
        sid = client.post("/api/v1/can/isotp/sessions",
                          json={"tx_id": "0x7E0", "rx_id": "0x7E8"}).get_json()["id"]
    r = client.delete(f"/api/v1/can/isotp/sessions/{sid}")
    assert r.status_code == 200


def test_isotp_delete_removes_session(client):
    ep = _mock_isotp()
    with patch("opensdv.protocols.isotp.IsoTpEndpoint", return_value=ep):
        sid = client.post("/api/v1/can/isotp/sessions",
                          json={"tx_id": "0x7E0", "rx_id": "0x7E8"}).get_json()["id"]
    client.delete(f"/api/v1/can/isotp/sessions/{sid}")
    ids = [s["id"] for s in client.get("/api/v1/can/isotp/sessions").get_json()["sessions"]]
    assert sid not in ids


def test_isotp_delete_404_unknown(client):
    r = client.delete("/api/v1/can/isotp/sessions/no_such")
    assert r.status_code == 404
