"""Rounds 1301-1310: FIBEX frame is-extended, ARXML senders detail, NM messages sent,
DBC FD messages list, scripts last run status, LDF signal publisher, SOME/IP all detail,
gateway rules total enabled, ODX comparam detail, coverage latest run status."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1301: FIBEX frame is-extended flag condensed summary ────────────────

def test_can_fibex_frame_is_extended_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1301/frame/MyFrame/is-extended/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1302: ARXML senders detail condensed summary ───────────────────────

def test_can_arxml_senders_detail_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1302/senders/detail/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1303: NM session messages sent condensed summary ───────────────────

def test_can_nm_messages_sent_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1303/messages/sent/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1304: DBC FD messages list condensed summary ───────────────────────

def test_can_dbc_fd_messages_list_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1304/messages/fd/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1305: Scripts last run status condensed summary ────────────────────

def test_can_scripts_runs_last_status_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/last/status/summary")
    assert r.status_code == 200


def test_can_scripts_runs_last_status_shape(client):
    r = client.get("/api/v1/can/scripts/runs/last/status/summary")
    data = r.get_json()
    assert "status" in data
    assert "run_id" in data
    assert "script_id" in data


# ── Round 1306: LDF signal publisher condensed summary ───────────────────────

def test_can_lin_signal_publisher_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1306/signal/MySig/publisher/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1307: SOME/IP all services detail condensed summary ────────────────

def test_can_someip_all_detail_returns_200(client):
    r = client.get("/api/v1/can/someip/all/detail/summary")
    assert r.status_code == 200


def test_can_someip_all_detail_shape(client):
    r = client.get("/api/v1/can/someip/all/detail/summary")
    data = r.get_json()
    assert "services" in data
    assert "count" in data
    assert isinstance(data["services"], list)


# ── Round 1308: Gateway rules total enabled condensed summary ─────────────────

def test_can_gateway_rules_total_enabled_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/total/enabled/summary")
    assert r.status_code == 200


def test_can_gateway_rules_total_enabled_shape(client):
    r = client.get("/api/v1/can/gateway/rules/total/enabled/summary")
    data = r.get_json()
    assert "total" in data
    assert "enabled" in data
    assert "disabled" in data
    assert isinstance(data["total"], int)


# ── Round 1309: ODX comparam detail condensed summary ────────────────────────

def test_can_odx_comparam_detail_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1309/comparam/MyParam/detail/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1310: Coverage latest run status condensed summary ──────────────────

def test_can_coverage_latest_run_status_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/run/status/summary")
    assert r.status_code == 200


def test_can_coverage_latest_run_status_shape(client):
    r = client.get("/api/v1/can/coverage/latest/run/status/summary")
    data = r.get_json()
    assert "status" in data
    assert "run_id" in data
    assert "project" in data
    assert "total" in data
    assert "passed" in data
    assert "failed" in data
