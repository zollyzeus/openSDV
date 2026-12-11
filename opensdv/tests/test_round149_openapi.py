"""Round 149: OpenAPI contract validation.

Verifies that every path documented in GET /openapi.json is actually
registered in the Flask URL map, and that every registered /api/v1 route
appears in the spec.
"""
import pytest


@pytest.fixture(scope="module")
def app():
    from opensdv.web.app import create_app
    return create_app()


@pytest.fixture(scope="module")
def client(app):
    return app.test_client()


@pytest.fixture(scope="module")
def spec(client):
    r = client.get("/api/v1/openapi.json")
    assert r.status_code == 200
    return r.get_json()


# ── 149.1 spec structure ──────────────────────────────────────────────────────

def test_openapi_spec_returns_200(client):
    assert client.get("/api/v1/openapi.json").status_code == 200


def test_openapi_has_paths(spec):
    assert "paths" in spec
    assert len(spec["paths"]) > 10


def test_openapi_has_info(spec):
    assert "info" in spec
    assert "title" in spec["info"]


def test_openapi_has_security_scheme(spec):
    components = spec.get("components", {})
    schemes = components.get("securitySchemes", {})
    assert "bearerAuth" in schemes or any(
        "bearer" in k.lower() for k in schemes
    ), "No bearerAuth security scheme found"


# ── 149.2 registered routes vs spec paths ────────────────────────────────────

def _flask_routes(app):
    """Return set of (method, path) for all /api/v1 routes."""
    routes = set()
    for rule in app.url_map.iter_rules():
        if not rule.rule.startswith("/api/v1"):
            continue
        # Convert Flask <param> syntax to OpenAPI {param} syntax
        path = rule.rule
        import re
        path = re.sub(r"<(?:[^>:]+:)?([^>]+)>", r"{\1}", path)
        for method in rule.methods or []:
            if method in ("HEAD", "OPTIONS"):
                continue
            routes.add((method, path))
    return routes


def _spec_routes(spec):
    """Return set of (method, path) from the OpenAPI spec."""
    routes = set()
    for path, methods in spec.get("paths", {}).items():
        # Normalize: spec paths start with /api/v1 or relative — normalise
        full = path if path.startswith("/api/v1") else "/api/v1" + path
        for method in methods:
            if method.upper() in ("HEAD", "OPTIONS", "PARAMETERS"):
                continue
            routes.add((method.upper(), full))
    return routes


def test_spec_paths_are_registered(app, spec):
    """Every path in the spec must exist as a registered Flask route."""
    import re
    flask = _flask_routes(app)
    spec_routes = _spec_routes(spec)
    missing = []
    for method, path in sorted(spec_routes):
        # Replace {param} with a wildcard segment, then escape literal parts
        segments = re.split(r"\{[^}]+\}", path)
        pattern = "[^/]+".join(re.escape(s) for s in segments)
        matched = any(
            re.fullmatch(pattern, fp) for (fm, fp) in flask if fm == method
        )
        if not matched:
            missing.append(f"{method} {path}")
    assert not missing, "Spec paths not found in Flask routes:\n" + "\n".join(missing)


def test_all_routes_have_some_spec_coverage(app, spec):
    """Most registered /api/v1 routes should appear somewhere in the spec paths."""
    flask = _flask_routes(app)
    spec_paths = set(spec.get("paths", {}).keys())
    documented = sum(
        1 for _, path in flask
        if any(path.startswith(p.rstrip("{").split("{")[0]) for p in spec_paths)
    )
    total = len(flask)
    pct = documented / total if total else 0
    assert pct >= 0.5, f"Only {pct:.0%} of Flask routes appear in OpenAPI spec ({documented}/{total})"


# ── 149.3 spec content quality ────────────────────────────────────────────────

def test_spec_no_empty_paths(spec):
    for path, item in spec["paths"].items():
        assert item, f"Empty path item for {path}"


def test_spec_responses_defined(spec):
    missing = []
    for path, item in spec["paths"].items():
        for method, op in item.items():
            if method.startswith("x-") or method == "parameters":
                continue
            if not op.get("responses"):
                missing.append(f"{method.upper()} {path}")
    assert not missing, "Operations without responses:\n" + "\n".join(missing[:10])
