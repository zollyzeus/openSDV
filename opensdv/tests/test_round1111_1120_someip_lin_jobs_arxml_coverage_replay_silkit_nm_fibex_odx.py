"""Rounds 1111-1120: SOME/IP instance, LIN master name, job started, ARXML frames
with senders, coverage run_id, replay active count, SIL Kit registry,
NM config, FIBEX flexray count, ODX service detail."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1111: SOME/IP instance_id condensed summary ────────────────────────

def test_can_someip_instance_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1111/instance/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1112: LIN master node name condensed summary ───────────────────────

def test_can_lin_master_name_unknown(client):
    r = client.get("/api/v1/can/lin/no_such_1112/master/name/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1113: Job started_at condensed summary ─────────────────────────────

def test_can_jobs_started_unknown(client):
    r = client.get("/api/v1/can/jobs/no_such_1113/started/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1114: ARXML frames with senders count condensed summary ─────────────

def test_can_arxml_frames_with_senders_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such_1114/frames/with-senders/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1115: Coverage latest run_id condensed summary ─────────────────────

def test_can_coverage_latest_run_id_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/run_id/summary")
    assert r.status_code == 200


def test_can_coverage_latest_run_id_shape(client):
    r = client.get("/api/v1/can/coverage/latest/run_id/summary")
    data = r.get_json()
    assert "run_id" in data
    assert "project" in data


# ── Round 1116: Replay active count condensed summary ────────────────────────

def test_can_replay_active_count_returns_200(client):
    r = client.get("/api/v1/can/replay/active/count/summary")
    assert r.status_code == 200


def test_can_replay_active_count_shape(client):
    r = client.get("/api/v1/can/replay/active/count/summary")
    data = r.get_json()
    assert "active_count" in data
    assert "total" in data
    assert isinstance(data["active_count"], int)


# ── Round 1117: SIL Kit bridge registry URI condensed summary ────────────────

def test_can_silkit_registry_unknown(client):
    r = client.get("/api/v1/can/silkit/no_such_1117/registry/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1118: NM session config condensed summary ──────────────────────────

def test_can_nm_config_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1118/config/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1119: FIBEX flexray frames count condensed summary ─────────────────

def test_can_fibex_flexray_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_1119/flexray/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1120: ODX service detail condensed summary ─────────────────────────

def test_can_odx_service_detail_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1120/service/TestSvc/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
