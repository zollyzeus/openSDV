"""Tests for rounds 2091-2100 summary endpoints."""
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


# ── Round 2091: FIBEX port-connections count ───────────────────────────────────

def test_fibex_port_connections_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such/port-connections/count/summary")
    assert r.status_code == 404

def test_fibex_port_connections_ok(client):
    from opensdv.web import api_canoe as m
    class _PC: pass
    class _F:
        port_connections = [_PC()]
    fid = "__test_fibex_pc__"
    m._get_fibexes()[fid] = _F()
    r = client.get(f"/api/v1/can/fibex/{fid}/port-connections/count/summary")
    assert r.status_code == 200
    assert r.get_json()["port_connection_count"] == 1
    del m._get_fibexes()[fid]


# ── Round 2092: ARXML data-type-mapping-sets count ─────────────────────────────

def test_arxml_dtms_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such/data-type-mapping-sets/count/summary")
    assert r.status_code == 404

def test_arxml_dtms_ok(client):
    from opensdv.web import api_canoe as m
    class _NoXml:
        pass
    aid = "__test_arxml_dtms__"
    m._arxml[aid] = _NoXml()
    r = client.get(f"/api/v1/can/arxml/{aid}/data-type-mapping-sets/count/summary")
    assert r.status_code == 200
    assert r.get_json()["data_type_mapping_set_count"] == 0
    del m._arxml[aid]


# ── Round 2093: NM busoff-recovery-count value ─────────────────────────────────

def test_nm_busoff_recovery_count_unknown(client):
    r = client.get("/api/v1/can/nm/no_such/busoff-recovery-count/value/summary")
    assert r.status_code == 404


# ── Round 2094: DBC signals with-unit count ────────────────────────────────────

def test_dbc_signals_with_unit_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such/signals/with-unit/count/summary")
    assert r.status_code == 404


# ── Round 2095: Scripts runs latest exit-code value ────────────────────────────

def test_scripts_latest_exit_code_ok(client):
    r = client.get("/api/v1/can/scripts/runs/latest/exit-code/value/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "latest_exit_code" in d
    assert "run_count" in d


# ── Round 2096: LIN frames crc-type count ──────────────────────────────────────

def test_lin_crc_type_unknown(client):
    r = client.get("/api/v1/can/lin/no_such/frames/crc-type/count/summary")
    assert r.status_code == 404


# ── Round 2097: SOME/IP services with-tcp count ────────────────────────────────

def test_someip_with_tcp_unknown(client):
    r = client.get("/api/v1/can/someip/no_such/services/with-tcp/count/summary")
    assert r.status_code == 404

def test_someip_with_tcp_ok(client):
    from opensdv.web import api_canoe as m
    store = m._get_someip()
    sid = "__test_svc_tcp__"
    store[sid] = {"transports": ["TCP", "UDP"]}
    r = client.get(f"/api/v1/can/someip/{sid}/services/with-tcp/count/summary")
    assert r.status_code == 200
    assert r.get_json()["has_tcp"] is True
    del store[sid]


# ── Round 2098: Gateway rules with-byte-swap count ─────────────────────────────

def test_gateway_byte_swap_ok(client):
    r = client.get("/api/v1/can/gateway/rules/with-byte-swap/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "rules_with_byte_swap" in d
    assert "total_rules" in d


# ── Round 2099: ODX request-bytes-total value ──────────────────────────────────

def test_odx_request_bytes_total_unknown(client):
    r = client.get("/api/v1/can/odx/no_such/request-bytes-total/value/summary")
    assert r.status_code == 404


# ── Round 2100: Coverage history total-warnings value ──────────────────────────

def test_coverage_total_warnings_ok(client):
    r = client.get("/api/v1/can/coverage/history/total-warnings/value/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "total_warnings" in d
    assert "run_count" in d
