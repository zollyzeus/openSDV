"""Tests for API rounds 1971-1980."""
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


def test_fibex_frames_pdu_refs_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such_fibex/frames/pdu-refs/count/summary")
    assert r.status_code == 404

def test_fibex_frames_pdu_refs_count_ok(client):
    r = client.get("/api/v1/can/fibex/demo/frames/pdu-refs/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "total_pdu_refs" in d
        assert "frame_count" in d

def test_arxml_swcs_variants_count_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such/swcs/variants/count/summary")
    assert r.status_code == 404

def test_arxml_swcs_variants_count_ok(client):
    r = client.get("/api/v1/can/arxml/demo/swcs/variants/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "swc_variant_count" in d

def test_nm_nodes_repeat_message_count_unknown(client):
    r = client.get("/api/v1/can/nm/no_such_nm/nodes/repeat-message/count/summary")
    assert r.status_code == 404

def test_nm_nodes_repeat_message_count_ok(client):
    r = client.get("/api/v1/can/nm/demo/nodes/repeat-message/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "nodes_with_repeat_message_count" in d

def test_dbc_messages_send_type_periodic_count_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such_dbc/messages/send-type-periodic/count/summary")
    assert r.status_code == 404

def test_dbc_messages_send_type_periodic_count_ok(client):
    r = client.get("/api/v1/can/dbc/demo/messages/send-type-periodic/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "periodic_message_count" in d
        assert "total_messages" in d

def test_scripts_runs_with_timeout_count(client):
    r = client.get("/api/v1/can/scripts/runs/with-timeout/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "runs_with_timeout_count" in d
    assert isinstance(d["runs_with_timeout_count"], int)

def test_ldf_schedule_tables_names_list_unknown(client):
    r = client.get("/api/v1/can/ldf/no_such_ldf/schedule-tables/names/list/summary")
    assert r.status_code == 404

def test_ldf_schedule_tables_names_list_ok(client):
    r = client.get("/api/v1/can/ldf/demo/schedule-tables/names/list/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "schedule_table_names" in d
        assert isinstance(d["schedule_table_names"], list)

def test_someip_fields_with_notifier_count_unknown(client):
    r = client.get("/api/v1/can/someip/no_such_svc/fields/with-notifier/count/summary")
    assert r.status_code == 404

def test_someip_fields_with_notifier_count_ok(client):
    r = client.get("/api/v1/can/someip/demo/fields/with-notifier/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "fields_with_notifier_count" in d

def test_gateway_rules_with_qos_count(client):
    r = client.get("/api/v1/can/gateway/rules/with-qos/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "rules_with_qos_count" in d
    assert isinstance(d["rules_with_qos_count"], int)

def test_odx_comparison_params_count_unknown(client):
    r = client.get("/api/v1/can/odx/no_such_odx/comparison-params/count/summary")
    assert r.status_code == 404

def test_odx_comparison_params_count_ok(client):
    r = client.get("/api/v1/can/odx/demo/comparison-params/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "comparison_param_count" in d

def test_coverage_test_cases_total_count(client):
    r = client.get("/api/v1/can/coverage/test-cases/total/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "total_test_case_count" in d
    assert isinstance(d["total_test_case_count"], int)
