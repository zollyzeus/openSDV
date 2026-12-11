"""Tests for API rounds 2011-2020."""
import pytest
import os
os.environ.setdefault("OPENSDV_TEST_SETUP", "1")

from opensdv.web.app import create_app

@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def test_fibex_frames_with_crc_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such/frames/with-crc/count/summary")
    assert r.status_code == 404

def test_fibex_frames_with_crc_ok(client):
    from opensdv.web.app import create_app as _ca
    app = _ca()
    fibexes = app.config.get("FIBEX_STORE", {})
    if not fibexes:
        pytest.skip("no fibex data")
    fid = next(iter(fibexes))
    r = client.get(f"/api/v1/can/fibex/{fid}/frames/with-crc/count/summary")
    assert r.status_code == 200
    assert "frames_with_crc_count" in r.get_json()

def test_arxml_swcs_with_calibration_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such/swcs/with-calibration/count/summary")
    assert r.status_code == 404

def test_nm_nodes_with_active_wakeup_unknown(client):
    r = client.get("/api/v1/can/nm/no_such/nodes/with-active-wakeup/count/summary")
    assert r.status_code == 404

def test_dbc_signals_with_factor_offset_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such/signals/with-factor-offset/count/summary")
    assert r.status_code == 404

def test_scripts_runs_with_setup_count(client):
    r = client.get("/api/v1/can/scripts/runs/with-setup/count/summary")
    assert r.status_code == 200
    j = r.get_json()
    assert "runs_with_setup_count" in j

def test_ldf_frames_with_checksum_unknown(client):
    r = client.get("/api/v1/can/ldf/no_such/frames/with-checksum/count/summary")
    assert r.status_code == 404

def test_someip_services_minor_version_unknown(client):
    r = client.get("/api/v1/can/someip/no_such/services/minor-version/value/summary")
    assert r.status_code == 404

def test_gateway_rules_with_can_fd_count(client):
    r = client.get("/api/v1/can/gateway/rules/with-can-fd/count/summary")
    assert r.status_code == 200
    j = r.get_json()
    assert "rules_with_can_fd_count" in j

def test_odx_functional_units_unknown(client):
    r = client.get("/api/v1/can/odx/no_such/functional-units/count/summary")
    assert r.status_code == 404

def test_coverage_latest_failures_value(client):
    r = client.get("/api/v1/can/coverage/history/runs/latest-failures/value/summary")
    assert r.status_code == 200
    j = r.get_json()
    assert "latest_failures" in j

def test_arxml_swcs_with_calibration_ok(client):
    from opensdv.web.api_canoe import _arxml
    if not _arxml:
        pytest.skip("no arxml data")
    aid = next(iter(_arxml))
    r = client.get(f"/api/v1/can/arxml/{aid}/swcs/with-calibration/count/summary")
    assert r.status_code == 200
    assert "swcs_with_calibration_port_count" in r.get_json()

def test_dbc_signals_with_factor_offset_ok(client):
    from opensdv.web.api_canoe import dbcs
    if not dbcs.databases:
        pytest.skip("no dbc data")
    dbc_id = next(iter(dbcs.databases))
    r = client.get(f"/api/v1/can/dbc/{dbc_id}/signals/with-factor-offset/count/summary")
    assert r.status_code == 200
    assert "signals_with_factor_or_offset_count" in r.get_json()
