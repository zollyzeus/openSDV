"""Tests for rounds 1861-1870 summary endpoints."""
import os
import pytest

os.environ.setdefault("OPENSDV_TEST_SETUP", "1")


@pytest.fixture()
def client():
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# 1861 — FIBEX frame triggering count
def test_fibex_frames_triggering_count_unknown(client):
    r = client.get("/api/v1/can/fibex/no-such/frames/triggering/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_fibex_frames_triggering_count_ok(client):
    r = client.get("/api/v1/can/fibex/demo/frames/triggering/count/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        assert "frame_triggering_count" in r.get_json()


# 1862 — ARXML port-interface types list
def test_arxml_port_interface_types_unknown(client):
    r = client.get("/api/v1/can/arxml/no-such/port-interfaces/types/list/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_arxml_port_interface_types_ok(client):
    r = client.get("/api/v1/can/arxml/demo/port-interfaces/types/list/summary")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        d = r.get_json()
        assert "port_interface_types" in d
        assert isinstance(d["port_interface_types"], list)


# 1863 — NM remote-sleep node count
def test_nm_remote_sleep_unknown(client):
    r = client.get("/api/v1/can/nm/no-such/nodes/remote-sleep/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# 1864 — DBC messages with transmitter count
def test_dbc_messages_with_transmitter_unknown(client):
    r = client.get("/api/v1/can/dbc/no-such/messages/with-transmitter/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# 1865 — Scripts with output count
def test_scripts_with_output_count(client):
    r = client.get("/api/v1/can/scripts/with-output/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "scripts_with_output" in d
    assert isinstance(d["scripts_with_output"], int)


# 1866 — LIN diagnostic frames count
def test_lin_diagnostic_frames_unknown(client):
    r = client.get("/api/v1/can/lin/no-such/diagnostic-frames/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# 1867 — SOME/IP event-group event-refs count
def test_someip_event_group_event_refs_unknown(client):
    r = client.get("/api/v1/can/someip/no-such/event-groups/event-refs/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# 1868 — Gateway active rules total count
def test_gateway_active_rules_total_count(client):
    r = client.get("/api/v1/can/gateway/rules/active/total/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "active_rule_count" in d
    assert isinstance(d["active_rule_count"], int)


# 1869 — ODX faults count
def test_odx_faults_count_unknown(client):
    r = client.get("/api/v1/can/odx/no-such/faults/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# 1870 — Coverage latest failed tests count
def test_coverage_latest_failed_tests_count(client):
    r = client.get("/api/v1/can/coverage/latest/failed-tests/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "failed_count" in d
    assert isinstance(d["failed_count"], int)
