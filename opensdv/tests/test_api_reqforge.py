"""reqforge REST API."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_types_200(client):
    r = client.get("/api/v1/reqforge/types")
    assert r.status_code == 200
    data = r.get_json()
    assert "functional" in data["types"]
    assert "test" in data["verification_methods"]


def test_create_and_get(client):
    r = client.post("/api/v1/reqforge/requirements",
                     json={"text": "The system shall brake", "type": "functional",
                           "verification_method": "test"})
    assert r.status_code == 201
    req_id = r.get_json()["id"]
    r2 = client.get(f"/api/v1/reqforge/requirements/{req_id}")
    assert r2.status_code == 200
    assert r2.get_json()["text"] == "The system shall brake"


def test_create_missing_field_400(client):
    r = client.post("/api/v1/reqforge/requirements", json={"text": "t"})
    assert r.status_code == 400


def test_get_missing_404(client):
    r = client.get("/api/v1/reqforge/requirements/NOPE")
    assert r.status_code == 404


def test_list_and_filter(client):
    client.post("/api/v1/reqforge/requirements",
                json={"id": "RF-API-1", "text": "speed control", "type": "functional",
                      "verification_method": "test"})
    client.post("/api/v1/reqforge/requirements",
                json={"id": "RF-API-2", "text": "display", "type": "hmi",
                      "verification_method": "inspect"})
    r = client.get("/api/v1/reqforge/requirements?type=hmi")
    ids = [x["id"] for x in r.get_json()["requirements"]]
    assert "RF-API-2" in ids
    assert "RF-API-1" not in ids


def test_patch_requirement(client):
    client.post("/api/v1/reqforge/requirements",
                json={"id": "RF-API-3", "text": "t", "type": "functional",
                      "verification_method": "test"})
    r = client.patch("/api/v1/reqforge/requirements/RF-API-3", json={"status": "approved"})
    assert r.status_code == 200
    assert r.get_json()["status"] == "approved"


def test_patch_missing_404(client):
    r = client.patch("/api/v1/reqforge/requirements/NOPE", json={"status": "approved"})
    assert r.status_code == 404


def test_delete_requirement(client):
    client.post("/api/v1/reqforge/requirements",
                json={"id": "RF-API-4", "text": "t", "type": "functional",
                      "verification_method": "test"})
    r = client.delete("/api/v1/reqforge/requirements/RF-API-4")
    assert r.status_code == 204
    assert client.get("/api/v1/reqforge/requirements/RF-API-4").status_code == 404


def test_add_and_remove_link(client):
    client.post("/api/v1/reqforge/requirements",
                json={"id": "RF-API-5", "text": "t", "type": "functional",
                      "verification_method": "test"})
    r = client.post("/api/v1/reqforge/requirements/RF-API-5/links",
                     json={"type": "ecu", "ref": "CruiseControl"})
    assert r.status_code == 201
    assert {"type": "ecu", "ref": "CruiseControl"} in r.get_json()["links"]
    r2 = client.delete("/api/v1/reqforge/requirements/RF-API-5/links",
                        json={"type": "ecu", "ref": "CruiseControl"})
    assert r2.get_json()["links"] == []


def test_baseline_create_list_diff(client):
    client.post("/api/v1/reqforge/requirements",
                json={"id": "RF-API-6", "text": "t", "type": "functional",
                      "verification_method": "test"})
    r = client.post("/api/v1/reqforge/baselines", json={"name": "api_test_baseline_1"})
    assert r.status_code == 201
    r2 = client.get("/api/v1/reqforge/baselines")
    names = [b["name"] for b in r2.get_json()["baselines"]]
    assert "api_test_baseline_1" in names
    client.patch("/api/v1/reqforge/requirements/RF-API-6", json={"status": "approved"})
    r3 = client.get("/api/v1/reqforge/baselines/api_test_baseline_1/diff")
    assert r3.status_code == 200
    changed_ids = [c["id"] for c in r3.get_json()["changed"]]
    assert "RF-API-6" in changed_ids


def test_baseline_duplicate_409(client):
    client.post("/api/v1/reqforge/baselines", json={"name": "api_test_baseline_dup"})
    r = client.post("/api/v1/reqforge/baselines", json={"name": "api_test_baseline_dup"})
    assert r.status_code == 409


def test_export_csv(client):
    client.post("/api/v1/reqforge/requirements",
                json={"id": "RF-API-7", "text": "t", "type": "functional",
                      "verification_method": "test"})
    r = client.get("/api/v1/reqforge/export.csv")
    assert r.status_code == 200
    assert "RF-API-7" in r.get_data(as_text=True)


def test_export_reqif(client):
    client.post("/api/v1/reqforge/requirements",
                json={"id": "RF-API-8", "text": "t", "type": "functional",
                      "verification_method": "test"})
    r = client.get("/api/v1/reqforge/export.reqif")
    assert r.status_code == 200
    assert "RF-API-8" in r.get_data(as_text=True)


def test_rtm_rows(client):
    client.post("/api/v1/reqforge/requirements",
                json={"id": "RF-API-9", "text": "t", "type": "functional",
                      "verification_method": "test", "status": "implemented"})
    r = client.get("/api/v1/reqforge/rtm-rows")
    assert r.status_code == 200
    rows = r.get_json()["rows"]
    assert any(row["Item ID"] == "RF-API-9" for row in rows)


def test_requires_auth(client):
    r = client.get("/api/v1/reqforge/requirements", headers={"Authorization": ""})
    assert r.status_code == 401
