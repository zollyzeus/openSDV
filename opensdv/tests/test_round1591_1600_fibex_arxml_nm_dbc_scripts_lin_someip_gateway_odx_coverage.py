"""Rounds 1591-1600: FIBEX clusters all names list, ARXML ECU name, NM message timeout,
DBC message sender name, scripts runs success rate, LDF signal subscribers count,
SOME/IP methods all names list, gateway rules destination channels list, ODX service response params count, coverage error req total count."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 1591: FIBEX clusters all names list condensed summary ───────────────

def test_can_fibex_clusters_all_names_list_unknown_fibex(client):
    r = client.get("/api/v1/can/fibex/no_such_1591/clusters/all/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1592: ARXML ECU name condensed summary ──────────────────────────────

def test_can_arxml_ecu_name_unknown_arxml(client):
    r = client.get("/api/v1/can/arxml/no_such_1592/ecu/MyECU/name/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1593: NM session message timeout condensed summary ──────────────────

def test_can_nm_message_timeout_unknown_session(client):
    r = client.get("/api/v1/can/nm/no_such_1593/message-timeout/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1594: DBC message sender name condensed summary ────────────────────

def test_can_dbc_message_sender_name_unknown_dbc(client):
    r = client.get("/api/v1/can/dbc/no_such_1594/message/100/sender/name/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1595: Scripts runs success rate condensed summary ──────────────────

def test_can_scripts_runs_success_rate_returns_200(client):
    r = client.get("/api/v1/can/scripts/runs/success/rate/summary")
    assert r.status_code == 200


def test_can_scripts_runs_success_rate_shape(client):
    r = client.get("/api/v1/can/scripts/runs/success/rate/summary")
    data = r.get_json()
    assert "success_rate" in data
    assert "success" in data
    assert "total" in data


# ── Round 1596: LDF signal subscribers count condensed summary ───────────────

def test_can_lin_signal_subscribers_count_unknown_ldf(client):
    r = client.get("/api/v1/can/lin/no_such_1596/signal/MySig/subscribers/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1597: SOME/IP methods all names list condensed summary ──────────────

def test_can_someip_methods_all_names_list_unknown_service(client):
    r = client.get("/api/v1/can/someip/no_such_1597/methods/all/names/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1598: Gateway rules destination channels list condensed summary ──────

def test_can_gateway_rules_destination_channels_list_returns_200(client):
    r = client.get("/api/v1/can/gateway/rules/destination-channels/list/summary")
    assert r.status_code == 200


def test_can_gateway_rules_destination_channels_list_shape(client):
    r = client.get("/api/v1/can/gateway/rules/destination-channels/list/summary")
    data = r.get_json()
    assert "destination_channels" in data
    assert "total" in data
    assert isinstance(data["destination_channels"], list)


# ── Round 1599: ODX service response params count condensed summary ───────────

def test_can_odx_service_response_params_count_unknown_odx(client):
    r = client.get("/api/v1/can/odx/no_such_1599/service/MySvc/response/params/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 1600: Coverage latest requirements error total count condensed summary

def test_can_coverage_latest_requirements_error_total_count_returns_200(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/error/total/count/summary")
    assert r.status_code == 200


def test_can_coverage_latest_requirements_error_total_count_shape(client):
    r = client.get("/api/v1/can/coverage/latest/requirements/error/total/count/summary")
    data = r.get_json()
    assert "error_count" in data
    assert "total" in data
    assert "run_id" in data
