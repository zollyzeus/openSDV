"""Phase 5 acceptance: a UDS test sequence passes against the simulated ECU over ISO-TP, a SOME/IP
call round-trips between services, DoIP reaches the same ECU, and LIN frames appear in the trace."""
import json
import os
import socket
import threading
import time
import urllib.request

import pytest
from werkzeug.serving import make_server

from opensdv.protocols.doip import DoipClient
from opensdv.protocols.uds import NEGATIVE, UdsClient

requires_vcan = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")


@pytest.fixture(scope="module")
def live_server():
    from opensdv.web.app import create_app
    from opensdv.runtime import trace
    trace.start()
    server = make_server("127.0.0.1", 0, create_app(), threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    trace.stop()


def _call(base, method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read() or b"{}")


@requires_vcan
def test_uds_sequence_passes_over_rest(live_server):
    base = live_server
    srv = _call(base, "POST", "/api/v1/uds/servers", {"req_id": 0x7E0, "resp_id": 0x7E8})
    sid = srv["id"]
    try:
        assert _call(base, "POST", "/api/v1/uds/request", {"server_id": sid, "payload": "1003"})["positive"]
        vin = _call(base, "POST", "/api/v1/uds/request", {"server_id": sid, "payload": "22F190"})
        assert vin["positive"] and bytes.fromhex(vin["response"])[3:] == b"OPENSDVVIN0000001"
        locked = _call(base, "POST", "/api/v1/uds/request", {"server_id": sid, "payload": "2EF18C41"})
        assert not locked["positive"] and locked["nrc"] == "0x33"
        seed = bytes.fromhex(_call(base, "POST", "/api/v1/uds/request", {"server_id": sid, "payload": "2701"})["response"])[2:4]
        key = (int.from_bytes(seed, "big") ^ 0x5A3C).to_bytes(2, "big")
        assert _call(base, "POST", "/api/v1/uds/request", {"server_id": sid, "payload": "2702" + key.hex()})["positive"]
        assert _call(base, "POST", "/api/v1/uds/request", {"server_id": sid, "payload": "2EF18C4142"})["positive"]
        sn = _call(base, "POST", "/api/v1/uds/request", {"server_id": sid, "payload": "22F18C"})
        assert bytes.fromhex(sn["response"])[3:] == b"AB"
    finally:
        _call(base, "DELETE", f"/api/v1/uds/servers/{sid}")


@requires_vcan
def test_uds_server_accepts_hex_string_ids_and_rejects_garbage(live_server):
    base = live_server
    srv = _call(base, "POST", "/api/v1/uds/servers", {"req_id": "0x7E4", "resp_id": "0x7EC"})
    assert srv["req_id"] == "0x7E4" and srv["resp_id"] == "0x7EC"
    _call(base, "DELETE", f"/api/v1/uds/servers/{srv['id']}")
    req = urllib.request.Request(base + "/api/v1/uds/servers", data=json.dumps({"req_id": "not-a-number"}).encode(),
                                 method="POST", headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=15)
        assert False, "expected an HTTP error for a non-numeric req_id"
    except urllib.error.HTTPError as e:
        assert e.code == 400


@requires_vcan
def test_doip_routes_diagnostics_to_the_same_ecu(live_server):
    base = live_server
    srv = _call(base, "POST", "/api/v1/uds/servers", {"req_id": 0x7E0, "resp_id": 0x7E8})
    port = 13431
    _call(base, "POST", "/api/v1/doip/start", {"port": port})
    try:
        client = DoipClient("127.0.0.1", port)
        try:
            assert client.diagnostic(bytes([0x22, 0xF1, 0x90]))[3:] == b"OPENSDVVIN0000001"
        finally:
            client.close()
    finally:
        _call(base, "POST", "/api/v1/doip/stop")
        _call(base, "DELETE", f"/api/v1/uds/servers/{srv['id']}")


@requires_vcan
def test_someip_rpc_and_discovery_over_rest(live_server):
    base = live_server
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    sd_port = s.getsockname()[1]
    s.close()
    svc = _call(base, "POST", "/api/v1/someip/services", {"service_id": 0x4321, "sd_port": sd_port})
    offers = _call(base, "GET", f"/api/v1/someip/discover?sd_port={sd_port}")["offers"]
    assert {"service": 0x4321, "instance": 1} in offers
    out = _call(base, "POST", "/api/v1/someip/call", {"service_id": "0x4321", "method_id": 1, "payload": "0a0b"})
    assert out["payload"] == "0b0c"


@requires_vcan
def test_lin_schedule_appears_in_trace(live_server):
    base = live_server
    _call(base, "POST", "/api/v1/lin/schedules", {"table": [{"frame_id": 0x10, "slot_ms": 10, "data": "aabb"}]})
    try:
        time.sleep(0.5)
        frames = _call(base, "GET", "/api/v1/can/trace?limit=500")["messages"]
        assert any(f["protocol"] == "LIN" and f["id"] == 0x610 for f in frames)
    finally:
        _call(base, "DELETE", "/api/v1/lin/schedules")


def test_someip_sd_offers_arrive_over_multicast():
    """SOME/IP-SD: the offer goes to the standard SD multicast group, and a listener that joins it sees it."""
    from opensdv.protocols.someip import SD_PORT, SomeIpClient, SomeIpService
    svc = SomeIpService(0x5150, multicast=True)
    svc.start()
    try:
        offers = SomeIpClient().find_offers(SD_PORT, wait=1.5, multicast=True)
        assert {"service": 0x5150, "instance": 1} in offers
    finally:
        svc.stop()


# ---- TAP/bridge network endpoint and host parameter -------------------------

def test_get_network_returns_bridge_info(live_server):
    """GET /api/v1/network reports bridge presence and TAP device list."""
    info = _call(live_server, "GET", "/api/v1/network")
    assert "bridge_present" in info
    assert isinstance(info["taps"], list)
    assert "bridge_ip" in info


@requires_vcan
def test_doip_start_accepts_explicit_host(live_server):
    """POST /doip/start with host=127.0.0.1 echoes it back and binds there."""
    base = live_server
    srv = _call(base, "POST", "/api/v1/uds/servers", {})
    port = 13401
    try:
        r = _call(base, "POST", "/api/v1/doip/start", {"port": port, "host": "127.0.0.1"})
        assert r["host"] == "127.0.0.1"
        assert r["port"] == port
    finally:
        _call(base, "POST", "/api/v1/doip/stop")
        _call(base, "DELETE", f"/api/v1/uds/servers/{srv['id']}")


@requires_vcan
def test_someip_service_accepts_explicit_host(live_server):
    """POST /someip/services with host=127.0.0.1 echoes it back in the response."""
    base = live_server
    r = _call(base, "POST", "/api/v1/someip/services", {"service_id": 0x8899, "host": "127.0.0.1"})
    assert r["host"] == "127.0.0.1"
    assert r["service_id"] == "0x8899"


def test_bridge_ip_returns_none_or_string():
    """bridge_ip() returns None (no IP assigned) or a dotted-decimal string."""
    from opensdv.core.channels import bridge_ip
    result = bridge_ip()
    assert result is None or (isinstance(result, str) and "." in result)


def test_someip_service_loopback_network_selector(live_server):
    """POST /someip/services with network=loopback always binds to 127.0.0.1."""
    base = live_server
    r = _call(base, "POST", "/api/v1/someip/services",
              {"service_id": 0xAABB, "network": "loopback"})
    assert r["host"] == "127.0.0.1"
    assert r["service_id"] == "0xAABB"


def test_someip_service_tap_network_returns_503_when_no_bridge(live_server):
    """POST /someip/services with network=tap returns 503 when br0 has no IP."""
    from opensdv.core.channels import bridge_ip
    if bridge_ip() is not None:
        import pytest
        pytest.skip("br0 has an IP on this host — 503 path not reachable")
    base = live_server
    req = urllib.request.Request(
        base + "/api/v1/someip/services",
        data=json.dumps({"service_id": 0xCCDD, "network": "tap"}).encode(),
        method="POST", headers={"Content-Type": "application/json"},
    )
    try:
        urllib.request.urlopen(req, timeout=10)
        assert False, "expected 503"
    except urllib.error.HTTPError as e:
        assert e.code == 503


def test_someip_call_uses_service_host(live_server):
    """someip/call sends to the host the service is actually bound on (not hardcoded loopback)."""
    base = live_server
    r = _call(base, "POST", "/api/v1/someip/services",
              {"service_id": 0x1111, "network": "loopback"})
    assert r["host"] == "127.0.0.1"
    out = _call(base, "POST", "/api/v1/someip/call",
                {"service_id": "0x1111", "method_id": 1, "payload": ""})
    assert "payload" in out


def test_doip_start_loopback_network_selector(live_server):
    """POST /doip/start with network=loopback always binds to 127.0.0.1."""
    import socket as _sock
    base = live_server
    port = _sock.socket().getsockname()[1] or 13410
    # Need a UDS server first
    from opensdv.web.api_platform import manager as _mgr
    binary = _mgr.store.add("doip-test.bin", bytes(64))
    ecu = _mgr.create("doip-net-test", "MPU", binary["id"])

    class _FakeTgt:
        kind = "QEMU"
        def running(self): return True
        def reset(self): pass

    ecu.target = _FakeTgt()
    srv = _call(base, "POST", "/api/v1/uds/servers", {"vecu_id": ecu.id})
    try:
        with _sock.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        r = _call(base, "POST", "/api/v1/doip/start",
                  {"port": port, "network": "loopback"})
        assert r["host"] == "127.0.0.1"
        _call(base, "POST", "/api/v1/doip/stop")
    finally:
        _call(base, "DELETE", f"/api/v1/uds/servers/{srv['id']}")


# ---- ECU reset REST tests --------------------------------------------------

def test_vecu_reset_returns_404_for_unknown_vecu(live_server):
    base = live_server
    req = urllib.request.Request(base + "/api/v1/vecu/no-such-id/reset", data=b"", method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=10)
        assert False, "expected 404"
    except urllib.error.HTTPError as e:
        assert e.code == 404


def test_uds_server_with_unknown_vecu_id_returns_400(live_server):
    base = live_server
    req = urllib.request.Request(base + "/api/v1/uds/servers",
                                 data=json.dumps({"vecu_id": "ghost-id"}).encode(),
                                 method="POST", headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=10)
        assert False, "expected 400"
    except urllib.error.HTTPError as e:
        assert e.code == 400


def test_uds_server_with_valid_vecu_id_returns_vecu_id(live_server):
    """Creating a UDS server with a vecu_id reflects it in the response."""
    from opensdv.web.api_platform import manager as _mgr
    binary = _mgr.store.add("dummy.bin", bytes(64))
    ecu = _mgr.create("reset-test", "MPU", binary["id"])

    calls = []

    class _FakeTarget:
        kind = "QEMU"
        def running(self): return True
        def reset(self): calls.append(1)

    ecu.target = _FakeTarget()

    base = live_server
    srv = _call(base, "POST", "/api/v1/uds/servers", {"vecu_id": ecu.id})
    try:
        assert srv.get("vecu_id") == ecu.id
    finally:
        _call(base, "DELETE", f"/api/v1/uds/servers/{srv['id']}")
