"""Tests for rounds 2061-2070 summary endpoints."""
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


# ── Round 2061: FIBEX frame-triggerings count ──────────────────────────────────

def test_fibex_frame_triggerings_unknown(client):
    r = client.get("/api/v1/can/fibex/no_such/frame-triggerings/count/summary")
    assert r.status_code == 404

def test_fibex_frame_triggerings_ok(client):
    from opensdv.web import api_canoe as m
    class _FT: pass
    class _F:
        frame_triggerings = [_FT(), _FT()]
    fid = "__test_fibex_ft__"
    m._get_fibexes()[fid] = _F()
    r = client.get(f"/api/v1/can/fibex/{fid}/frame-triggerings/count/summary")
    assert r.status_code == 200
    assert r.get_json()["frame_triggering_count"] == 2
    del m._get_fibexes()[fid]


# ── Round 2062: ARXML NvBlock descriptors count ────────────────────────────────

def test_arxml_nv_blocks_unknown(client):
    r = client.get("/api/v1/can/arxml/no_such/nv-blocks/count/summary")
    assert r.status_code == 404

def test_arxml_nv_blocks_ok(client):
    from opensdv.web import api_canoe as m
    class _NoXml:
        pass
    aid = "__test_arxml_nvb__"
    m._arxml[aid] = _NoXml()
    r = client.get(f"/api/v1/can/arxml/{aid}/nv-blocks/count/summary")
    assert r.status_code == 200
    assert r.get_json()["nv_block_count"] == 0
    del m._arxml[aid]


# ── Round 2063: NM nodes remote-sleep-indication count ─────────────────────────

def test_nm_remote_sleep_indication_unknown(client):
    r = client.get("/api/v1/can/nm/no_such/nodes/remote-sleep-indication/count/summary")
    assert r.status_code == 404


# ── Round 2064: DBC messages-with-multiplexed-signals count ───────────────────

def test_dbc_multiplexed_unknown(client):
    r = client.get("/api/v1/can/dbc/no_such/messages/multiplexed/count/summary")
    assert r.status_code == 404


# ── Round 2065: Scripts runs failure-reasons list ──────────────────────────────

def test_scripts_failure_reasons_ok(client):
    r = client.get("/api/v1/can/scripts/runs/failure-reasons/list/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "failure_reasons" in d
    assert "count" in d


# ── Round 2066: LIN frames with-checksum-classic count ─────────────────────────

def test_lin_checksum_classic_unknown(client):
    r = client.get("/api/v1/can/lin/no_such/frames/with-checksum-classic/count/summary")
    assert r.status_code == 404


# ── Round 2067: SOME/IP eventgroups with-multicast count ──────────────────────

def test_someip_multicast_eventgroups_unknown(client):
    r = client.get("/api/v1/can/someip/no_such/eventgroups/with-multicast/count/summary")
    assert r.status_code == 404

def test_someip_multicast_eventgroups_ok(client):
    from opensdv.web import api_canoe as m
    store = m._get_someip()
    sid = "__test_svc_mcast__"
    store[sid] = {"eventgroups": [{"multicast": True}, {"multicast": False}]}
    r = client.get(f"/api/v1/can/someip/{sid}/eventgroups/with-multicast/count/summary")
    assert r.status_code == 200
    assert r.get_json()["multicast_eventgroup_count"] == 1
    del store[sid]


# ── Round 2068: Gateway rules enabled-with-vlan count ──────────────────────────

def test_gateway_enabled_with_vlan_ok(client):
    r = client.get("/api/v1/can/gateway/rules/enabled-with-vlan/count/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "enabled_rules_with_vlan" in d
    assert "total_rules" in d


# ── Round 2069: ODX services with-negative-response count ─────────────────────

def test_odx_negative_response_unknown(client):
    r = client.get("/api/v1/can/odx/no_such/services/with-negative-response/count/summary")
    assert r.status_code == 404


# ── Round 2070: Coverage history average duration value ───────────────────────

def test_coverage_avg_duration_ok(client):
    r = client.get("/api/v1/can/coverage/history/avg-duration/value/summary")
    assert r.status_code == 200
    d = r.get_json()
    assert "avg_duration_s" in d
    assert "run_count" in d
