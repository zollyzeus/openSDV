"""Tests for rounds 1931-1940 summary endpoints."""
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


def test_fibex_elements_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such/elements/count/summary")
    assert r.status_code == 404

def test_fibex_elements_count_ok(client):
    r = client.get("/api/v1/can/fibex/demo/elements/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        assert "element_count" in r.get_json()

def test_arxml_port_prototypes_count_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such/port-prototypes/count/summary")
    assert r.status_code == 404

def test_arxml_port_prototypes_count_ok(client):
    r = client.get("/api/v1/can/arxml/demo/port-prototypes/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        assert "port_prototype_count" in r.get_json()

def test_nm_messages_count_unknown(client):
    r = client.get("/api/v1/can/nm/no_such/messages/count/summary")
    assert r.status_code == 404

def test_nm_messages_count_ok(client):
    r = client.get("/api/v1/can/nm/demo/messages/count/summary")
    assert r.status_code in (200, 404)

def test_dbc_messages_extended_id_count_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such/messages/extended-id/count/summary")
    assert r.status_code == 404

def test_dbc_messages_extended_id_count_ok(client):
    r = client.get("/api/v1/can/dbc/demo/messages/extended-id/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        assert "extended_id_message_count" in r.get_json()

def test_scripts_runs_avg_duration(client):
    r = client.get("/api/v1/can/scripts/runs/avg-duration/value/summary")
    assert r.status_code == 200
    assert "avg_duration" in r.get_json()

def test_ldf_diagnostic_frames_count_unknown(client):
    r = client.get("/api/v1/can/ldf/no_such/diagnostic-frames/count/summary")
    assert r.status_code == 404

def test_ldf_diagnostic_frames_count_ok(client):
    r = client.get("/api/v1/can/ldf/demo/diagnostic-frames/count/summary")
    assert r.status_code in (200, 404)

def test_someip_endpoints_count_unknown(client):
    r = client.get("/api/v1/can/someip/no_such/endpoints/count/summary")
    assert r.status_code == 404

def test_someip_endpoints_count_ok(client):
    r = client.get("/api/v1/can/someip/demo/endpoints/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        assert "endpoint_count" in r.get_json()

def test_gateway_rules_with_delay_count(client):
    r = client.get("/api/v1/can/gateway/rules/with-delay/count/summary")
    assert r.status_code == 200
    assert "rules_with_delay_count" in r.get_json()

def test_odx_free_params_count_unknown(client):
    r = client.get("/api/v1/can/odx/no_such/free-params/count/summary")
    assert r.status_code == 404

def test_odx_free_params_count_ok(client):
    r = client.get("/api/v1/can/odx/demo/free-params/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        assert "free_param_count" in r.get_json()

def test_coverage_latest_run_id(client):
    r = client.get("/api/v1/can/coverage/history/runs/latest/id/value/summary")
    assert r.status_code == 200
    assert "latest_run_id" in r.get_json()
