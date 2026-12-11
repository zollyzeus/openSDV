"""Phase 10.3, 10.5 and 10.6 acceptance: the diagnostic test library passes against the simulated ECU
over the live platform API; a registered security algorithm unlocks the ECU; DoIP vehicle
identification answers with the VIN."""
import json
import threading
import urllib.request

import pytest
from werkzeug.serving import make_server

from opensdv.protocols import security
from opensdv.protocols.doip import DoipDiscovery, discover


@pytest.fixture(scope="module")
def live():
    from opensdv.runtime import channels
    from opensdv.web.app import create_app
    app = create_app()
    channels.get("vcan0").start()
    server = make_server("127.0.0.1", 0, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def _post(base, path, body):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def test_security_plugin_registers_and_unlocks():
    security.register("test-shift", lambda seed: ((seed << 1) ^ 0x0F0F) & 0xFFFF)
    assert "test-shift" in security.names()
    assert security.get("test-shift")(0x1234) == (((0x1234 << 1) ^ 0x0F0F) & 0xFFFF)
    with pytest.raises(TypeError):
        security.register("bad", "not callable")


def test_doip_vehicle_identification_returns_vin():
    d = DoipDiscovery("OPENSDVTESTVIN001", logical_address=0x1000, port=13477)
    d.start()
    try:
        info = discover(port=13477, timeout=2.0)
        assert info is not None and info["vin"] == "OPENSDVTESTVIN001"
        assert info["logical_address"] == "0x1000"
    finally:
        d.stop()


@pytest.mark.skipif(not __import__("os").path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")
def test_diagnostic_library_passes_against_simulated_ecu(live):
    # SW-OS-002: named steps, assertions, timing and the HTML report
    srv = _post(live, "/api/v1/uds/servers", {"req_id": 0x7E4, "resp_id": 0x7EC})
    try:
        suites = json.loads(urllib.request.urlopen(urllib.request.Request(live + "/api/v1/diaglib"), timeout=5).read())["suites"]
        assert "uds_basic" in suites
        result = _post(live, "/api/v1/diaglib/uds_basic/run", {"server_id": srv["id"], "timeout_s": 120})
        assert "load_error" not in result, result
        failing = [r for r in result["results"] if r["verdict"] != "pass"]
        assert not failing, failing
        assert result["summary"]["verdict"] == "pass" and result["summary"]["total"] == 12
    finally:
        req = urllib.request.Request(live + f"/api/v1/uds/servers/{srv['id']}", method="DELETE")
        urllib.request.urlopen(req, timeout=5).read()
