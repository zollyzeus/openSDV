# FMU Export for openSDV vECUs (FMI 2.0 and FMI 3.0)

## Status and correction

An earlier version of this exporter was marked "Done" in the project's status notes.
That was wrong. The old exporter wrote a ZIP with a hand-written `modelDescription.xml`, a
loose `opensdv_fmu.py`, and a `<SourceFiles>` element. No FMI tool can load that package. A
real FMI 2.0 Co-Simulation FMU needs a compiled shared library (`binaries/<platform>/*.so`
or `.dll`) that implements the `fmi2*` C ABI. The old package had none, and the FMPy tests in
`test_fmu.py` had always skipped on this host, so the bug was not caught. This version
replaces the packaging entirely.

The current exporter produces real FMUs:

- **FMI 2.0** (default): built with `pythonfmu` 0.7.0.
- **FMI 3.0**: built with `pythonfmu3` 0.3.4 (`?fmi_version=3.0`).

Both are checked by FMPy against a running Renode vECU (see [Testing](#testing)).

## How it works

`opensdv/targets/fmu.py` writes a Python model file that subclasses `Fmi2Slave` (or
`Fmi3Slave`), then runs `python -m pythonfmu build` (or `python -m pythonfmu3 build`) on it.
The builder produces `modelDescription.xml` and the platform binaries. The exporter then adds
`documentation/README.md` to the package.

The model does not hold vECU state. Its base URL and vECU id are written into the model at
export time. Each co-simulation step calls back into the live openSDV REST API with
`urllib.request` (standard library only):

| FMI event | REST call |
|---|---|
| enter initialization | `POST /api/v1/vecu/<id>/time` with `{"mode": "paused"}` |
| exit initialization | `GET /api/v1/vecu/<id>/time`, `GET .../vars/<name>` for each output, `GET /api/v1/can/trace` to start CAN tracking |
| `doStep` | `PUT .../vars/<name>` for each changed input, `POST /api/v1/can/send` for new `can_tx` frames, `POST .../time/step`, then `GET .../vars/<name>` for each output and `GET /api/v1/can/trace` for `can_rx` |

So the FMU works only while the openSDV server it was exported from is running and the vECU
still exists. The server address is the one the export request came in on (`request.host_url`),
or `OPENSDV_URL` when the exporter is used from Python.

## Usage

### REST API

```bash
# Variables and the FMI version the list is for (default 2.0)
curl "http://127.0.0.1:9000/api/v1/vecu/<id>/fmu/variables?fmi_version=3.0"

# Export (default FMI 2.0); the response is the .fmu file
curl -o vecu.fmu -X POST "http://127.0.0.1:9000/api/v1/vecu/<id>/export/fmu?fmi_version=2.0"
```

`fmi_version` accepts `2.0` or `3.0`. Anything else returns HTTP 400.

### Python

```python
from opensdv.targets.fmu import FmuExporter
from opensdv.web.api_platform import manager

exporter = FmuExporter(ecu, manager, base_url="http://127.0.0.1:9000", fmi_version="2.0")
open("vecu.fmu", "wb").write(exporter.export())
```

### Loading in FMPy

```python
import fmpy

result = fmpy.simulate_fmu("vecu.fmu", start_time=0.0, stop_time=1.0,
                           step_size=0.01, output_interval=0.01,
                           output=["virtual_time_s", "tick_count"])
```

`output_interval` matters: FMPy otherwise uses the FMU's DefaultExperiment step, which can be
much smaller than the step you asked for.

For step-by-step control, use `fmpy.instantiate_fmu` and `doStep`. The test file
`opensdv/tests/test_fmu.py` has working examples for both FMI versions.

### Simulink and OpenModelica

Both tools import standard FMI 2.0 Co-Simulation FMUs. Use the FMU as a Co-Simulation FMU
block. This has not been verified in those tools on this host. Only FMPy has been run.

## Variables

Variables come from the vECU's A2L file and its ELF symbols:

| Source | Direction | Notes |
|---|---|---|
| A2L `CHARACTERISTIC` | input | Written to the vECU when it changes (`PUT`). |
| A2L `MEASUREMENT` | output | Read after each step (`GET`). |
| ELF symbol not in A2L, 1-8 bytes | output | Read as `u32` unless an A2L entry gives the type. |
| `can_tx` | input (String) | CAN frames to send. See [CAN passthrough](#can-frame-passthrough). |
| `can_rx` | output (String) | CAN frames received during the last step. |
| `virtual_time_s` | output (Real) | The vECU's absolute virtual time. Read at exit of initialization, updated after each step. |

Type mapping:

| openSDV type | FMI 2.0 | FMI 3.0 |
|---|---|---|
| `u8`, `u16`, `i8`, `i16`, `i32` | Integer (32-bit) | Int32 |
| `u32`, `i64` | Real (exact up to 2^53) | Int64 |
| `u64` | Real (exact up to 2^53) | UInt64 |
| `f32`, `f64` | Real | Float64 |

`pythonfmu3` has no Int8, UInt8, Int16 or UInt16 types, so FMI 3.0 exports those as Int32.

## CAN frame passthrough

The old exporter had no bus traffic at all, so this capability is new.

FMI 3.0 has native Binary variables and Clocks for bus frames. The packaging library used here
(`pythonfmu3`) does not expose either, so CAN traffic is carried as **String variables** in
both FMI versions. This is a substitute for the native mechanism. It is not the same thing.

- `can_tx` (input String): one or more frames separated by `;`, each `ID#DATA`, with ID in hex
  and DATA as an even-length hex string. Example: `123#0102030405060708`.
  A frame is sent when the text of `can_tx` changes, so setting the same text again sends
  nothing. The bus channel is `OPENSDV_FMU_CAN_CHANNEL`, default `vcan0`.
- `can_rx` (output String): frames received on that channel during the last step, in the same
  format and separated by `;`. Empty when nothing arrived.

Limits:

- At most 500 frames are fetched per step (the newest). Larger bursts lose the older ones.
- The bus records the FMU's own transmissions, so a frame sent through `can_tx` shows up in
  `can_rx` on a later step.
- Frames carry no timestamps inside the FMU. Timing is by step.
- Only classic CAN (up to 8 bytes) is passed through. CAN FD is not.

## Limitations

- **Works only while the openSDV server is up.** Each step is an HTTP call, so FMU step rate
  is limited by REST latency. The FMU is not a standalone model of the vECU.
- **Not verified in Simulink or OpenModelica.** The FMUs are standard FMI packages, but only
  FMPy has run them here.
- **Platform binaries are per-host.** pythonfmu builds for the platforms it supports. The
  package on this host contains `linux64` and `win64` binaries.
- **Not tested with a real Vector vVIRTUALtarget or CANoe.** The feature comparison
  is about coverage, not interoperability.
- **Not a vVIRTUALtarget-compatible FMU.** It does not use FMI 3.0 Binary or Clock variables,
  and its CAN passthrough differs in format from `ls-bus`.
- **Ethernet and LS-XCP traffic is not passed through.** Only CAN is.
- **Unique model name per export.** Each export gets a suffix (`vecu_<name>_<8 hex>`), so two
  exports with the same name do not share an embedded Python module. This is deliberate.

## Testing

`opensdv/tests/test_fmu.py` runs against a real Renode vECU and a live Flask server (served on
a real port with `make_server`). The round-trip tests load the built FMU with FMPy and step it
through the REST callbacks:

- FMI 2.0 and FMI 3.0 packages are real FMUs (FMPy reads a valid model description, and the
  binaries are present).
- Output: a value written into vECU memory is read through the FMU after initialization and
  after a step.
- Input: a value set on the FMU reaches the vECU on the next step (verified with a REST read
  of the vECU variable).
- Time: after one 0.1 s step, `virtual_time_s` matches the vECU's clock to 1 ms.
- `fmpy.simulate_fmu` co-simulates both versions over several steps, and virtual time advances.
- CAN passthrough, both directions, on `vcan0`: a `can_tx` frame appears on the bus, and a bus
  frame appears in `can_rx`.
- REST: `fmi_version` selection and rejection of unknown versions.

The round-trip, simulate and CAN tests skip with a printed reason when Renode, FMPy, pythonfmu,
pythonfmu3 or `vcan0` is missing. On the host where this was built, all were present and all
tests ran, with none skipped.

Run them with:

```bash
python3 -m pytest opensdv/tests/test_fmu.py -v
```

## Troubleshooting

### `ModuleNotFoundError: pythonfmu` or `pythonfmu3` on export

Both are required runtime dependencies for export. Install them with
`pip3 install -r requirements-opensdv.txt`.

### The FMU loads but reads zeros

The vECU is not running, or its time is not paused. Start the vECU and check that
`/api/v1/vecu/<id>/time` answers. The FMU pauses it on entering initialization.

### Connection refused during a step

The openSDV server the FMU was exported from has stopped, or the export was made against a
different host. Re-export from the running server, or pass `base_url` explicitly.

## Technical details

- **Standard:** FMI 2.0 Co-Simulation, or FMI 3.0 Co-Simulation.
- **Packaging:** `pythonfmu` 0.7.0 (FMI 2.0), `pythonfmu3` 0.3.4 (FMI 3.0).
- **Model class:** one class per export, named after the model identifier.
- **Callback transport:** `urllib.request` with a 10 s timeout per request.
- **Errors:** a failed step returns an error status to the master. The message is kept in the
  model's `last_error` attribute.
