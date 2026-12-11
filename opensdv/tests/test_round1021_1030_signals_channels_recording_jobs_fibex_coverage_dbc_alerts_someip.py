"""Rounds 1021-1030: Signal min/max, channel speed, recording rows,
job stage, FIBEX clusters list, coverage score, DBC filter status,
alert rules names, SOME/IP service info."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1021: Signal min value condensed summary ───────────────────────────

def test_can_signal_min_unknown(client):
    r = client.get("/api/v1/can/signals/no_such_1021/min/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1022: Signal max value condensed summary ───────────────────────────

def test_can_signal_max_unknown(client):
    r = client.get("/api/v1/can/signals/no_such_1022/max/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1023: Channel speed condensed summary ──────────────────────────────

def test_can_channel_speed_unknown(client):
    r = client.get("/api/v1/can/channels/no_such_1023/speed/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1024: Recording session rows condensed summary ─────────────────────

def test_can_recording_rows_unknown(client):
    r = client.get("/api/v1/can/recording/no_such_1024/rows/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1025: Job stage condensed summary ──────────────────────────────────

def test_can_job_stage_unknown(client):
    r = client.get("/api/v1/can/jobs/no_such_1025/stage/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1026: FIBEX clusters list condensed summary ────────────────────────

def test_can_fibex_clusters_list_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_1026/clusters/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1027: Coverage score condensed summary ─────────────────────────────

def test_can_coverage_score_returns_200(client):
    r = client.get("/api/v1/can/coverage/score/summary")
    assert r.status_code == 200


def test_can_coverage_score_shape(client):
    r = client.get("/api/v1/can/coverage/score/summary")
    data = r.get_json()
    assert "score_pct" in data
    assert "total" in data
    assert "passed" in data
    assert isinstance(data["score_pct"], (int, float))
    assert isinstance(data["total"], int)


# ── Round 1028: DBC filter status condensed summary ──────────────────────────

def test_can_dbc_filter_status_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_1028/filter/status/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1029: Alert rules names condensed summary ──────────────────────────

def test_can_alerts_rules_names_returns_200(client):
    r = client.get("/api/v1/can/alerts/rules/names/summary")
    assert r.status_code == 200


def test_can_alerts_rules_names_shape(client):
    r = client.get("/api/v1/can/alerts/rules/names/summary")
    data = r.get_json()
    assert "rule_count" in data
    assert "names" in data
    assert isinstance(data["rule_count"], int)
    assert isinstance(data["names"], list)


# ── Round 1030: SOME/IP service info condensed summary ───────────────────────

def test_can_someip_service_info_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1030/info/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
