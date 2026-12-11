"""Round 119/120/121/122: Config improvements, channel lifecycle, sysvars, event log."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── 119: Config export/import improvements ────────────────────────────────────

def test_config_validate_200(client):
    r = client.post("/api/v1/can/config/validate",
                    json={"alert_rules": [{"name": "r1", "expr": "id == 0x100"}]})
    assert r.status_code == 200


def test_config_validate_valid(client):
    data = client.post("/api/v1/can/config/validate",
                       json={"alert_rules": [{"name": "r1"}]}).get_json()
    assert "valid" in data


def test_config_validate_detects_errors(client):
    data = client.post("/api/v1/can/config/validate",
                       json={"alert_rules": [{"expr": "id == 0x100"}]}).get_json()
    assert data["valid"] is False
    assert len(data["errors"]) > 0


def test_config_reset_200(client):
    r = client.post("/api/v1/can/config/reset")
    assert r.status_code == 200


def test_config_history_200(client):
    r = client.get("/api/v1/can/config/history")
    assert r.status_code == 200


def test_config_history_has_count(client):
    client.post("/api/v1/can/config/reset")
    data = client.get("/api/v1/can/config/history").get_json()
    assert "count" in data
    assert data["count"] >= 1


# ── 120: Channel lifecycle (DELETE) ───────────────────────────────────────────

def test_delete_channel_404_unknown(client):
    r = client.delete("/api/v1/channels/no_such_channel_xyz")
    assert r.status_code == 404


# ── 121: System variables REST ────────────────────────────────────────────────

def test_list_sysvars_200(client):
    r = client.get("/api/v1/sysvars")
    assert r.status_code == 200


def test_list_sysvars_has_list(client):
    data = client.get("/api/v1/sysvars").get_json()
    assert "sysvars" in data


def test_set_sysvar_200(client):
    r = client.post("/api/v1/sysvars", json={"name": "test_var", "value": 42})
    assert r.status_code == 200


def test_set_sysvar_persists(client):
    client.post("/api/v1/sysvars", json={"name": "persist_var", "value": "hello"})
    data = client.get("/api/v1/sysvars").get_json()
    assert "persist_var" in data["sysvars"]


def test_set_sysvar_missing_name_400(client):
    r = client.post("/api/v1/sysvars", json={"value": 42})
    assert r.status_code == 400


def test_set_sysvar_missing_value_400(client):
    r = client.post("/api/v1/sysvars", json={"name": "no_val"})
    assert r.status_code == 400


def test_delete_sysvar_200(client):
    client.post("/api/v1/sysvars", json={"name": "del_var", "value": 1})
    r = client.delete("/api/v1/sysvars/del_var")
    assert r.status_code == 200


def test_delete_sysvar_removes(client):
    client.post("/api/v1/sysvars", json={"name": "del_var2", "value": 2})
    client.delete("/api/v1/sysvars/del_var2")
    data = client.get("/api/v1/sysvars").get_json()
    assert "del_var2" not in data["sysvars"]


def test_delete_sysvar_404_unknown(client):
    r = client.delete("/api/v1/sysvars/no_such_var_xyz")
    assert r.status_code == 404


# ── 122: Event log REST improvements ─────────────────────────────────────────

def test_clear_event_log_200(client):
    r = client.delete("/api/v1/can/log")
    assert r.status_code == 200


def test_inject_log_entry_201(client):
    r = client.post("/api/v1/can/log", json={"message": "test injection"})
    assert r.status_code == 201


def test_inject_log_entry_has_seq(client):
    data = client.post("/api/v1/can/log", json={"message": "seq test"}).get_json()
    assert "seq" in data


def test_inject_log_entry_missing_message_400(client):
    r = client.post("/api/v1/can/log", json={})
    assert r.status_code == 400


def test_export_log_csv_200(client):
    r = client.get("/api/v1/can/log/export.csv")
    assert r.status_code == 200


def test_export_log_csv_is_csv(client):
    client.post("/api/v1/can/log", json={"message": "csv test"})
    r = client.get("/api/v1/can/log/export.csv")
    assert r.content_type.startswith("text/csv")
    assert "seq" in r.data.decode()
