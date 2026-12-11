"""Phase 4 acceptance: DBC-driven ECU traffic on vcan0 is decoded to signals, and a test script
asserts those signals over the live REST API (pass and fail paths), with an ASC export."""
import os
import threading
import time
from pathlib import Path

import pytest
from werkzeug.serving import make_server

from opensdv import dbc_sample
from opensdv.core import dbc

requires_vcan = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")


def test_dbc_decode_intel_and_motorola_roundtrip():
    db = dbc.parse(dbc_sample.TEXT)
    msg = db[291]
    data = dbc.encode(msg, {"RPM": 2052.0, "Temp": 90})
    assert dbc.decode(msg, data) == {"RPM": 2052.0, "Temp": 90.0}
    big = db[1110]
    assert dbc.decode(big, dbc.encode(big, {"Pressure": 123.5})) == {"Pressure": 123.5}


@pytest.fixture(scope="module")
def live_server():
    from opensdv.web.app import create_app, run
    from opensdv.runtime import trace
    app = create_app()
    trace.start()
    server = make_server("127.0.0.1", 0, app, threaded=True)
    port = server.server_port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}"
    server.shutdown()
    trace.stop()


def _post_json(base, path, body):
    import json
    import urllib.request
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def _upload(base, path, field, filename, mime="text/plain"):
    import urllib.request
    boundary = "----opensdvtest"
    data = Path(path).read_bytes() if isinstance(path, (str, Path)) else path
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{filename}\"\r\n"
            f"Content-Type: {mime}\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(base + "/api/v1/" + ("dbc" if field == "file" and filename.endswith(".dbc") else "scripts"),
                                 data=body, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    import json
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


@requires_vcan
def test_dbc_traffic_is_decoded_and_scripts_assert_it(live_server, tmp_path):
    base = live_server
    dbc_rec = _upload(base, tmp_path / "x", "file", "engine.dbc") if False else None
    dbc_file = tmp_path / "engine.dbc"
    dbc_file.write_text(dbc_sample.TEXT)
    dbc_rec = _upload(base, dbc_file, "file", "engine.dbc")
    assert dbc_rec["message_count"] == 2

    node = _post_json(base, "/api/v1/can/nodes", {
        "name": "Engine_ECU", "role": "EUT",
        "tx_messages": [{"message": "Engine_Status", "period_ms": 20, "signals": {"RPM": 2000, "Temp": 90}}]})
    try:
        _post_json(base, f"/api/v1/can/nodes/{node['id']}/start", {})
        time.sleep(0.6)
        import json
        import urllib.request
        with urllib.request.urlopen(urllib.request.Request(base + "/api/v1/can/signals"), timeout=5) as r:
            sigs = json.loads(r.read())["signals"]
        assert abs(sigs["RPM"]["value"] - 2000) < 0.25 and sigs["Temp"]["value"] == 90

        good = tmp_path / "rpm_ok.py"
        good.write_text("from opensdv.testkit import bus, expect\n"
                        "v = bus.wait_signal('RPM', lambda v: v > 1000, timeout=5)\n"
                        "expect(v is not None, 'RPM never seen')\n")
        bad = tmp_path / "rpm_bad.py"
        bad.write_text("from opensdv.testkit import bus, expect\n"
                       "expect(bus.signal('RPM') > 9000, 'RPM too low')\n")
        sid_good = _upload(base, good, "file", "rpm_ok.py", "text/x-python")["id"]
        sid_bad = _upload(base, bad, "file", "rpm_bad.py", "text/x-python")["id"]
        ok = _post_json(base, f"/api/v1/scripts/{sid_good}/run", {})
        ko = _post_json(base, f"/api/v1/scripts/{sid_bad}/run", {})
        assert ok["status"] == "pass", ok["output"]
        assert ko["status"] == "fail" and "RPM too low" in ko["output"], ko["output"]

        with urllib.request.urlopen(urllib.request.Request(base + "/api/v1/can/export.asc"), timeout=5) as r:
            asc = r.read().decode()
        assert asc.startswith("date ")
        assert "123" in asc and "Rx" in asc  # ASC uses hex IDs; exact column widths are python-can's own
    finally:
        _post_json(base, f"/api/v1/can/nodes/{node['id']}/stop", {})
