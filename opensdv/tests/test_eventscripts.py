"""Phase 8.1 acceptance: event-driven node scripts run against the live service on vcan0.
Covers message, timer, DBC signal and start/stop handlers, system variables, and a failing handler
that is reported without stopping the other handlers."""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
requires_vcan = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")

SCRIPT = '''
from opensdv.scripting.api import on_message, on_signal, on_timer, on_start, on_stop, output, sysvar_set, sysvar_get

@on_start
def begin():
    sysvar_set("script_started", True)

@on_message(0x123)
def seen(frame):
    sysvar_set("rx_count", (sysvar_get("rx_count", 0) or 0) + 1)

@on_timer(50)
def heartbeat():
    output(0x7F0, "01020304")

@on_timer(200)
def broken():
    raise ValueError("boom from a handler")

@on_signal("RPM", lambda v: v > 1000, on_change=True)
def high_rpm(value):
    sysvar_set("rpm_alarm", value)

@on_stop
def end():
    sysvar_set("script_stopped", True)
'''

DBC = ('BO_ 291 Engine_Status: 8 Engine\n'
       ' SG_ RPM : 0|16@1+ (0.25,0) [0|16000] "rpm" Dash\n'
       ' SG_ Temp : 16|8@1+ (1,-40) [-40|215] "degC" Dash\n')


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _call(base, method, path, body=None, raw=None, headers=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(base + path, data=data, method=method,
                                 headers=headers or {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read() or b"{}")


def _upload(base, path, field, filename, content, mime):
    boundary = "----evs"
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{filename}\"\r\n"
            f"Content-Type: {mime}\r\n\r\n").encode() + content + f"\r\n--{boundary}--\r\n".encode()
    return _call(base, "POST", path, raw=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})


def _wait(predicate, timeout=8.0):
    end = time.time() + timeout
    while time.time() < end:
        if predicate():
            return True
        time.sleep(0.1)
    return False


@requires_vcan
def test_event_script_handlers_run_on_the_bus():
    port = _free_port()
    proc = subprocess.Popen([sys.executable, "-m", "opensdv", "serve", "--port", str(port)], cwd=str(ROOT),
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    node = None
    run = None
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(base + "/health", timeout=1)
                break
            except OSError:
                time.sleep(0.2)
        dbc_rec = _upload(base, "/api/v1/dbc", "file", "engine.dbc", DBC.encode(), "text/plain")
        script = _upload(base, "/api/v1/scripts", "file", "behaviour.py", SCRIPT.encode(), "text/x-python")
        node = _call(base, "POST", "/api/v1/can/nodes", {"name": "Engine_ECU", "role": "ECU", "tx_messages": [
            {"message": "Engine_Status", "period_ms": 20, "signals": {"RPM": 2000, "Temp": 90}},
            {"id": 0x123, "data": "0102030405060708", "period_ms": 20}]})
        _call(base, "POST", f"/api/v1/can/nodes/{node['id']}/start")

        run = _call(base, "POST", f"/api/v1/eventscripts/{script['id']}/start",
                    {"channel": "vcan0", "dbc_id": dbc_rec["id"]})
        assert _wait(lambda: _call(base, "GET", "/api/v1/sysvars")["sysvars"].get("script_started"))

        assert _wait(lambda: any(f["id"] == 0x7F0 for f in _call(base, "GET", "/api/v1/can/trace?limit=500")["messages"]))
        assert _wait(lambda: (_call(base, "GET", "/api/v1/sysvars/rx_count")["value"] or 0) > 5)
        rpm = _call(base, "GET", "/api/v1/sysvars/rpm_alarm")["value"]
        assert abs(rpm - 2000) < 0.25
        def boom_logged():
            logs = _call(base, "GET", "/api/v1/logs?limit=500")["logs"]
            return any("boom from a handler" in l["message"] and l["level"] == "ERROR" for l in logs)
        assert _wait(boom_logged)  # the failing handler is reported as an error

        _call(base, "POST", f"/api/v1/eventscripts/{run['id']}/stop")
        assert _wait(lambda: _call(base, "GET", "/api/v1/sysvars")["sysvars"].get("script_stopped"))
    finally:
        if run:
            try:
                _call(base, "POST", f"/api/v1/eventscripts/{run['id']}/stop")
            except OSError:
                pass
        if node:
            try:
                _call(base, "POST", f"/api/v1/can/nodes/{node['id']}/stop")
            except OSError:
                pass
        proc.terminate()
        proc.wait(timeout=10)
