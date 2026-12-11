"""Rounds 201-210: NM instance extensions and sysvar bulk/export ops."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def nm_id(client):
    """A stopped NM instance (no vcan0 needed — just tests the REST layer)."""
    from opensdv.web._nm_sessions import nm_sessions, _NmSession
    sess = _NmSession("vcan0", {"ECU1": 0x01, "ECU2": 0x02})
    nm_sessions[sess.session_id] = sess
    yield sess.session_id
    nm_sessions.pop(sess.session_id, None)


# ── Round 201: NM node listing ────────────────────────────────────────────────

def test_nm_nodes_unknown(client):
    r = client.get("/api/v1/can/nm/instances/nm_nope/nodes")
    assert r.status_code == 404


def test_nm_nodes_returns_200(client, nm_id):
    r = client.get(f"/api/v1/can/nm/instances/{nm_id}/nodes")
    assert r.status_code == 200


def test_nm_nodes_shape(client, nm_id):
    r = client.get(f"/api/v1/can/nm/instances/{nm_id}/nodes")
    data = r.get_json()
    assert "nodes" in data
    assert "count" in data
    assert data["count"] == 2


def test_nm_nodes_contains_ecu1(client, nm_id):
    r = client.get(f"/api/v1/can/nm/instances/{nm_id}/nodes")
    names = [n["name"] for n in r.get_json()["nodes"]]
    assert "ECU1" in names and "ECU2" in names


# ── Round 202: NM instance statistics ─────────────────────────────────────────

def test_nm_stats_unknown(client):
    r = client.get("/api/v1/can/nm/instances/nm_nope/stats")
    assert r.status_code == 404


def test_nm_stats_returns_200(client, nm_id):
    r = client.get(f"/api/v1/can/nm/instances/{nm_id}/stats")
    assert r.status_code == 200


def test_nm_stats_shape(client, nm_id):
    r = client.get(f"/api/v1/can/nm/instances/{nm_id}/stats")
    data = r.get_json()
    for key in ("session_id", "state", "running", "total_nodes", "bus_requesters",
                "sleeping_nodes", "messages_sent"):
        assert key in data, f"missing key: {key}"


def test_nm_stats_node_count(client, nm_id):
    r = client.get(f"/api/v1/can/nm/instances/{nm_id}/stats")
    assert r.get_json()["total_nodes"] == 2


# ── Round 203: NM node configure ──────────────────────────────────────────────

def test_nm_configure_unknown_instance(client):
    r = client.patch("/api/v1/can/nm/instances/nm_nope/nodes/ECU1",
                     json={"wants_bus": False})
    assert r.status_code == 404


def test_nm_configure_unknown_node(client, nm_id):
    r = client.patch(f"/api/v1/can/nm/instances/{nm_id}/nodes/GhostNode",
                     json={"wants_bus": True})
    assert r.status_code == 404


def test_nm_configure_missing_wants_bus(client, nm_id):
    r = client.patch(f"/api/v1/can/nm/instances/{nm_id}/nodes/ECU1", json={})
    assert r.status_code == 400


def test_nm_configure_sleep(client, nm_id):
    r = client.patch(f"/api/v1/can/nm/instances/{nm_id}/nodes/ECU1",
                     json={"wants_bus": False})
    assert r.status_code == 200
    assert r.get_json()["wants_bus"] is False


def test_nm_configure_bus(client, nm_id):
    # put to sleep first, then wake
    client.patch(f"/api/v1/can/nm/instances/{nm_id}/nodes/ECU1",
                 json={"wants_bus": False})
    r = client.patch(f"/api/v1/can/nm/instances/{nm_id}/nodes/ECU1",
                     json={"wants_bus": True})
    assert r.status_code == 200
    assert r.get_json()["wants_bus"] is True


# ── Round 204: NM global summary ──────────────────────────────────────────────

def test_nm_summary_returns_200(client):
    r = client.get("/api/v1/can/nm/summary")
    assert r.status_code == 200


def test_nm_summary_shape(client):
    r = client.get("/api/v1/can/nm/summary")
    data = r.get_json()
    assert "instances" in data
    assert "count" in data
    assert "running" in data


def test_nm_summary_count(client, nm_id):
    r = client.get("/api/v1/can/nm/summary")
    assert r.get_json()["count"] >= 1


# ── Round 205: NM instance reset ──────────────────────────────────────────────

def test_nm_reset_unknown(client):
    r = client.post("/api/v1/can/nm/instances/nm_nope/reset")
    assert r.status_code == 404


def test_nm_reset_returns_200(client, nm_id):
    r = client.post(f"/api/v1/can/nm/instances/{nm_id}/reset")
    assert r.status_code == 200


def test_nm_reset_flag(client, nm_id):
    r = client.post(f"/api/v1/can/nm/instances/{nm_id}/reset")
    assert r.get_json()["reset"] is True


def test_nm_reset_restores_bus(client, nm_id):
    # put ECU1 to sleep, then reset — ECU1 should want bus again
    client.patch(f"/api/v1/can/nm/instances/{nm_id}/nodes/ECU1",
                 json={"wants_bus": False})
    client.post(f"/api/v1/can/nm/instances/{nm_id}/reset")
    r = client.get(f"/api/v1/can/nm/instances/{nm_id}/nodes")
    nodes = {n["name"]: n for n in r.get_json()["nodes"]}
    assert nodes["ECU1"]["wants_bus"] is True


# ── Round 206: sysvar bulk set ────────────────────────────────────────────────

def test_sysvars_bulk_missing_vars(client):
    r = client.post("/api/v1/sysvars/bulk", json={})
    assert r.status_code == 400


def test_sysvars_bulk_empty_vars(client):
    r = client.post("/api/v1/sysvars/bulk", json={"vars": {}})
    assert r.status_code == 400


def test_sysvars_bulk_returns_200(client):
    r = client.post("/api/v1/sysvars/bulk",
                    json={"vars": {"BulkA": 1, "BulkB": 2}})
    assert r.status_code == 200


def test_sysvars_bulk_count(client):
    r = client.post("/api/v1/sysvars/bulk",
                    json={"vars": {"BulkX": 10, "BulkY": 20}})
    assert r.get_json()["count"] == 2


def test_sysvars_bulk_values_readable(client):
    client.post("/api/v1/sysvars/bulk",
                json={"vars": {"ReadBack": 99}})
    r = client.get("/api/v1/sysvars/ReadBack")
    assert r.status_code == 200
    assert r.get_json()["value"] == 99


# ── Round 207: sysvar export ──────────────────────────────────────────────────

def test_sysvars_export_returns_200(client):
    r = client.get("/api/v1/sysvars/export")
    assert r.status_code == 200


def test_sysvars_export_content_type(client):
    r = client.get("/api/v1/sysvars/export")
    assert "application/json" in r.content_type


def test_sysvars_export_is_parseable(client):
    import json
    client.post("/api/v1/sysvars/bulk", json={"vars": {"ExportMe": 42}})
    r = client.get("/api/v1/sysvars/export")
    data = json.loads(r.data)
    assert isinstance(data, dict)


# ── Round 208: sysvar import ──────────────────────────────────────────────────

def test_sysvars_import_missing_vars(client):
    r = client.post("/api/v1/sysvars/import", json={})
    assert r.status_code == 400


def test_sysvars_import_returns_200(client):
    r = client.post("/api/v1/sysvars/import",
                    json={"vars": {"ImportedA": 100}})
    assert r.status_code == 200


def test_sysvars_import_count(client):
    r = client.post("/api/v1/sysvars/import",
                    json={"vars": {"ImpX": 1, "ImpY": 2}})
    assert r.get_json()["count"] == 2


def test_sysvars_import_readable_after(client):
    client.post("/api/v1/sysvars/import", json={"vars": {"AfterImport": 55}})
    r = client.get("/api/v1/sysvars/AfterImport")
    assert r.status_code == 200
    assert r.get_json()["value"] == 55


# ── Round 209: sysvar clear all ───────────────────────────────────────────────

def test_sysvars_clear_returns_200(client):
    client.post("/api/v1/sysvars/bulk", json={"vars": {"ClearMe": 1}})
    r = client.delete("/api/v1/sysvars")
    assert r.status_code == 200


def test_sysvars_clear_count(client):
    client.post("/api/v1/sysvars/bulk", json={"vars": {"ClearA": 1, "ClearB": 2}})
    r = client.delete("/api/v1/sysvars")
    assert r.get_json()["cleared"] >= 2


def test_sysvars_clear_removes_all(client):
    client.post("/api/v1/sysvars/bulk", json={"vars": {"Gone": 1}})
    client.delete("/api/v1/sysvars")
    r = client.get("/api/v1/sysvars/Gone")
    assert r.status_code == 404


# ── Round 210: sysvar schema ──────────────────────────────────────────────────

def test_sysvars_schema_returns_200(client):
    r = client.get("/api/v1/sysvars/schema")
    assert r.status_code == 200


def test_sysvars_schema_shape(client):
    r = client.get("/api/v1/sysvars/schema")
    data = r.get_json()
    assert "schema" in data
    assert "count" in data


def test_sysvars_schema_has_type(client):
    client.post("/api/v1/sysvars/bulk", json={"vars": {"SchemaTest": 3.14}})
    r = client.get("/api/v1/sysvars/schema")
    schema = r.get_json()["schema"]
    if "SchemaTest" in schema:
        assert "type" in schema["SchemaTest"]
        assert "value" in schema["SchemaTest"]
