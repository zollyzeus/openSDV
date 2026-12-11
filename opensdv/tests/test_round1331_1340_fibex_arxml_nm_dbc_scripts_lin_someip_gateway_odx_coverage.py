"""Rounds 1331-1340: FIBEX cluster names list, ARXML multi-sender count, NM offline nodes list,
DBC message names list, script-specific last run status, LDF signals init list,
SOME/IP subscriptions detail, gateway enabled list, ODX service names list, coverage req names."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1331: FIBEX cluster names list condensed summary ───────────────────

def test_can_fibex_clusters_names_list_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1331/clusters/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1332: ARXML frames multi-sender count condensed summary ─────────────

def test_can_arxml_frames_multi_sender_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1332/frames/multi-sender/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1333: NM offline nodes list condensed summary ──────────────────────

def test_can_nm_nodes_offline_list_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_1333/nodes/offline/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1334: DBC message names list condensed summary ─────────────────────

def test_can_dbc_messages_name_list_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1334/messages/name/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1335: Script-specific last run status condensed summary ─────────────

def test_can_scripts_script_runs_last_status_returns_200(client):
    r = client.get("/api/v1/can/scripts/my_script_1335/runs/last/status/summary")
    assert r.status_code == 200


def test_can_scripts_script_runs_last_status_shape(client):
    r = client.get("/api/v1/can/scripts/my_script_1335/runs/last/status/summary")
    data = r.get_json()
    assert "script_id" in data
    assert "status" in data
    assert "run_id" in data


# ── Round 1336: LDF signals initial values list condensed summary ─────────────

def test_can_lin_signals_init_list_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1336/signals/init/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1337: SOME/IP subscriptions detail condensed summary ───────────────

def test_can_someip_subscriptions_detail_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_1337/subscriptions/detail/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1338: Gateway rules enabled list condensed summary ─────────────────

def test_can_gateway_rules_enabled_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/enabled/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_enabled_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/enabled/list/summary")
    data = r.get_json()
    assert "enabled_rule_ids" in data
    assert "count" in data
    assert isinstance(data["enabled_rule_ids"], list)


# ── Round 1339: ODX service names list condensed summary ─────────────────────

def test_can_odx_services_names_list_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1339/services/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1340: Coverage latest requirement names list condensed summary ───────

def test_can_coverage_latest_requirements_names_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/names/list/summary")
    assert r.status_code == 200


def test_can_coverage_latest_requirements_names_shape(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/names/list/summary")
    data = r.get_json()
    assert "names" in data
    assert "count" in data
    assert isinstance(data["names"], list)
