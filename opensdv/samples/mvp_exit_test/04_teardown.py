"""MVP exit test, step 4: stop every vECU and node this scenario started, so no Renode or QEMU
process is left running after the CLI exits."""
import json
import os
import urllib.request

from opensdv.testing.units import testcase

OPENSDV_URL = os.environ.get("OPENSDV_URL", "http://127.0.0.1:9000")


def _call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    token = os.environ.get("OPENSDV_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(OPENSDV_URL + path, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read() or b"{}")


@testcase("All vECUs started by this scenario are stopped", group="Teardown")
def stop_vecus():
    for v in _call("GET", "/api/v1/vecu")["vecus"]:
        if v["name"] in ("Engine_MCU", "Body_MCU", "Cockpit_MPU"):
            _call("POST", f"/api/v1/vecu/{v['id']}/stop")


@testcase("All CAN nodes started by this scenario are stopped", group="Teardown")
def stop_nodes():
    for n in _call("GET", "/api/v1/can/nodes")["nodes"]:
        if n["name"] == "Speed_Sensor":
            _call("POST", f"/api/v1/can/nodes/{n['id']}/stop")
