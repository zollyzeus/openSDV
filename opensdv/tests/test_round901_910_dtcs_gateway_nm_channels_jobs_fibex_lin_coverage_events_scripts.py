"""Rounds 901-910: Active DTCs list, gateway rules list, NM nodes count,
active channels list, running jobs list, FIBEX frames list, LIN frames count,
coverage report count, events backlog count, eventscript runs list."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 901: Active DTCs list condensed summary ────────────────────────────

def test_can_dtcs_list_returns_200(client):
    r = client.get("/api/v1/can/dtcs/list/summary")
    assert r.status_code == 200


def test_can_dtcs_list_shape(client):
    r = client.get("/api/v1/can/dtcs/list/summary")
    data = r.get_json()
    assert "dtc_count" in data
    assert "codes" in data
    assert isinstance(data["dtc_count"], int)
    assert isinstance(data["codes"], list)


# ── Round 902: Gateway rules list condensed summary ──────────────────────────

def test_gateway_rules_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/list/summary")
    assert r.status_code == 200


def test_gateway_rules_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/list/summary")
    data = r.get_json()
    assert "rule_count" in data
    assert "rule_ids" in data
    assert isinstance(data["rule_count"], int)
    assert isinstance(data["rule_ids"], list)


# ── Round 903: NM nodes count condensed summary ──────────────────────────────

def test_nm_nodes_count_returns_200(client):
    r = client.get("/api/v1/can/nm/nodes/count/summary")
    assert r.status_code == 200


def test_nm_nodes_count_shape(client):
    r = client.get("/api/v1/can/nm/nodes/count/summary")
    data = r.get_json()
    assert "node_count" in data
    assert isinstance(data["node_count"], int)
    assert data["node_count"] >= 0


# ── Round 904: Active channels list condensed summary ────────────────────────

def test_channels_active_list_returns_200(client):
    r = client.get("/api/v1/can/channels/active/list/summary")
    assert r.status_code == 200


def test_channels_active_list_shape(client):
    r = client.get("/api/v1/can/channels/active/list/summary")
    data = r.get_json()
    assert "active_count" in data
    assert "channels" in data
    assert isinstance(data["active_count"], int)
    assert isinstance(data["channels"], list)


# ── Round 905: Running jobs list condensed summary ───────────────────────────

def test_jobs_running_list_returns_200(client):
    r = client.get("/api/v1/can/jobs/running/list/summary")
    assert r.status_code == 200


def test_jobs_running_list_shape(client):
    r = client.get("/api/v1/can/jobs/running/list/summary")
    data = r.get_json()
    assert "running_count" in data
    assert "job_ids" in data
    assert isinstance(data["running_count"], int)
    assert isinstance(data["job_ids"], list)


# ── Round 906: FIBEX frames list condensed summary ───────────────────────────

def test_fibex_frames_list_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_906/frames/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 907: LIN frames aggregate count condensed summary ──────────────────

def test_lin_frames_list_returns_200(client):
    r = client.get("/api/v1/can/lin/frames/list/summary")
    assert r.status_code == 200


def test_lin_frames_list_shape(client):
    r = client.get("/api/v1/can/lin/frames/list/summary")
    data = r.get_json()
    assert "ldf_count" in data
    assert "total_frames" in data
    assert isinstance(data["ldf_count"], int)
    assert isinstance(data["total_frames"], int)


# ── Round 908: Coverage report count condensed summary ───────────────────────

def test_coverage_report_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/report/count/summary")
    assert r.status_code == 200


def test_coverage_report_count_shape(client):
    r = client.get("/api/v1/can/coverage/report/count/summary")
    data = r.get_json()
    assert "report_count" in data
    assert isinstance(data["report_count"], int)
    assert data["report_count"] >= 0


# ── Round 909: Events backlog count condensed summary ────────────────────────

def test_events_backlog_count_returns_200(client):
    r = client.get("/api/v1/can/events/backlog/count/summary")
    assert r.status_code == 200


def test_events_backlog_count_shape(client):
    r = client.get("/api/v1/can/events/backlog/count/summary")
    data = r.get_json()
    assert "backlog_count" in data
    assert isinstance(data["backlog_count"], int)
    assert data["backlog_count"] >= 0


# ── Round 910: Eventscript runs list condensed summary ───────────────────────

def test_eventscripts_list_returns_200(client):
    r = client.get("/api/v1/eventscripts/list/summary")
    assert r.status_code == 200


def test_eventscripts_list_shape(client):
    r = client.get("/api/v1/eventscripts/list/summary")
    data = r.get_json()
    assert "run_count" in data
    assert "run_ids" in data
    assert isinstance(data["run_count"], int)
    assert isinstance(data["run_ids"], list)
