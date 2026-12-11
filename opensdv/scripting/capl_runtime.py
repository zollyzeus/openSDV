"""Runtime helpers for scripts generated from CAPL source by opensdv/scripting/capl.py.

Generated scripts import this module and use the existing event API in opensdv/scripting/api.py, so they run
unchanged under the existing runner (opensdv/scripting/runner.py) and manager.
"""
import heapq
import math as _math
import random as _random
import re
import threading

from opensdv.scripting import api
from opensdv.scripting.capl_parser import CaplError

_timer_handlers = {}  # CAPL timer name -> handler function (from `on timer name`)

# ---------------------------------------------------------------------------
# on_message priority queue — CANoe CAPL semantics: multiple on_message handlers
# for the same message ID run in priority order (lower numeric priority first).
# A handler registered with priority=0 is an exact-ID match; priority=1+ is used
# for wildcard /* or on_message_star handlers.
# ---------------------------------------------------------------------------
_msg_handler_lock = threading.Lock()
_msg_handlers: list = []   # heap of (priority, sequence, can_id_or_None, fn)
_msg_handler_seq = 0       # tie-break counter to keep heap stable


def register_message_handler(can_id, fn, priority: int = 0):
    """Register an `on message` handler with CANoe-style priority ordering.

    can_id: int CAN ID (exact match) or None (wildcard — matches all IDs).
    priority: lower = higher priority, matching CANoe's declaration-order semantics.
    """
    global _msg_handler_seq
    with _msg_handler_lock:
        heapq.heappush(_msg_handlers, (priority, _msg_handler_seq, can_id, fn))
        _msg_handler_seq += 1


def dispatch_message(frame):
    """Dispatch a received CAN frame through all registered on_message handlers.

    Handlers run in ascending priority order. If a handler raises StopDispatch,
    lower-priority handlers are skipped (models CANoe's `stop` statement behaviour).
    """
    with _msg_handler_lock:
        ordered = list(_msg_handlers)   # snapshot while locked
    for _prio, _seq, can_id, fn in ordered:
        if can_id is None or can_id == frame.id:
            try:
                fn(frame)
            except StopDispatch:
                break
            except Exception:
                pass  # individual handler errors must not break the dispatch loop


class StopDispatch(Exception):
    """Raise inside an on_message handler to skip lower-priority handlers (CANoe `stop`)."""


def register_timer(name, fn):
    _timer_handlers[name] = fn


# ---- arithmetic and typed storage -------------------------------------------------
def wrap(value, bits, signed):
    """Store into a CAPL integer type: truncate toward zero, then wrap to the type's width (as CAPL does)."""
    v = int(value)
    mask = (1 << bits) - 1
    v &= mask
    if signed and v & (1 << (bits - 1)):
        v -= 1 << bits
    return v


def div(a, b):
    if b == 0:
        raise CaplError("division by zero")
    if isinstance(a, float) or isinstance(b, float):
        return a / b
    q = abs(a) // abs(b)  # C semantics: truncate toward zero
    return q if (a >= 0) == (b >= 0) else -q


def mod(a, b):
    if b == 0:
        raise CaplError("modulo by zero")
    return a - div(a, b) * b


# ---- arrays -----------------------------------------------------------------------
def aget(arr, i):
    if not 0 <= i < len(arr):
        raise CaplError(f"array index {i} out of bounds (size {len(arr)})")
    return arr[i]


def aset(arr, i, value):
    if not 0 <= i < len(arr):
        raise CaplError(f"array index {i} out of bounds (size {len(arr)})")
    arr[i] = value


# ---- write() with printf-style formatting -----------------------------------------
_SPEC = re.compile(r"%([-+ 0#]*)(\d*)(?:\.(\d+))?([lh]*)([dixXuocsfgeE%])")


def fmt(template, args):
    it = iter(args)
    out, pos = [], 0
    for m in _SPEC.finditer(template):
        out.append(template[pos:m.start()])
        pos = m.end()
        flags, width, prec, _len, conv = m.groups()
        if conv == "%":
            out.append("%")
            continue
        try:
            value = next(it)
        except StopIteration:
            raise CaplError(f"write(): too few arguments for format {template!r}") from None
        spec = f"%{flags}{width}{'.' + prec if prec else ''}"
        if conv in "diuoxX":
            out.append((spec + ("d" if conv in "diu" else conv)) % int(value))
        elif conv == "c":
            out.append((spec + "s") % chr(int(value) & 0xFF))
        elif conv == "s":
            if isinstance(value, list):
                value = "".join(chr(c) for c in value if c)
            out.append((spec + "s") % str(value))
        else:  # f g e E
            out.append((spec + conv) % float(value))
    out.append(template[pos:])
    return "".join(out)


def write(template, *args):
    api.log(fmt(template, args))


# ---- messages and signals ----------------------------------------------------------
class Msg:
    """A CAPL message variable: `message EngineStatus m;` or `message 0x123 m;`.

    Signal access is dot notation (`m.RPM = 3000;`, read `m.RPM`). Names are checked against the loaded DBC when
    the message is used (output or access), not at load time, so a script can declare a message it never uses.
    """

    def __init__(self, ident, name):
        self._ident = ident      # CAN ID (int) or DBC message name (str), from the declaration
        self._label = name       # the name used in the script, for error text
        self._values = {}

    def _resolve(self):
        backend = api._require_runner()
        if isinstance(self._ident, str):
            if self._ident not in backend.by_name:
                raise CaplError(f"message {self._ident}: not in the loaded DBC")
            return backend.by_name[self._ident]
        msg = backend.messages.get(self._ident)
        if msg is None:
            raise CaplError(f"message 0x{self._ident:03X}: not in the loaded DBC (signal access needs a DBC)")
        return msg

    def get(self, signal):
        msg = self._resolve()
        if signal not in msg.signals:
            raise CaplError(f"message {msg.name} has no signal {signal}")
        return self._values.get(signal, 0)

    def set(self, signal, value):
        msg = self._resolve()
        if signal not in msg.signals:
            raise CaplError(f"message {msg.name} has no signal {signal}")
        self._values[signal] = value


def output(msg):
    backend = api._require_runner()
    dbc_msg = msg._resolve()
    backend.send(dbc_msg.id, backend.encode(dbc_msg.name, msg._values).hex())


def this_get(frame, signal):
    """`this.SIGNAL` inside `on message`: the decoded physical value from the received frame."""
    if frame.name is None:
        raise CaplError(f"received message 0x{frame.id:03X} has no DBC definition, so this.{signal} is unavailable")
    if signal not in frame.signals:
        raise CaplError(f"message {frame.name} has no signal {signal}")
    return frame.signals[signal]


# ---- timers and system variables ----------------------------------------------------
def set_timer(name, ms):
    if name not in _timer_handlers:
        raise CaplError(f"setTimer({name}): no 'on timer {name}' handler in this script")
    api.set_timer(name, float(ms), _timer_handlers[name], one_shot=True)


def cancel_timer(name):
    api.cancel_timer(name)


def get_value(name):
    value = api.sysvar_get(name, 0)
    return 0 if value is None else value


def put_value(name, value):
    api.sysvar_set(name, value)


# ---- signal access (DBC signals via $SignalName) --------------------------------
# Live signal cache: a wildcard message handler updates signal:: sysvars for every
# decoded frame so get_signal() always returns the current physical value, not just
# the last value that was manually set.
def _init_live_signal_cache():
    """Register a catch-all message handler to keep signal:: sysvars in sync."""
    @api.on_message_star
    def _live_cache(frame):
        for sig_name, value in frame.signals.items():
            api.sysvar_set(f"signal::{sig_name}", value)

_init_live_signal_cache()


def get_signal(name):
    return api.sysvar_get(f"signal::{name}", 0.0)


def set_signal(name, value):
    """Write $Signal: update sysvar cache AND transmit a CAN frame if a DBC is loaded."""
    api.sysvar_set(f"signal::{name}", value)
    # Transmit: find the message that owns this signal in the loaded DBC and send it.
    b = api._backend
    if b is None:
        return
    try:
        msg_name = b.signal_message(name)   # raises KeyError if not found
        current = {}
        # Collect current values for all signals in that message from sysvar cache
        for sn in b.message_signals(msg_name):
            current[sn] = api.sysvar_get(f"signal::{sn}", 0.0)
        current[name] = value
        b.send(b.message_id(msg_name), b.encode(msg_name, current).hex())
    except (KeyError, AttributeError):
        pass  # no DBC loaded or signal not found — cache-only update is acceptable


# ---- time -----------------------------------------------------------------------
def time_now():
    """Return current simulation time in CAPL 100-ns ticks (int)."""
    import time as _time
    return int(_time.monotonic() * 1e7)


def time_now_ns():
    """Return current simulation time in nanoseconds (int)."""
    import time as _time
    return int(_time.monotonic() * 1e9)


# ---- string functions -----------------------------------------------------------
def str_len(s):
    if isinstance(s, list):
        s = "".join(chr(c) for c in s if c)
    return len(s)


def str_cmp(a, b):
    if isinstance(a, list):
        a = "".join(chr(c) for c in a if c)
    if isinstance(b, list):
        b = "".join(chr(c) for c in b if c)
    return 0 if a == b else (-1 if a < b else 1)


def str_str(haystack, needle):
    if isinstance(haystack, list):
        haystack = "".join(chr(c) for c in haystack if c)
    if isinstance(needle, list):
        needle = "".join(chr(c) for c in needle if c)
    idx = haystack.find(needle)
    return 0 if idx < 0 else idx + 1   # CAPL strstr is 1-based


def str_cpy(dst, src):
    """Return new char array with src contents (dst is replaced)."""
    if isinstance(src, list):
        src = "".join(chr(c) for c in src if c)
    if isinstance(dst, list):
        n = len(dst)
        result = list(dst)
        for i, c in enumerate(src[:n - 1]):
            result[i] = ord(c)
        result[min(len(src), n - 1)] = 0
        return result
    return src


def str_cat(dst, src):
    """Return new char array with src appended to dst."""
    if isinstance(src, list):
        src = "".join(chr(c) for c in src if c)
    if isinstance(dst, list):
        existing = "".join(chr(c) for c in dst if c)
        combined = existing + src
        n = len(dst)
        result = list(dst)
        for i, c in enumerate(combined[:n - 1]):
            result[i] = ord(c)
        result[min(len(combined), n - 1)] = 0
        return result
    return dst + src


def snprintf(n, template, *args):
    """Format a string (like snprintf) and return it as a string (caller stores into char array)."""
    from opensdv.scripting.capl_runtime import fmt as _fmt
    result = _fmt(template, args)
    return result[:n - 1] if n > 0 else ""


# ---- file I/O -------------------------------------------------------------------
_file_handles = {}   # handle (int) -> file object
_file_next_handle = [1]


def file_open(path, mode):
    h = _file_next_handle[0]
    _file_next_handle[0] += 1
    try:
        f = open(path, mode)
        _file_handles[h] = f
        return h
    except OSError:
        return -1


def file_close(h):
    f = _file_handles.pop(h, None)
    if f is not None:
        f.close()


def file_write(h, template, *args):
    from opensdv.scripting.capl_runtime import fmt as _fmt
    f = _file_handles.get(h)
    if f is not None:
        f.write(_fmt(template, args))
    return 0


def file_read(h, buf, n):
    f = _file_handles.get(h)
    if f is None:
        return 0
    data = f.read(n)
    if isinstance(buf, list):
        for i, c in enumerate(data[:len(buf) - 1]):
            buf[i] = ord(c) if isinstance(c, str) else c
        buf[min(len(data), len(buf) - 1)] = 0
    return len(data)


def file_get_string(buf, n, h):
    f = _file_handles.get(h)
    if f is None:
        return 0
    line = f.readline(n - 1)
    if not line:
        return 0
    if isinstance(buf, list):
        for i, c in enumerate(line[:len(buf) - 1]):
            buf[i] = ord(c) if isinstance(c, str) else c
        buf[min(len(line), len(buf) - 1)] = 0
    return len(line)


# ---- math built-ins (CAPL mirrors C math.h) -------------------------------------
def capl_abs(x):
    return abs(x)

def capl_min(a, b):
    return a if a < b else b

def capl_max(a, b):
    return a if a > b else b

def capl_pow(x, y):
    return _math.pow(x, y)

def capl_sqrt(x):
    return _math.sqrt(x)

def capl_log(x):
    return _math.log(x)

def capl_log10(x):
    return _math.log10(x)

def capl_ceil(x):
    return int(_math.ceil(x))

def capl_floor(x):
    return int(_math.floor(x))

def capl_round(x):
    return int(_math.floor(float(x) + 0.5))

def capl_sin(x):
    return _math.sin(x)

def capl_cos(x):
    return _math.cos(x)

def capl_tan(x):
    return _math.tan(x)

def capl_asin(x):
    return _math.asin(x)

def capl_acos(x):
    return _math.acos(x)

def capl_atan(x):
    return _math.atan(x)

def capl_atan2(y, x):
    return _math.atan2(y, x)

def capl_exp(x):
    return _math.exp(x)

def capl_fabs(x):
    return float(abs(x))


# ---- string conversion built-ins ------------------------------------------------
def _to_str(s):
    if isinstance(s, list):
        return "".join(chr(c) for c in s if c)
    return s

def atol(s):
    """Convert string to long (integer), like C atol — stops at first non-numeric char."""
    s = _to_str(s).strip()
    m = re.match(r"[+-]?\d+", s)
    return int(m.group()) if m else 0

def atof(s):
    """Convert string to float, like C atof."""
    s = _to_str(s).strip()
    m = re.match(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?", s)
    return float(m.group()) if m else 0.0

def ltoa(value, buf, radix=10):
    """Convert long to string in given radix; write into char array buf. Returns buf."""
    if radix == 16:
        s = hex(int(value))[2:]
    elif radix == 8:
        s = oct(int(value))[2:]
    else:
        s = str(int(value))
    if isinstance(buf, list):
        n = len(buf)
        for i, c in enumerate(s[:n - 1]):
            buf[i] = ord(c)
        buf[min(len(s), n - 1)] = 0
        return buf
    return s

def ftoa(value, buf, fmt_str=None):
    """Convert float to string; write into char array buf. Returns buf."""
    s = f"{float(value):.6g}"
    if isinstance(buf, list):
        n = len(buf)
        for i, c in enumerate(s[:n - 1]):
            buf[i] = ord(c)
        buf[min(len(s), n - 1)] = 0
        return buf
    return s

def strtol(s, _end, base):
    """Parse integer with given base from string (C strtol — _end unused)."""
    s = _to_str(s).strip()
    try:
        return int(s, int(base))
    except ValueError:
        return 0

def strtod(s, _end):
    """Parse float from string (C strtod — _end unused)."""
    return atof(s)

def strncpy(dst, src, n):
    """Copy at most n chars from src into dst char array. Returns dst."""
    src = _to_str(src)
    if isinstance(dst, list):
        cap = len(dst)
        chars = src[:min(n, cap - 1)]
        result = list(dst)
        for i, c in enumerate(chars):
            result[i] = ord(c)
        if len(chars) < cap:
            result[len(chars)] = 0
        return result
    return src[:n]

def strncmp(a, b, n):
    """Compare at most n chars of a and b (C strncmp semantics)."""
    a = _to_str(a)[:n]
    b = _to_str(b)[:n]
    return 0 if a == b else (-1 if a < b else 1)

def strlwr(s):
    """Return lowercase copy of string (CAPL strlwr does not modify in place)."""
    return _to_str(s).lower()

def strupr(s):
    """Return uppercase copy of string (CAPL strupr does not modify in place)."""
    return _to_str(s).upper()

def substr_cpy(dst, src, offset, length):
    """Copy length chars starting at offset from src into dst char array. Returns dst."""
    src = _to_str(src)
    sub = src[offset:offset + length]
    if isinstance(dst, list):
        n = len(dst)
        result = list(dst)
        for i, c in enumerate(sub[:n - 1]):
            result[i] = ord(c)
        result[min(len(sub), n - 1)] = 0
        return result
    return sub

def sprintf(buf, template, *args):
    """Format into buf (like sprintf). Returns buf."""
    from opensdv.scripting.capl_runtime import fmt as _fmt
    s = _fmt(template, args)
    if isinstance(buf, list):
        n = len(buf)
        result = list(buf)
        for i, c in enumerate(s[:n - 1]):
            result[i] = ord(c)
        result[min(len(s), n - 1)] = 0
        return result
    return s


# ---- timer query ----------------------------------------------------------------
def is_timer_active(name):
    """Return 1 if the named timer is currently armed, 0 otherwise."""
    for t in api.REGISTRY.timers:
        if t.name == name and t.active:
            return 1
    return 0


# ---- bit operations -------------------------------------------------------------
def get_bit(value, bit):
    """Return value of bit at position `bit` (0 = LSB)."""
    return 1 if (int(value) >> int(bit)) & 1 else 0

def set_bit(value, bit):
    """Return value with bit at position `bit` set to 1."""
    return int(value) | (1 << int(bit))

def clear_bit(value, bit):
    """Return value with bit at position `bit` cleared to 0."""
    return int(value) & ~(1 << int(bit))


# ---- diagnostics (CAPL diagSendRequest / diagGetLastResponse) -------------------
_capl_diag = None   # CaplDiagBridge, lazily created on first use


def _get_diag(host: str = "127.0.0.1", port: int = 13400):
    global _capl_diag
    if _capl_diag is None:
        from opensdv.protocols.diag_capl import CaplDiagBridge
        _capl_diag = CaplDiagBridge(host, port)
    return _capl_diag


def diag_send_request(logical_addr: int, service_id: int, *data_bytes: int) -> bytes:
    """CAPL diagSendRequest(addr, service, data...) — send UDS via DoIP."""
    return _get_diag().diag_send_request(logical_addr, service_id, *data_bytes)


def diag_get_response(timeout_ms: int = 2000) -> tuple:
    """CAPL diagGetLastResponse() — returns (sid, data_bytes) or raises DiagError."""
    return _get_diag().diag_get_response(timeout_ms)


def diag_read_did(logical_addr: int, did: int) -> bytes:
    """CAPL diagReadDID(addr, did) — 0x22 ReadDataByIdentifier."""
    return _get_diag().diag_read_did(logical_addr, did)


def diag_write_did(logical_addr: int, did: int, *data_bytes: int) -> bool:
    """CAPL diagWriteDID(addr, did, data...) — 0x2E WriteDataByIdentifier."""
    return _get_diag().diag_write_did(logical_addr, did, *data_bytes)


def diag_session_control(session_id: int) -> bytes:
    """CAPL diagSessionControl(session_id) — 0x10 DiagnosticSessionControl."""
    return _get_diag().diag_session_control(session_id)


def diag_security_access(seed_fn=None) -> bool:
    """CAPL diagSecurityAccess() — full 0x27 seed/key handshake. Returns True on unlock."""
    return _get_diag().diag_security_access(seed_fn)


# ---- misc -----------------------------------------------------------------------
def capl_random(n):
    """Return a random integer in [0, n-1] (CAPL random(n))."""
    return _random.randint(0, int(n) - 1)

def capl_stop():
    """Stop the measurement (signal the runner to stop via log + runner.stop)."""
    api.log("CAPL stop() called")
    b = api._backend
    if b is not None and hasattr(b, "stop"):
        b.stop()


def start_measurement():
    """CAPL startMeasurement() — start the measurement session."""
    from opensdv.scripting.measurement_api import _mapi
    return _mapi.start()


def stop_measurement():
    """CAPL stopMeasurement() — stop the measurement session."""
    from opensdv.scripting.measurement_api import _mapi
    return _mapi.stop()

def run_error(text, num):
    """Log a fatal error and stop the measurement (CAPL runError)."""
    api.log(f"CAPL runError: {text} (code {num})")
    b = api._backend
    if b is not None and hasattr(b, "stop"):
        b.stop()


# ---- XCP calibration (CAPL xcpGetValue / xcpWriteValue) ----------------------
_capl_xcp_session = None   # CalSession, created by xcpConnect


def xcp_connect(host: str = "127.0.0.1", port: int = 17521, a2l_path: str = "") -> int:
    """CAPL xcpConnect(host, port, a2l_path) — open XCP/TCP and load A2L.

    Returns 1 on success, 0 on failure. The session is stored globally and used
    by xcpGetValue / xcpWriteValue. If a2l_path is empty, an XCP-only session
    with no A2L variables is created (values can still be set via inject_value).
    """
    global _capl_xcp_session
    try:
        from opensdv.protocols.xcp import XcpMaster
        from opensdv.calibration.session import CalSession
        a2l_text = ""
        if a2l_path:
            import pathlib
            a2l_text = pathlib.Path(str(a2l_path)).read_text(encoding="utf-8")
        master = XcpMaster(str(host), int(port))
        master.connect()
        _capl_xcp_session = CalSession(a2l_text, xcp_master=master)
        api.log(f"xcpConnect: connected to {host}:{port}")
        return 1
    except Exception as e:
        api.log(f"xcpConnect failed: {e}")
        return 0


def xcp_disconnect():
    """CAPL xcpDisconnect() — close the XCP connection."""
    global _capl_xcp_session
    if _capl_xcp_session is not None:
        try:
            if _capl_xcp_session._xcp is not None:
                _capl_xcp_session._xcp.close()
        except Exception:
            pass
        _capl_xcp_session = None


def xcp_get_value(name: str) -> float:
    """CAPL xcpGetValue("VariableName") — read a MEASUREMENT via XCP or in-memory."""
    if _capl_xcp_session is None:
        raise RuntimeError("xcpGetValue: no active XCP session; call xcpConnect first")
    return _capl_xcp_session.read_measurement(str(name))


def xcp_set_value(name: str, value: float) -> int:
    """CAPL xcpWriteValue("VariableName", value) — write a CHARACTERISTIC via XCP."""
    if _capl_xcp_session is None:
        raise RuntimeError("xcpWriteValue: no active XCP session; call xcpConnect first")
    _capl_xcp_session.write_characteristic(str(name), float(value))
    return 1


def write_ex(channel: int, fmt: str, *args) -> None:
    """CAPL writeEx(channel, text, ...) — write with channel prefix."""
    import logging
    msg = fmt % args if args else fmt
    logging.getLogger(f"capl.ch{channel}").info(msg)


def write_dbg_level(level: int, fmt: str, *args) -> None:
    """CAPL writeDbgLevel(level, text, ...) — write at debug level."""
    import logging
    msg = fmt % args if args else fmt
    logging.getLogger("capl.dbg").log(max(10, 50 - level * 10), msg)


def env_var_get(name: str):
    """CAPL envVarGet("name") — read an environment variable value (maps to sysvar)."""
    value = api.sysvar_get(str(name), None)
    return 0 if value is None else value


def env_var_set(name: str, value) -> None:
    """CAPL envVarSet("name", value) — write an environment variable value (maps to sysvar)."""
    api.sysvar_set(str(name), value)


def _get_sysvar_store() -> dict:
    """Return a local fallback dict for test_wait_for_signal_change signal tracking."""
    if not hasattr(_get_sysvar_store, "_store"):
        _get_sysvar_store._store = {}
    return _get_sysvar_store._store


def test_start_delay(ms: int) -> None:
    """CAPL testStartDelay(ms) — pause test execution for ms milliseconds."""
    import time
    time.sleep(max(0, int(ms)) / 1000.0)


def test_report_add_step(step_id: str, description: str) -> None:
    """CAPL testReportAddStep(id, desc) — append a free-form step to the test report."""
    import logging
    logging.getLogger("capl.testreport").info("[STEP %s] %s", step_id, description)


def test_get_current_chapter() -> str:
    """CAPL testGetCurrentChapter() — return the name of the currently executing test chapter."""
    return getattr(test_get_current_chapter, "_chapter", "")


def test_wait_for_signal_change(signal_name: str, timeout_ms: int) -> int:
    """CAPL testWaitForSignalChange(signal, timeout_ms) — wait until signal value changes."""
    import time
    deadline = time.monotonic() + max(0, int(timeout_ms)) / 1000.0
    initial = api.sysvar_get(str(signal_name), None)
    while time.monotonic() < deadline:
        if api.sysvar_get(str(signal_name), None) != initial:
            return 1
        time.sleep(0.005)
    return 0  # timeout


def lin_send_frame(frame_id: int, data) -> int:
    """CAPL linSendFrame(id, data) — send a LIN frame (stubbed; real impl via LIN gateway)."""
    import logging
    logging.getLogger("capl.lin").debug("linSendFrame id=0x%02X data=%s", int(frame_id), data)
    return 0


def lin_set_slave(node_id: int, response_data) -> int:
    """CAPL linSetSlave(nodeId, data) — configure a LIN slave node response (stubbed)."""
    import logging
    logging.getLogger("capl.lin").debug("linSetSlave node=%d data=%s", int(node_id), response_data)
    return 0
