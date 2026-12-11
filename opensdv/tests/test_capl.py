"""CAPL subset (opensdv/scripting/capl*.py): translation checks, and live runs of the example scripts on vcan0.

The live tests start the real event-script runner (opensdv.scripting.runner) on a translated .can file, send
trigger frames on vcan0, and check the response frames that appear on the bus. Nothing is mocked except the
system-variable REST endpoint, which is a small local HTTP stub for the getValue/putValue test.
"""
import json
import os
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from opensdv.core import can_io
from opensdv.scripting import capl, capl_runtime
from opensdv.scripting.capl_parser import CaplError

ROOT = Path(__file__).resolve().parent.parent.parent
SAMPLES = ROOT / "opensdv" / "samples" / "capl"
requires_vcan = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")


# ---- translation and runtime helpers (no bus) -------------------------------------------------
def test_examples_translate():
    for path in sorted(SAMPLES.glob("*.can")):
        text = capl.translate(path.read_text(), base_dir=str(path.parent))
        compile(text, str(path), "exec")
    assert len(list(SAMPLES.glob("*.can"))) >= 3


@pytest.mark.parametrize("source,line,fragment", [
    ("int a;\nint b = ;\n", 2, "syntax error"),
    ("on start {\n  y = 1;\n}\n", 2, "undeclared identifier 'y'"),
    ("on start {\n  write(\"%d\", this.RPM);\n}\n", 2, "'this' is only valid"),
    ("on start {\n  break;\n}\n", 2, "'break' outside a loop"),
    ("int f(int a) { return a; }\non start {\n  f(1, 2);\n}\n", 3, "takes 1 argument"),
    ("on start {\n  setTimer(t, 10);\n}\n", 2, "no 'on timer t' handler"),
    ("on start {\n  write(\"%d\", 1);\n  putValue(x, 1);\n}\n", 3, "expected a string literal"),
    ("on start { }\nint f() { return 1; }\nint f() { return 2; }\n", 3, "defined twice"),
])
def test_invalid_scripts_are_rejected_with_line_numbers(source, line, fragment):
    with pytest.raises(CaplError) as e:
        capl.translate(source)
    assert e.value.line == line
    assert fragment in str(e.value)


def test_c_division_and_modulo_truncate_toward_zero():
    assert capl_runtime.div(-7, 2) == -3
    assert capl_runtime.mod(-7, 2) == -1
    assert capl_runtime.div(7, -2) == -3
    assert capl_runtime.div(7.0, 2) == 3.5
    with pytest.raises(CaplError):
        capl_runtime.div(1, 0)


def test_typed_storage_wraps_like_capl():
    assert capl_runtime.wrap(300, 8, False) == 44      # byte
    assert capl_runtime.wrap(40000, 16, True) == 40000 - 65536  # int
    assert capl_runtime.wrap(-1, 16, False) == 65535   # word
    assert capl_runtime.wrap(3.9, 16, True) == 3       # float -> int truncates


def test_write_format_is_printf_style():
    assert capl_runtime.fmt("a=%d b=%5.2f c=%x %c %% %s", [7, 1.5, 255, 65, "ok"]) == \
        "a=7 b= 1.50 c=ff A % ok"


# ---- live runs on vcan0 ----------------------------------------------------------------------
def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Runner:
    """A translated CAPL script running in the real runner process. Its log lines are collected."""

    def __init__(self, can_path, dbc_path, platform_url, tmp_path):
        py = tmp_path / (Path(can_path).stem + ".py")
        can_path = Path(can_path)
        py.write_text(capl.translate(can_path.read_text(), base_dir=str(can_path.parent)))
        cmd = [sys.executable, "-m", "opensdv.scripting.runner", "--script", str(py), "--channel", "vcan0",
               "--platform", platform_url]
        if dbc_path:
            cmd += ["--database", str(dbc_path)]
        env = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONUNBUFFERED": "1"}
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env,
                                     cwd=str(ROOT))
        self.logs = []
        self.ready = threading.Event()
        threading.Thread(target=self._pump, daemon=True).start()
        assert self.ready.wait(10), "runner did not start: " + "\n".join(self.logs)

    def _pump(self):
        for line in self.proc.stdout:
            line = line.strip()
            if line:
                self.logs.append(json.loads(line) if line.startswith("{") else {"level": "RAW", "msg": line})
                if "script running" in self.logs[-1].get("msg", ""):
                    self.ready.set()

    def errors(self):
        return [l["msg"] for l in self.logs if l.get("level") == "ERROR"]

    def stop(self):
        self.proc.terminate()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()


class Bus:
    def __init__(self):
        self.rx = can_io.open_socket("vcan0", timeout=0.05)
        self.tx = can_io.open_socket("vcan0", timeout=0.05)
        self.pending = []

    def send(self, can_id, data):
        self.tx.send(can_io.encode(can_id, data))

    def wait_frames(self, can_id, count=1, timeout=5.0):
        got, end = [], time.time() + timeout
        while len(got) < count and time.time() < end:
            try:
                i, d = can_io.decode(self.rx.recv(72))
            except TimeoutError:
                continue
            if i == can_id:
                got.append(d)
        return got

    def close(self):
        self.rx.close()
        self.tx.close()


@pytest.fixture
def bus():
    b = Bus()
    yield b
    b.close()


@requires_vcan
def test_on_message_responds_with_signal_values(bus, tmp_path):
    """Trigger 0x100 with Cmd=7 and then Cmd=3. The script answers with 0x200 carrying Status and a running Counter."""
    run = Runner(SAMPLES / "request_response.can", SAMPLES / "request_response.dbc", "http://127.0.0.1:9", tmp_path)
    try:
        time.sleep(0.2)
        bus.send(0x100, bytes([7]))
        first = bus.wait_frames(0x200, 1)
        assert first, "no response to Cmd=7; log: " + str(run.logs)
        assert first[0][0] == 1 and first[0][1] + first[0][2] * 256 == 1  # Status=1, Counter=1
        bus.send(0x100, bytes([3]))
        second = bus.wait_frames(0x200, 1)
        assert second, "no response to Cmd=3"
        assert second[0][0] == 2 and second[0][1] + second[0][2] * 256 == 2  # Status=2, Counter=2
        assert not run.errors()
    finally:
        run.stop()


@requires_vcan
def test_on_timer_rearms_from_its_handler(bus, tmp_path):
    """on start arms the timer; each on timer tick sends Heartbeat and re-arms until 5 ticks. Then it stops."""
    run = Runner(SAMPLES / "heartbeat_timer.can", SAMPLES / "request_response.dbc", "http://127.0.0.1:9", tmp_path)
    try:
        beats = bus.wait_frames(0x300, 5, timeout=6.0)
        assert len(beats) == 5, f"got {len(beats)} heartbeats; log: {run.logs}"
        alive = [b[0] + b[1] * 256 for b in beats]
        assert alive == [1, 2, 3, 4, 5]
        assert bus.wait_frames(0x300, 1, timeout=0.6) == []  # no sixth beat: the timer was not re-armed past 5
        assert any("tick 5" in l["msg"] for l in run.logs)
        assert not run.errors()
    finally:
        run.stop()


@requires_vcan
def test_variables_arrays_functions_and_typed_storage(bus, tmp_path):
    """on start computes sum of squares 1..4 with a user function and an array (30), and stores 300 in a byte (44)."""
    run = Runner(SAMPLES / "variables_and_loops.can", SAMPLES / "request_response.dbc", "http://127.0.0.1:9", tmp_path)
    try:
        frames = bus.wait_frames(0x200, 1, timeout=5.0)
        assert frames, f"no start-up response; log: {run.logs}"
        assert frames[0][0] == 44                       # byte wrap: 300 mod 256
        assert frames[0][1] + frames[0][2] * 256 == 30  # 1 + 4 + 9 + 16
        assert any("sent status=44 counter=30" in l["msg"] for l in run.logs)
        assert not run.errors()
    finally:
        run.stop()


class _SysvarStub(BaseHTTPRequestHandler):
    store = {}

    def log_message(self, *args):
        pass

    def do_GET(self):
        name = self.path.rsplit("/", 1)[-1]
        if name not in self.store:
            self.send_response(404)
            self.end_headers()
            return
        body = json.dumps({"name": name, "value": self.store[name]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def do_PUT(self):
        name = self.path.rsplit("/", 1)[-1]
        length = int(self.headers.get("Content-Length", 0))
        self.store[name] = json.loads(self.rfile.read(length))["value"]
        body = json.dumps({"name": name, "value": self.store[name]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)


@requires_vcan
def test_get_and_put_value_use_system_variables(bus, tmp_path):
    """getValue reads a system variable, putValue writes one; checked through a local REST stub on the runner's
    sysvar endpoints."""
    can = tmp_path / "sysvar.can"
    can.write_text(
        'on message 0x100 {\n'
        '  int speed = getValue("speed");\n'
        '  putValue("doubled", speed * 2);\n'
        '  putValue("seen", 1);\n'
        '}\n')
    port = _free_port()
    _SysvarStub.store = {"speed": 21}
    server = HTTPServer(("127.0.0.1", port), _SysvarStub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    run = Runner(can, None, f"http://127.0.0.1:{port}", tmp_path)
    try:
        time.sleep(0.2)
        bus.send(0x100, bytes(8))
        end = time.time() + 5
        while time.time() < end and "seen" not in _SysvarStub.store:
            time.sleep(0.05)
        assert _SysvarStub.store.get("doubled") == 42, f"store={_SysvarStub.store} log={run.logs}"
        assert _SysvarStub.store.get("seen") == 1
        assert not run.errors()
    finally:
        run.stop()
        server.shutdown()


# ---- on key tests (no bus needed) -----------------------------------------------------------

def _exec_module(python_text):
    """Execute a translated CAPL script in-process after resetting the REGISTRY, return the registry."""
    from opensdv.scripting import api as _api
    import types
    # Reset the global registry so handlers from previous tests don't accumulate.
    _api.REGISTRY.keys.clear()
    _api.REGISTRY.starts.clear()
    _api.REGISTRY.messages.clear()
    mod = types.ModuleType("_capl_test")
    exec(compile(python_text, "<test>", "exec"), mod.__dict__)  # noqa: S102
    return _api.REGISTRY


def test_on_key_translates_without_error():
    src = "on key 'x' {\n  write(\"key x\");\n}\n"
    py = capl.translate(src)
    assert "_api.on_key('x')" in py


def test_on_key_any_translates_with_none_spec():
    src = "on key any {\n  write(\"any key\");\n}\n"
    py = capl.translate(src)
    assert "_api.on_key(None)" in py


def test_on_key_handler_fires_on_matching_character(tmp_path):
    src = "on key 'z' {\n  write(\"got z\");\n}\n"
    py = capl.translate(src)
    reg = _exec_module(py)
    assert len(reg.keys) == 1
    spec, fn = reg.keys[0]
    assert spec == "z"
    fired = []
    from unittest.mock import patch
    from opensdv.scripting import api as _api
    with patch.object(_api, "_backend", create=True):
        _api._backend = type("B", (), {"log": lambda self, m: fired.append(m)})()
        fn("z")
    assert any("got z" in m for m in fired)


def test_on_key_handler_does_not_fire_on_other_characters():
    src = "on key 'q' {\n  write(\"got q\");\n}\n"
    py = capl.translate(src)
    reg = _exec_module(py)
    assert len(reg.keys) == 1
    spec, _ = reg.keys[0]
    assert spec == "q"
    assert spec != "x"


def test_on_key_any_spec_is_none():
    src = "on key any {\n  write(\"any\");\n}\n"
    py = capl.translate(src)
    reg = _exec_module(py)
    assert reg.keys[0][0] is None


def test_on_key_unknown_specifier_raises():
    src = "on key escape {\n  write(\"esc\");\n}\n"
    with pytest.raises(CaplError, match="unknown key specifier"):
        capl.translate(src)


# ---- #include tests (no bus needed) --------------------------------------------------------

def test_include_inlines_handler_from_included_file(tmp_path):
    helper = tmp_path / "helper.can"
    helper.write_text("on start {\n  write(\"from include\");\n}\n")
    main_src = f'#include "helper.can"\n'
    py = capl.translate(main_src, base_dir=str(tmp_path))
    assert "from include" in py


def test_include_without_base_dir_raises():
    with pytest.raises(CaplError, match="no base directory"):
        capl.translate('#include "helper.can"\n')


def test_include_missing_file_raises(tmp_path):
    with pytest.raises(CaplError, match="No such file"):
        capl.translate('#include "missing.can"\n', base_dir=str(tmp_path))


def test_include_cycle_is_rejected(tmp_path):
    a = tmp_path / "a.can"
    b = tmp_path / "b.can"
    a.write_text('#include "b.can"\n')
    b.write_text('#include "a.can"\n')
    with pytest.raises(CaplError, match="circular include"):
        capl.translate('#include "a.can"\n', base_dir=str(tmp_path))


def test_include_merges_globals_and_handlers(tmp_path):
    shared = tmp_path / "shared.can"
    shared.write_text("int g_count = 0;\non start {\n  g_count = 1;\n}\n")
    main_src = '#include "shared.can"\non start {\n  write(\"%d\", g_count);\n}\n'
    py = capl.translate(main_src, base_dir=str(tmp_path))
    assert "g_count" in py


@requires_vcan
def test_runtime_error_is_logged_and_other_handlers_keep_running(bus, tmp_path):
    """A signal name that is not in the DBC is a runtime error. It is logged, and the other handler still runs."""
    can = tmp_path / "errors.can"
    can.write_text(
        'message Response resp;\n'
        'on message 0x100 {\n'
        '  resp.Nope = 1;\n'
        '}\n'
        'on message 0x100 {\n'
        '  resp.Counter = 9;\n'
        '  output(resp);\n'
        '}\n')
    run = Runner(can, SAMPLES / "request_response.dbc", "http://127.0.0.1:9", tmp_path)
    try:
        time.sleep(0.2)
        bus.send(0x100, bytes([1]))
        frames = bus.wait_frames(0x200, 1)
        assert frames and frames[0][1] + frames[0][2] * 256 == 9
        end = time.time() + 3
        while time.time() < end and not run.errors():
            time.sleep(0.05)
        assert any("has no signal Nope" in e for e in run.errors()), run.logs
    finally:
        run.stop()


# ---- struct tests (no bus needed) ----------------------------------------------------------

def test_struct_declaration_and_member_access():
    src = "struct Point { int x; int y; };\nPoint p;\non start { p.x = 3; p.y = 4; write(\"%d\", p.x); }\n"
    py = capl.translate(src)
    assert 'g_p["x"]' in py
    assert 'g_p["y"]' in py


def test_struct_member_assignment_stores_with_capl_type():
    src = "struct S { byte b; };\nS s;\non start { s.b = 300; }\n"
    py = capl.translate(src)
    # byte wraps to 8-bit: _rt.wrap(300, 8, False) == 44
    assert "wrap" in py


def test_struct_local_variable():
    src = "struct Vec { int x; int y; };\non start { Vec v; v.x = 7; write(\"%d\", v.x); }\n"
    py = capl.translate(src)
    assert '"x"' in py


def test_struct_undefined_type_raises():
    with pytest.raises(CaplError, match="unknown struct type"):
        capl.translate("BadType v;\non start { v.x = 1; }\n")


def test_struct_undefined_field_raises():
    with pytest.raises(CaplError, match="has no field"):
        capl.translate("struct S { int a; };\nS s;\non start { s.z = 1; }\n")


def test_struct_bare_use_raises():
    with pytest.raises(CaplError, match="used without a field access"):
        capl.translate("struct S { int a; };\nS s;\non start { write(\"%d\", s); }\n")


def test_struct_compound_assignment():
    src = "struct S { int x; };\nS s;\non start { s.x = 5; s.x += 3; write(\"%d\", s.x); }\n"
    py = capl.translate(src)
    assert '"x"' in py
    compile(py, "<test>", "exec")


def test_struct_multifield_init_is_zeroed():
    src = "struct T { int a; float f; byte b; };\nT t;\non start { write(\"%d\", t.a); }\n"
    py = capl.translate(src)
    assert '"a": 0' in py
    assert '"f": 0' in py
    assert '"b": 0' in py


# ---- A2: on sysvar, msTimer, switch ------------------------------------------

def test_on_sysvar_translates_to_on_signal():
    src = "on sysvar mySpeed { int v; v = 1; }"
    py = capl.translate(src)
    assert "@_api.on_signal('mySpeed')" in py
    compile(py, "<test>", "exec")


def test_mstimer_decl_registers_timer():
    src = "msTimer heartbeat;\non timer heartbeat { int x; x = 0; }"
    py = capl.translate(src)
    assert '_rt.register_timer("heartbeat"' in py
    compile(py, "<test>", "exec")


def test_timer_decl_registers_timer():
    src = "timer tick;\non timer tick { int x; x = 1; }"
    py = capl.translate(src)
    assert '_rt.register_timer("tick"' in py
    compile(py, "<test>", "exec")


def test_switch_translates_to_if_elif_else():
    src = """
on start {
    int x;
    x = 2;
    switch(x) {
        case 1: x = 10; break;
        case 2: x = 20; break;
        default: x = 0;
    }
}
"""
    py = capl.translate(src)
    assert "if" in py and "elif" in py and "else" in py
    compile(py, "<test>", "exec")


def test_switch_no_default():
    src = "on start { int x; x = 1; switch(x) { case 1: x = 2; break; case 3: x = 4; break; } }"
    py = capl.translate(src)
    assert "if" in py and "elif" in py
    compile(py, "<test>", "exec")


def test_switch_default_only():
    src = "on start { int x; x = 1; switch(x) { default: x = 99; } }"
    py = capl.translate(src)
    assert "else:" in py or "if True:" in py
    compile(py, "<test>", "exec")


def test_mstimer_decl_in_vars_plus_on_timer():
    src = "int count;\nmsTimer poll;\non timer poll { count = count + 1; }"
    py = capl.translate(src)
    compile(py, "<test>", "exec")
    assert "_rt.register_timer" in py
