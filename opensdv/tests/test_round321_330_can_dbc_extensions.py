"""Rounds 321-330: CAN node/webhook/DTC/traffic extensions and DBC extensions."""
import io
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def node_id(client):
    """Create a CAN node and return its id."""
    r = client.post("/api/v1/can/nodes",
                    json={"name": "ECU_321", "role": "ECU", "tx_messages": []})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


@pytest.fixture
def webhook_id(client):
    """Create a webhook and return its id."""
    r = client.post("/api/v1/can/webhooks",
                    json={"url": "http://localhost:9999/hook", "events": ["frame"]})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["webhook"]["id"]


@pytest.fixture
def dtc_code(client):
    """Inject a DTC and return its hex code."""
    r = client.post("/api/v1/can/dtcs",
                    json={"code": "0xB0100", "description": "test DTC", "source": "test"})
    assert r.status_code == 200
    return r.get_json()["code_hex"]


@pytest.fixture
def dbc_id(client):
    """Upload a minimal DBC and return its id."""
    dbc_text = (
        'VERSION ""\n'
        "NS_ :\n"
        "BS_:\n"
        "BU_:\n"
        "BO_ 256 TestMsg: 8 Vector__XXX\n"
        ' SG_ Speed : 0|8@1+ (1,0) [0|0] "" Vector__XXX\n'
        ' SG_ RPM : 8|8@1+ (10,0) [0|0] "" Vector__XXX\n'
    )
    r = client.post("/api/v1/dbc",
                    data={"file": (io.BytesIO(dbc_text.encode()), "test_321.dbc")},
                    content_type="multipart/form-data")
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


# ── Round 321: CAN node get ───────────────────────────────────────────────────

def test_can_node_get_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such")
    assert r.status_code == 404


def test_can_node_get_returns_200(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}")
    assert r.status_code == 200


def test_can_node_get_shape(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}")
    data = r.get_json()
    assert "id" in data
    assert "name" in data


# ── Round 322: Webhook get ────────────────────────────────────────────────────

def test_webhook_get_unknown(client):
    r = client.get("/api/v1/can/webhooks/no_such")
    assert r.status_code == 404


def test_webhook_get_returns_200(client, webhook_id):
    r = client.get(f"/api/v1/can/webhooks/{webhook_id}")
    assert r.status_code == 200


def test_webhook_get_shape(client, webhook_id):
    r = client.get(f"/api/v1/can/webhooks/{webhook_id}")
    data = r.get_json()
    assert "id" in data
    assert "url" in data


# ── Round 323: DTC code get ───────────────────────────────────────────────────

def test_dtc_get_unknown(client):
    r = client.get("/api/v1/can/dtcs/FFFFFF")
    assert r.status_code == 404


def test_dtc_get_returns_200(client, dtc_code):
    r = client.get(f"/api/v1/can/dtcs/{dtc_code}")
    assert r.status_code == 200


def test_dtc_get_shape(client, dtc_code):
    r = client.get(f"/api/v1/can/dtcs/{dtc_code}")
    data = r.get_json()
    assert "code_hex" in data


# ── Round 324: Traffic profiles summary ──────────────────────────────────────

def test_traffic_summary_returns_200(client):
    r = client.get("/api/v1/can/traffic/summary")
    assert r.status_code == 200


def test_traffic_summary_shape(client):
    r = client.get("/api/v1/can/traffic/summary")
    data = r.get_json()
    assert "count" in data
    assert "by_state" in data


# ── Round 325: DTC by source ──────────────────────────────────────────────────

def test_dtcs_by_source_returns_200(client):
    r = client.get("/api/v1/can/dtcs/by-source")
    assert r.status_code == 200


def test_dtcs_by_source_shape(client):
    r = client.get("/api/v1/can/dtcs/by-source")
    data = r.get_json()
    assert "count" in data
    assert "by_source" in data
    assert "groups" in data


def test_dtcs_by_source_with_dtc(client, dtc_code):
    r = client.get("/api/v1/can/dtcs/by-source")
    data = r.get_json()
    assert data["count"] >= 1
    assert "test" in data["by_source"]


# ── Round 326: DBC message get ────────────────────────────────────────────────

def test_dbc_message_get_unknown_dbc(client):
    r = client.get("/api/v1/dbc/no_such/messages/256")
    assert r.status_code == 404


def test_dbc_message_get_unknown_msg(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}/messages/99999")
    assert r.status_code == 404


def test_dbc_message_get_returns_200(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}/messages/256")
    assert r.status_code == 200


def test_dbc_message_get_shape(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}/messages/256")
    data = r.get_json()
    assert "id" in data
    assert "name" in data


# ── Round 327: CAN signals summary ───────────────────────────────────────────

def test_can_signals_summary_returns_200(client):
    r = client.get("/api/v1/can/signals/summary")
    assert r.status_code == 200


def test_can_signals_summary_shape(client):
    r = client.get("/api/v1/can/signals/summary")
    data = r.get_json()
    assert "total" in data
    assert "with_value" in data
    assert "without_value" in data


# ── Round 328: Signal groups summary ─────────────────────────────────────────

def test_signal_groups_summary_returns_200(client):
    r = client.get("/api/v1/can/signals/groups/summary")
    assert r.status_code == 200


def test_signal_groups_summary_shape(client):
    r = client.get("/api/v1/can/signals/groups/summary")
    data = r.get_json()
    assert "group_count" in data
    assert "total_signal_refs" in data


# ── Round 329: Webhook delivery summary ──────────────────────────────────────

def test_webhooks_summary_returns_200(client):
    r = client.get("/api/v1/can/webhooks/summary")
    assert r.status_code == 200


def test_webhooks_summary_shape(client):
    r = client.get("/api/v1/can/webhooks/summary")
    data = r.get_json()
    assert "webhook_count" in data
    assert "total_deliveries" in data


# ── Round 330: DBC signal counts ─────────────────────────────────────────────

def test_dbc_signal_counts_unknown(client):
    r = client.get("/api/v1/dbc/no_such/signal-counts")
    assert r.status_code == 404


def test_dbc_signal_counts_returns_200(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}/signal-counts")
    assert r.status_code == 200


def test_dbc_signal_counts_shape(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}/signal-counts")
    data = r.get_json()
    assert "message_count" in data
    assert "total_signals" in data
    assert "messages" in data


def test_dbc_signal_counts_values(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}/signal-counts")
    data = r.get_json()
    assert data["message_count"] == 1
    assert data["total_signals"] == 2
