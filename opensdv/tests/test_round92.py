"""Round 92: Derived signal improvements (get one, PUT update, batch add)."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _add_rule(client, name="ds_92", expr="A+B"):
    r = client.post("/api/v1/can/signals/derived", json={"name": name, "expr": expr})
    assert r.status_code == 201
    return r.get_json()["rule"]["id"]


# ── 92.1 GET /can/signals/derived/<id> ───────────────────────────────────────

def test_derived_get_200(client):
    rid = _add_rule(client, "get_92", "A+1")
    r = client.get(f"/api/v1/can/signals/derived/{rid}")
    assert r.status_code == 200


def test_derived_get_fields(client):
    rid = _add_rule(client, "getf_92", "A*2")
    data = client.get(f"/api/v1/can/signals/derived/{rid}").get_json()
    assert data["name"] == "getf_92"
    assert data["expr"] == "A*2"


def test_derived_get_404(client):
    r = client.get("/api/v1/can/signals/derived/no_such")
    assert r.status_code == 404


# ── 92.2 PUT /can/signals/derived/<id> ───────────────────────────────────────

def test_derived_put_200(client):
    rid = _add_rule(client, "put_92", "A+B")
    r = client.put(f"/api/v1/can/signals/derived/{rid}",
                   json={"expr": "A*B"})
    assert r.status_code == 200


def test_derived_put_updates_expr(client):
    rid = _add_rule(client, "updexpr_92", "X+1")
    client.put(f"/api/v1/can/signals/derived/{rid}", json={"expr": "X*2"})
    data = client.get(f"/api/v1/can/signals/derived/{rid}").get_json()
    assert data["expr"] == "X*2"


def test_derived_put_updates_name(client):
    rid = _add_rule(client, "renme_92", "A+B")
    client.put(f"/api/v1/can/signals/derived/{rid}", json={"name": "renamed_92"})
    data = client.get(f"/api/v1/can/signals/derived/{rid}").get_json()
    assert data["name"] == "renamed_92"


def test_derived_put_bad_expr_400(client):
    rid = _add_rule(client, "badexpr_92", "A+B")
    r = client.put(f"/api/v1/can/signals/derived/{rid}", json={"expr": "import os"})
    assert r.status_code == 400


def test_derived_put_404(client):
    r = client.put("/api/v1/can/signals/derived/no_such", json={"expr": "A+B"})
    assert r.status_code == 404


# ── 92.3 POST /can/signals/derived/batch ─────────────────────────────────────

def test_derived_batch_200(client):
    r = client.post("/api/v1/can/signals/derived/batch",
                    json=[{"name": "ba_92", "expr": "A+1"},
                          {"name": "bb_92", "expr": "B*2"}])
    assert r.status_code == 200


def test_derived_batch_added_count(client):
    data = client.post("/api/v1/can/signals/derived/batch",
                       json=[{"name": "bc_92", "expr": "C+0"},
                             {"name": "bd_92", "expr": "D-0"}]).get_json()
    assert len(data["added"]) == 2
    assert len(data["errors"]) == 0


def test_derived_batch_error_tolerance(client):
    data = client.post("/api/v1/can/signals/derived/batch",
                       json=[{"name": "good_92", "expr": "A+B"},
                             {"name": "", "expr": "X"}]).get_json()
    assert len(data["added"]) == 1
    assert len(data["errors"]) == 1


def test_derived_batch_not_list_400(client):
    r = client.post("/api/v1/can/signals/derived/batch", json={"name": "x"})
    assert r.status_code == 400
