"""Rounds 1601-1610: FIBEX frame bit-length, ARXML cluster channels count, NM nodes active total count,
DBC signals all names list, scripts last run status, LDF schedule entries count,
SOME/IP event groups names list, gateway rules action list, ODX DTCs all detail names list, coverage history last status."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1601: FIBEX frame bit-length condensed summary ─────────────────────

def test_can_fibex_frame_bit_length_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1601/frame/MyFrame/bit-length/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1602: ARXML cluster channels count condensed summary ────────────────

def test_can_arxml_cluster_channels_count_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1602/cluster/MyCluster/channels/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1603: NM session nodes active total count condensed summary ─────────

def test_can_nm_nodes_active_total_count_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1603/nodes/active/total/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1604: DBC signals all names list condensed summary ──────────────────

def test_can_dbc_signals_all_names_list_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1604/signals/all/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1605: Scripts last run status condensed summary ────────────────────

def test_can_scripts_runs_last_run_status_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/last/run-status/summary")
    assert r.status_code == 200


def test_can_scripts_runs_last_run_status_shape(client):
    r = client.get("/api/v1/can/scripts/runs/last/run-status/summary")
    data = r.get_json()
    assert "status" in data
    assert "run_id" in data


# ── Round 1606: LDF schedule entries count condensed summary ─────────────────

def test_can_lin_schedule_entries_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1606/schedule/entries/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1607: SOME/IP event groups names list condensed summary ─────────────

def test_can_someip_event_groups_names_list_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1607/event-groups/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1608: Gateway rules action list condensed summary ──────────────────

def test_can_gateway_rules_action_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/action/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_action_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/action/list/summary")
    data = r.get_json()
    assert "actions" in data
    assert "total" in data
    assert isinstance(data["actions"], list)


# ── Round 1609: ODX DTCs all detail names list condensed summary ──────────────

def test_can_odx_dtcs_all_detail_names_list_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1609/dtcs/all/detail/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1610: Coverage history last status condensed summary ────────────────

def test_can_coverage_history_last_status_returns_200(client):
    r = client.get("/api/v1/can/coverage/history/last/status/summary")
    assert r.status_code == 200


def test_can_coverage_history_last_status_shape(client):
    r = client.get("/api/v1/can/coverage/history/last/status/summary")
    data = r.get_json()
    assert "status" in data
    assert "run_id" in data
