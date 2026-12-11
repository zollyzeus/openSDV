"""Sprint 1: CAPL core language feature tests.

Covers: variables{} block, ternary, on message *, on preStart/preStop/stopMeasurement,
        $Signal, @sysvar, timeNow/timeNowNS, string functions, file I/O,
        #define, elCount, arrays of structs.
"""
import pytest
from opensdv.scripting.capl import translate
from opensdv.scripting.capl_parser import CaplError


# ---------------------------------------------------------------------------
# variables {} block
# ---------------------------------------------------------------------------

def test_variables_block_global_decl():
    src = """
variables {
  int speed;
  float temp;
}
on start {
  speed = 100;
}
"""
    out = translate(src)
    assert "speed" in out
    assert "@_api.on_start" in out


def test_variables_block_with_timer():
    src = """
variables {
  msTimer heartbeat;
  int counter;
}
on start {
  setTimer(heartbeat, 100);
}
on timer heartbeat {
  counter = counter + 1;
}
"""
    out = translate(src)
    assert "_rt.register_timer(" in out
    assert "@_api.on_start" in out


def test_variables_block_with_struct():
    src = """
variables {
  int x;
}
struct Point {
  int x;
  int y;
};
Point p;
on start {
  p.x = 10;
  p.y = 20;
}
"""
    out = translate(src)
    assert "@_api.on_start" in out


# ---------------------------------------------------------------------------
# Ternary ?:
# ---------------------------------------------------------------------------

def test_ternary_basic():
    src = """
on start {
  int x;
  x = 5 > 3 ? 1 : 0;
  write("%d", x);
}
"""
    out = translate(src)
    assert "(1 if" in out or "if" in out


def test_ternary_nested():
    src = """
on start {
  int x;
  int y;
  x = 10;
  y = x > 5 ? (x > 8 ? 2 : 1) : 0;
}
"""
    out = translate(src)
    assert "@_api.on_start" in out


def test_ternary_in_expression():
    src = """
on start {
  int a;
  int b;
  a = 3;
  b = a > 0 ? a * 2 : -a;
  write("%d", b);
}
"""
    out = translate(src)
    assert "@_api.on_start" in out


# ---------------------------------------------------------------------------
# on message *
# ---------------------------------------------------------------------------

def test_on_message_star():
    src = """
on message * {
  write("got frame %d", this.id);
}
"""
    out = translate(src)
    assert "@_api.on_message_star" in out


def test_on_message_star_with_id_check():
    src = """
on message * {
  if (this.id == 0x100) {
    write("engine frame");
  }
}
"""
    out = translate(src)
    assert "@_api.on_message_star" in out


# ---------------------------------------------------------------------------
# on preStart / preStop / stopMeasurement
# ---------------------------------------------------------------------------

def test_on_prestart():
    src = """
on preStart {
  write("initializing");
}
"""
    out = translate(src)
    assert "@_api.on_prestart" in out


def test_on_prestop():
    src = """
on preStop {
  write("stopping");
}
"""
    out = translate(src)
    assert "@_api.on_prestop" in out


def test_on_stop_measurement():
    src = """
on stopMeasurement {
  write("measurement done");
}
"""
    out = translate(src)
    assert "@_api.on_stop_measurement" in out


def test_all_lifecycle_handlers():
    src = """
on preStart { write("pre-start"); }
on start { write("start"); }
on stopMeasurement { write("stop-meas"); }
on preStop { write("pre-stop"); }
"""
    out = translate(src)
    assert "@_api.on_prestart" in out
    assert "@_api.on_start" in out
    assert "@_api.on_stop_measurement" in out
    assert "@_api.on_prestop" in out


# ---------------------------------------------------------------------------
# $Signal and @sysvar
# ---------------------------------------------------------------------------

def test_signal_ref_read():
    src = """
on start {
  float rpm;
  rpm = $EngineRPM;
  write("%f", rpm);
}
"""
    out = translate(src)
    assert "_rt.get_signal(" in out
    assert "EngineRPM" in out


def test_sysvar_ref_read():
    src = """
on start {
  int v;
  v = @Engine::RPM;
  write("%d", v);
}
"""
    out = translate(src)
    assert "_rt.get_value(" in out


def test_sysvar_ref_write():
    src = """
on start {
  @Engine::RPM = 3000;
}
"""
    out = translate(src)
    assert "_rt.put_value(" in out


def test_signal_ref_write():
    src = """
on start {
  $Throttle = 0.5;
}
"""
    out = translate(src)
    assert "_rt.set_signal(" in out
    assert "Throttle" in out


# ---------------------------------------------------------------------------
# timeNow / timeNowNS
# ---------------------------------------------------------------------------

def test_time_now():
    src = """
on start {
  long t;
  t = timeNow();
  write("%d", t);
}
"""
    out = translate(src)
    assert "_rt.time_now()" in out


def test_time_now_ns():
    src = """
on start {
  long t;
  t = timeNowNS();
  write("%d", t);
}
"""
    out = translate(src)
    assert "_rt.time_now_ns()" in out


# ---------------------------------------------------------------------------
# String functions
# ---------------------------------------------------------------------------

def test_strlen():
    src = """
on start {
  int n;
  n = strlen("hello");
  write("%d", n);
}
"""
    out = translate(src)
    assert "_rt.str_len(" in out


def test_strcmp():
    src = """
on start {
  int r;
  r = strcmp("abc", "abc");
  write("%d", r);
}
"""
    out = translate(src)
    assert "_rt.str_cmp(" in out


def test_strcpy():
    src = """
char buf[32];
on start {
  strcpy(buf, "hello");
  write("%s", buf);
}
"""
    out = translate(src)
    assert "_rt.str_cpy(" in out


def test_strcat():
    src = """
char buf[32];
on start {
  strcpy(buf, "hello");
  strcat(buf, " world");
}
"""
    out = translate(src)
    assert "_rt.str_cat(" in out


def test_strstr():
    src = """
on start {
  int pos;
  pos = strstr("hello world", "world");
  write("%d", pos);
}
"""
    out = translate(src)
    assert "_rt.str_str(" in out


def test_snprintf():
    src = """
char buf[64];
on start {
  snprintf(buf, 64, "val=%d", 42);
  write("%s", buf);
}
"""
    out = translate(src)
    assert "_rt.snprintf(" in out


# ---------------------------------------------------------------------------
# File I/O
# ---------------------------------------------------------------------------

def test_file_open_close():
    src = """
on start {
  int h;
  h = fileOpen("test.txt", "w");
  fileClose(h);
}
"""
    out = translate(src)
    assert "_rt.file_open(" in out
    assert "_rt.file_close(" in out


def test_file_write():
    src = """
on start {
  int h;
  h = fileOpen("out.txt", "w");
  fileWrite(h, "value=%d", 42);
  fileClose(h);
}
"""
    out = translate(src)
    assert "_rt.file_write(" in out


def test_file_read():
    src = """
char buf[128];
on start {
  int h;
  h = fileOpen("in.txt", "r");
  fileRead(h, buf, 128);
  fileClose(h);
}
"""
    out = translate(src)
    assert "_rt.file_read(" in out


def test_file_get_string():
    src = """
char line[256];
on start {
  int h;
  h = fileOpen("data.txt", "r");
  fileGetString(line, 256, h);
  fileClose(h);
}
"""
    out = translate(src)
    assert "_rt.file_get_string(" in out


# ---------------------------------------------------------------------------
# #define preprocessing
# ---------------------------------------------------------------------------

def test_define_integer():
    src = """
#define MAX_SPEED 200
on start {
  int s;
  s = MAX_SPEED;
  write("%d", s);
}
"""
    out = translate(src)
    assert "200" in out


def test_define_substitution():
    src = """
#define THRESHOLD 50
on start {
  int x;
  x = 10;
  if (x > THRESHOLD) {
    write("over");
  }
}
"""
    out = translate(src)
    assert "50" in out


# ---------------------------------------------------------------------------
# elCount
# ---------------------------------------------------------------------------

def test_elcount_basic():
    src = """
int arr[16];
on start {
  int n;
  n = elCount(arr);
  write("%d", n);
}
"""
    out = translate(src)
    assert "16" in out


def test_elcount_in_loop():
    src = """
int data[8];
on start {
  int i;
  for (i = 0; i < elCount(data); i++) {
    data[i] = i;
  }
}
"""
    out = translate(src)
    assert "8" in out


# ---------------------------------------------------------------------------
# Arrays of structs
# ---------------------------------------------------------------------------

def test_struct_array_declare():
    src = """
struct Fault {
  int code;
  int count;
};
Fault faults[10];
on start {
  faults[0].code = 42;
  faults[0].count = 1;
}
"""
    out = translate(src)
    assert "faults" in out
    assert "@_api.on_start" in out


def test_struct_array_read():
    src = """
struct Item {
  int id;
  float value;
};
Item items[5];
on start {
  int x;
  items[2].id = 99;
  x = items[2].id;
  write("%d", x);
}
"""
    out = translate(src)
    assert "@_api.on_start" in out
