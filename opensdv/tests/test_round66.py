"""Round 66: derived signal expression preview — POST /can/signals/derived/preview."""
import pytest
from opensdv.core.derived_signals import DerivedSignalStore


# ── 66.1 DerivedSignalStore.preview unit tests ───────────────────────────────

def test_preview_simple_expression():
    store = DerivedSignalStore()
    assert store.preview("a + b", {"a": 3.0, "b": 2.0}) == 5.0


def test_preview_multiplication():
    store = DerivedSignalStore()
    assert store.preview("rpm * 0.1047", {"rpm": 1000.0}) == pytest.approx(104.7)


def test_preview_constant_expression():
    store = DerivedSignalStore()
    assert store.preview("42", {}) == 42.0


def test_preview_missing_variable_raises():
    store = DerivedSignalStore()
    with pytest.raises(ValueError, match="unknown variable"):
        store.preview("a + b", {"a": 1.0})  # b missing


def test_preview_syntax_error_raises():
    store = DerivedSignalStore()
    with pytest.raises(ValueError, match="invalid expression"):
        store.preview("a + * b", {"a": 1.0, "b": 2.0})


def test_preview_call_disallowed():
    store = DerivedSignalStore()
    with pytest.raises(ValueError, match="disallowed"):
        store.preview("abs(a)", {"a": -1.0})


def test_preview_empty_expr_raises():
    store = DerivedSignalStore()
    with pytest.raises(ValueError, match="expr is required"):
        store.preview("", {})


def test_preview_division_by_zero_raises():
    store = DerivedSignalStore()
    with pytest.raises(ZeroDivisionError):
        store.preview("a / b", {"a": 1.0, "b": 0.0})


def test_preview_does_not_create_rule():
    store = DerivedSignalStore()
    store.preview("a + 1", {"a": 5.0})
    assert store.list_all() == []


# ── 66.2 REST endpoint ────────────────────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_preview_endpoint_200(client):
    r = client.post("/api/v1/can/signals/derived/preview",
                    json={"expr": "a + b", "values": {"a": 3.0, "b": 2.0}})
    assert r.status_code == 200


def test_preview_endpoint_returns_result(client):
    r = client.post("/api/v1/can/signals/derived/preview",
                    json={"expr": "a * 2", "values": {"a": 5.0}})
    assert r.get_json()["result"] == pytest.approx(10.0)


def test_preview_endpoint_bad_expr_400(client):
    r = client.post("/api/v1/can/signals/derived/preview",
                    json={"expr": "a + * b", "values": {"a": 1.0}})
    assert r.status_code == 400


def test_preview_endpoint_missing_var_400(client):
    r = client.post("/api/v1/can/signals/derived/preview",
                    json={"expr": "a + b", "values": {"a": 1.0}})
    assert r.status_code == 400


def test_preview_endpoint_call_disallowed_400(client):
    r = client.post("/api/v1/can/signals/derived/preview",
                    json={"expr": "abs(a)", "values": {"a": -1.0}})
    assert r.status_code == 400


def test_preview_endpoint_values_not_dict_400(client):
    r = client.post("/api/v1/can/signals/derived/preview",
                    json={"expr": "a + 1", "values": [1, 2, 3]})
    assert r.status_code == 400


def test_preview_endpoint_no_rules_created(client):
    import opensdv.runtime as rt
    before = len(rt.derived.list_all())
    client.post("/api/v1/can/signals/derived/preview",
                json={"expr": "x + 1", "values": {"x": 9.0}})
    assert len(rt.derived.list_all()) == before
