"""MVP exit test, step 3: the vECU's internal variables are checked in virtual time. Engine_MCU's
clock is paused, its tick_count is confirmed frozen, a calibration variable is written, the clock
is stepped by an exact amount, and tick_count is confirmed to have advanced accordingly."""
import json
import os
import urllib.request

from opensdv.testing.units import testcase
from opensdv.testkit import expect

OPENSDV_URL = os.environ.get("OPENSDV_URL", "http://127.0.0.1:9000")
ENGINE = {}


def _call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    token = os.environ.get("OPENSDV_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(OPENSDV_URL + path, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read() or b"{}")


@testcase("Engine_MCU's vECU id is resolved from the running project", group="Virtual time")
def find_engine():
    for v in _call("GET", "/api/v1/vecu")["vecus"]:
        if v["name"] == "Engine_MCU":
            ENGINE["id"] = v["id"]
            return
    raise AssertionError("Engine_MCU not found; step 1 should have started it")


@testcase("The clock pauses and tick_count stays frozen while paused", group="Virtual time")
def paused_clock_freezes_counter():
    _call("POST", f"/api/v1/vecu/{ENGINE['id']}/time", {"mode": "paused"})
    a = _call("GET", f"/api/v1/vecu/{ENGINE['id']}/vars/tick_count")["value"]
    import time as _t
    _t.sleep(0.5)
    b = _call("GET", f"/api/v1/vecu/{ENGINE['id']}/vars/tick_count")["value"]
    expect(a == b, f"tick_count moved while the clock was paused ({a} -> {b})")


@testcase("A calibration variable write is read back by the running firmware", group="Virtual time")
def variable_write_is_read_back():
    r = _call("PUT", f"/api/v1/vecu/{ENGINE['id']}/vars/opensdv_setpoint", {"type": "u32", "value": 10})
    expect(r["value"] == 10, f"write was not echoed: {r}")


@testcase("Stepping the clock by an exact amount advances tick_count accordingly", group="Virtual time")
def stepping_advances_counter():
    t0 = _call("GET", f"/api/v1/vecu/{ENGINE['id']}/time")["virtual_time_s"]
    before = _call("GET", f"/api/v1/vecu/{ENGINE['id']}/vars/tick_count")["value"]
    _call("POST", f"/api/v1/vecu/{ENGINE['id']}/time/step", {"seconds": 0.2})
    t1 = _call("GET", f"/api/v1/vecu/{ENGINE['id']}/time")["virtual_time_s"]
    after = _call("GET", f"/api/v1/vecu/{ENGINE['id']}/vars/tick_count")["value"]
    expect(abs((t1 - t0) - 0.2) < 0.05, f"the clock did not step by the requested amount: {t1 - t0}")
    expect(after != before, "tick_count did not advance while the firmware ran during the step")
