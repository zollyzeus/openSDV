"""Rounds 431-440: signal group members, derived rule summary, replay metrics,
config summary, binaries, LDF signals, failed jobs, vECU, ARXML nodes, group stats."""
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
                    json={"name": "grp_431", "signals": ["Speed", "RPM"]})
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


@pytest.fixture
def derived_rule_id(client):
    r = client.post("/api/v1/can/signals/derived",
                    json={"name": "Ratio431", "expr": "Speed + RPM"})
    assert r.status_code == 201, r.get_data(as_text=True)
    data = r.get_json()
    return data.get("id") or data.get("rule", {}).get("id")


# ── Round 431: Signal group members summary ───────────────────────────────────

def test_signal_group_members_summary_unknown(client):
    r = client.get("/api/v1/can/signals/groups/no_such_431/members/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_group_members_summary_shape(client, group_id):
    r = client.get(f"/api/v1/can/signals/groups/{group_id}/members/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "group_id" in data
    assert "name" in data
    assert "member_count" in data


def test_signal_group_members_summary_count(client, group_id):
    r = client.get(f"/api/v1/can/signals/groups/{group_id}/members/summary")
    data = r.get_json()
    assert data["member_count"] == 2


# ── Round 432: Derived signal rule summary ────────────────────────────────────

def test_derived_rule_summary_unknown(client):
    r = client.get("/api/v1/can/signals/derived/no_such_432/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_derived_rule_summary_shape(client, derived_rule_id):
    r = client.get(f"/api/v1/can/signals/derived/{derived_rule_id}/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "id" in data
    assert "name" in data
    assert "expr" in data
    assert "enabled" in data


# ── Round 433: CAN replay session metrics ────────────────────────────────────

def test_can_replay_metrics_unknown(client):
    r = client.get("/api/v1/can/replay/no_such_433/metrics")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 434: Config state summary ──────────────────────────────────────────

def test_can_config_summary_returns_200(client):
    r = client.get("/api/v1/can/config/summary")
    assert r.status_code == 200


def test_can_config_summary_shape(client):
    r = client.get("/api/v1/can/config/summary")
    data = r.get_json()
    assert "alert_rules" in data
    assert "signal_groups" in data
    assert "derived_signals" in data
    assert "routing_rules" in data


def test_can_config_summary_types(client):
    r = client.get("/api/v1/can/config/summary")
    data = r.get_json()
    assert isinstance(data["alert_rules"], int)
    assert isinstance(data["signal_groups"], int)


# ── Round 435: Binaries aggregate summary ────────────────────────────────────

def test_binaries_summary_returns_200(client):
    r = client.get("/api/v1/binaries/summary")
    assert r.status_code == 200


def test_binaries_summary_shape(client):
    r = client.get("/api/v1/binaries/summary")
    data = r.get_json()
    assert "binary_count" in data
    assert "by_type" in data


def test_binaries_summary_types(client):
    r = client.get("/api/v1/binaries/summary")
    data = r.get_json()
    assert isinstance(data["binary_count"], int)
    assert isinstance(data["by_type"], dict)


# ── Round 436: LIN LDF signals summary ───────────────────────────────────────

def test_ldf_signals_summary_unknown(client):
    r = client.get("/api/v1/lin/ldf/no_such_436/signals/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_ldf_signals_summary_shape(client):
    r = client.get("/api/v1/lin/ldf")
    if r.status_code != 200:
        pytest.skip("LDF listing unavailable")
    ldfs = r.get_json().get("ldfs", r.get_json().get("ldf_files", []))
    if not ldfs:
        pytest.skip("no LDF files loaded")
    lid = ldfs[0]["id"]
    r2 = client.get(f"/api/v1/lin/ldf/{lid}/signals/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "id" in data
    assert "signal_count" in data


# ── Round 437: Failed jobs summary ───────────────────────────────────────────

def test_jobs_failed_summary_returns_200(client):
    r = client.get("/api/v1/jobs/failed/summary")
    assert r.status_code == 200


def test_jobs_failed_summary_shape(client):
    r = client.get("/api/v1/jobs/failed/summary")
    data = r.get_json()
    assert "failed_count" in data
    assert "by_kind" in data


def test_jobs_failed_summary_types(client):
    r = client.get("/api/v1/jobs/failed/summary")
    data = r.get_json()
    assert isinstance(data["failed_count"], int)
    assert isinstance(data["by_kind"], dict)


# ── Round 438: vECU condensed summary ────────────────────────────────────────

def test_vecu_ecu_summary_unknown(client):
    r = client.get("/api/v1/vecu/no_such_438/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_vecu_ecu_summary_shape(client):
    r = client.get("/api/v1/vecu")
    if r.status_code != 200:
        pytest.skip("vECU listing unavailable")
    ecus = r.get_json().get("ecus", [])
    if not ecus:
        pytest.skip("no vECUs created")
    eid = ecus[0]["id"]
    r2 = client.get(f"/api/v1/vecu/{eid}/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "ecu_id" in data
    assert "name" in data
    assert "state" in data


# ── Round 439: ARXML nodes summary ───────────────────────────────────────────

def test_arxml_nodes_summary_unknown(client):
    r = client.get("/api/v1/arxml/no_such_439/nodes/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_arxml_nodes_summary_shape(client):
    r = client.get("/api/v1/arxml")
    if r.status_code != 200:
        pytest.skip("ARXML listing unavailable")
    arxmls = r.get_json().get("arxmls", [])
    if not arxmls:
        pytest.skip("no ARXML files loaded")
    aid = arxmls[0]["id"]
    r2 = client.get(f"/api/v1/arxml/{aid}/nodes/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "id" in data
    assert "node_count" in data


# ── Round 440: Signal group stats summary ────────────────────────────────────

def test_signal_group_stats_summary_unknown(client):
    r = client.get("/api/v1/can/signals/groups/no_such_440/stats/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_signal_group_stats_summary_shape(client, group_id):
    r = client.get(f"/api/v1/can/signals/groups/{group_id}/stats/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "group_id" in data
    assert "member_count" in data
    assert "with_data" in data
    assert "without_data" in data


def test_signal_group_stats_summary_counts(client, group_id):
    r = client.get(f"/api/v1/can/signals/groups/{group_id}/stats/summary")
    data = r.get_json()
    assert data["with_data"] + data["without_data"] == data["member_count"]
