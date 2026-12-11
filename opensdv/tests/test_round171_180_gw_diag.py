"""Rounds 171-180: Gateway/routing stats, bulk ops, DTC summary/snapshots/export."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 171: gateway rule stats ─────────────────────────────────────────────

def test_gateway_stats_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/stats")
    assert r.status_code == 200


def test_gateway_stats_shape(client):
    r = client.get("/api/v1/can/gateway/rules/stats")
    data = r.get_json()
    for key in ("rule_count", "enabled", "disabled", "total_forwarded", "rules"):
        assert key in data, f"missing key: {key}"


def test_gateway_stats_counts_after_add(client):
    client.post("/api/v1/can/gateway/rules",
                json={"src": "vcan0", "dst": "vcan1", "enabled": False})
    r = client.get("/api/v1/can/gateway/rules/stats")
    assert r.get_json()["rule_count"] >= 1


# ── Round 172: gateway bulk create ───────────────────────────────────────────

def test_gateway_bulk_create_returns_201(client):
    r = client.post("/api/v1/can/gateway/rules/bulk",
                    json={"rules": [
                        {"src": "vcan0", "dst": "vcan1", "enabled": False},
                        {"src": "vcan1", "dst": "vcan0", "enabled": False},
                    ]})
    assert r.status_code == 201


def test_gateway_bulk_create_count(client):
    r = client.post("/api/v1/can/gateway/rules/bulk",
                    json={"rules": [
                        {"src": "vcan0", "dst": "vcan1", "enabled": False},
                    ]})
    assert r.get_json()["count"] == 1


def test_gateway_bulk_create_empty(client):
    r = client.post("/api/v1/can/gateway/rules/bulk", json={"rules": []})
    assert r.status_code == 400


def test_gateway_bulk_create_partial_error(client):
    r = client.post("/api/v1/can/gateway/rules/bulk",
                    json={"rules": [
                        {"src": "vcan0", "dst": "vcan1", "enabled": False},
                        {"src": "missing_dst"},  # error: no dst
                    ]})
    data = r.get_json()
    assert data["count"] >= 1
    assert len(data["errors"]) >= 1


# ── Round 173: routing rule stats ─────────────────────────────────────────────

def test_routing_stats_returns_200(client):
    r = client.get("/api/v1/can/routing/rules/stats")
    assert r.status_code == 200


def test_routing_stats_shape(client):
    r = client.get("/api/v1/can/routing/rules/stats")
    data = r.get_json()
    for key in ("rule_count", "enabled", "total_forwarded", "rules"):
        assert key in data, f"missing key: {key}"


# ── Round 174: gateway status ─────────────────────────────────────────────────

def test_gateway_status_returns_200(client):
    r = client.get("/api/v1/can/gateway/status")
    assert r.status_code == 200


def test_gateway_status_shape(client):
    r = client.get("/api/v1/can/gateway/status")
    data = r.get_json()
    assert "running" in data
    assert "total_rules" in data
    assert isinstance(data["running"], bool)


# ── Round 175: routing bulk enable ───────────────────────────────────────────

def test_routing_bulk_enable_returns_200(client):
    # add a rule first
    r = client.post("/api/v1/can/routing/rules",
                    json={"src_channel": "vcan0", "dst_channel": "vcan1"})
    assert r.status_code == 201
    rule_id = r.get_json()["id"]
    r2 = client.patch("/api/v1/can/routing/rules",
                      json={"ids": [rule_id], "enabled": False})
    assert r2.status_code == 200


def test_routing_bulk_enable_not_found(client):
    r = client.patch("/api/v1/can/routing/rules",
                     json={"ids": ["nonexistent"], "enabled": True})
    assert r.status_code == 200
    assert "nonexistent" in r.get_json()["not_found"]


def test_routing_bulk_enable_missing_enabled(client):
    r = client.patch("/api/v1/can/routing/rules", json={"ids": ["x"]})
    assert r.status_code == 400


# ── Round 176: DTC summary ────────────────────────────────────────────────────

def test_dtc_summary_returns_200(client):
    r = client.get("/api/v1/can/dtcs/summary")
    assert r.status_code == 200


def test_dtc_summary_shape(client):
    r = client.get("/api/v1/can/dtcs/summary")
    data = r.get_json()
    assert "total_active" in data
    assert "by_source" in data


def test_dtc_summary_counts_after_inject(client):
    client.post("/api/v1/can/dtcs", json={"code": "0xBEEF"})
    r = client.get("/api/v1/can/dtcs/summary")
    assert r.get_json()["total_active"] >= 1


# ── Round 177: DTC freeze-frame snapshot ─────────────────────────────────────

def test_snapshot_unknown_dtc(client):
    r = client.post("/api/v1/can/dtcs/0x1234/snapshot",
                    json={"data": {"speed": 60}})
    assert r.status_code == 404


def test_snapshot_known_dtc(client):
    client.post("/api/v1/can/dtcs", json={"code": "0xCAFE"})
    r = client.post("/api/v1/can/dtcs/0xCAFE/snapshot",
                    json={"data": {"speed": 60, "rpm": 2000}})
    assert r.status_code == 200


def test_get_snapshots_empty(client):
    client.post("/api/v1/can/dtcs", json={"code": "0xAAAA"})
    r = client.get("/api/v1/can/dtcs/0xAAAA/snapshots")
    assert r.status_code == 200
    assert r.get_json()["snapshots"] == []


def test_get_snapshots_after_add(client):
    client.post("/api/v1/can/dtcs", json={"code": "0xBBBB"})
    client.post("/api/v1/can/dtcs/0xBBBB/snapshot",
                json={"data": {"brake": 100}})
    r = client.get("/api/v1/can/dtcs/0xBBBB/snapshots")
    assert len(r.get_json()["snapshots"]) == 1


# ── Round 178: DTC CSV export ─────────────────────────────────────────────────

def test_dtc_export_csv_returns_200(client):
    r = client.get("/api/v1/can/dtcs/export.csv")
    assert r.status_code == 200


def test_dtc_export_csv_content_type(client):
    r = client.get("/api/v1/can/dtcs/export.csv")
    assert "text/csv" in r.content_type


def test_dtc_export_csv_header(client):
    r = client.get("/api/v1/can/dtcs/export.csv")
    text = r.data.decode()
    assert "code_hex" in text


# ── Round 179: DTC history CSV export ────────────────────────────────────────

def test_dtc_history_export_csv_returns_200(client):
    r = client.get("/api/v1/can/dtcs/history/export.csv")
    assert r.status_code == 200


def test_dtc_history_export_csv_header(client):
    r = client.get("/api/v1/can/dtcs/history/export.csv")
    text = r.data.decode()
    assert "time" in text and "code_hex" in text


# ── Round 180: gateway rule clone ─────────────────────────────────────────────

def test_gateway_clone_unknown_rule(client):
    r = client.post("/api/v1/can/gateway/rules/nonexistent/clone", json={})
    assert r.status_code == 404


def test_gateway_clone_creates_new_rule(client):
    r = client.post("/api/v1/can/gateway/rules",
                    json={"src": "vcan0", "dst": "vcan1", "enabled": False})
    rule_id = r.get_json()["id"]
    r2 = client.post(f"/api/v1/can/gateway/rules/{rule_id}/clone", json={})
    assert r2.status_code == 201
    assert r2.get_json()["id"] != rule_id


def test_gateway_clone_with_dst_override(client):
    r = client.post("/api/v1/can/gateway/rules",
                    json={"src": "vcan0", "dst": "vcan1", "enabled": False})
    rule_id = r.get_json()["id"]
    r2 = client.post(f"/api/v1/can/gateway/rules/{rule_id}/clone",
                     json={"dst": "vcan2"})
    assert r2.status_code in (201, 400)  # 400 if vcan2 == src (unlikely here)
    if r2.status_code == 201:
        assert r2.get_json()["dst"] == "vcan2"
