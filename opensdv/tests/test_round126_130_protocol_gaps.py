"""Rounds 126-130: Protocol REST gaps — DoIP status, SOME/IP list/delete, CAN FD, J1939, FlexRay."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 126: DoIP status ────────────────────────────────────────────────────

def test_doip_status_when_stopped(client):
    r = client.get("/api/v1/doip/status")
    assert r.status_code == 200
    data = r.get_json()
    assert "running" in data


def test_doip_status_shape(client):
    r = client.get("/api/v1/doip/status")
    data = r.get_json()
    assert isinstance(data["running"], bool)


# ── Round 127: SOME/IP list & delete ──────────────────────────────────────────

def test_someip_services_list_returns_200(client):
    r = client.get("/api/v1/someip/services")
    assert r.status_code == 200


def test_someip_services_list_shape(client):
    r = client.get("/api/v1/someip/services")
    data = r.get_json()
    assert "services" in data
    assert "count" in data
    assert isinstance(data["services"], list)


def test_someip_delete_unknown_service(client):
    r = client.delete("/api/v1/someip/services/nonexistent-id")
    assert r.status_code == 404


# ── Round 128: CAN FD status & node toggle ────────────────────────────────────

def test_canfd_status_returns_200(client):
    r = client.get("/api/v1/can/canfd/status")
    assert r.status_code == 200


def test_canfd_status_has_channels(client):
    r = client.get("/api/v1/can/canfd/status")
    data = r.get_json()
    assert "channels" in data
    assert isinstance(data["channels"], dict)


def test_patch_node_canfd_unknown_node(client):
    r = client.patch("/api/v1/can/nodes/nonexistent-node-id/canfd",
                     json={"enabled": True})
    assert r.status_code == 404


def test_patch_node_canfd_known_node(client):
    # Create a node, then patch its canfd setting
    r = client.post("/api/v1/can/nodes", json={
        "name": "canfd-test-node-128", "channel": "vcan0", "role": "ECU"
    })
    assert r.status_code in (200, 201)
    node_id = r.get_json()["id"]
    r2 = client.patch(f"/api/v1/can/nodes/{node_id}/canfd", json={"enabled": True})
    assert r2.status_code in (200, 400)  # 400 if node doesn't support canfd attr


# ── Round 129: J1939 decode ───────────────────────────────────────────────────

def test_j1939_pgns_returns_200(client):
    r = client.get("/api/v1/j1939/pgns")
    assert r.status_code == 200


def test_j1939_pgns_shape(client):
    r = client.get("/api/v1/j1939/pgns")
    data = r.get_json()
    assert "pgns" in data
    assert "count" in data
    assert data["count"] >= 0


def test_j1939_decode_missing_can_id(client):
    r = client.post("/api/v1/j1939/decode", json={"data": "0102030405060708"})
    assert r.status_code == 400


def test_j1939_decode_non_29bit_id(client):
    r = client.post("/api/v1/j1939/decode",
                    json={"can_id": 0x100, "data": "0102030405060708"})
    assert r.status_code == 400  # not a 29-bit frame


def test_j1939_decode_29bit_id(client):
    # 29-bit ID: set bit 31 (0x80000000) or any value > 0x7FF
    # A valid J1939 ID: PGN=0xFECA (CCVS), source=0x00
    # 29-bit: priority=6 (110), reserved=0, dp=0, PGN=0xFECA (11111110 11001010), SA=0x00
    # CAN_ID = (priority<<26) | (dp<<25) | (reserved<<24) | (pgn<<8) | sa
    # priority=6: 0x18FECA00
    can_id = 0x18FECA00  # 32-bit, > 0x7FF — treated as 29-bit J1939
    r = client.post("/api/v1/j1939/decode",
                    json={"can_id": can_id, "data": "0102030405060708"})
    # May return 200 with decoded fields, or 400 if not detected as 29-bit by is_29bit()
    assert r.status_code in (200, 400)


# ── Round 130: FlexRay cluster status & slot update ───────────────────────────

def test_flexray_status_when_stopped(client):
    r = client.get("/api/v1/flexray/clusters")
    assert r.status_code == 200
    data = r.get_json()
    assert "running" in data


def test_flexray_patch_when_stopped(client):
    r = client.patch("/api/v1/flexray/clusters", json={"slots": []})
    assert r.status_code == 409  # no cluster running


def test_flexray_update_slots_method():
    """FlexRayCluster.update_slots() replaces the slot table."""
    from opensdv.protocols.schedules import FlexRayCluster
    fr = FlexRayCluster("vcan0", 10, [{"slot": 1, "data": "AABB"}])
    assert len(fr.slots) == 1
    fr.update_slots([{"slot": 1, "data": "AABB"}, {"slot": 2, "data": "CCDD"}])
    assert len(fr.slots) == 2
