"""Round 123/124/125: AI test gen improvements, coverage REST, OpenAPI completeness."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── 123: AI test generation improvements ──────────────────────────────────────

def test_ai_models_200(client):
    r = client.get("/api/v1/ai/models")
    assert r.status_code == 200


def test_ai_models_has_fields(client):
    data = client.get("/api/v1/ai/models").get_json()
    assert "configured_model" in data
    assert "ollama_available" in data


def test_ai_batch_generate_404_unknown_dbc(client):
    r = client.post("/api/v1/ai/generate-test/batch", json={"dbc_id": "no_such"})
    assert r.status_code == 404


# ── 124: Coverage report REST ─────────────────────────────────────────────────

def test_coverage_latest_exists_or_404(client):
    r = client.get("/api/v1/coverage/latest")
    assert r.status_code in (200, 404)


def test_coverage_summary_exists_or_404(client):
    r = client.get("/api/v1/coverage/summary")
    assert r.status_code in (200, 404)


def test_coverage_by_tag_exists_or_404(client):
    r = client.get("/api/v1/coverage/by-tag")
    assert r.status_code in (200, 404)


def test_coverage_history_200(client):
    r = client.get("/api/v1/coverage/history")
    assert r.status_code == 200


def test_coverage_history_has_list(client):
    data = client.get("/api/v1/coverage/history").get_json()
    assert "history" in data


# ── 125: OpenAPI spec completeness ────────────────────────────────────────────

def test_openapi_spec_200(client):
    r = client.get("/api/v1/openapi.json")
    assert r.status_code == 200


def test_openapi_spec_is_json(client):
    r = client.get("/api/v1/openapi.json")
    assert "application/json" in r.content_type


def test_openapi_spec_has_paths(client):
    import json
    data = json.loads(client.get("/api/v1/openapi.json").data)
    assert "paths" in data
    assert len(data["paths"]) > 10


def test_openapi_spec_has_security_scheme(client):
    import json
    data = json.loads(client.get("/api/v1/openapi.json").data)
    assert "components" in data
    assert "securitySchemes" in data["components"]
    assert "bearerAuth" in data["components"]["securitySchemes"]


def test_openapi_spec_has_tags(client):
    import json
    data = json.loads(client.get("/api/v1/openapi.json").data)
    for path, methods in data["paths"].items():
        for method, op in methods.items():
            assert "tags" in op, f"missing tags on {method.upper()} {path}"
            break
        break


def test_openapi_spec_has_version(client):
    import json
    data = json.loads(client.get("/api/v1/openapi.json").data)
    assert data.get("openapi", "").startswith("3.")
    assert "version" in data.get("info", {})
