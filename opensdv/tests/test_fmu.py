"""FMU export tests for vECUs (FMI 2.0 and FMI 3.0 co-simulation).

Structure tests check the generated package with FMPy's model-description reader (lightweight
XML parsing, no native code loaded) in-process. The round-trip tests load the exported FMU with
real FMPy, step it against a running Renode vECU through a live openSDV server (a real HTTP
callback), and check values in both directions, including CAN frame passthrough on vcan0 - but
they do this through `_fmu_worker.py`, run as a subprocess, not in-process.

Why a subprocess: FMPy's `instantiate_fmu` dlopens the FMU's compiled shared library, which for a
pythonfmu/pythonfmu3 FMU embeds its own CPython interpreter. Loading that inside the pytest
process corrupts the host interpreter's heap at shutdown - reproduced consistently as
"corrupted double-linked list" after a full suite run exercising several FMU instances, even
though every individual test passed. Isolating each real FMPy load into its own process avoids
that entirely: whatever the embedded interpreter does to its own process's memory at exit never
touches the process running the test suite.

The round-trip tests need: Renode, FMPy (`pip3 install fmpy`), pythonfmu (FMI 2.0) and
pythonfmu3 (FMI 3.0). Without them they skip, and the reason is printed.
"""
import io
import json
import os
import struct
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

import pytest
from werkzeug.serving import make_server

from opensdv import PROJECT_ROOT
from opensdv.config import find_renode
from opensdv.targets.fmu import FmuExporter

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "stm32f4_hello" / "stm32f4_hello.elf"

try:
    import fmpy
    HAS_FMPY = True
except ImportError:
    HAS_FMPY = False

try:
    import pythonfmu  # noqa: F401
    HAS_PYTHONFMU = True
except ImportError:
    HAS_PYTHONFMU = False

try:
    import pythonfmu3  # noqa: F401
    HAS_PYTHONFMU3 = True
except ImportError:
    HAS_PYTHONFMU3 = False

requires_renode = pytest.mark.skipif(find_renode() is None, reason="Renode not installed")
requires_fmpy = pytest.mark.skipif(not HAS_FMPY, reason="FMPy not installed (pip3 install fmpy)")
requires_fmi2 = pytest.mark.skipif(not HAS_PYTHONFMU, reason="pythonfmu not installed (pip3 install pythonfmu)")
requires_fmi3 = pytest.mark.skipif(not HAS_PYTHONFMU3, reason="pythonfmu3 not installed (pip3 install pythonfmu3)")
requires_vcan = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")

# A2L with one MEASUREMENT (output) and one CHARACTERISTIC (input) at fixed RAM addresses.
OUTPUT_ADDR = 0x20000200
INPUT_ADDR = 0x20000210
A2L_TEXT = f"""
/begin MEASUREMENT probe_out "" ULONG ECU_ADDRESS 0x{OUTPUT_ADDR:X} /end MEASUREMENT
/begin CHARACTERISTIC setpoint_in "" VALUE 0x{INPUT_ADDR:X} DATATYPE ULONG /end CHARACTERISTIC
"""


@pytest.fixture
def started_mcu():
    """Start a Renode vECU and wait for its boot marker."""
    from opensdv.web.api_platform import manager
    binary = manager.store.add("stm32f4_hello.elf", SAMPLE.read_bytes())
    ecu = manager.create("FmuTestMCU", "MCU", binary["id"])
    manager.start(ecu.id)
    deadline = time.time() + 20
    while time.time() < deadline and "OPENSDV_VECU_BOOT_OK" not in "\n".join(
        l["text"] for l in ecu.uart.tail(50)
    ):
        time.sleep(0.2)
    yield ecu
    manager.stop(ecu.id)


@pytest.fixture
def live_url():
    """Serve the openSDV app on a real port and record CAN traffic, as the FMU callbacks need."""
    from opensdv.web.app import create_app
    from opensdv.runtime import trace
    app = create_app()
    trace.start()
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    trace.stop()


def _http(base, method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read() or b"{}")


def _export(ecu, base_url, fmi_version, tmp_path):
    from opensdv.web.api_platform import manager
    exporter = FmuExporter(ecu, manager, base_url=base_url, fmi_version=fmi_version)
    path = tmp_path / f"{exporter.model_name}_{fmi_version}.fmu"
    path.write_bytes(exporter.export())
    return path, exporter


def _run_worker(scenario, args, timeout=30):
    """Run one FMPy scenario in a fresh subprocess (see the module docstring for why) and return
    its result dict. Raises AssertionError with the worker's stderr on failure, so a broken
    scenario still gives a readable pytest failure."""
    proc = subprocess.run([sys.executable, "-m", "opensdv.tests._fmu_worker", scenario, json.dumps(args)],
                          capture_output=True, text=True, timeout=timeout, cwd=str(PROJECT_ROOT))
    line = next((l for l in proc.stdout.splitlines() if l.startswith("RESULT:")), None)
    assert line is not None, f"worker produced no RESULT line (exit {proc.returncode}):\n{proc.stderr}"
    return json.loads(line[len("RESULT:"):])


# ---- structure: packages must be real FMUs, not hand-written ZIPs ------------------------

@requires_renode
@requires_fmi2
def test_fmi2_export_is_a_real_fmu(started_mcu, live_url, tmp_path):
    path, exporter = _export(started_mcu, live_url, "2.0", tmp_path)
    md = fmpy.read_model_description(str(path))
    assert md.fmiVersion == "2.0"
    assert md.modelName == exporter.model_name
    assert md.coSimulation is not None
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        assert any(n.startswith("binaries/") and n.endswith((".so", ".dll")) for n in names)
        assert "documentation/README.md" in names


@requires_renode
@requires_fmi3
def test_fmi3_export_is_a_real_fmu(started_mcu, live_url, tmp_path):
    path, exporter = _export(started_mcu, live_url, "3.0", tmp_path)
    md = fmpy.read_model_description(str(path))
    assert md.fmiVersion == "3.0"
    assert md.modelName == exporter.model_name
    assert md.coSimulation is not None
    with zipfile.ZipFile(path) as zf:
        assert any(n.startswith("binaries/") and n.endswith((".so", ".dll")) for n in zf.namelist())


@requires_renode
@requires_fmi2
def test_fmi2_variables_and_can_passthrough_are_described(started_mcu, live_url, tmp_path):
    from opensdv.web.api_platform import manager
    manager.load_a2l(started_mcu.id, A2L_TEXT)
    path, _ = _export(started_mcu, live_url, "2.0", tmp_path)
    md = fmpy.read_model_description(str(path))
    by_name = {v.name: v for v in md.modelVariables}
    assert by_name["probe_out"].causality == "output"
    assert by_name["setpoint_in"].causality == "input"
    assert by_name["can_tx"].causality == "input"
    assert by_name["can_tx"].type.__class__.__name__ == "String" or "String" in str(by_name["can_tx"].type)
    assert by_name["can_rx"].causality == "output"
    assert "virtual_time_s" in by_name


# ---- round trips: FMPy against a running vECU --------------------------------------------

@requires_renode
@requires_fmpy
@requires_fmi2
def test_fmi2_round_trip_with_running_vecu(started_mcu, live_url, tmp_path):
    from opensdv.web.api_platform import manager
    manager.load_a2l(started_mcu.id, A2L_TEXT)
    manager.set_time(started_mcu.id, "paused")
    ecu, target = manager._memory_target(started_mcu.id)
    target.write_memory(OUTPUT_ADDR, struct.pack("<I", 777))

    path, _ = _export(started_mcu, live_url, "2.0", tmp_path)
    result = _run_worker("round_trip", {"path": str(path), "fmi_version": "2.0",
                                        "live_url": live_url, "ecu_id": started_mcu.id,
                                        "setpoint_value": 4242})
    # Output: value written in the vECU memory is visible through the FMU after init.
    assert result["probe_out_after_init"] == 777.0
    # Input: a value the worker's FMU set reaches the real vECU on the next step.
    assert manager.read_variable(started_mcu.id, "setpoint_in")["value"] == 4242
    assert result["virtual_time_after_step"] == pytest.approx(result["t0"] + 0.1, abs=1e-3)


@requires_renode
@requires_fmpy
@requires_fmi3
def test_fmi3_round_trip_with_running_vecu(started_mcu, live_url, tmp_path):
    from opensdv.web.api_platform import manager
    manager.load_a2l(started_mcu.id, A2L_TEXT)
    manager.set_time(started_mcu.id, "paused")
    ecu, target = manager._memory_target(started_mcu.id)
    target.write_memory(OUTPUT_ADDR, struct.pack("<I", 555))

    path, _ = _export(started_mcu, live_url, "3.0", tmp_path)
    result = _run_worker("round_trip", {"path": str(path), "fmi_version": "3.0",
                                        "live_url": live_url, "ecu_id": started_mcu.id,
                                        "setpoint_value": 1234})
    assert result["probe_out_after_init"] == 555.0
    assert manager.read_variable(started_mcu.id, "setpoint_in")["value"] == 1234


@requires_renode
@requires_fmpy
@requires_fmi2
def test_fmi2_simulate_fmu_full_run(started_mcu, live_url, tmp_path):
    """FMPy's own co-simulation driver: time must advance through the vECU for each step."""
    path, _ = _export(started_mcu, live_url, "2.0", tmp_path)
    result = _run_worker("simulate_full_run", {"path": str(path), "stop_time": 0.5, "step_size": 0.1})
    times = result["times"]
    assert len(times) >= 5
    assert all(b > a for a, b in zip(times, times[1:]))
    assert times[-1] - times[0] == pytest.approx(0.5, abs=0.02)


@requires_renode
@requires_fmpy
@requires_fmi3
def test_fmi3_simulate_fmu_full_run(started_mcu, live_url, tmp_path):
    path, _ = _export(started_mcu, live_url, "3.0", tmp_path)
    result = _run_worker("simulate_full_run", {"path": str(path), "stop_time": 0.5, "step_size": 0.1})
    times = result["times"]
    assert len(times) >= 5
    assert all(b > a for a, b in zip(times, times[1:]))
    assert times[-1] - times[0] == pytest.approx(0.5, abs=0.02)


@requires_renode
@requires_fmpy
@requires_fmi2
@requires_vcan
def test_fmi2_can_passthrough_both_directions(started_mcu, live_url, tmp_path):
    """can_tx -> bus and bus -> can_rx, through a real FMPy step loop on vcan0."""
    path, _ = _export(started_mcu, live_url, "2.0", tmp_path)
    result = _run_worker("can_passthrough", {"path": str(path), "fmi_version": "2.0",
                                             "live_url": live_url, "tx_frame": "123#0102030405060708",
                                             "rx_id": 0x456, "rx_data": "aabb", "rx_frame": "456#aabb"},
                         timeout=30)
    assert result["tx_seen"], "FMU's can_tx frame never appeared on the bus"
    assert result["rx_seen"], f"bus frame never appeared on can_rx (last seen: {result['can_rx_last']!r})"


# ---- REST surface ------------------------------------------------------------------------

@requires_renode
def test_fmu_rest_endpoints_select_fmi_version(started_mcu):
    from opensdv.web.app import create_app
    client = create_app().test_client()

    response = client.get(f"/api/v1/vecu/{started_mcu.id}/fmu/variables?fmi_version=3.0")
    assert response.status_code == 200
    data = response.get_json()
    assert data["fmi_version"] == "3.0"
    names = {v["name"] for v in data["variables"]}
    assert {"can_tx", "can_rx"} <= names

    assert client.get(f"/api/v1/vecu/{started_mcu.id}/fmu/variables?fmi_version=9").status_code == 400
    assert client.post(f"/api/v1/vecu/{started_mcu.id}/export/fmu?fmi_version=9").status_code == 400


@requires_renode
@requires_fmi2
def test_fmu_export_via_rest_api_returns_fmi2_by_default(started_mcu):
    from opensdv.web.app import create_app
    client = create_app().test_client()
    response = client.post(f"/api/v1/vecu/{started_mcu.id}/export/fmu")
    assert response.status_code == 200
    assert response.content_type == "application/zip"
    with zipfile.ZipFile(io.BytesIO(response.data)) as zf:
        assert "modelDescription.xml" in zf.namelist()
        assert 'fmiVersion="2.0"' in zf.read("modelDescription.xml").decode()


# ---- pure unit tests (no Renode needed) --------------------------------------------------

def test_fmu_model_name_sanitization():
    from opensdv.web.api_platform import manager
    manager.store.add("test.bin", b"\x00" * 100)
    binary = manager.store.list()[0]
    ecu = manager.create("My Test ECU", "MCU", binary["id"])
    exporter = FmuExporter(ecu, manager)
    assert " " not in exporter.model_name
    assert "My_Test_ECU" in exporter.model_name


def test_fmu_guid_is_unique():
    from opensdv.web.api_platform import manager
    manager.store.add("test.bin", b"\x00" * 100)
    binary = manager.store.list()[0]
    ecu1 = manager.create("ECU1", "MCU", binary["id"])
    ecu2 = manager.create("ECU2", "MCU", binary["id"])
    assert FmuExporter(ecu1, manager).guid != FmuExporter(ecu2, manager).guid


def test_unsupported_fmi_version_is_rejected():
    from opensdv.web.api_platform import manager
    manager.store.add("test.bin", b"\x00" * 100)
    binary = manager.store.list()[0]
    ecu = manager.create("BadVersion", "MCU", binary["id"])
    with pytest.raises(ValueError):
        FmuExporter(ecu, manager, fmi_version="1.0")


def test_lsbus_encode_decode_round_trips():
    """ls-bus CAN frame encode/decode is idempotent for valid frames."""
    from opensdv.targets.fmu import _lsbus_encode, _lsbus_decode
    frames = "123#0102030405060708;7FF#aabb"
    blob = _lsbus_encode(frames)
    assert isinstance(blob, bytes) and len(blob) > 0
    rt = _lsbus_decode(blob)
    assert "123#0102030405060708" in rt
    assert "7ff#aabb" in rt.lower()


def test_lsbus_encode_empty_and_garbage():
    """ls-bus helpers handle empty input and malformed frames without crashing."""
    from opensdv.targets.fmu import _lsbus_encode, _lsbus_decode
    assert _lsbus_encode("") == b""
    assert _lsbus_encode("notaframe") == b""
    assert _lsbus_decode(b"") == ""
    assert _lsbus_decode(b"\x99\x01") == ""  # truncated, no crash


def test_fmi3_lsbus_variables_when_cmake_available():
    """FMI 3.0 exporter adds Binary+Clock vars when CMake is present."""
    from opensdv.targets.fmu import FmuExporter, _lsbus_cmake_available
    from opensdv.web.api_platform import manager
    if not _lsbus_cmake_available():
        pytest.skip("CMake not available — ls-bus path not active")
    manager.store.add("test.bin", b"\x00" * 100)
    binary = manager.store.list()[0]
    ecu = manager.create("LsBusTest", "MCU", binary["id"])
    exp = FmuExporter(ecu, manager, fmi_version="3.0")
    assert exp._use_lsbus
    kinds = {v["kind"] for v in exp.variables}
    assert "CAN" in kinds and "CAN_CLK" in kinds
    # modelDescription.xml should declare Binary and Clock elements
    xml = exp._generate_lsbus_model_description()
    assert 'Binary' in xml
    assert 'Clock' in xml
    assert 'application/x-automotive-bus' in xml


def test_fmi3_string_fallback_when_cmake_missing(monkeypatch):
    """FMI 3.0 falls back to String CAN vars when CMake is unavailable."""
    from opensdv.targets import fmu as fmu_mod
    from opensdv.web.api_platform import manager
    monkeypatch.setattr(fmu_mod, "_lsbus_cmake_available", lambda: False)
    manager.store.add("test.bin", b"\x00" * 100)
    binary = manager.store.list()[0]
    ecu = manager.create("StringFallback", "MCU", binary["id"])
    exp = fmu_mod.FmuExporter(ecu, manager, fmi_version="3.0")
    assert not exp._use_lsbus
    can_vars = [v for v in exp.variables if v["kind"] == "CAN"]
    assert all(v["type"] == "string" for v in can_vars)
