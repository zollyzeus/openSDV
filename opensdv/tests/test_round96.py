"""Round 96: Test unit coverage REST endpoints."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── 96.1 POST /can/test-units ─────────────────────────────────────────────────

def test_test_unit_create_201(client):
    r = client.post("/api/v1/can/test-units",
                    json={"name": "unit_96", "steps": [{"signal": "RPM", "operator": ">", "value": 0}]})
    assert r.status_code == 201


def test_test_unit_create_has_id(client):
    data = client.post("/api/v1/can/test-units",
                       json={"name": "unit_id_96", "steps": []}).get_json()
    assert "id" in data
    assert data["id"].startswith("unit_")


def test_test_unit_create_missing_name_400(client):
    r = client.post("/api/v1/can/test-units", json={"steps": []})
    assert r.status_code == 400


def test_test_unit_create_has_status(client):
    data = client.post("/api/v1/can/test-units",
                       json={"name": "stat_96", "steps": []}).get_json()
    assert data["status"] == "defined"


# ── 96.2 GET /can/test-units/<job_id>/coverage ───────────────────────────────

def test_test_unit_coverage_unknown_404(client):
    r = client.get("/api/v1/can/test-units/no_such_job_96/coverage")
    assert r.status_code == 404
