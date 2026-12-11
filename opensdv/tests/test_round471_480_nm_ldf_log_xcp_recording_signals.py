"""Rounds 471-480: NM instance config, LDF frames summary, log filter summary,
XCP session summary, recording session signals summary, signal history summary,
ARXML ECUs summary, channel nodes summary, signals snapshot summary,
signal group history summary."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def nm_session_id(client):
    r = client.post("/api/v1/can/nm/instances",
                    json={"channel": "can0", "nodes": ["ECU_A", "ECU_B"]})
    if r.status_code not in (200, 201):
        pytest.skip(f"NM instance creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("session_id")


@pytest.fixture
def xcp_session_id(client):
    r = client.post("/api/v1/xcp/sessions",
                    json={"host": "127.0.0.1", "port": 5555})
    if r.status_code not in (200, 201):
        pytest.skip(f"XCP session creation failed: {r.get_data(as_text=True)}")
    data = r.get_json()
    return data.get("session_id") or data.get("id")


@pytest.fixture
def group_id(client):
    r = client.post("/api/v1/can/signals/groups",
                    json={"name": "grp_471", "signals": ["sig_A", "sig_B"]})
    if r.status_code not in (200, 201):
        pytest.skip(f"Signal group creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


# ── Round 471: NM instance config ────────────────────────────────────────────

def test_nm_instance_config_unknown(client):
    r = client.get("/api/v1/can/nm/instances/no_such_471/config")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_nm_instance_config_shape(client, nm_session_id):
    r = client.get(f"/api/v1/can/nm/instances/{nm_session_id}/config")
    assert r.status_code == 200
    data = r.get_json()
    assert "session_id" in data
    assert "channel" in data
    assert "cycle_ms" in data
    assert "sleep_timeout_ms" in data


def test_nm_instance_config_types(client, nm_session_id):
    r = client.get(f"/api/v1/can/nm/instances/{nm_session_id}/config")
    data = r.get_json()
    assert isinstance(data["cycle_ms"], int)
    assert isinstance(data["sleep_timeout_ms"], int)


# ── Round 472: LDF frames condensed summary ───────────────────────────────────

def test_lin_ldf_frames_summary_unknown(client):
    r = client.get("/api/v1/lin/ldf/no_such_472/frames/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_lin_ldf_frames_summary_shape(client):
    r = client.get("/api/v1/lin/ldf")
    if r.status_code != 200:
        pytest.skip("LDF listing unavailable")
    ldfs = r.get_json().get("ldfs", r.get_json().get("ldf_files", []))
    if not ldfs:
        pytest.skip("no LDF files loaded")
    lid = ldfs[0]["id"]
    r2 = client.get(f"/api/v1/lin/ldf/{lid}/frames/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "id" in data
    assert "frame_count" in data
    assert isinstance(data["frame_count"], int)


# ── Round 473: Log filter summary ─────────────────────────────────────────────

def test_log_filter_summary_returns_200(client):
    r = client.get("/api/v1/can/log/filter/summary")
    assert r.status_code == 200


def test_log_filter_summary_shape(client):
    r = client.get("/api/v1/can/log/filter/summary")
    data = r.get_json()
    assert "active" in data
    assert "level" in data
    assert "source" in data


def test_log_filter_summary_inactive(client):
    r = client.get("/api/v1/can/log/filter/summary")
    data = r.get_json()
    if data["level"] is None and data["source"] is None:
        assert data["active"] is False


# ── Round 474: XCP session condensed summary ──────────────────────────────────

def test_xcp_session_summary_unknown(client):
    r = client.get("/api/v1/xcp/sessions/no_such_474/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_xcp_session_summary_shape(client, xcp_session_id):
    r = client.get(f"/api/v1/xcp/sessions/{xcp_session_id}/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "session_id" in data
    assert "host" in data
    assert "connected" in data


def test_xcp_session_summary_types(client, xcp_session_id):
    r = client.get(f"/api/v1/xcp/sessions/{xcp_session_id}/summary")
    data = r.get_json()
    assert isinstance(data["connected"], bool)


# ── Round 475: Recording session signals summary ──────────────────────────────

def test_recording_session_signals_summary_unknown(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_475/signals/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_recording_session_signals_summary_shape(client):
    r = client.post("/api/v1/can/recording/sessions", json={})
    if r.status_code not in (200, 201):
        pytest.skip("recording session creation unavailable")
    sid = r.get_json().get("session_id") or r.get_json().get("id")
    r2 = client.get(f"/api/v1/can/recording/sessions/{sid}/signals/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "session_id" in data
    assert "signal_count" in data
    assert isinstance(data["signal_count"], int)


# ── Round 476: Single signal history condensed summary ────────────────────────

def test_signal_history_summary_unknown(client):
    r = client.get("/api/v1/can/signals/no_such_signal_476/history/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_history_summary_shape(client):
    r = client.get("/api/v1/can/signals/window/summary")
    if r.status_code != 200:
        pytest.skip("signals window summary unavailable")
    names = r.get_json().get("signal_names", [])
    if not names:
        pytest.skip("no signals with history")
    r2 = client.get(f"/api/v1/can/signals/{names[0]}/history/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "name" in data
    assert "sample_count" in data
    assert isinstance(data["sample_count"], int)


# ── Round 477: ARXML ECUs condensed summary ───────────────────────────────────

def test_arxml_ecus_summary_unknown(client):
    r = client.get("/api/v1/arxml/no_such_477/ecus/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_arxml_ecus_summary_shape(client):
    r = client.get("/api/v1/arxml")
    if r.status_code != 200:
        pytest.skip("ARXML listing unavailable")
    arxmls = r.get_json().get("descriptions", r.get_json().get("arxmls", []))
    if not arxmls:
        pytest.skip("no ARXML files loaded")
    aid = arxmls[0]["id"]
    r2 = client.get(f"/api/v1/arxml/{aid}/ecus/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "id" in data
    assert "ecu_count" in data
    assert isinstance(data["ecu_count"], int)


# ── Round 478: Channel nodes condensed summary ────────────────────────────────

def test_channel_nodes_summary_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_channel_478/nodes/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_channel_nodes_summary_shape(client):
    r = client.get("/api/v1/channels")
    if r.status_code != 200:
        pytest.skip("channels listing unavailable")
    chans = r.get_json().get("channels", [])
    if not chans:
        pytest.skip("no channels defined")
    name = chans[0]["name"]
    r2 = client.get(f"/api/v1/can/channels/{name}/nodes/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "channel" in data
    assert "node_count" in data
    assert isinstance(data["node_count"], int)


# ── Round 479: Signals snapshot condensed summary ────────────────────────────

def test_signals_snapshot_summary_returns_200(client):
    r = client.get("/api/v1/can/signals/snapshot/summary")
    assert r.status_code == 200


def test_signals_snapshot_summary_shape(client):
    r = client.get("/api/v1/can/signals/snapshot/summary")
    data = r.get_json()
    assert "signal_count" in data
    assert isinstance(data["signal_count"], int)


# ── Round 480: Signal group history condensed summary ────────────────────────

def test_signal_group_history_summary_unknown(client):
    r = client.get("/api/v1/can/signals/groups/no_such_480/history/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_group_history_summary_shape(client, group_id):
    r = client.get(f"/api/v1/can/signals/groups/{group_id}/history/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "group_id" in data
    assert "member_count" in data
    assert "total_samples" in data


def test_signal_group_history_summary_types(client, group_id):
    r = client.get(f"/api/v1/can/signals/groups/{group_id}/history/summary")
    data = r.get_json()
    assert isinstance(data["member_count"], int)
    assert isinstance(data["total_samples"], int)
    assert data["member_count"] == 2
