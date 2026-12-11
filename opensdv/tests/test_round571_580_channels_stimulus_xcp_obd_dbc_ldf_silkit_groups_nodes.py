"""Rounds 571-580: CAN channels count, stimulus job count, XCP/OBD sessions count,
DBC/LDF/SIL-KIT count summaries, signal group members count, node channel summary,
channel frame-rate condensed summary."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def node_id(client):
    r = client.post("/api/v1/can/nodes",
                    json={"name": "ECU_571", "role": "ECU", "channel": "can0"})
    if r.status_code not in (200, 201):
        pytest.skip(f"Node creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


@pytest.fixture
def group_id(client):
    r = client.post("/api/v1/can/signals/groups",
                    json={"name": "grp571", "signals": ["RPM", "SPEED"]})
    if r.status_code not in (200, 201):
        pytest.skip(f"Group creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


# ── Round 571: CAN channels count condensed summary ──────────────────────────

def test_can_channels_count_summary_returns_200(client):
    r = client.get("/api/v1/can/channels/count/summary")
    assert r.status_code == 200


def test_can_channels_count_summary_shape(client):
    r = client.get("/api/v1/can/channels/count/summary")
    data = r.get_json()
    assert "channel_count" in data
    assert isinstance(data["channel_count"], int)
    assert data["channel_count"] >= 1


# ── Round 572: CAN stimulus job count condensed summary ──────────────────────

def test_stimulus_count_summary_returns_200(client):
    r = client.get("/api/v1/can/stimulus/count/summary")
    assert r.status_code == 200


def test_stimulus_count_summary_shape(client):
    r = client.get("/api/v1/can/stimulus/count/summary")
    data = r.get_json()
    assert "total" in data
    assert "running" in data
    assert isinstance(data["total"], int)
    assert isinstance(data["running"], int)


# ── Round 573: XCP sessions count condensed summary ──────────────────────────

def test_xcp_sessions_count_summary_returns_200(client):
    r = client.get("/api/v1/xcp/sessions/count/summary")
    assert r.status_code == 200


def test_xcp_sessions_count_summary_shape(client):
    r = client.get("/api/v1/xcp/sessions/count/summary")
    data = r.get_json()
    assert "session_count" in data
    assert isinstance(data["session_count"], int)


# ── Round 574: OBD sessions count condensed summary ──────────────────────────

def test_obd_sessions_count_summary_returns_200(client):
    r = client.get("/api/v1/obd/sessions/count/summary")
    assert r.status_code == 200


def test_obd_sessions_count_summary_shape(client):
    r = client.get("/api/v1/obd/sessions/count/summary")
    data = r.get_json()
    assert "session_count" in data
    assert isinstance(data["session_count"], int)


# ── Round 575: DBC count condensed summary ───────────────────────────────────

def test_dbc_count_summary_returns_200(client):
    r = client.get("/api/v1/dbc/count/summary")
    assert r.status_code == 200


def test_dbc_count_summary_shape(client):
    r = client.get("/api/v1/dbc/count/summary")
    data = r.get_json()
    assert "dbc_count" in data
    assert isinstance(data["dbc_count"], int)


# ── Round 576: LDF count condensed summary ───────────────────────────────────

def test_lin_ldf_count_summary_returns_200(client):
    r = client.get("/api/v1/lin/ldf/count/summary")
    assert r.status_code == 200


def test_lin_ldf_count_summary_shape(client):
    r = client.get("/api/v1/lin/ldf/count/summary")
    data = r.get_json()
    assert "ldf_count" in data
    assert isinstance(data["ldf_count"], int)


# ── Round 577: SIL-KIT bridges count condensed summary ───────────────────────

def test_silkit_bridges_count_summary_returns_200(client):
    r = client.get("/api/v1/silkit/bridges/count/summary")
    assert r.status_code == 200


def test_silkit_bridges_count_summary_shape(client):
    r = client.get("/api/v1/silkit/bridges/count/summary")
    data = r.get_json()
    assert "bridge_count" in data
    assert isinstance(data["bridge_count"], int)


# ── Round 578: Signal group members count condensed summary ──────────────────

def test_signal_group_members_count_unknown(client):
    r = client.get("/api/v1/can/signals/groups/no_such_578/members/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_group_members_count_shape(client, group_id):
    r = client.get(f"/api/v1/can/signals/groups/{group_id}/members/count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "group_id" in data
    assert "member_count" in data
    assert isinstance(data["member_count"], int)
    assert data["member_count"] == 2


# ── Round 579: Node channel condensed summary ────────────────────────────────

def test_node_channel_summary_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_579/channel/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_node_channel_summary_shape(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/channel/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "channel" in data


# ── Round 580: Channel frame-rate condensed summary ──────────────────────────

def test_channel_frame_rate_condensed_summary_returns_200(client):
    r = client.get("/api/v1/can/channels/vcan0/frame-rate/condensed-summary")
    assert r.status_code == 200


def test_channel_frame_rate_condensed_summary_shape(client):
    r = client.get("/api/v1/can/channels/vcan0/frame-rate/condensed-summary")
    data = r.get_json()
    assert "name" in data
    assert "fps_now" in data
    assert "has_data" in data
    assert isinstance(data["fps_now"], (int, float))
    assert isinstance(data["has_data"], bool)
