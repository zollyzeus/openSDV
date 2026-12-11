"""Round 84: OpenAPI spec endpoint."""
import json
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── 84.1 GET /api/v1/openapi.json ─────────────────────────────────────────────

def test_openapi_200(client):
    r = client.get("/api/v1/openapi.json")
    assert r.status_code == 200


def test_openapi_content_type(client):
    r = client.get("/api/v1/openapi.json")
    assert "application/json" in r.content_type


def test_openapi_valid_json(client):
    r = client.get("/api/v1/openapi.json")
    spec = json.loads(r.data)
    assert isinstance(spec, dict)


def test_openapi_version_field(client):
    spec = json.loads(client.get("/api/v1/openapi.json").data)
    assert spec["openapi"].startswith("3.")


def test_openapi_info_field(client):
    spec = json.loads(client.get("/api/v1/openapi.json").data)
    assert "info" in spec
    assert "title" in spec["info"]
    assert "version" in spec["info"]


def test_openapi_paths_not_empty(client):
    spec = json.loads(client.get("/api/v1/openapi.json").data)
    assert "paths" in spec
    assert len(spec["paths"]) > 0


def test_openapi_has_health_path(client):
    spec = json.loads(client.get("/api/v1/openapi.json").data)
    assert "/api/v1/health" in spec["paths"]


def test_openapi_has_system_path(client):
    spec = json.loads(client.get("/api/v1/openapi.json").data)
    assert "/api/v1/system" in spec["paths"]


def test_openapi_methods_are_lowercase(client):
    spec = json.loads(client.get("/api/v1/openapi.json").data)
    for _path, methods in spec["paths"].items():
        for method in methods:
            assert method == method.lower(), f"method {method!r} is not lowercase"


def test_openapi_each_operation_has_responses(client):
    spec = json.loads(client.get("/api/v1/openapi.json").data)
    for path, methods in spec["paths"].items():
        for method, op in methods.items():
            assert "responses" in op, f"{method.upper()} {path} missing responses"


def test_openapi_includes_alerts_path(client):
    spec = json.loads(client.get("/api/v1/openapi.json").data)
    alert_paths = [p for p in spec["paths"] if "alerts" in p]
    assert len(alert_paths) > 0


def test_openapi_includes_recording_path(client):
    spec = json.loads(client.get("/api/v1/openapi.json").data)
    rec_paths = [p for p in spec["paths"] if "recording" in p]
    assert len(rec_paths) > 0
