"""Round 95: Runtime DTC tracker."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture(autouse=True)
def clear_dtcs():
    from opensdv.runtime import dtc_tracker
    dtc_tracker.clear()
    yield
    dtc_tracker.clear()


# ── 95.1 GET /can/dtcs ───────────────────────────────────────────────────────

def test_dtcs_list_200(client):
    r = client.get("/api/v1/can/dtcs")
    assert r.status_code == 200
    assert "dtcs" in r.get_json()


def test_dtcs_list_empty_initially(client):
    data = client.get("/api/v1/can/dtcs").get_json()
    assert data["count"] == 0


# ── 95.2 POST /can/dtcs ──────────────────────────────────────────────────────

def test_dtc_observe_200(client):
    r = client.post("/api/v1/can/dtcs",
                    json={"code": "0x0100", "description": "Test DTC"})
    assert r.status_code == 200


def test_dtc_observe_has_code_hex(client):
    data = client.post("/api/v1/can/dtcs",
                       json={"code": "0x0100"}).get_json()
    assert "code_hex" in data
    assert data["code_hex"] == "0x0100"


def test_dtc_observe_missing_code_400(client):
    r = client.post("/api/v1/can/dtcs", json={})
    assert r.status_code == 400


def test_dtc_observe_appears_in_list(client):
    client.post("/api/v1/can/dtcs", json={"code": "0x0200"})
    data = client.get("/api/v1/can/dtcs").get_json()
    assert any(d["code_hex"] == "0x0200" for d in data["dtcs"])


def test_dtc_observe_count_increments(client):
    client.post("/api/v1/can/dtcs", json={"code": "0x0300"})
    client.post("/api/v1/can/dtcs", json={"code": "0x0300"})
    data = client.get("/api/v1/can/dtcs").get_json()
    dtc = next(d for d in data["dtcs"] if d["code_hex"] == "0x0300")
    assert dtc["count"] == 2


# ── 95.3 DELETE /can/dtcs ────────────────────────────────────────────────────

def test_dtc_clear_all_204(client):
    client.post("/api/v1/can/dtcs", json={"code": "0x0400"})
    r = client.delete("/api/v1/can/dtcs")
    assert r.status_code == 204


def test_dtc_clear_all_empties_list(client):
    client.post("/api/v1/can/dtcs", json={"code": "0x0500"})
    client.delete("/api/v1/can/dtcs")
    data = client.get("/api/v1/can/dtcs").get_json()
    assert data["count"] == 0


def test_dtc_clear_one_204(client):
    client.post("/api/v1/can/dtcs", json={"code": "0x0600"})
    r = client.delete("/api/v1/can/dtcs/0x0600")
    assert r.status_code == 204


def test_dtc_clear_one_removes_specific(client):
    client.post("/api/v1/can/dtcs", json={"code": "0x0700"})
    client.post("/api/v1/can/dtcs", json={"code": "0x0800"})
    client.delete("/api/v1/can/dtcs/0x0700")
    data = client.get("/api/v1/can/dtcs").get_json()
    codes = [d["code_hex"] for d in data["dtcs"]]
    assert "0x0700" not in codes
    assert "0x0800" in codes


# ── 95.4 GET /can/dtcs/history ───────────────────────────────────────────────

def test_dtc_history_200(client):
    r = client.get("/api/v1/can/dtcs/history")
    assert r.status_code == 200
    assert "events" in r.get_json()


def test_dtc_history_records_events(client):
    client.post("/api/v1/can/dtcs", json={"code": "0x0900"})
    data = client.get("/api/v1/can/dtcs/history").get_json()
    assert data["count"] >= 1
