"""Round 73: alert rule import/export — GET /can/alerts/rules/export and POST /can/alerts/rules/import."""
import pytest
from opensdv.core.alerts import AlertStore


# ── 73.1 AlertStore.export_rules / import_rules unit tests ───────────────────

def test_export_rules_returns_list():
    store = AlertStore()
    store.add({"signal": "RPM", "max": 5000.0})
    rules = store.export_rules()
    assert isinstance(rules, list)
    assert len(rules) == 1


def test_export_rules_strips_id():
    store = AlertStore()
    store.add({"signal": "RPM", "max": 5000.0})
    rule = store.export_rules()[0]
    assert "id" not in rule


def test_export_rules_preserves_signal_and_thresholds():
    store = AlertStore()
    store.add({"signal": "TEMP", "min": -10.0, "max": 120.0})
    rule = store.export_rules()[0]
    assert rule["signal"] == "TEMP"
    assert rule["min"] == -10.0
    assert rule["max"] == 120.0


def test_export_empty_store_returns_empty_list():
    store = AlertStore()
    assert store.export_rules() == []


def test_import_rules_returns_count():
    store = AlertStore()
    result = store.import_rules([
        {"signal": "RPM", "max": 5000.0},
        {"signal": "TEMP", "min": -10.0},
    ])
    assert result["imported"] == 2
    assert result["errors"] == []


def test_import_rules_creates_rules():
    store = AlertStore()
    store.import_rules([{"signal": "RPM", "max": 5000.0}])
    assert len(store.list_rules()) == 1


def test_import_rules_bad_spec_recorded_in_errors():
    store = AlertStore()
    result = store.import_rules([
        {"signal": "RPM", "max": 5000.0},
        {"signal": ""},   # invalid
    ])
    assert result["imported"] == 1
    assert len(result["errors"]) == 1


def test_import_rules_continues_after_error():
    store = AlertStore()
    result = store.import_rules([
        {"signal": ""},           # bad
        {"signal": "RPM", "max": 5000.0},
        {"signal": "SPEED", "max": 200.0},
    ])
    assert result["imported"] == 2
    assert len(result["errors"]) == 1


def test_export_import_round_trip():
    """Export from one store and import into another produces equivalent rules."""
    src = AlertStore()
    src.add({"signal": "RPM", "max": 5000.0})
    src.add({"signal": "TEMP", "min": -10.0, "max": 120.0, "stale_s": 5.0})

    dst = AlertStore()
    result = dst.import_rules(src.export_rules())
    assert result["imported"] == 2
    dst_signals = {r["signal"] for r in dst.list_rules()}
    assert dst_signals == {"RPM", "TEMP"}


# ── 73.2 REST endpoints ───────────────────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_export_rules_endpoint_200(client):
    r = client.get("/api/v1/can/alerts/rules/export")
    assert r.status_code == 200


def test_export_rules_endpoint_returns_list(client):
    data = client.get("/api/v1/can/alerts/rules/export").get_json()
    assert "rules" in data
    assert isinstance(data["rules"], list)


def test_export_rules_no_ids_in_response(client):
    import opensdv.runtime as rt
    rt.alerts.add({"signal": "EXP_T", "max": 100.0})
    data = client.get("/api/v1/can/alerts/rules/export").get_json()
    for rule in data["rules"]:
        assert "id" not in rule


def test_import_rules_endpoint_200(client):
    r = client.post("/api/v1/can/alerts/rules/import",
                    json=[{"signal": "IMP_A", "max": 5000.0}])
    assert r.status_code == 200


def test_import_rules_endpoint_creates_rules(client):
    import opensdv.runtime as rt
    before = len(rt.alerts.list_rules())
    client.post("/api/v1/can/alerts/rules/import",
                json=[{"signal": "IMP_B", "max": 100.0},
                      {"signal": "IMP_C", "min": 0.0}])
    assert len(rt.alerts.list_rules()) >= before + 2


def test_import_rules_partial_errors_200(client):
    r = client.post("/api/v1/can/alerts/rules/import",
                    json=[
                        {"signal": "IMP_D", "max": 100.0},
                        {"signal": ""},
                    ])
    assert r.status_code == 200
    data = r.get_json()
    assert data["imported"] == 1
    assert len(data["errors"]) == 1


def test_import_rules_not_array_400(client):
    r = client.post("/api/v1/can/alerts/rules/import",
                    json={"signal": "SINGLE", "max": 100.0})
    assert r.status_code == 400


def test_export_then_import_round_trip_via_api(client):
    """Export via API and re-import; imported count matches exported count."""
    import opensdv.runtime as rt
    rt.alerts.add({"signal": "RT_A", "max": 50.0})
    rt.alerts.add({"signal": "RT_B", "min": 5.0})
    exported = client.get("/api/v1/can/alerts/rules/export").get_json()["rules"]
    result = client.post("/api/v1/can/alerts/rules/import", json=exported).get_json()
    assert result["imported"] == len(exported)
