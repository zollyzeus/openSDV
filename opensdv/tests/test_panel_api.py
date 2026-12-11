"""Tests for panel REST API (D1): CRUD operations on saved panel layouts."""
import os
import pytest

os.environ.setdefault("OPENSDV_TEST_SETUP", "1")

from opensdv.web.app import create_app


@pytest.fixture(scope="module")
def client():
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


@pytest.fixture(autouse=True)
def clear_panels(client):
    # Remove all panels before each test
    from opensdv.web.api_panel import _panels
    _panels.clear()
    yield
    _panels.clear()


_WIDGETS = [{"type": "gauge", "sysvar": "engine.rpm", "label": "RPM", "unit": "rpm",
             "min": 0, "max": 8000, "x": 20, "y": 20}]


def test_list_panels_initially_empty(client):
    r = client.get("/api/v1/panels")
    assert r.status_code == 200
    assert r.get_json()["panels"] == []


def test_create_panel(client):
    r = client.post("/api/v1/panels", json={"name": "Test", "widgets": _WIDGETS})
    assert r.status_code == 201
    body = r.get_json()
    assert body["name"] == "Test"
    assert len(body["widgets"]) == 1
    assert "id" in body


def test_list_panels_after_create(client):
    client.post("/api/v1/panels", json={"name": "P1", "widgets": []})
    r = client.get("/api/v1/panels")
    assert r.status_code == 200
    assert len(r.get_json()["panels"]) == 1


def test_get_panel_by_id(client):
    r = client.post("/api/v1/panels", json={"name": "Detail", "widgets": _WIDGETS})
    pid = r.get_json()["id"]
    r2 = client.get(f"/api/v1/panels/{pid}")
    assert r2.status_code == 200
    body = r2.get_json()
    assert body["id"] == pid
    assert body["name"] == "Detail"
    assert len(body["widgets"]) == 1


def test_get_panel_not_found(client):
    r = client.get("/api/v1/panels/no-such-id")
    assert r.status_code == 404


def test_update_panel_name_and_widgets(client):
    r = client.post("/api/v1/panels", json={"name": "Old", "widgets": []})
    pid = r.get_json()["id"]
    r2 = client.put(f"/api/v1/panels/{pid}", json={"name": "New", "widgets": _WIDGETS})
    assert r2.status_code == 200
    body = r2.get_json()
    assert body["name"] == "New"
    assert len(body["widgets"]) == 1


def test_delete_panel(client):
    r = client.post("/api/v1/panels", json={"name": "To delete", "widgets": []})
    pid = r.get_json()["id"]
    r2 = client.delete(f"/api/v1/panels/{pid}")
    assert r2.status_code == 200
    assert r2.get_json()["deleted"] is True
    assert client.get(f"/api/v1/panels/{pid}").status_code == 404


def test_delete_nonexistent_panel(client):
    r = client.delete("/api/v1/panels/ghost")
    assert r.status_code == 200
    assert r.get_json()["deleted"] is False


def test_create_panel_requires_widgets_list(client):
    r = client.post("/api/v1/panels", json={"name": "Bad", "widgets": "not-a-list"})
    assert r.status_code == 400
