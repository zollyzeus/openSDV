"""Round 93: A2L upload and browser."""
import io
import pytest

_A2L = """
/begin MEASUREMENT RPM "Engine RPM" UWORD NO_COMPU_METHOD 1 1 0 6500
  ECU_ADDRESS 0x12345678
/end MEASUREMENT
/begin MEASUREMENT SPEED "Vehicle speed" UWORD NO_COMPU_METHOD 1 1 0 250
  ECU_ADDRESS 0x1234567C
/end MEASUREMENT
"""


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _upload(client, content=_A2L):
    r = client.post("/api/v1/a2l",
                    data={"file": (io.BytesIO(content.encode()), "test.a2l")},
                    content_type="multipart/form-data")
    assert r.status_code == 201
    return r.get_json()["id"]


# ── 93.1 POST /a2l ───────────────────────────────────────────────────────────

def test_a2l_upload_201(client):
    r = client.post("/api/v1/a2l",
                    data={"file": (io.BytesIO(_A2L.encode()), "test.a2l")},
                    content_type="multipart/form-data")
    assert r.status_code == 201


def test_a2l_upload_has_id(client):
    data = client.post("/api/v1/a2l",
                       data={"file": (io.BytesIO(_A2L.encode()), "test.a2l")},
                       content_type="multipart/form-data").get_json()
    assert "id" in data
    assert data["id"].startswith("a2l_")


def test_a2l_upload_empty_400(client):
    r = client.post("/api/v1/a2l", json={"content": ""})
    assert r.status_code == 400


def test_a2l_upload_json_body(client):
    r = client.post("/api/v1/a2l",
                    json={"name": "test.a2l", "content": _A2L})
    assert r.status_code == 201


# ── 93.2 GET /a2l ────────────────────────────────────────────────────────────

def test_a2l_list_200(client):
    r = client.get("/api/v1/a2l")
    assert r.status_code == 200
    assert "databases" in r.get_json()


def test_a2l_list_includes_uploaded(client):
    a2l_id = _upload(client)
    data = client.get("/api/v1/a2l").get_json()
    assert any(d["id"] == a2l_id for d in data["databases"])


# ── 93.3 GET /a2l/<id>/measurements ──────────────────────────────────────────

def test_a2l_measurements_200(client):
    a2l_id = _upload(client)
    r = client.get(f"/api/v1/a2l/{a2l_id}/measurements")
    assert r.status_code == 200


def test_a2l_measurements_count(client):
    a2l_id = _upload(client)
    data = client.get(f"/api/v1/a2l/{a2l_id}/measurements").get_json()
    assert data["count"] == 2


def test_a2l_measurements_names(client):
    a2l_id = _upload(client)
    data = client.get(f"/api/v1/a2l/{a2l_id}/measurements").get_json()
    names = [m["name"] for m in data["measurements"]]
    assert "RPM" in names and "SPEED" in names


def test_a2l_measurements_404(client):
    r = client.get("/api/v1/a2l/no_such/measurements")
    assert r.status_code == 404


# ── 93.4 GET /a2l/<id>/characteristics ───────────────────────────────────────

def test_a2l_characteristics_200(client):
    a2l_id = _upload(client)
    r = client.get(f"/api/v1/a2l/{a2l_id}/characteristics")
    assert r.status_code == 200
    assert "characteristics" in r.get_json()


# ── 93.5 DELETE /a2l/<id> ────────────────────────────────────────────────────

def test_a2l_delete_204(client):
    a2l_id = _upload(client)
    r = client.delete(f"/api/v1/a2l/{a2l_id}")
    assert r.status_code == 204


def test_a2l_delete_404(client):
    r = client.delete("/api/v1/a2l/no_such")
    assert r.status_code == 404
