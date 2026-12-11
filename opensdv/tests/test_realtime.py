"""SocketIO push: frames and log entries reach a connected client without polling.

Runs the real service process (`python -m opensdv serve`) so the test exercises the same server as
production."""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
import socketio as pysio

ROOT = Path(__file__).resolve().parent.parent.parent
requires_vcan = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _post(base, path, body=None, raw=None, headers=None):
    data = raw if raw is not None else json.dumps(body or {}).encode()
    req = urllib.request.Request(base + path, data=data, method="POST",
                                 headers=headers or {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


@requires_vcan
def test_frames_and_logs_are_pushed_over_socketio():
    port = _free_port()
    proc = subprocess.Popen([sys.executable, "-m", "opensdv", "serve", "--port", str(port)], cwd=str(ROOT),
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    got = {"frame": [], "log": []}
    client = pysio.Client()
    client.on("frame", lambda f: got["frame"].append(f))
    client.on("log", lambda l: got["log"].append(l))
    try:
        for _ in range(50):
            try:
                urllib.request.urlopen(base + "/health", timeout=1)
                break
            except OSError:
                time.sleep(0.2)
        client.connect(base, auth={"token": os.environ.get("OPENSDV_TOKEN", "")},
                       transports=["polling"])
        client.emit("join", {"room": "channel/vcan0"})
        time.sleep(0.1)  # let the join propagate before sending
        _post(base, "/api/v1/can/send", {"id": 0x321, "data": "deadbeef"})
        dbc = ('BO_ 500 Marker: 1 Test\n SG_ Flag : 0|8@1+ (1,0) [0|255] "" Dash\n').encode()
        boundary = "----rt"
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"marker.dbc\"\r\n"
                f"Content-Type: text/plain\r\n\r\n").encode() + dbc + f"\r\n--{boundary}--\r\n".encode()
        _post(base, "/api/v1/dbc", raw=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        end = time.time() + 5
        while time.time() < end and not (
                any(f["id"] == 0x321 for f in got["frame"]) and any("marker.dbc" in l["message"] for l in got["log"])):
            time.sleep(0.05)
        assert any(f["id"] == 0x321 and f["data"] == "deadbeef" for f in got["frame"])
        assert any("marker.dbc" in l["message"] for l in got["log"])
    finally:
        client.disconnect()
        proc.terminate()
        proc.wait(timeout=10)
