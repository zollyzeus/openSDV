"""Round 45: derived / virtual signals — AST evaluator, store CRUD, REST API."""
import pytest

from opensdv.core.derived_signals import DerivedSignalStore, _eval_expr, _ExprError


# ── 45.1 _eval_expr ───────────────────────────────────────────────────────────

def test_eval_addition():
    assert _eval_expr("a + b", {"a": 1.0, "b": 2.0}) == 3.0


def test_eval_multiplication():
    assert _eval_expr("speed * 0.621371", {"speed": 100.0}) == pytest.approx(62.1371)


def test_eval_nested_arithmetic():
    assert _eval_expr("(a + b) * c", {"a": 2.0, "b": 3.0, "c": 4.0}) == 20.0


def test_eval_power():
    assert _eval_expr("x ** 2", {"x": 3.0}) == 9.0


def test_eval_floor_div():
    assert _eval_expr("a // b", {"a": 7.0, "b": 2.0}) == 3.0


def test_eval_unary_negate():
    assert _eval_expr("-x", {"x": 5.0}) == -5.0


def test_eval_literal_only():
    assert _eval_expr("42.0", {}) == 42.0


def test_eval_unknown_variable_raises():
    with pytest.raises(_ExprError, match="unknown variable"):
        _eval_expr("x + y", {"x": 1.0})


def test_eval_function_call_raises():
    with pytest.raises(Exception):
        _eval_expr("abs(x)", {"x": -1.0})


def test_eval_attribute_access_raises():
    with pytest.raises(Exception):
        _eval_expr("x.y", {"x": object()})


def test_eval_division_by_zero_raises():
    with pytest.raises(ZeroDivisionError):
        _eval_expr("a / b", {"a": 1.0, "b": 0.0})


# ── 45.2 DerivedSignalStore ───────────────────────────────────────────────────

def test_add_returns_rule():
    store = DerivedSignalStore()
    rule = store.add({"name": "speed_mph", "expr": "speed_kph * 0.621"})
    assert rule["id"].startswith("ds_")
    assert rule["name"] == "speed_mph"
    assert rule["enabled"] is True


def test_add_missing_name_raises():
    with pytest.raises(ValueError, match="name"):
        DerivedSignalStore().add({"expr": "a + b"})


def test_add_missing_expr_raises():
    with pytest.raises(ValueError, match="expr"):
        DerivedSignalStore().add({"name": "x"})


def test_add_syntax_error_raises():
    with pytest.raises(ValueError):
        DerivedSignalStore().add({"name": "x", "expr": "a +"})


def test_add_disallowed_expr_raises():
    with pytest.raises(ValueError):
        DerivedSignalStore().add({"name": "x", "expr": "import os"})


def test_list_all_empty():
    assert DerivedSignalStore().list_all() == []


def test_list_all_returns_added():
    store = DerivedSignalStore()
    store.add({"name": "a", "expr": "b + c"})
    store.add({"name": "d", "expr": "e * 2"})
    assert len(store.list_all()) == 2


def test_remove_existing():
    store = DerivedSignalStore()
    r = store.add({"name": "x", "expr": "a + 1"})
    assert store.remove(r["id"]) is True
    assert store.list_all() == []


def test_remove_missing():
    assert DerivedSignalStore().remove("ds_bad") is False


def test_evaluate_basic():
    store = DerivedSignalStore()
    store.add({"name": "speed_mph", "expr": "speed_kph * 0.621371"})
    snap = {"speed_kph": {"value": 100.0, "unit": "km/h", "message": "M", "time": 0}}
    result = store.evaluate(snap)
    assert "speed_mph" in result
    assert result["speed_mph"] == pytest.approx(62.1371)


def test_evaluate_missing_input_skips_rule():
    store = DerivedSignalStore()
    store.add({"name": "power", "expr": "voltage * current"})
    snap = {"voltage": {"value": 12.0, "unit": "V", "message": "M", "time": 0}}
    result = store.evaluate(snap)
    assert "power" not in result  # current not in snapshot


def test_evaluate_disabled_rule_skipped():
    store = DerivedSignalStore()
    r = store.add({"name": "x", "expr": "a + 1", "enabled": False})
    snap = {"a": {"value": 5.0, "unit": "", "message": "M", "time": 0}}
    result = store.evaluate(snap)
    assert "x" not in result


def test_evaluate_multiple_rules():
    store = DerivedSignalStore()
    store.add({"name": "fahrenheit", "expr": "celsius * 9 / 5 + 32"})
    store.add({"name": "double", "expr": "celsius * 2"})
    snap = {"celsius": {"value": 100.0, "unit": "°C", "message": "M", "time": 0}}
    result = store.evaluate(snap)
    assert result["fahrenheit"] == pytest.approx(212.0)
    assert result["double"] == pytest.approx(200.0)


def test_evaluate_division_by_zero_skips():
    store = DerivedSignalStore()
    store.add({"name": "ratio", "expr": "a / b"})
    snap = {"a": {"value": 1.0, "unit": "", "message": "M", "time": 0},
            "b": {"value": 0.0, "unit": "", "message": "M", "time": 0}}
    result = store.evaluate(snap)
    assert "ratio" not in result  # silently skipped


# ── 45.3 REST ─────────────────────────────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_list_derived_empty(client):
    import opensdv.runtime as rt
    rt.derived._rules.clear()
    r = client.get("/api/v1/can/signals/derived")
    assert r.status_code == 200
    assert r.get_json()["rules"] == []


def test_add_derived_rule(client):
    import opensdv.runtime as rt
    rt.derived._rules.clear()
    r = client.post("/api/v1/can/signals/derived",
                    json={"name": "mph", "expr": "kph * 0.621"})
    assert r.status_code == 201
    body = r.get_json()
    assert body["rule"]["name"] == "mph"


def test_add_derived_bad_syntax(client):
    r = client.post("/api/v1/can/signals/derived",
                    json={"name": "x", "expr": "a +"})
    assert r.status_code == 400


def test_delete_derived_rule(client):
    import opensdv.runtime as rt
    rt.derived._rules.clear()
    r = client.post("/api/v1/can/signals/derived",
                    json={"name": "x", "expr": "a + 1"})
    rule_id = r.get_json()["rule"]["id"]
    r2 = client.delete(f"/api/v1/can/signals/derived/{rule_id}")
    assert r2.status_code == 204
    assert rt.derived.list_all() == []


def test_delete_missing_derived(client):
    r = client.delete("/api/v1/can/signals/derived/ds_bad")
    assert r.status_code == 404


def test_list_shows_added_rule(client):
    import opensdv.runtime as rt
    rt.derived._rules.clear()
    client.post("/api/v1/can/signals/derived",
                json={"name": "power", "expr": "v * i"})
    r = client.get("/api/v1/can/signals/derived")
    names = [rl["name"] for rl in r.get_json()["rules"]]
    assert "power" in names
