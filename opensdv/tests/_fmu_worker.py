"""Runs FMPy against a built FMU in its own process, one scenario per invocation.

FMPy's `instantiate_fmu` dlopens the FMU's compiled shared library, which (for a pythonfmu/
pythonfmu3 FMU) embeds its own CPython interpreter. Doing that inside the pytest process itself
corrupts the host interpreter's heap at shutdown ("corrupted double-linked list"), reproduced
consistently after a full suite run that exercises several FMU instances. Isolating every real
FMPy load into its own disposable process avoids that: whatever the embedded interpreter does to
its own process's memory at exit no longer touches the process running the test suite.

Usage: python3 -m opensdv.tests._fmu_worker <scenario> <json-args>
Prints one line "RESULT:<json>" to stdout (the same convention opensdv.testing.unit_runner uses
for subprocess results) and exits 0 on success, 1 with "ERROR:<message>" on failure.
"""
import json
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import fmpy


def _http(base, method, path, body=None):
    import os
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    token = os.environ.get("OPENSDV_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(base + path, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read() or b"{}")


class _Fmu:
    """Thin wrapper over an FMPy instance, picking the right getter/setter per variable type so
    FMI 3.0 Int64 variables aren't read as Float64 (and FMI 2.0 Integer as Real)."""

    def __init__(self, path, fmi_version):
        self.fmi3 = fmi_version == "3.0"
        self.md = fmpy.read_model_description(str(path))
        self.vr = {v.name: v.valueReference for v in self.md.modelVariables}
        self.types = {v.name: v.type for v in self.md.modelVariables}
        self.unzipdir = tempfile.mkdtemp(prefix="fmu_worker_")
        fmpy.extract(str(path), self.unzipdir)
        self.inst = fmpy.instantiate_fmu(self.unzipdir, self.md, fmi_type="CoSimulation")

    def init(self):
        if self.fmi3:
            self.inst.enterInitializationMode()
        else:
            self.inst.setupExperiment(startTime=0.0)
            self.inst.enterInitializationMode()
        self.inst.exitInitializationMode()

    def _accessor(self, name, prefix):
        return getattr(self.inst, prefix + self.types[name])

    def get_real(self, name):
        return float(self._accessor(name, "get")([self.vr[name]])[0])

    def set_real(self, name, value):
        integer = self.types[name] in ("Integer", "Int32", "Int64", "UInt64")
        self._accessor(name, "set")([self.vr[name]], [int(value) if integer else float(value)])

    def get_str(self, name):
        value = self.inst.getString([self.vr[name]])[0]
        return value.decode() if isinstance(value, bytes) else value

    def set_str(self, name, value):
        self.inst.setString([self.vr[name]], [value])

    def step(self, t, dt):
        self.inst.doStep(t, dt)

    def close(self):
        self.inst.terminate()
        self.inst.freeInstance()


def _round_trip(args):
    fmu = _Fmu(args["path"], args["fmi_version"])
    try:
        fmu.init()
        out = {"probe_out_after_init": fmu.get_real("probe_out")}
        t0 = _http(args["live_url"], "GET", f"/api/v1/vecu/{args['ecu_id']}/time")["virtual_time_s"]
        fmu.set_real("setpoint_in", args["setpoint_value"])
        fmu.step(0.0, 0.1)
        out["virtual_time_after_step"] = fmu.get_real("virtual_time_s")
        out["t0"] = t0
        if "probe_out_second_value" in args:
            out["probe_out_after_second_step_placeholder"] = True  # caller re-checks via REST, not here
        return out
    finally:
        fmu.close()


def _simulate_full_run(args):
    result = fmpy.simulate_fmu(args["path"], start_time=0.0, stop_time=args["stop_time"],
                               step_size=args["step_size"], output_interval=args["step_size"],
                               output=["virtual_time_s"])
    return {"times": [float(x) for x in result["virtual_time_s"]]}


def _can_passthrough(args):
    fmu = _Fmu(args["path"], args["fmi_version"])
    try:
        fmu.init()
        t = 0.0
        fmu.set_str("can_tx", args["tx_frame"])
        fmu.step(t, 0.05)
        t += 0.05

        def frame_strings():
            msgs = _http(args["live_url"], "GET", "/api/v1/can/trace?limit=500")["messages"]
            return {f"{m['id']:X}#{m['data']}" for m in msgs}

        deadline = time.time() + 5
        tx_seen = False
        while time.time() < deadline:
            if args["tx_frame"] in frame_strings():
                tx_seen = True
                break
            time.sleep(0.1)

        _http(args["live_url"], "POST", "/api/v1/can/send", {"id": args["rx_id"], "data": args["rx_data"]})
        rx_seen, seen_str = False, ""
        deadline = time.time() + 5
        while time.time() < deadline:
            fmu.step(t, 0.05)
            t += 0.05
            seen_str = fmu.get_str("can_rx")
            if args["rx_frame"] in seen_str:
                rx_seen = True
                break
            time.sleep(0.1)
        return {"tx_seen": tx_seen, "rx_seen": rx_seen, "can_rx_last": seen_str}
    finally:
        fmu.close()


SCENARIOS = {"round_trip": _round_trip, "simulate_full_run": _simulate_full_run,
            "can_passthrough": _can_passthrough}


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in SCENARIOS:
        print(f"ERROR:usage: python3 -m opensdv.tests._fmu_worker <{'|'.join(SCENARIOS)}> <json-args>",
              file=sys.stderr)
        raise SystemExit(2)
    args = json.loads(sys.argv[2])
    try:
        result = SCENARIOS[sys.argv[1]](args)
        print("RESULT:" + json.dumps(result))
    except Exception as e:
        print(f"ERROR:{type(e).__name__}: {e}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
