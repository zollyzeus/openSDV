"""Rounds 461-470: ISO-TP session summary, DBC messages summary, testunits summary,
CAN node roles summary, recording export summary, ARXML frames summary, SIL-KIT bridge
summary, preset metadata, running jobs summary, signal correlate summary."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def isotp_sid(client):
    r = client.post("/api/v1/can/isotp/sessions",
                    json={"channel": "can0", "tx_id": "0x7E0", "rx_id": "0x7E8"})
    if r.status_code not in (200, 201):
        pytest.skip(f"ISO-TP session creation failed: {r.get_data(as_text=True)}")
    data = r.get_json()
    return data.get("id") or data.get("session_id")


@pytest.fixture
def dbc_id(client):
    r = client.post("/api/v1/dbc", json={"name": "test461.dbc"})
    if r.status_code not in (200, 201):
        pytest.skip(f"DBC creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


@pytest.fixture
def preset_name(client):
    r = client.post("/api/v1/can/nodes",
                    json={"name": "ECU_461", "role": "ECU", "channel": "can0"})
    if r.status_code not in (200, 201):
        pytest.skip(f"Node creation failed: {r.get_data(as_text=True)}")
    r2 = client.post("/api/v1/can/presets", json={"name": "preset_461"})
    if r2.status_code not in (200, 201):
        pytest.skip(f"Preset creation failed: {r2.get_data(as_text=True)}")
    return "preset_461"


# ── Round 461: ISO-TP session condensed summary ───────────────────────────────

def test_isotp_session_summary_unknown(client):
    r = client.get("/api/v1/can/isotp/sessions/no_such_461/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_isotp_session_summary_shape(client, isotp_sid):
    r = client.get(f"/api/v1/can/isotp/sessions/{isotp_sid}/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "id" in data
    assert "channel" in data


def test_isotp_session_summary_ids(client, isotp_sid):
    r = client.get(f"/api/v1/can/isotp/sessions/{isotp_sid}/summary")
    data = r.get_json()
    assert data["id"] == isotp_sid
    assert "tx_id" in data
    assert "rx_id" in data


# ── Round 462: DBC messages condensed summary ─────────────────────────────────

def test_dbc_messages_summary_unknown(client):
    r = client.get("/api/v1/dbc/no_such_462/messages/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_dbc_messages_summary_shape(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}/messages/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "message_count" in data
    assert "total_signals" in data


def test_dbc_messages_summary_types(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}/messages/summary")
    data = r.get_json()
    assert isinstance(data["message_count"], int)
    assert isinstance(data["total_signals"], int)


# ── Round 463: Test units aggregate summary ───────────────────────────────────

def test_testunits_summary_returns_200(client):
    r = client.get("/api/v1/testunits/summary")
    assert r.status_code == 200


def test_testunits_summary_shape(client):
    r = client.get("/api/v1/testunits/summary")
    data = r.get_json()
    assert "run_count" in data
    assert "by_verdict" in data


def test_testunits_summary_types(client):
    r = client.get("/api/v1/testunits/summary")
    data = r.get_json()
    assert isinstance(data["run_count"], int)
    assert isinstance(data["by_verdict"], dict)


# ── Round 464: CAN node roles summary ────────────────────────────────────────

def test_can_nodes_roles_summary_returns_200(client):
    r = client.get("/api/v1/can/nodes/roles/summary")
    assert r.status_code == 200


def test_can_nodes_roles_summary_shape(client):
    r = client.get("/api/v1/can/nodes/roles/summary")
    data = r.get_json()
    assert "node_count" in data
    assert "by_role" in data


def test_can_nodes_roles_summary_types(client):
    r = client.get("/api/v1/can/nodes/roles/summary")
    data = r.get_json()
    assert isinstance(data["node_count"], int)
    assert isinstance(data["by_role"], dict)


# ── Round 465: Recording export summary ──────────────────────────────────────

def test_recording_export_summary_returns_200(client):
    r = client.get("/api/v1/can/recording/export/summary")
    assert r.status_code == 200


def test_recording_export_summary_shape(client):
    r = client.get("/api/v1/can/recording/export/summary")
    data = r.get_json()
    assert "state" in data
    assert "row_count" in data
    assert "exportable" in data


def test_recording_export_summary_types(client):
    r = client.get("/api/v1/can/recording/export/summary")
    data = r.get_json()
    assert isinstance(data["row_count"], int)
    assert isinstance(data["exportable"], bool)


# ── Round 466: ARXML frames condensed summary ─────────────────────────────────

def test_arxml_frames_summary_unknown(client):
    r = client.get("/api/v1/arxml/no_such_466/frames/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_arxml_frames_summary_shape(client):
    r = client.get("/api/v1/arxml")
    if r.status_code != 200:
        pytest.skip("ARXML listing unavailable")
    arxmls = r.get_json().get("descriptions", r.get_json().get("arxmls", []))
    if not arxmls:
        pytest.skip("no ARXML files loaded")
    aid = arxmls[0]["id"]
    r2 = client.get(f"/api/v1/arxml/{aid}/frames/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "id" in data
    assert "frame_count" in data


# ── Round 467: SIL-KIT bridge condensed summary ───────────────────────────────

def test_silkit_bridge_summary_unknown(client):
    r = client.get("/api/v1/silkit/bridges/no_such_467/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_silkit_bridge_summary_shape(client):
    r = client.get("/api/v1/silkit/bridges/summary")
    if r.status_code != 200:
        pytest.skip("SIL-KIT bridges listing unavailable")
    bridges = r.get_json().get("bridges", [])
    if not bridges:
        pytest.skip("no SIL-KIT bridges registered")
    bid = bridges[0]["id"]
    r2 = client.get(f"/api/v1/silkit/bridges/{bid}/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "id" in data
    assert "network" in data
    assert "state" in data


# ── Round 468: Preset metadata ────────────────────────────────────────────────

def test_preset_metadata_unknown(client):
    r = client.get("/api/v1/can/presets/no_such_468/metadata")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_preset_metadata_shape(client, preset_name):
    r = client.get(f"/api/v1/can/presets/{preset_name}/metadata")
    assert r.status_code == 200
    data = r.get_json()
    assert "name" in data
    assert "node_count" in data


def test_preset_metadata_types(client, preset_name):
    r = client.get(f"/api/v1/can/presets/{preset_name}/metadata")
    data = r.get_json()
    assert isinstance(data["node_count"], int)
    assert data["name"] == preset_name


# ── Round 469: Running jobs condensed summary ─────────────────────────────────

def test_jobs_running_summary_returns_200(client):
    r = client.get("/api/v1/jobs/running/summary")
    assert r.status_code == 200


def test_jobs_running_summary_shape(client):
    r = client.get("/api/v1/jobs/running/summary")
    data = r.get_json()
    assert "running_count" in data
    assert "by_kind" in data


def test_jobs_running_summary_types(client):
    r = client.get("/api/v1/jobs/running/summary")
    data = r.get_json()
    assert isinstance(data["running_count"], int)
    assert isinstance(data["by_kind"], dict)


# ── Round 470: Signal correlation eligibility summary ────────────────────────

def test_signals_correlate_summary_returns_200(client):
    r = client.get("/api/v1/can/signals/correlate/summary")
    assert r.status_code == 200


def test_signals_correlate_summary_shape(client):
    r = client.get("/api/v1/can/signals/correlate/summary")
    data = r.get_json()
    assert "eligible_count" in data
    assert "available" in data


def test_signals_correlate_summary_types(client):
    r = client.get("/api/v1/can/signals/correlate/summary")
    data = r.get_json()
    assert isinstance(data["eligible_count"], int)
    assert data["available"] is True
