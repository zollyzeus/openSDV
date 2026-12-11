"""MVP exit test, step 1: start two MCU vECUs and one MPU vECU from real firmware, confirm each
boots, confirm the CAN bus carries the project's node traffic, and confirm the virtual Ethernet
switch (TAP + bridge) is up for the MPU vECU."""
import json
import os
import time
import urllib.request

from opensdv.testing.units import testcase
from opensdv.testkit import expect

OPENSDV_URL = os.environ.get("OPENSDV_URL", "http://127.0.0.1:9000")


def _call(method, path, body=None, timeout=15):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    token = os.environ.get("OPENSDV_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(OPENSDV_URL + path, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def _vecu_id(name):
    for v in _call("GET", "/api/v1/vecu")["vecus"]:
        if v["name"] == name:
            return v["id"]
    raise AssertionError(f"vECU {name!r} not found in the imported project")


def _uart_text(ecu_id):
    lines = _call("GET", f"/api/v1/vecu/{ecu_id}/uart?limit=300")["lines"]
    return "\n".join(l["text"] for l in lines)


def _wait_for(predicate, timeout=40.0, interval=0.1):
    end = time.time() + timeout
    while time.time() < end:
        if predicate():
            return True
        time.sleep(interval)
    return False


START_TIMEOUT = 45  # server-side UART bridge wait is 30s; stay comfortably above it


@testcase("Engine_MCU starts on Renode and boots real STM32F4 firmware", group="Boot")
def engine_boots():
    ecu_id = _vecu_id("Engine_MCU")
    r = _call("POST", f"/api/v1/vecu/{ecu_id}/start", timeout=START_TIMEOUT)
    expect(r.get("state") == "running", f"Engine_MCU did not start: {r}")
    expect(_wait_for(lambda: "OPENSDV_VECU_BOOT_OK" in _uart_text(ecu_id)),
           "Engine_MCU never printed its boot marker over UART")


@testcase("Cockpit_MPU starts on QEMU and boots real AArch64 firmware", group="Boot")
def cockpit_boots():
    ecu_id = _vecu_id("Cockpit_MPU")
    r = _call("POST", f"/api/v1/vecu/{ecu_id}/start", timeout=START_TIMEOUT)
    expect(r.get("state") == "running", f"Cockpit_MPU did not start: {r}")
    expect(_wait_for(lambda: "OPENSDV_MPU_BOOT_OK" in _uart_text(ecu_id)),
           "Cockpit_MPU never printed its boot marker over UART")


@testcase("Body_MCU starts and its DIO loop copies PA0 to PA5", group="Boot")
def body_boots_and_echoes_dio():
    ecu_id = _vecu_id("Body_MCU")
    r = _call("POST", f"/api/v1/vecu/{ecu_id}/start", timeout=START_TIMEOUT)
    expect(r.get("state") == "running", f"Body_MCU did not start: {r}")
    time.sleep(1.0)  # let the CPU start executing before driving an input
    _call("PUT", f"/api/v1/vecu/{ecu_id}/dio/A/0", {"value": 1})

    def _pa5_is_set():
        out = int(_call("GET", f"/api/v1/vecu/{ecu_id}/dio")["ports"]["A"]["output"], 16)
        return bool(out & (1 << 5))

    expect(_wait_for(_pa5_is_set, timeout=90.0), "Body_MCU's firmware did not copy PA0 to PA5 within the timeout")


@testcase("The CAN bus carries the project's periodic node traffic", group="CAN")
def can_node_transmits():
    node_id = next(n["id"] for n in _call("GET", "/api/v1/can/nodes")["nodes"] if n["name"] == "Speed_Sensor")
    _call("POST", f"/api/v1/can/nodes/{node_id}/start")
    seen = _wait_for(lambda: any(f["id"] == 0x300 for f in
                                 _call("GET", "/api/v1/can/trace?limit=200")["messages"]), timeout=5)
    expect(seen, "Speed_Sensor's periodic frame 0x300 never appeared on vcan0")


@testcase("The virtual Ethernet switch (TAP + bridge) is up for the MPU vECU", group="Ethernet")
def ethernet_switch_is_up():
    net = _call("GET", "/api/v1/platform/network")
    expect(bool(net.get("taps")), f"no TAP devices reported by the platform: {net}")
    expect(net.get("bridge_present") is True, f"no bridge reported by the platform: {net}")
