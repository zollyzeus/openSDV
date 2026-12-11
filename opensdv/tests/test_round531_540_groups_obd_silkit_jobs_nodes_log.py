"""Rounds 531-540: signal group snapshot summary, OBD PIDs summary, SIL-KIT stats summary,
job kinds summary, node TX/RX summaries, preset diff summary, LIN slaves summary,
jobs history summary, log stats summary."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def group_id(client):
    r = client.post("/api/v1/can/signals/groups",
                    json={"name": "grp531", "signals": ["RPM", "SPEED"]})
    if r.status_code not in (200, 201):
        pytest.skip(f"Group creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


@pytest.fixture
def node_id(client):
    r = client.post("/api/v1/can/nodes",
                    json={"name": "ECU_531", "role": "ECU", "channel": "can0"})
    if r.status_code not in (200, 201):
        pytest.skip(f"Node creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


@pytest.fixture
def preset_name(client):
    r = client.post("/api/v1/can/presets", json={"name": "p531"})
    if r.status_code not in (200, 201):
        pytest.skip(f"Preset creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("name", "p531")


# ── Round 531: Signal group snapshot condensed summary ───────────────────────

def test_signal_group_snapshot_summary_unknown(client):
    r = client.get("/api/v1/can/signals/groups/no_such_531/snapshot/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_group_snapshot_summary_shape(client, group_id):
    r = client.get(f"/api/v1/can/signals/groups/{group_id}/snapshot/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "group_id" in data
    assert "member_count" in data
    assert "live_count" in data
    assert isinstance(data["member_count"], int)
    assert isinstance(data["live_count"], int)


# ── Round 532: OBD PIDs condensed summary ────────────────────────────────────

def test_obd_pids_summary_returns_200(client):
    r = client.get("/api/v1/obd/pids/summary")
    assert r.status_code == 200


def test_obd_pids_summary_shape(client):
    r = client.get("/api/v1/obd/pids/summary")
    data = r.get_json()
    assert "pid_count" in data
    assert isinstance(data["pid_count"], int)
    assert data["pid_count"] > 0


# ── Round 533: SIL-KIT stats condensed summary ───────────────────────────────

def test_silkit_stats_summary_returns_200(client):
    r = client.get("/api/v1/silkit/stats/summary")
    assert r.status_code == 200


def test_silkit_stats_summary_shape(client):
    r = client.get("/api/v1/silkit/stats/summary")
    data = r.get_json()
    assert "bridge_count" in data
    assert "channel_count" in data
    assert isinstance(data["bridge_count"], int)
    assert isinstance(data["channel_count"], int)


# ── Round 534: Job kinds condensed summary ────────────────────────────────────

def test_jobs_kinds_summary_returns_200(client):
    r = client.get("/api/v1/jobs/kinds/summary")
    assert r.status_code == 200


def test_jobs_kinds_summary_shape(client):
    r = client.get("/api/v1/jobs/kinds/summary")
    data = r.get_json()
    assert "kind_count" in data
    assert isinstance(data["kind_count"], int)


# ── Round 535: CAN node TX count condensed summary ───────────────────────────

def test_can_node_tx_count_summary_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_535/tx-count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_can_node_tx_count_summary_shape(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/tx-count/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "sent" in data
    assert "received" in data
    assert isinstance(data["sent"], int)
    assert isinstance(data["received"], int)


# ── Round 536: CAN node RX messages condensed summary ────────────────────────

def test_can_node_rx_messages_summary_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_536/rx-messages/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_can_node_rx_messages_summary_shape(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/rx-messages/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "rx_message_count" in data
    assert isinstance(data["rx_message_count"], int)


# ── Round 537: Preset diff availability condensed summary ────────────────────

def test_preset_diff_summary_unknown(client):
    r = client.get("/api/v1/can/presets/no_such_537/diff/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_preset_diff_summary_shape(client, preset_name):
    r = client.get(f"/api/v1/can/presets/{preset_name}/diff/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "diff_targets" in data
    assert isinstance(data["diff_targets"], int)


# ── Round 538: LIN slave status condensed summary ─────────────────────────────

def test_lin_slaves_summary_returns_200(client):
    r = client.get("/api/v1/lin/slaves/summary")
    assert r.status_code == 200


def test_lin_slaves_summary_shape(client):
    r = client.get("/api/v1/lin/slaves/summary")
    data = r.get_json()
    assert "active" in data
    assert "frame_count" in data
    assert isinstance(data["active"], bool)
    assert isinstance(data["frame_count"], int)


# ── Round 539: Jobs history condensed summary ─────────────────────────────────

def test_jobs_history_summary_returns_200(client):
    r = client.get("/api/v1/jobs/history/summary")
    assert r.status_code == 200


def test_jobs_history_summary_shape(client):
    r = client.get("/api/v1/jobs/history/summary")
    data = r.get_json()
    assert "total_finished" in data
    assert "by_status" in data
    assert isinstance(data["total_finished"], int)
    assert isinstance(data["by_status"], dict)


# ── Round 540: Log stats condensed summary ────────────────────────────────────

def test_log_stats_summary_returns_200(client):
    r = client.get("/api/v1/can/log/stats/summary")
    assert r.status_code == 200


def test_log_stats_summary_shape(client):
    r = client.get("/api/v1/can/log/stats/summary")
    data = r.get_json()
    assert "total" in data
    assert "level_count" in data
    assert "source_count" in data
    assert isinstance(data["total"], int)
    assert isinstance(data["level_count"], int)
    assert isinstance(data["source_count"], int)
