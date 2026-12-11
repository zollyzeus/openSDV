"""Project templates: saved as a project file, listed apart from named saves, and loaded back through the
same import path with the same content."""
import io

import pytest

from opensdv import project
from opensdv.web.app import create_app

EMPTY = {"format": "opensdv-project", "version": 1, "name": "empty", "dbcs": [], "binaries": [],
         "vecus": [], "can_nodes": [], "scripts": [], "faults": []}
CONFIG = dict(EMPTY, name="Bench", can_nodes=[{"name": "Brake_ECU", "role": "ECU", "auto_start": False,
                                                "tx_messages": [{"id": 0x456, "data": "0102", "period_ms": 50}]}])


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(project, "PROJECTS_DIR", tmp_path / "projects")
    monkeypatch.setattr(project, "TEMPLATES_DIR", tmp_path / "templates")
    return create_app().test_client()


def _canonical(doc):
    return {k: doc[k] for k in ("dbcs", "binaries", "vecus", "can_nodes", "eut", "scripts", "faults")}


def test_template_is_listed_apart_from_saved_projects(client):
    assert client.post("/api/v1/project/import", json=CONFIG).status_code == 200
    r = client.post("/api/v1/project/templates", json={"name": "Brake Template"})
    assert r.status_code == 201 and r.get_json()["file"] == "Brake_Template.opensdv.json"
    templates = client.get("/api/v1/project/templates").get_json()["templates"]
    assert [t["file"] for t in templates] == ["Brake_Template.opensdv.json"]
    saved = client.get("/api/v1/project/saved").get_json()["projects"]
    assert saved == []                                  # a template is not a named save
    assert (project.TEMPLATES_DIR / "Brake_Template.opensdv.json").exists()
    assert not (project.PROJECTS_DIR / "Brake_Template.opensdv.json").exists()


def test_template_round_trips_through_import(client):
    client.post("/api/v1/project/import", json=CONFIG)
    before = _canonical(client.get("/api/v1/project?name=x").get_json())
    client.post("/api/v1/project/templates", json={"name": "Brake Template"})
    client.post("/api/v1/project/import", json=EMPTY)
    assert client.get("/api/v1/project?name=x").get_json()["can_nodes"] == []
    r = client.post("/api/v1/project/templates/Brake_Template.opensdv.json/load")
    assert r.status_code == 200 and r.get_json()["imported"]["can_nodes"] == 1
    assert _canonical(client.get("/api/v1/project?name=x").get_json()) == before


def test_template_load_rejects_bad_names_and_missing_files(client):
    assert client.post("/api/v1/project/templates/bad-name.json/load").status_code == 400
    r = client.post("/api/v1/project/templates/none.opensdv.json/load")
    assert r.status_code == 400 and "no such template" in r.get_json()["error"]


def test_template_and_saved_project_with_same_name_are_separate(client):
    client.post("/api/v1/project/import", json=CONFIG)
    client.post("/api/v1/project/save", json={"name": "Same"})
    client.post("/api/v1/project/templates", json={"name": "Same"})
    assert [p["file"] for p in client.get("/api/v1/project/saved").get_json()["projects"]] == ["Same.opensdv.json"]
    assert [t["file"] for t in client.get("/api/v1/project/templates").get_json()["templates"]] == ["Same.opensdv.json"]
