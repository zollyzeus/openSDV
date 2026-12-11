"""Tests for rounds 1901-1910 summary endpoints."""
import os
import pytest

os.environ.setdefault("OPENSDV_TEST_SETUP", "1")

from opensdv.web.app import create_app


@pytest.fixture(scope="module")
def client():
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


# 1901: FIBEX signals factor list
def test_fibex_signals_factor_list_unknown(client):
    r = client.get("/api/v1/can/fibex/no-such-fibex/signals/factor/list/summary")
    assert r.status_code == 404

def test_fibex_signals_factor_list_ok(client):
    r = client.get("/api/v1/can/fibex/demo/signals/factor/list/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "signals_with_factor" in d and "count" in d


# 1902: ARXML runnables period list
def test_arxml_runnables_period_list_unknown(client):
    r = client.get("/api/v1/can/arxml/no-such-arxml/runnables/period/list/summary")
    assert r.status_code == 404

def test_arxml_runnables_period_list_ok(client):
    r = client.get("/api/v1/can/arxml/demo/runnables/period/list/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "runnables_with_period" in d and "count" in d


# 1903: NM channels speed list
def test_nm_channels_speed_list_unknown(client):
    r = client.get("/api/v1/can/nm/no-such-nm/channels/speed/list/summary")
    assert r.status_code == 404

def test_nm_channels_speed_list_ok(client):
    r = client.get("/api/v1/can/nm/demo/channels/speed/list/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "channel_speeds" in d and "count" in d


# 1904: DBC signal length stats
def test_dbc_signal_length_stats_unknown(client):
    r = client.get("/api/v1/can/dbc/no-such-dbc/signals/length/stats/summary")
    assert r.status_code == 404

def test_dbc_signal_length_stats_ok(client):
    r = client.get("/api/v1/can/dbc/demo/signals/length/stats/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "signal_count" in d


# 1905: Scripts runs with-warning count
def test_scripts_runs_warning_count(client):
    r = client.get("/api/v1/can/scripts/runs/warning/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "runs_with_warnings" in d and "total_runs" in d
    assert d["runs_with_warnings"] >= 0


# 1906: LDF schedule tables count
def test_ldf_schedule_tables_count_unknown(client):
    r = client.get("/api/v1/can/ldf/no-such-ldf/schedule-tables/count/summary")
    assert r.status_code == 404

def test_ldf_schedule_tables_count_ok(client):
    r = client.get("/api/v1/can/ldf/demo/schedule-tables/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "schedule_table_count" in d


# 1907: SOME/IP TCP-only methods count
def test_someip_tcp_only_methods_unknown(client):
    r = client.get("/api/v1/can/someip/no-such-sid/methods/tcp-only/count/summary")
    assert r.status_code == 404

def test_someip_tcp_only_methods_ok(client):
    r = client.get("/api/v1/can/someip/demo/methods/tcp-only/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "tcp_only_method_count" in d


# 1908: Gateway rules unfiltered count
def test_gateway_rules_unfiltered_count(client):
    r = client.get("/api/v1/can/gateway/rules/unfiltered/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "unfiltered_rule_count" in d
    assert d["unfiltered_rule_count"] >= 0


# 1909: ODX services response-params count
def test_odx_response_params_count_unknown(client):
    r = client.get("/api/v1/can/odx/no-such-odx/services/response-params/count/summary")
    assert r.status_code == 404

def test_odx_response_params_count_ok(client):
    r = client.get("/api/v1/can/odx/demo/services/response-params/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "response_param_count" in d


# 1910: Coverage history fail-rate value
def test_coverage_fail_rate_value(client):
    r = client.get("/api/v1/can/coverage/history/runs/fail-rate/value/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "overall_fail_rate" in d and "run_count" in d
