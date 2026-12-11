"""Script runner: one process per event script. Loads the script, dispatches bus events to its handlers.

Usage (started by the platform, not by hand):
    python3 -m opensdv.scripting.runner --script FILE --channel vcan0 --platform URL [--dbc-id ID]
                                        [--budget-ms 10]

Output is JSON lines on stdout: {"level": "INFO|WARNING|ERROR", "msg": "...", "t": unix_time}.
"""
import argparse
import importlib.util
import json
import os
import signal
import sys
import time
import traceback
import urllib.error
import urllib.request

from opensdv.core import can_io, dbc
from opensdv.scripting import api


class Runner:
    def __init__(self, channel, platform, database_text=None, budget_ms=10.0):
        self.channel = channel
        self.platform = platform.rstrip("/")
        self.budget = budget_ms / 1000.0
        self.messages = dbc.parse(database_text) if database_text else {}
        self.by_name = {m.name: m for m in self.messages.values()}
        self.sock = None
        self.last_value = {}
        self.running = True

    # ---- backend used by api helpers ------------------------------------
    def send(self, can_id, data_hex):
        self.sock.send(can_io.encode(can_id, bytes.fromhex(data_hex)))

    def message_id(self, name):
        if name not in self.by_name:
            raise KeyError(f"unknown DBC message {name}")
        return self.by_name[name].id

    def encode(self, name, values):
        if name not in self.by_name:
            raise KeyError(f"unknown DBC message {name}")
        return dbc.encode(self.by_name[name], values)

    def _auth_headers(self, extra=None):
        headers = dict(extra or {})
        token = os.environ.get("OPENSDV_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def sysvar_get(self, name, default=None):
        try:
            req = urllib.request.Request(f"{self.platform}/api/v1/sysvars/{name}",
                                         headers=self._auth_headers())
            with urllib.request.urlopen(req, timeout=2) as r:
                return json.loads(r.read())["value"]
        except urllib.error.HTTPError:
            return default

    def sysvar_set(self, name, value):
        body = json.dumps({"value": value}).encode()
        req = urllib.request.Request(f"{self.platform}/api/v1/sysvars/{name}", data=body, method="PUT",
                                     headers=self._auth_headers({"Content-Type": "application/json"}))
        urllib.request.urlopen(req, timeout=2).read()

    def log(self, msg, level="INFO"):
        print(json.dumps({"level": level, "msg": msg, "t": time.time()}), flush=True)

    # ---- dispatch -----------------------------------------------------------
    def _timed(self, label, fn, *args):
        t0 = time.monotonic()
        try:
            fn(*args)
        except Exception as e:  # a failing handler is reported; the other handlers keep running
            self.log(f"{label} raised {type(e).__name__}: {e}\n{traceback.format_exc(limit=2)}", "ERROR")
        elapsed = time.monotonic() - t0
        if elapsed > self.budget:
            self.log(f"{label} took {elapsed * 1000:.1f} ms (budget {self.budget * 1000:.0f} ms)", "WARNING")

    def _frame(self, can_id, data):
        name, signals = None, {}
        msg = self.messages.get(can_id)
        if msg is not None:
            name = msg.name
            signals = dbc.decode(msg, data)
        return api.Frame(id=can_id, data=data, time=time.time(), channel=self.channel, name=name, signals=signals)

    def _dispatch(self, can_id, data):
        frame = self._frame(can_id, data)
        for ident, fn in list(api.REGISTRY.messages):
            if ident == can_id or (isinstance(ident, str) and ident == frame.name):
                self._timed(f"on_message({ident})", fn, frame)
        for fn in list(api.REGISTRY.message_star):
            self._timed("on_message(*)", fn, frame)
        for name, predicate, fn, on_change in list(api.REGISTRY.signals):
            if name not in frame.signals:
                continue
            value = frame.signals[name]
            if on_change and self.last_value.get(name) == value:
                continue
            self.last_value[name] = value
            if predicate is None or predicate(value):
                self._timed(f"on_signal({name})", fn, value)

    def _run_timers(self, now):
        for t in list(api.REGISTRY.timers):
            if not t.active or now < t.due:
                continue
            self._timed(f"on_timer({t.name})", t.fn)
            if t.one_shot:
                t.active = False
            else:
                t.due = max(t.due + t.period, now)

    def _arm_timers(self, now):
        for t in api.REGISTRY.timers:
            t.due = now + t.period

    def serve(self):
        self.sock = can_io.open_socket(self.channel, recv_own=False, timeout=0.005)
        for fn in api.REGISTRY.prestarts:
            self._timed("on_preStart", fn)
        for fn in api.REGISTRY.starts:
            self._timed("on_start", fn)
        self._arm_timers(time.monotonic())
        self.log(f"script running on {self.channel}: {len(api.REGISTRY.messages)} message, "
                 f"{len(api.REGISTRY.timers)} timer, {len(api.REGISTRY.signals)} signal handler(s)")
        while self.running:
            try:
                raw = self.sock.recv(16)
                can_id, data = can_io.decode(raw)
                self._dispatch(can_id, data)
            except TimeoutError:
                pass
            self._run_timers(time.monotonic())
        for fn in api.REGISTRY.stop_measurements:
            self._timed("on_stopMeasurement", fn)
        for fn in api.REGISTRY.prestops:
            self._timed("on_preStop", fn)
        for fn in api.REGISTRY.stops:
            self._timed("on_stop", fn)
        self.sock.close()
        self.log("script stopped")

    def error_state_change(self, new_state: str):
        """Dispatch CAN error-state transition events to registered handlers.

        Call this when the channel's FaultConfinement state changes.
        new_state: 'error-active', 'error-passive', or 'bus-off'
        """
        from opensdv.core.errors import PASSIVE, BUS_OFF
        if new_state == PASSIVE:
            for fn in list(api.REGISTRY.error_passives):
                self._timed("on_errorPassive", fn)
        elif new_state == BUS_OFF:
            for fn in list(api.REGISTRY.bus_offs):
                self._timed("on_busOff", fn)
        for fn in list(api.REGISTRY.chip_states):
            self._timed("on_chipState", fn, new_state)

    def key_press(self, ch):
        """Dispatch a key-press event to registered on key handlers."""
        for key_spec, fn in list(api.REGISTRY.keys):
            if key_spec is None or key_spec == ch:
                self._timed(f"on_key({ch!r})", fn, ch)

    def stop(self, *_):
        self.running = False


def load_script(path):
    spec = importlib.util.spec_from_file_location("opensdv_user_script", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(argv=None):
    p = argparse.ArgumentParser(prog="opensdv.scripting.runner")
    p.add_argument("--script", required=True)
    p.add_argument("--channel", default="vcan0")
    p.add_argument("--platform", default="http://127.0.0.1:9000")
    p.add_argument("--database", default=None, help="path to a DBC file for signal names")
    p.add_argument("--budget-ms", type=float, default=10.0)
    args = p.parse_args(argv)
    database = open(args.database).read() if args.database else None
    runner = Runner(args.channel, args.platform, database, args.budget_ms)
    api._bind(runner)
    signal.signal(signal.SIGTERM, runner.stop)
    signal.signal(signal.SIGINT, runner.stop)
    try:
        load_script(args.script)
    except Exception as e:
        runner.log(f"script failed to load: {type(e).__name__}: {e}", "ERROR")
        return 2
    runner.serve()
    return 0


if __name__ == "__main__":
    sys.exit(main())
