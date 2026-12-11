"""FMU exporter for vECUs (FMI 2.0 and FMI 3.0 co-simulation).

The exporter writes a small Python model class that subclasses ``Fmi2Slave``
(package ``pythonfmu``) or ``Fmi3Slave`` (package ``pythonfmu3``), builds it into a
genuine FMU with ``python -m pythonfmu build`` / ``python -m pythonfmu3 build``, and
appends a README to the package. Those builders produce ``modelDescription.xml`` and a
compiled FMI C-API shim, so the result is a real FMU that FMPy and other FMI tools load.

The generated model does not embed any vECU state. At co-simulation time it calls back
into the live openSDV REST API with ``urllib.request``:

- ``POST /api/v1/vecu/<id>/time`` (pause the vECU on entering initialization)
- ``PUT/GET /api/v1/vecu/<id>/vars/<name>`` (inputs are written, outputs are read)
- ``POST /api/v1/vecu/<id>/time/step`` (advance virtual time by the master's step size)
- ``POST /api/v1/can/send`` and ``GET /api/v1/can/trace`` (CAN frame passthrough)

FMI 2.0 CAN passthrough uses String variables (``can_tx``/``can_rx`` as ``id#hex``
semicolon-separated frames). FMI 3.0 uses proper ``Binary`` and ``Clock`` variables
per the FMI-LS-BUS spec when CMake and g++ are available at export time (detected via
``_lsbus_cmake_available()``); it falls back to the String representation otherwise.
The ls-bus path rebuilds the C shim from the pythonfmu3 sources with Binary/Clock
delegations added — the standard pre-built binary has these as NOT_IMPLEMENTED stubs.
"""
import io
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import uuid
import zipfile
from datetime import datetime
from pathlib import Path

SUPPORTED_FMI_VERSIONS = ("2.0", "3.0")
DEFAULT_FMI_VERSION = "2.0"
DEFAULT_CAN_CHANNEL = "vcan0"

# FMI type selection per exported variable. FMI 2.0 Integer is 32-bit, so wider
# unsigned/64-bit integers are exported as Real (exact up to 2**53). FMI 3.0 has
# Int32/Int64/UInt64 natively, so the mapping is tighter.
_FMI2_TYPES = {
    "f32": "real", "f64": "real", "u32": "real", "u64": "real", "i64": "real",
    "u8": "integer", "u16": "integer", "i8": "integer", "i16": "integer", "i32": "integer",
}
_FMI3_TYPES = {
    "f32": "float64", "f64": "float64",
    "u8": "int32", "u16": "int32", "i8": "int32", "i16": "int32", "i32": "int32",
    "u32": "int64", "i64": "int64", "u64": "uint64",
}

# FMI 3.0 XML element name per fmi_type
_FMI3_XML_TAG = {
    "float64": "Float64", "int32": "Int32", "int64": "Int64", "uint64": "UInt64",
    "string": "String", "binary": "Binary", "clock": "Clock",
}

# ls-bus CAN frame mimeType per FMI-LS-BUS spec
_LSBUS_MIME = "application/x-automotive-bus; type=can; protocolVersion=CAN_20_B"

# ls-bus operation type for a CAN data frame (FMI-LS-BUS §3.2.1)
_LSBUS_OP_CAN_TX = 0x01


def _lsbus_encode(frames_str):
    """Encode 'ID#DATA;...' string to ls-bus binary blob (FMI-LS-BUS §3.2.1 CAN_TRANSMIT)."""
    buf = bytearray()
    for frame in frames_str.split(";") if frames_str else []:
        frame = frame.strip()
        if not frame:
            continue
        can_id_s, _, data_hex = frame.partition("#")
        try:
            can_id = int(can_id_s, 16)
            data = bytes.fromhex(data_hex) if data_hex else b""
        except ValueError:
            continue
        dlc = min(len(data), 8)
        ide = 1 if can_id > 0x7FF else 0
        # header: op_type(1) + op_length(2LE) + id(4LE) + ide(1) + rtr(1) + dlc(1) = 10 bytes + data
        op_len = 10 + dlc
        buf += struct.pack("<BHI", _LSBUS_OP_CAN_TX, op_len, can_id)
        buf += struct.pack("BBB", ide, 0, dlc)
        buf += data[:dlc]
    return bytes(buf)


def _lsbus_decode(blob):
    """Decode ls-bus binary blob to 'ID#DATA;...' string."""
    frames, i = [], 0
    while i + 3 <= len(blob):
        op_type, op_len = struct.unpack_from("<BH", blob, i)
        if op_type == _LSBUS_OP_CAN_TX and i + op_len <= len(blob):
            can_id = struct.unpack_from("<I", blob, i + 3)[0]
            dlc = blob[i + 9] if i + 10 <= len(blob) else 0
            data = blob[i + 10: i + 10 + dlc]
            frames.append("%X#%s" % (can_id, data.hex()))
        i += op_len if op_len > 0 else 1
    return ";".join(frames)


def _lsbus_cmake_available():
    """True when CMake and a C++ compiler are present (needed to rebuild the FMI shim)."""
    try:
        subprocess.run(["cmake", "--version"], capture_output=True, timeout=5, check=True)
        subprocess.run(["c++", "--version"], capture_output=True, timeout=5, check=True)
        return True
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return False


# Shared model code (identical for both FMI versions). Tokens __X__ are substituted.
_COMMON_SOURCE = """
import json
import os
import urllib.parse
import urllib.request

BASE_URL = __BASE_URL__
ECU_ID = __ECU_ID__
CAN_CHANNEL = __CAN_CHANNEL__
VARIABLES = __VARIABLES__
INT_TYPES = ("u8", "u16", "u32", "u64", "i8", "i16", "i32", "i64")


def _http(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    token = os.environ.get("OPENSDV_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(BASE_URL + path, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read() or b"{}")


def _var_path(name, vtype=None):
    path = "/api/v1/vecu/" + str(ECU_ID) + "/vars/" + urllib.parse.quote(name, safe="")
    return path + ("?type=" + vtype if vtype else "")


def _coerce(vtype, value):
    if vtype in INT_TYPES:
        return int(round(float(value)))
    return float(value)


def _as_fmi(v, value):
    t = v["fmi_type"]
    if t == "string":
        return str(value)
    if t in ("real", "float64"):
        return float(value)
    return int(value)


def _default(v):
    return "" if v["fmi_type"] == "string" else 0


def _init_state(s):
    s._inputs = {}
    s._pushed = {}
    s._values = {}
    s._time = 0.0
    s._virtual_time = 0.0
    s._can_tx = ""
    s._can_tx_sent = ""
    s._can_rx = ""
    s._can_seq = -1
    s.last_error = ""


def _get(s, v):
    if v["kind"] == "TIME":
        return s._virtual_time
    if v["kind"] == "CAN":
        return s._can_tx if v["is_input"] else s._can_rx
    if v["is_input"]:
        return s._inputs.get(v["name"], _default(v))
    return s._values.get(v["name"], _default(v))


def _set(s, v, value):
    if v["kind"] == "CAN" and v["is_input"]:
        s._can_tx = str(value)
    elif v["is_input"]:
        s._inputs[v["name"]] = value


def _push_inputs(s):
    for v in VARIABLES:
        name = v["name"]
        if not v["is_input"] or v["kind"] == "CAN" or name not in s._inputs:
            continue
        value = s._inputs[name]
        if s._pushed.get(name) != value:
            _http("PUT", _var_path(name), {"type": v["type"], "value": _coerce(v["type"], value)})
            s._pushed[name] = value


def _read_outputs(s):
    for v in VARIABLES:
        if v["is_input"] or v["kind"] in ("CAN", "TIME"):
            continue
        s._values[v["name"]] = _http("GET", _var_path(v["name"], v["type"]))["value"]


def _trace(since):
    query = "/api/v1/can/trace?channel=" + urllib.parse.quote(CAN_CHANNEL) + "&limit=500"
    if since is not None:
        query += "&since=" + str(since)
    return _http("GET", query)["messages"]


def _seed_can(s):
    msgs = _trace(None)
    s._can_seq = msgs[-1]["seq"] if msgs else -1


def _send_can(s):
    tx = s._can_tx
    if not tx or tx == s._can_tx_sent:
        return
    for frame in tx.split(";"):
        frame = frame.strip()
        if not frame:
            continue
        can_id, _, data = frame.partition("#")
        _http("POST", "/api/v1/can/send", {"id": int(can_id, 16), "data": data, "channel": CAN_CHANNEL})
    s._can_tx_sent = tx


def _collect_can(s):
    msgs = [m for m in _trace(s._can_seq) if m["seq"] > s._can_seq]
    s._can_rx = ";".join("%X#%s" % (m["id"], m["data"]) for m in msgs)
    if msgs:
        s._can_seq = msgs[-1]["seq"]


def _enter_init(s):
    _http("POST", "/api/v1/vecu/" + str(ECU_ID) + "/time", {"mode": "paused"})


def _exit_init(s):
    s._virtual_time = float(_http("GET", "/api/v1/vecu/" + str(ECU_ID) + "/time")["virtual_time_s"])
    _read_outputs(s)
    _seed_can(s)


def _do_step(s, current_time, step_size):
    s._time = float(current_time)
    try:
        _push_inputs(s)
        _send_can(s)
        result = _http("POST", "/api/v1/vecu/" + str(ECU_ID) + "/time/step", {"seconds": float(step_size)})
        s._virtual_time = float(result.get("virtual_time_s", s._virtual_time + float(step_size)))
        _read_outputs(s)
        _collect_can(s)
        s.last_error = ""
        return True
    except Exception as exc:
        s.last_error = type(exc).__name__ + ": " + str(exc)
        return False
"""

_FMI2_CLASS = """

from pythonfmu import Fmi2Causality, Fmi2Slave, Fmi2Variability, Integer, Real, String

_CTORS = {"real": Real, "integer": Integer, "string": String}


class __MODEL_NAME__(Fmi2Slave):
    author = "openSDV"
    description = __DESCRIPTION__

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        _init_state(self)
        for v in VARIABLES:
            causality = Fmi2Causality.input if v["is_input"] else Fmi2Causality.output
            var = _CTORS[v["fmi_type"]](
                v["name"],
                causality=causality,
                variability=Fmi2Variability.discrete,
                getter=lambda v=v: _as_fmi(v, _get(self, v)),
                setter=lambda value, v=v: _set(self, v, value),
            )
            self.register_variable(var)

    def enter_initialization_mode(self):
        _enter_init(self)

    def exit_initialization_mode(self):
        _exit_init(self)

    def do_step(self, current_time, step_size):
        return _do_step(self, current_time, step_size)
"""

_FMI3_CLASS = """

from pythonfmu3 import Fmi3Causality, Fmi3Slave, Fmi3Variability, Float64, Int32, Int64, String, UInt64

_CTORS = {"float64": Float64, "int32": Int32, "int64": Int64, "uint64": UInt64, "string": String}


class __MODEL_NAME__(Fmi3Slave):
    author = "openSDV"
    description = __DESCRIPTION__

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        _init_state(self)
        self.register_variable(Float64("time", causality=Fmi3Causality.independent,
                                       variability=Fmi3Variability.continuous,
                                       getter=lambda: self._time))
        for v in VARIABLES:
            causality = Fmi3Causality.input if v["is_input"] else Fmi3Causality.output
            var = _CTORS[v["fmi_type"]](
                v["name"],
                causality=causality,
                variability=Fmi3Variability.discrete,
                getter=lambda v=v: _as_fmi(v, _get(self, v)),
                setter=lambda value, v=v: _set(self, v, value),
            )
            self.register_variable(var)

    def enter_initialization_mode(self):
        _enter_init(self)

    def exit_initialization_mode(self):
        _exit_init(self)

    def do_step(self, current_time, step_size):
        from pythonfmu3 import Fmi3StepResult
        from pythonfmu3.enums import Fmi3Status
        ok = _do_step(self, current_time, step_size)
        return Fmi3StepResult(status=Fmi3Status.ok if ok else Fmi3Status.error)
"""

# FMI 3.0 ls-bus model: uses get_binary/set_binary/get_clock methods that the patched
# C shim calls via fmi3GetBinary / fmi3SetBinary / fmi3GetClock / fmi3SetClock.
# Variables in LSBUS_CAN_VRS: {name: vr} for can_tx, can_tx_clk, can_rx, can_rx_clk.
_FMI3_LSBUS_CLASS = """

from pythonfmu3 import Fmi3Causality, Fmi3Slave, Fmi3Variability, Float64, Int32, Int64, String, UInt64

_CTORS = {"float64": Float64, "int32": Int32, "int64": Int64, "uint64": UInt64, "string": String}


class __MODEL_NAME__(Fmi3Slave):
    author = "openSDV"
    description = __DESCRIPTION__

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        _init_state(self)
        # ls-bus CAN variables are NOT registered via register_variable; they are
        # declared in the hand-crafted modelDescription.xml and handled by get_binary /
        # set_binary / get_clock.  Only scalar variables go through pythonfmu3.
        self.register_variable(Float64("time", causality=Fmi3Causality.independent,
                                       variability=Fmi3Variability.continuous,
                                       getter=lambda: self._time))
        for v in VARIABLES:
            if v["kind"] in ("CAN",):
                continue  # CAN handled via Binary/Clock, not String
            causality = Fmi3Causality.input if v["is_input"] else Fmi3Causality.output
            var = _CTORS[v["fmi_type"]](
                v["name"],
                causality=causality,
                variability=Fmi3Variability.discrete,
                getter=lambda v=v: _as_fmi(v, _get(self, v)),
                setter=lambda value, v=v: _set(self, v, value),
            )
            self.register_variable(var)

    def enter_initialization_mode(self):
        _enter_init(self)

    def exit_initialization_mode(self):
        _exit_init(self)

    def do_step(self, current_time, step_size):
        from pythonfmu3 import Fmi3StepResult
        from pythonfmu3.enums import Fmi3Status
        ok = _do_step(self, current_time, step_size)
        return Fmi3StepResult(status=Fmi3Status.ok if ok else Fmi3Status.error)

    # ---- FMI 3.0 Binary / Clock methods called by the patched C shim ----

    def get_binary(self, vrs):
        result = []
        for vr in vrs:
            if vr == LSBUS_CAN_VRS["can_rx"]:
                result.append(_lsbus_encode(self._can_rx))
            elif vr == LSBUS_CAN_VRS["can_tx"]:
                result.append(_lsbus_encode(self._can_tx))
            else:
                result.append(b"")
        return result

    def set_binary(self, vrs, values):
        for vr, val in zip(vrs, values):
            if vr == LSBUS_CAN_VRS["can_tx"]:
                self._can_tx = _lsbus_decode(val)

    def get_clock(self, vrs):
        result = []
        for vr in vrs:
            if vr == LSBUS_CAN_VRS["can_rx_clk"]:
                result.append(bool(self._can_rx))
            elif vr == LSBUS_CAN_VRS["can_tx_clk"]:
                result.append(bool(self._can_tx))
            else:
                result.append(False)
        return result

    def set_clock(self, vrs, values):
        pass  # input clock activation handled by set_binary
"""


class FmuExporter:
    """Exports a running vECU as an FMI 2.0 or FMI 3.0 co-simulation FMU."""

    def __init__(self, vecu, vecu_manager, base_url=None, fmi_version=DEFAULT_FMI_VERSION, can_channel=None):
        """
        Args:
            vecu: VirtualEcu instance to export.
            vecu_manager: VEcuManager instance (used for ELF symbol lookup).
            base_url: openSDV server base URL the FMU calls back into. Defaults to the
                OPENSDV_URL environment variable, then http://127.0.0.1:9000.
            fmi_version: "2.0" or "3.0".
            can_channel: CAN channel the can_tx/can_rx variables use (default vcan0).
        """
        if fmi_version not in SUPPORTED_FMI_VERSIONS:
            raise ValueError(f"unsupported FMI version {fmi_version!r}; use one of {SUPPORTED_FMI_VERSIONS}")
        self.vecu = vecu
        self.manager = vecu_manager
        self.fmi_version = fmi_version
        self.base_url = (base_url or os.environ.get("OPENSDV_URL", "http://127.0.0.1:9000")).rstrip("/")
        self.can_channel = can_channel or os.environ.get("OPENSDV_FMU_CAN_CHANNEL", DEFAULT_CAN_CHANNEL)
        self.guid = str(uuid.uuid4())
        # The suffix makes each export a distinct model identifier. Two FMUs with the same
        # identifier loaded into one process share the embedded Python module, so the second
        # would call back with the first one's base URL and vECU id.
        self.model_name = "vecu_" + re.sub(r"[^A-Za-z0-9_]", "_", vecu.name) + "_" + self.guid[:8]
        self.variables = []
        self._collect_variables()
        self._add_can_variables()

    # ---- variable collection ---------------------------------------------------------

    def _collect_variables(self):
        """Collect accessible variables from the vECU's A2L and ELF symbols."""
        if not self.vecu.a2l and self.vecu.target is None:
            return

        # From A2L: MEASUREMENTs (outputs) and CHARACTERISTICs (inputs)
        for name, info in self.vecu.a2l.items():
            kind = info["kind"]
            self.variables.append({
                "name": name,
                "type": info["type"],
                "kind": kind,
                "is_input": kind == "CHARACTERISTIC",
                "source": "A2L",
                "address": info["address"],
            })

        # From ELF symbols not covered by A2L: read-only outputs (1-8 bytes)
        if self.vecu.target and hasattr(self.vecu.target, "read_memory"):
            record = self.manager.store.get(self.vecu.binary_id)
            if record and record.get("format") == "ELF":
                for sym in record.get("symbols", []):
                    name = sym["name"]
                    if name not in self.vecu.a2l and 1 <= sym["size"] <= 8:
                        self.variables.append({
                            "name": name,
                            "type": "u32",  # default type for unknown symbols
                            "kind": "SYMBOL",
                            "is_input": False,
                            "source": "ELF",
                            "address": sym["address"],
                        })

    def _add_can_variables(self):
        """CAN frame passthrough variables.

        FMI 2.0: String (``id#data;...``).
        FMI 3.0 with ls-bus: Binary + Clock per FMI-LS-BUS; falls back to String if
        CMake is unavailable.  The ``lsbus`` flag on each variable marks which path to take.
        """
        src = f"CAN {self.can_channel}"
        if self.fmi_version == "3.0" and _lsbus_cmake_available():
            self.variables.append({"name": "can_tx", "type": "binary", "kind": "CAN", "is_input": True,
                                   "source": src, "address": None, "lsbus": True})
            self.variables.append({"name": "can_tx_clk", "type": "clock", "kind": "CAN_CLK", "is_input": True,
                                   "source": src, "address": None, "lsbus": True})
            self.variables.append({"name": "can_rx", "type": "binary", "kind": "CAN", "is_input": False,
                                   "source": src, "address": None, "lsbus": True})
            self.variables.append({"name": "can_rx_clk", "type": "clock", "kind": "CAN_CLK", "is_input": False,
                                   "source": src, "address": None, "lsbus": True})
        else:
            self.variables.append({"name": "can_tx", "type": "string", "kind": "CAN", "is_input": True,
                                   "source": src, "address": None, "lsbus": False})
            self.variables.append({"name": "can_rx", "type": "string", "kind": "CAN", "is_input": False,
                                   "source": src, "address": None, "lsbus": False})

    @property
    def _use_lsbus(self):
        return any(v.get("lsbus") for v in self.variables)

    def _fmi_type(self, v):
        if v["kind"] in ("CAN", "CAN_CLK"):
            return v.get("type", "string")
        if v["kind"] == "TIME":
            return "real" if self.fmi_version == "2.0" else "float64"
        table = _FMI2_TYPES if self.fmi_version == "2.0" else _FMI3_TYPES
        default = "real" if self.fmi_version == "2.0" else "float64"
        return table.get(v["type"], default)

    # ---- packaging ---------------------------------------------------------------------

    def export(self) -> bytes:
        """Build and return the FMU (a ZIP package) as bytes."""
        if self._use_lsbus:
            return self._export_lsbus()
        source = self._generate_model_source()
        fmu_bytes = self._build(source)
        return self._add_documentation(fmu_bytes)

    def _generate_model_source(self) -> str:
        entries = [
            {"name": v["name"], "type": v["type"] or "u32", "kind": v["kind"],
             "is_input": bool(v["is_input"]), "fmi_type": self._fmi_type(v)}
            for v in self.variables
        ]
        entries.append({"name": "virtual_time_s", "type": "", "kind": "TIME",
                        "is_input": False, "fmi_type": self._fmi_type({"kind": "TIME"})})
        class_src = _FMI2_CLASS if self.fmi_version == "2.0" else _FMI3_CLASS
        description = f"openSDV vECU {self.vecu.name} (FMI {self.fmi_version} co-simulation export)"
        source = _COMMON_SOURCE + class_src
        return (source
                .replace("__MODEL_NAME__", self.model_name)
                .replace("__DESCRIPTION__", repr(description))
                .replace("__BASE_URL__", repr(self.base_url))
                .replace("__ECU_ID__", repr(self.vecu.id))
                .replace("__CAN_CHANNEL__", repr(self.can_channel))
                .replace("__VARIABLES__", repr(entries)))

    def _build(self, source: str) -> bytes:
        """Run the pythonfmu (FMI 2.0) or pythonfmu3 (FMI 3.0) builder on the model source."""
        module = "pythonfmu" if self.fmi_version == "2.0" else "pythonfmu3"
        with tempfile.TemporaryDirectory(prefix="opensdv_fmu_") as tmp:
            tmp = Path(tmp)
            src_dir, out_dir = tmp / "src", tmp / "out"
            src_dir.mkdir()
            out_dir.mkdir()
            model = src_dir / f"{self.model_name}.py"
            model.write_text(source, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-m", module, "build", "-f", str(model), "-d", str(out_dir)],
                capture_output=True, text=True, timeout=600,
            )
            if proc.returncode != 0:
                detail = (proc.stderr or proc.stdout).strip()[-800:]
                raise RuntimeError(f"{module} build failed: {detail}")
            built = sorted(out_dir.glob("*.fmu"))
            if not built:
                raise RuntimeError(f"{module} build produced no .fmu file")
            return built[0].read_bytes()

    # ---- ls-bus FMU build ----------------------------------------------------------------

    def _export_lsbus(self) -> bytes:
        """Build and return an FMI 3.0 ls-bus FMU with proper Binary/Clock variables."""
        so_bytes = self._build_lsbus_so()
        model_py = self._generate_lsbus_model_source()
        xml = self._generate_lsbus_model_description()
        readme = self._generate_readme()
        # Determine platform suffix
        import platform as _platform
        arch = "x86_64" if "64" in _platform.machine() else "x86"
        plat = "linux" if sys.platform.startswith("linux") else ("darwin" if sys.platform == "darwin" else "windows")
        so_path = f"binaries/{arch}-{plat}/{self.model_name}.so"
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("modelDescription.xml", xml)
            zf.writestr(so_path, so_bytes)
            zf.writestr(f"resources/{self.model_name}.py", model_py)
            zf.writestr("resources/slavemodule.txt", self.model_name)
            zf.writestr("documentation/README.md", readme)
        return out.getvalue()

    def _generate_lsbus_model_source(self) -> str:
        # Scalar (non-CAN) variables only — CAN handled by Binary/Clock methods
        entries = [
            {"name": v["name"], "type": v["type"] or "u32", "kind": v["kind"],
             "is_input": bool(v["is_input"]), "fmi_type": self._fmi_type(v)}
            for v in self.variables if v["kind"] not in ("CAN", "CAN_CLK")
        ]
        entries.append({"name": "virtual_time_s", "type": "", "kind": "TIME",
                        "is_input": False, "fmi_type": "float64"})
        # VR assignment: pythonfmu3 assigns VRs in registration order starting at 0.
        # The CAN Binary/Clock vars get VRs starting after the last scalar var.
        can_vr_base = 1 + len(entries)  # +1 for the "time" independent variable
        can_vrs = {
            "can_tx": can_vr_base,
            "can_tx_clk": can_vr_base + 1,
            "can_rx": can_vr_base + 2,
            "can_rx_clk": can_vr_base + 3,
        }
        description = f"openSDV vECU {self.vecu.name} (FMI 3.0 ls-bus co-simulation export)"
        import textwrap as _tw
        lsbus_helpers = _tw.dedent(f"""\

            import struct as _struct

            _LSBUS_OP_CAN_TX = {_LSBUS_OP_CAN_TX!r}

            def _lsbus_encode(frames_str):
                buf = bytearray()
                for frame in frames_str.split(";") if frames_str else []:
                    frame = frame.strip()
                    if not frame: continue
                    can_id_s, _, data_hex = frame.partition("#")
                    try:
                        can_id = int(can_id_s, 16)
                        data = bytes.fromhex(data_hex) if data_hex else b""
                    except ValueError:
                        continue
                    dlc = min(len(data), 8)
                    ide = 1 if can_id > 0x7FF else 0
                    op_len = 10 + dlc
                    buf += _struct.pack("<BHI", _LSBUS_OP_CAN_TX, op_len, can_id)
                    buf += _struct.pack("BBB", ide, 0, dlc)
                    buf += data[:dlc]
                return bytes(buf)

            def _lsbus_decode(blob):
                frames, i = [], 0
                while i + 3 <= len(blob):
                    op_type, op_len = _struct.unpack_from("<BH", blob, i)
                    if op_type == _LSBUS_OP_CAN_TX and i + op_len <= len(blob):
                        can_id = _struct.unpack_from("<I", blob, i + 3)[0]
                        dlc = blob[i + 9] if i + 10 <= len(blob) else 0
                        data = blob[i + 10: i + 10 + dlc]
                        frames.append("%X#%s" % (can_id, data.hex()))
                    i += op_len if op_len > 0 else 1
                return ";".join(frames)

            LSBUS_CAN_VRS = {can_vrs!r}
            """)
        source = _COMMON_SOURCE + lsbus_helpers + _FMI3_LSBUS_CLASS
        return (source
                .replace("__MODEL_NAME__", self.model_name)
                .replace("__DESCRIPTION__", repr(description))
                .replace("__BASE_URL__", repr(self.base_url))
                .replace("__ECU_ID__", repr(self.vecu.id))
                .replace("__CAN_CHANNEL__", repr(self.can_channel))
                .replace("__VARIABLES__", repr(entries)))

    def _generate_lsbus_model_description(self) -> str:
        """Generate modelDescription.xml with Binary+Clock vars for FMI 3.0 ls-bus."""
        from xml.etree.ElementTree import Element, SubElement, tostring
        from xml.dom.minidom import parseString
        # Mimic pythonfmu3's format but add our Binary/Clock variables
        root = Element("fmiModelDescription")
        root.set("fmiVersion", "3.0")
        root.set("modelName", self.model_name)
        root.set("instantiationToken", self.guid)
        root.set("generationTool", "openSDV FmuExporter (ls-bus)")
        root.set("generationDateAndTime", datetime.now().isoformat())
        root.set("variableNamingConvention", "structured")
        cs = SubElement(root, "CoSimulation")
        cs.set("needsExecutionTool", "true")
        cs.set("canBeInstantiatedOnlyOncePerProcess", "false")
        cs.set("canGetAndSetFMUState", "false")
        cs.set("canSerializeFMUState", "false")
        cs.set("modelIdentifier", self.model_name)
        cs.set("canHandleVariableCommunicationStepSize", "false")
        mv = SubElement(root, "ModelVariables")
        # independent time variable (VR 0)
        t = SubElement(mv, "Float64")
        t.set("name", "time"); t.set("valueReference", "0")
        t.set("causality", "independent"); t.set("variability", "continuous")
        ms_outputs = []
        vr = 1
        for v in self.variables:
            if v["kind"] in ("CAN", "CAN_CLK"):
                continue
            el = SubElement(mv, _FMI3_XML_TAG.get(self._fmi_type(v), "Float64"))
            el.set("name", v["name"])
            el.set("valueReference", str(vr))
            el.set("causality", "input" if v["is_input"] else "output")
            el.set("variability", "discrete")
            if v["is_input"]:
                el.set("start", "0")   # FMI 3.0 requires start on all input variables
            else:
                ms_outputs.append(str(vr))
            vr += 1
        # virtual_time_s: Float64 output (registered by the Python model as kind=TIME)
        vt = SubElement(mv, "Float64")
        vt.set("name", "virtual_time_s"); vt.set("valueReference", str(vr))
        vt.set("causality", "output"); vt.set("variability", "discrete")
        ms_outputs.append(str(vr))
        vr += 1
        # Binary+Clock CAN variables — VR base must match LSBUS_CAN_VRS in the Python model
        can_vr_base = vr
        for name, causality, is_clk in (
            ("can_tx",     "input",  False),
            ("can_tx_clk", "input",  True),
            ("can_rx",     "output", False),
            ("can_rx_clk", "output", True),
        ):
            if is_clk:
                el = SubElement(mv, "Clock")
                el.set("name", name); el.set("valueReference", str(vr))
                el.set("causality", causality)
                el.set("intervalVariability", "triggered")
            else:
                el = SubElement(mv, "Binary")
                el.set("name", name); el.set("valueReference", str(vr))
                el.set("causality", causality); el.set("variability", "discrete")
                el.set("mimeType", _LSBUS_MIME)
                if causality == "input":
                    # FMI 3.0 Binary inputs need a <Start> child element (not 'start' attribute)
                    SubElement(el, "Start").set("value", "")
                if causality == "output":
                    ms_outputs.append(str(vr))
            vr += 1
        ms = SubElement(root, "ModelStructure")
        for ovr in ms_outputs:
            SubElement(ms, "Output").set("valueReference", ovr)
        xml_bytes = parseString(tostring(root, "UTF-8")).toprettyxml(encoding="UTF-8")
        return xml_bytes.decode("UTF-8")

    def _build_lsbus_so(self) -> bytes:
        """Patch pythonfmu3's C++ sources to add Binary/Clock support and compile."""
        import pythonfmu3 as _pf3
        src_root = Path(_pf3.__file__).parent / "pythonfmu-export"
        with tempfile.TemporaryDirectory(prefix="opensdv_lsbus_") as tmp:
            tmp = Path(tmp)
            patched = tmp / "patched"
            shutil.copytree(str(src_root), str(patched))
            # Apply text patches
            for rel_path, old, new in _LSBUS_CPP_PATCHES:
                f = patched / rel_path
                text = f.read_text()
                if old not in text:
                    raise RuntimeError(f"ls-bus patch target not found in {rel_path!r} — "
                                       "pythonfmu3 version mismatch?")
                f.write_text(text.replace(old, new, 1))
            # Append Binary/Clock methods to PySlaveInstance.cpp
            pyslv = patched / "src" / "pythonfmu" / "PySlaveInstance.cpp"
            pyslv.write_text(pyslv.read_text() + _LSBUS_PYSLAVEINSTANCE_CPP_APPEND)
            # CMake build — pass explicit native compiler paths so that a cross-compiler
            # entry earlier in PATH (e.g. tricore-elf-as from Aurix toolchain) is not
            # picked up when CMake probes the C compiler.
            import os as _os
            _native_cc = "/usr/bin/gcc"
            _native_cxx = "/usr/bin/g++"
            _cmake_env = {**_os.environ,
                          "PATH": "/usr/bin:/usr/local/bin:/bin:" + _os.environ.get("PATH", ""),
                          "CC": _native_cc, "CXX": _native_cxx}
            build_dir = tmp / "build"
            build_dir.mkdir()
            cmake_conf = subprocess.run(
                ["cmake", str(patched), "-DCMAKE_BUILD_TYPE=Release",
                 f"-DCMAKE_LIBRARY_OUTPUT_DIRECTORY={tmp / 'out'}",
                 f"-DCMAKE_C_COMPILER={_native_cc}",
                 f"-DCMAKE_CXX_COMPILER={_native_cxx}"],
                cwd=str(build_dir), capture_output=True, text=True, timeout=120,
                env=_cmake_env,
            )
            if cmake_conf.returncode != 0:
                raise RuntimeError(f"ls-bus cmake configure failed: {cmake_conf.stderr[-600:]}")
            cmake_build = subprocess.run(
                ["cmake", "--build", ".", "--config", "Release", "-j"],
                cwd=str(build_dir), capture_output=True, text=True, timeout=300,
                env=_cmake_env,
            )
            if cmake_build.returncode != 0:
                raise RuntimeError(f"ls-bus cmake build failed: {cmake_build.stderr[-600:]}")
            # Find the built .so (CMake may write to build_dir or to a project-defined
            # output path like resources/binaries/<arch>/; search the whole tmp tree)
            sos = list(tmp.rglob("*.so"))
            if not sos:
                raise RuntimeError("ls-bus cmake build produced no .so")
            return sos[0].read_bytes()

    def _add_documentation(self, fmu_bytes: bytes) -> bytes:
        out = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(fmu_bytes)) as src, \
                zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
            for item in src.infolist():
                dst.writestr(item, src.read(item.filename))
            dst.writestr("documentation/README.md", self._generate_readme())
        return out.getvalue()

    def _generate_readme(self) -> str:
        var_lines = "\n".join(
            f"- `{v['name']}` ({v['type'] or 'string'}, "
            f"{'input' if v['is_input'] else 'output'}, {v['source']})"
            for v in self.variables
        ) or "No variables available"
        return f"""# openSDV vECU FMU: {self.model_name}

Generated: {datetime.now().isoformat()}
FMI version: {self.fmi_version} (Co-Simulation)
Callback server: {self.base_url}
vECU id: {self.vecu.id}

## What this FMU is

A real FMI {self.fmi_version} co-simulation FMU built with pythonfmu
{'(FMI 2.0)' if self.fmi_version == '2.0' else '(pythonfmu3, FMI 3.0)'}. The model runs in
the FMU's embedded Python interpreter and forwards each co-simulation step to the openSDV
REST API at the callback server above. The FMU is only useful while that openSDV server
is running and the vECU with the id above still exists.

## Variables

{var_lines}

- `virtual_time_s` (output, Real): the vECU's absolute virtual time. It is read when
  initialization exits and updated after each step, so it includes any time the vECU ran before
  the export.

## Co-simulation behaviour

- Entering initialization pauses the vECU (`POST /api/v1/vecu/<id>/time` mode `paused`).
- Each `doStep` writes changed inputs (`PUT .../vars/<name>`), sends pending `can_tx`
  frames, advances virtual time by the step size (`POST .../time/step`), then reads all
  outputs (`GET .../vars/<name>`) and collects CAN frames received during the step.
- Only the vECU's time is stepped. Use the master's step size to set the simulation rate.

## CAN frame passthrough

{'### FMI 3.0 ls-bus Binary/Clock variables' if self._use_lsbus else '### String substitute (FMI 2.0 / ls-bus unavailable)'}

{_CAN_README_LSBUS if self._use_lsbus else _CAN_README_STRING.format(channel=self.can_channel)}

## Notes

- Variables from A2L CHARACTERISTICs are inputs; A2L MEASUREMENTs and ELF symbols are outputs.
- FMI 2.0 Integer is 32-bit. 64-bit and unsigned 32-bit values are Real (exact up to 2**53).
- FMI 3.0 Int32 covers 8-bit and 16-bit types, Int64 covers u32/i64, UInt64 covers u64.
  The pythonfmu3 library has no Int8/UInt8/Int16/UInt16 types, so those are exported as Int32.
"""


_CAN_README_STRING = """\
- `can_tx` (input String): frames to send, separated by `;`, each `ID#DATA` where ID is hex
  and DATA is an even-length hex string. A frame list is sent when its text changes.
- `can_rx` (output String): frames received on channel `{channel}` during the last step.
- Limits: at most 500 frames are fetched per step; echoed frames appear on the next step.
"""

_CAN_README_LSBUS = """\
CAN frames use FMI 3.0 Binary variables per the FMI-LS-BUS spec (§3.2.1 CAN_TRANSMIT op).

- `can_tx` (input Binary, mimeType ls-bus CAN): frames to send as ls-bus binary blob.
- `can_tx_clk` (input Clock, triggered): activate to push the pending `can_tx` frame.
- `can_rx` (output Binary, mimeType ls-bus CAN): frames collected during the last step.
- `can_rx_clk` (output Clock, triggered): fires when new frames arrived.

Each Binary value is a concatenation of CAN_TRANSMIT operations:
  op_type(1B=0x01) + op_length(2B LE) + can_id(4B LE) + ide(1B) + rtr(1B) + dlc(1B) + data[dlc]
"""


# ---- ls-bus FMU build path -----------------------------------------------------------------

# C++ patches applied to the pythonfmu3 shim sources to add Binary/Clock support.
# Each entry is (filename_suffix, old_text, new_text).
_LSBUS_CPP_PATCHES = [
    # 1. cppfmu_cs.hpp: add virtual Binary/Clock methods after GetString
    (
        "src/cppfmu/cppfmu_cs.hpp",
        "    virtual void GetString(",
        """\
    virtual void GetBinary(
        const FMIValueReference vr[], std::size_t nvr,
        std::size_t valueSizes[], const fmi3Byte* values[], std::size_t nValues) const {}
    virtual void SetBinary(
        const FMIValueReference vr[], std::size_t nvr,
        const std::size_t valueSizes[], const fmi3Byte* const values[], std::size_t nValues) {}
    virtual void GetClock(
        const FMIValueReference vr[], std::size_t nvr, fmi3Clock values[]) const {}
    virtual void SetClock(
        const FMIValueReference vr[], std::size_t nvr, const fmi3Clock values[]) {}
    virtual void GetString(""",
    ),
    # 2. PySlaveInstance.hpp: add binBuffer member after strBuffer
    (
        "src/pythonfmu/PySlaveInstance.hpp",
        "    mutable std::vector<PyObject*> strBuffer;",
        """\
    mutable std::vector<PyObject*> strBuffer;
    mutable std::vector<PyObject*> binBuffer;
    inline void clearBinBuffer() const {
        for (auto obj : binBuffer) { Py_DECREF(obj); }
        binBuffer.clear();
    }""",
    ),
    # 3. PySlaveInstance.hpp: declare Binary/Clock method overrides before private
    (
        "src/pythonfmu/PySlaveInstance.hpp",
        "private:",
        """\
    void GetBinary(const cppfmu::FMIValueReference* vr, std::size_t nvr,
                   std::size_t* valueSizes, const fmi3Byte** values, std::size_t nValues) const override;
    void SetBinary(const cppfmu::FMIValueReference* vr, std::size_t nvr,
                   const std::size_t* valueSizes, const fmi3Byte* const* values, std::size_t nValues) override;
    void GetClock(const cppfmu::FMIValueReference* vr, std::size_t nvr, fmi3Clock* values) const override;
    void SetClock(const cppfmu::FMIValueReference* vr, std::size_t nvr, const fmi3Clock* values) override;
private:""",
    ),
    # 4. fmi_functions.cpp: replace NOT_IMPLEMENTED stubs for Binary/Clock
    (
        "src/cppfmu/fmi_functions.cpp",
        """\
fmi3Status fmi3GetClock(fmi3Instance instance,
    const fmi3ValueReference valueReferences[],
    size_t nValueReferences,
    fmi3Clock values[])
{
    NOT_IMPLEMENTED;
}

fmi3Status fmi3SetClock(fmi3Instance instance,
    const fmi3ValueReference valueReferences[],
    size_t nValueReferences,
    const fmi3Clock values[])
{
    NOT_IMPLEMENTED;
}

fmi3Status fmi3GetBinary(fmi3Instance instance,
    const fmi3ValueReference valueReferences[],
    size_t nValueReferences,
    size_t valueSizes[],
    fmi3Binary values[],
    size_t nValues)
{

    NOT_IMPLEMENTED;
}

fmi3Status fmi3SetBinary(fmi3Instance instance,
    const fmi3ValueReference valueReferences[],
    size_t nValueReferences,
    const size_t valueSizes[],
    const fmi3Binary values[],
    size_t nValues)
{
    NOT_IMPLEMENTED;
}""",
        """\
fmi3Status fmi3GetClock(fmi3Instance instance,
    const fmi3ValueReference valueReferences[],
    size_t nValueReferences,
    fmi3Clock values[])
{
    const auto component = reinterpret_cast<Component*>(instance);
    try {
        component->slave->GetClock(valueReferences, nValueReferences, values);
        return fmi3OK;
    } catch (const cppfmu::FatalError& e) {
        component->logger.Log(fmi3Fatal, "", e.what());
        return fmi3Fatal;
    } catch (const std::exception& e) {
        component->logger.Log(fmi3Error, "", e.what());
        return fmi3Error;
    }
}

fmi3Status fmi3SetClock(fmi3Instance instance,
    const fmi3ValueReference valueReferences[],
    size_t nValueReferences,
    const fmi3Clock values[])
{
    const auto component = reinterpret_cast<Component*>(instance);
    try {
        component->slave->SetClock(valueReferences, nValueReferences, values);
        return fmi3OK;
    } catch (const cppfmu::FatalError& e) {
        component->logger.Log(fmi3Fatal, "", e.what());
        return fmi3Fatal;
    } catch (const std::exception& e) {
        component->logger.Log(fmi3Error, "", e.what());
        return fmi3Error;
    }
}

fmi3Status fmi3GetBinary(fmi3Instance instance,
    const fmi3ValueReference valueReferences[],
    size_t nValueReferences,
    size_t valueSizes[],
    fmi3Binary values[],
    size_t nValues)
{
    const auto component = reinterpret_cast<Component*>(instance);
    try {
        component->slave->GetBinary(valueReferences, nValueReferences, valueSizes,
                                    const_cast<const fmi3Byte**>(values), nValues);
        return fmi3OK;
    } catch (const cppfmu::FatalError& e) {
        component->logger.Log(fmi3Fatal, "", e.what());
        return fmi3Fatal;
    } catch (const std::exception& e) {
        component->logger.Log(fmi3Error, "", e.what());
        return fmi3Error;
    }
}

fmi3Status fmi3SetBinary(fmi3Instance instance,
    const fmi3ValueReference valueReferences[],
    size_t nValueReferences,
    const size_t valueSizes[],
    const fmi3Binary values[],
    size_t nValues)
{
    const auto component = reinterpret_cast<Component*>(instance);
    try {
        component->slave->SetBinary(valueReferences, nValueReferences, valueSizes, values, nValues);
        return fmi3OK;
    } catch (const cppfmu::FatalError& e) {
        component->logger.Log(fmi3Fatal, "", e.what());
        return fmi3Fatal;
    } catch (const std::exception& e) {
        component->logger.Log(fmi3Error, "", e.what());
        return fmi3Error;
    }
}""",
    ),
]

# PySlaveInstance.cpp additions: GetBinary/SetBinary/GetClock/SetClock implementations.
# Appended verbatim after the last closing brace of the file (inside namespace pythonfmu).
_LSBUS_PYSLAVEINSTANCE_CPP_APPEND = r"""

namespace pythonfmu {

void PySlaveInstance::GetBinary(
    const cppfmu::FMIValueReference* vr, std::size_t nvr,
    std::size_t* valueSizes, const fmi3Byte** values, std::size_t nValues) const
{
    py_safe_run([this, &vr, nvr, &valueSizes, &values, nValues](PyGILState_STATE gilState) {
        clearBinBuffer();
        PyObject* vrs = PyList_New(nvr);
        for (std::size_t i = 0; i < nvr; i++)
            PyList_SetItem(vrs, i, PyLong_FromLong(vr[i]));
        auto refs = PyObject_CallMethod(pInstance_, "get_binary", "O", vrs);
        Py_DECREF(vrs);
        if (refs == nullptr)
            handle_py_exception("[getBinary] PyObject_CallMethod", gilState);
        for (std::size_t i = 0; i < nValues; i++) {
            PyObject* item = PyList_GetItem(refs, i);
            PyObject* bobj = PyBytes_FromObject(item);
            if (!bobj) bobj = PyBytes_FromStringAndSize("", 0);
            valueSizes[i] = static_cast<std::size_t>(PyBytes_Size(bobj));
            values[i] = reinterpret_cast<const fmi3Byte*>(PyBytes_AsString(bobj));
            binBuffer.emplace_back(bobj);
        }
        Py_DECREF(refs);
        clearLogBuffer();
    });
}

void PySlaveInstance::SetBinary(
    const cppfmu::FMIValueReference* vr, std::size_t nvr,
    const std::size_t* valueSizes, const fmi3Byte* const* values, std::size_t nValues)
{
    py_safe_run([this, &vr, nvr, &valueSizes, &values, nValues](PyGILState_STATE gilState) {
        PyObject* vrs = PyList_New(nvr);
        PyObject* vals = PyList_New(nValues);
        for (std::size_t i = 0; i < nvr; i++)
            PyList_SetItem(vrs, i, PyLong_FromLong(vr[i]));
        for (std::size_t i = 0; i < nValues; i++)
            PyList_SetItem(vals, i, PyBytes_FromStringAndSize(
                reinterpret_cast<const char*>(values[i]),
                static_cast<Py_ssize_t>(valueSizes[i])));
        auto f = PyObject_CallMethod(pInstance_, "set_binary", "(OO)", vrs, vals);
        Py_DECREF(vrs); Py_DECREF(vals);
        if (f == nullptr)
            handle_py_exception("[setBinary] PyObject_CallMethod", gilState);
        Py_DECREF(f);
        clearLogBuffer();
    });
}

void PySlaveInstance::GetClock(
    const cppfmu::FMIValueReference* vr, std::size_t nvr, fmi3Clock* values) const
{
    py_safe_run([this, &vr, nvr, &values](PyGILState_STATE gilState) {
        PyObject* vrs = PyList_New(nvr);
        for (std::size_t i = 0; i < nvr; i++)
            PyList_SetItem(vrs, i, PyLong_FromLong(vr[i]));
        auto refs = PyObject_CallMethod(pInstance_, "get_clock", "O", vrs);
        Py_DECREF(vrs);
        if (refs == nullptr)
            handle_py_exception("[getClock] PyObject_CallMethod", gilState);
        for (std::size_t i = 0; i < nvr; i++)
            values[i] = PyObject_IsTrue(PyList_GetItem(refs, i)) ? fmi3ClockActive : fmi3ClockInactive;
        Py_DECREF(refs);
        clearLogBuffer();
    });
}

void PySlaveInstance::SetClock(
    const cppfmu::FMIValueReference* vr, std::size_t nvr, const fmi3Clock* values)
{
    py_safe_run([this, &vr, nvr, &values](PyGILState_STATE gilState) {
        PyObject* vrs  = PyList_New(nvr);
        PyObject* vals = PyList_New(nvr);
        for (std::size_t i = 0; i < nvr; i++) {
            PyList_SetItem(vrs,  i, PyLong_FromLong(vr[i]));
            PyList_SetItem(vals, i, PyBool_FromLong(values[i] == fmi3ClockActive ? 1 : 0));
        }
        auto f = PyObject_CallMethod(pInstance_, "set_clock", "(OO)", vrs, vals);
        Py_DECREF(vrs); Py_DECREF(vals);
        if (f == nullptr)
            handle_py_exception("[setClock] PyObject_CallMethod", gilState);
        Py_DECREF(f);
        clearLogBuffer();
    });
}

} // namespace pythonfmu
"""
