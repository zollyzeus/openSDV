"""Helper for test scripts: talk to the running platform (CAN bus, signals, nodes).

    from opensdv.testkit import bus, expect
    bus.send(0x123, "10203040")
    expect(bus.wait_signal("RPM", lambda v: v > 1000, timeout=5), "RPM did not rise")
"""
import json
import os
import time
import urllib.request


class ExpectationFailed(AssertionError):
    pass


def expect(condition, message="expectation failed"):
    if not condition:
        raise ExpectationFailed(message)


class Bus:
    def __init__(self, base_url=None):
        self.base = (base_url or os.environ.get("OPENSDV_URL", "http://127.0.0.1:9000")).rstrip("/")

    def _call(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        headers = {"Content-Type": "application/json"}
        token = os.environ.get("OPENSDV_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read() or b"{}")

    def send(self, can_id, data_hex):
        return self._call("POST", "/api/v1/can/send", {"id": can_id, "data": data_hex})

    def signals(self):
        return self._call("GET", "/api/v1/can/signals")["signals"]

    def signal(self, name):
        s = self.signals().get(name)
        return None if s is None else s["value"]

    def wait_signal(self, name, predicate=lambda v: True, timeout=5.0, interval=0.1):
        end = time.time() + timeout
        while time.time() < end:
            value = self.signal(name)
            if value is not None and predicate(value):
                return value
            time.sleep(interval)
        return None

    def wait_frame(self, can_id, timeout=5.0, interval=0.05):
        end = time.time() + timeout
        last_seq = self._call("GET", "/api/v1/can/trace?limit=1")["messages"]
        since = last_seq[-1]["seq"] if last_seq else -1
        while time.time() < end:
            frames = self._call("GET", f"/api/v1/can/trace?limit=500&since={since}")["messages"]
            for f in frames:
                if f["id"] == can_id:
                    return f
            if frames:
                since = frames[-1]["seq"]
            time.sleep(interval)
        return None

    def uds(self, server_id, payload_hex):
        """Send a UDS request to a platform UDS server; returns the decoded response dict."""
        return self._call("POST", "/api/v1/uds/request", {"server_id": server_id, "payload": payload_hex})

    def set_signals(self, node_id, index, values):
        return self._call("POST", f"/api/v1/can/nodes/{node_id}/signals", {"index": index, "values": values})


bus = Bus()


def expect_frame(can_id, timeout_ms=500):
    """Assert a frame with can_id arrives within timeout_ms; raise ExpectationFailed if not."""
    f = bus.wait_frame(can_id, timeout=timeout_ms / 1000.0)
    expect(f is not None, f"no frame 0x{can_id:X} within {timeout_ms} ms")
    return f


def expect_signal(name, value, tolerance=0.0, timeout_ms=1000):
    """Assert signal reaches value ± tolerance within timeout_ms."""
    v = bus.wait_signal(name, lambda v: abs(v - value) <= tolerance, timeout=timeout_ms / 1000.0)
    expect(v is not None, f"signal {name!r} did not reach {value} ± {tolerance} within {timeout_ms} ms")
    return v


_plugins_loaded_for_testkit = False


def __getattr__(name):
    """Plugin `testkit_function`s are importable from here: `from opensdv.testkit import my_helper`.
    Test scripts run in their own process, so the first miss loads the plugins (the same discovery the
    platform runs at startup)."""
    global _plugins_loaded_for_testkit
    from opensdv import plugins
    if not _plugins_loaded_for_testkit:
        _plugins_loaded_for_testkit = True
        plugins.load_all()
    if plugins.REGISTRY.has("testkit_function", name):
        return plugins.get("testkit_function", name)
    raise AttributeError(f"module 'opensdv.testkit' has no attribute {name!r}")
