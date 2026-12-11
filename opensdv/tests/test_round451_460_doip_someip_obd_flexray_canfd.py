"""Rounds 451-460: DoIP targets, SOME-IP methods, OBD sessions, FlexRay cluster,
CAN-FD frames, plugin extension, job timeline, suppressed alerts, log errors, signal history."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def someip_sid(client):
    r = client.post("/api/v1/someip/services",
                    json={"service_id": "0x1234", "instance_id": "0x0001",
                          "host": "127.0.0.1", "port": 30490})
    if r.status_code != 201:
        pytest.skip(f"SOME/IP service creation failed: {r.get_data(as_text=True)}")
    return r.get_json()["id"]


# ── Round 451: DoIP targets summary ──────────────────────────────────────────

def test_doip_targets_summary_returns_200(client):
    r = client.get("/api/v1/doip/targets/summary")
    assert r.status_code == 200


def test_doip_targets_summary_shape(client):
    r = client.get("/api/v1/doip/targets/summary")
    data = r.get_json()
    assert "connection_count" in data
    assert "by_protocol" in data


def test_doip_targets_summary_types(client):
    r = client.get("/api/v1/doip/targets/summary")
    data = r.get_json()
    assert isinstance(data["connection_count"], int)
    assert isinstance(data["by_protocol"], dict)


# ── Round 452: SOME/IP service methods summary ────────────────────────────────

def test_someip_methods_summary_unknown(client):
    r = client.get("/api/v1/someip/services/no_such_452/methods/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_someip_methods_summary_shape(client, someip_sid):
    r = client.get(f"/api/v1/someip/services/{someip_sid}/methods/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "id" in data
    assert "method_count" in data


def test_someip_methods_summary_types(client, someip_sid):
    r = client.get(f"/api/v1/someip/services/{someip_sid}/methods/summary")
    data = r.get_json()
    assert isinstance(data["method_count"], int)


# ── Round 453: OBD sessions summary ──────────────────────────────────────────

def test_obd_sessions_summary_returns_200(client):
    r = client.get("/api/v1/obd/sessions/summary")
    assert r.status_code == 200


def test_obd_sessions_summary_shape(client):
    r = client.get("/api/v1/obd/sessions/summary")
    data = r.get_json()
    assert "session_count" in data
    assert isinstance(data["session_count"], int)


# ── Round 454: FlexRay cluster condensed summary ──────────────────────────────

def test_flexray_clusters_summary_returns_200(client):
    r = client.get("/api/v1/flexray/clusters/summary")
    assert r.status_code == 200


def test_flexray_clusters_summary_shape(client):
    r = client.get("/api/v1/flexray/clusters/summary")
    data = r.get_json()
    assert "running" in data
    assert "slot_count" in data
    assert "cycles" in data


def test_flexray_clusters_summary_not_running(client):
    r = client.get("/api/v1/flexray/clusters/summary")
    data = r.get_json()
    if not data["running"]:
        assert data["slot_count"] == 0
        assert data["cycles"] == 0


# ── Round 455: CAN-FD frames summary ─────────────────────────────────────────

def test_canfd_frames_summary_returns_200(client):
    r = client.get("/api/v1/can/canfd/frames/summary")
    assert r.status_code == 200


def test_canfd_frames_summary_shape(client):
    r = client.get("/api/v1/can/canfd/frames/summary")
    data = r.get_json()
    assert "sampled_frames" in data
    assert "fd_frame_count" in data


def test_canfd_frames_summary_types(client):
    r = client.get("/api/v1/can/canfd/frames/summary")
    data = r.get_json()
    assert isinstance(data["fd_frame_count"], int)
    assert data["fd_frame_count"] <= data["sampled_frames"]


# ── Round 456: Plugin extension point summary ─────────────────────────────────

def test_plugin_extension_point_summary_unknown(client):
    r = client.get("/api/v1/plugins/no_such_extension_456/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_plugin_extension_point_summary_shape(client):
    r = client.get("/api/v1/plugins/summary")
    if r.status_code != 200:
        pytest.skip("plugins summary unavailable")
    points = r.get_json().get("by_point", {})
    if not points:
        pytest.skip("no extension points registered")
    ep = list(points.keys())[0]
    r2 = client.get(f"/api/v1/plugins/{ep}/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "extension_point" in data
    assert "plugin_count" in data


# ── Round 457: Job timeline summary ──────────────────────────────────────────

def test_job_timeline_summary_unknown(client):
    r = client.get("/api/v1/jobs/no_such_457/timeline/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 458: Suppressed alerts summary ─────────────────────────────────────

def test_alerts_suppressed_summary_returns_200(client):
    r = client.get("/api/v1/can/alerts/suppressed/summary")
    assert r.status_code == 200


def test_alerts_suppressed_summary_shape(client):
    r = client.get("/api/v1/can/alerts/suppressed/summary")
    data = r.get_json()
    assert "suppressed_count" in data
    assert isinstance(data["suppressed_count"], int)


# ── Round 459: Log errors summary ────────────────────────────────────────────

def test_log_errors_summary_returns_200(client):
    r = client.get("/api/v1/can/log/errors/summary")
    assert r.status_code == 200


def test_log_errors_summary_shape(client):
    r = client.get("/api/v1/can/log/errors/summary")
    data = r.get_json()
    assert "total_entries" in data
    assert "error_count" in data
    assert "warning_count" in data


def test_log_errors_summary_types(client):
    r = client.get("/api/v1/can/log/errors/summary")
    data = r.get_json()
    assert isinstance(data["error_count"], int)
    assert isinstance(data["warning_count"], int)


# ── Round 460: Signals history summary ───────────────────────────────────────

def test_signals_history_summary_returns_200(client):
    r = client.get("/api/v1/can/signals/history/summary")
    assert r.status_code == 200


def test_signals_history_summary_shape(client):
    r = client.get("/api/v1/can/signals/history/summary")
    data = r.get_json()
    assert "signal_count" in data
    assert "total_samples" in data


def test_signals_history_summary_types(client):
    r = client.get("/api/v1/can/signals/history/summary")
    data = r.get_json()
    assert isinstance(data["signal_count"], int)
    assert isinstance(data["total_samples"], int)
