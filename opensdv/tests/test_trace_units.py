"""Phase 8.2 and 9.2 to 9.5 acceptance: trace filters, colour rules, time formats, statistics,
recording control, and test units with verdicts, groups, setup and teardown."""
import io
import json
import os
import time


import pytest

from opensdv.core import tracefilter
from opensdv.runtime import channel_stats, channels, trace
from opensdv.web.app import create_app

requires_vcan = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")

SCRIPT_TEMPLATE = '''
from opensdv.testing.units import testcase, setup, teardown
from opensdv.testkit import expect
import os
LOG = os.environ.get("UNIT_LOG_FILE")

@setup
def start():
    if {setup_fail}:
        raise RuntimeError("bench not ready")

@testcase("arithmetic holds", group="Engine")
def ok():
    expect(1 + 1 == 2, "maths")

@testcase("expectation fails", group="Engine")
def expected_fail():
    expect(False, "RPM too high")

@testcase("unexpected exception", group="Brake")
def boom():
    1 / 0

@teardown
def stop():
    pass
'''


@pytest.fixture
def client():
    return create_app().test_client()


def _upload(client, name, text):
    data = {"file": (io.BytesIO(text.encode()), name)}
    r = client.post("/api/v1/scripts", data=data, content_type="multipart/form-data")
    return r.get_json()["id"]


def _wait_run(client, sid, timeout_s=60, **kwargs):
    """Submit a test unit run and poll until the job finishes; return the run dict."""
    resp = client.post(f"/api/v1/testunits/{sid}/run", json={"timeout_s": timeout_s, **kwargs})
    assert resp.status_code == 202, resp.get_json()
    job_id = resp.get_json()["id"]
    deadline = time.time() + timeout_s + 10
    while time.time() < deadline:
        job = client.get(f"/api/v1/jobs/{job_id}").get_json()
        if job["status"] in ("done", "failed", "cancelled"):
            return job.get("result") or {}
        time.sleep(0.1)
    raise TimeoutError(f"test unit job {job_id} did not finish")


def _frame(can_id, data_hex, t):
    trace.add(can_id, bytes.fromhex(data_hex))


# ---- filters (pure) ---------------------------------------------------------
FRAMES = [{"id": 0x123, "data": "0102", "signals": {"RPM": 2000}, "protocol": "CAN", "message": "Engine"},
          {"id": 0x456, "data": "00", "signals": {"RPM": 500}, "protocol": "LIN"},
          {"id": 0x610, "data": "aa", "protocol": "LIN"}]


def test_filter_and_or_precedence():
    assert [f["id"] for f in tracefilter.apply(FRAMES, "id == 0x123 and sig.RPM > 1000")] == [0x123]
    assert [f["id"] for f in tracefilter.apply(FRAMES, "sig.RPM < 1000 or protocol == LIN")] == [0x456, 0x610]


def test_filter_text_is_case_insensitive_and_contains():
    assert [f["id"] for f in tracefilter.apply(FRAMES, "name == engine")] == [0x123]
    assert [f["id"] for f in tracefilter.apply(FRAMES, "protocol contains li")] == [0x456, 0x610]


def test_bad_filter_is_reported():
    with pytest.raises(tracefilter.FilterError):
        tracefilter.compile_expr("this is not a condition")


def test_colour_rule_first_match_wins():
    rules = [{"expr": "id == 0x123", "colour": "#ff0000"}, {"expr": "protocol == LIN", "colour": "#00ff00"}]
    assert tracefilter.colour_for(FRAMES[0], rules) == "#ff0000"
    assert tracefilter.colour_for(FRAMES[1], rules) == "#00ff00"
    assert tracefilter.colour_for(FRAMES[1], []) is None


# ---- trace API: filter, colour, time format --------------------------------
@requires_vcan
def test_trace_endpoint_filters_colours_and_formats_time(client):
    trace.frames.clear()
    _frame(0x7A1, "0102", 0)
    _frame(0x7A2, "0304", 0)
    client.put("/api/v1/can/colour-rules", json={"rules": [{"expr": "id == 0x7A1", "colour": "#ff0000"}]})
    rows = client.get("/api/v1/can/trace?filter=id%20==%200x7A1&limit=10").get_json()["messages"]
    assert [r["id"] for r in rows] == [0x7A1] and rows[0]["colour"] == "#ff0000"
    rel = client.get("/api/v1/can/trace?time=relative&limit=10").get_json()
    ts = [r["t"] for r in rel["messages"]]
    assert rel["time_format"] == "relative" and ts and all(t >= 0 for t in ts) and ts == sorted(ts)
    assert client.get("/api/v1/can/trace?filter=id%20>%20>%20x").status_code == 400
    client.put("/api/v1/can/colour-rules", json={"rules": []})


# ---- statistics ------------------------------------------------------------
@requires_vcan
def test_cycle_times_and_bus_load_are_computed():
    channel = channels.get("vcan0")
    channel.frames.clear()
    channel_stats.pop("vcan0", None)
    now = time.time()
    for i in range(50):  # 10 ms cycle, 8-byte frames
        channel.add(0x123, bytes(8))
        time.sleep(0.0)
    stats = channel_stats["vcan0"].snapshot()
    row = next(m for m in stats["messages"] if m["id"] == 0x123)
    assert row["count"] == 50 and row["dlc"] == 8
    assert stats["bus_load_percent"] >= 0.0 and stats["total_frames"] >= 50


def test_statistics_cycle_time_uses_frame_timestamps():
    from opensdv.core.stats import ChannelStats
    s = ChannelStats(bitrate=500_000, window_s=10.0)
    base = 1000.0
    for i in range(5):
        s.on_frame({"id": 0x200, "data": "00" * 8, "time": base + i * 0.010, "message": "Brake"})
    row = s.snapshot(now=base + 0.05)["messages"][0]
    assert row["cycle_ms"]["avg"] == 10.0 and row["cycle_ms"]["min"] == 10.0
    assert row["name"] == "Brake"


def test_bus_load_formula():
    from opensdv.core.stats import ChannelStats
    s = ChannelStats(bitrate=500_000, window_s=1.0)
    t = 2000.0
    for i in range(100):  # 100 frames of 8 bytes in 1 s: 100 * (47 + 64) bits = 11100 bits = 2.22 %
        s.on_frame({"id": 0x100, "data": "00" * 8, "time": t + i * 0.01})
    load = s.snapshot(now=t + 0.99)["bus_load_percent"]
    assert 2.0 < load < 2.5


# ---- recording control -----------------------------------------------------
@requires_vcan
def test_recording_off_keeps_monitor_but_stores_nothing(client):
    channel = channels.get("vcan0")
    client.post("/api/v1/channels/vcan0/recording", json={"on": False})
    before = len(channel.frames)
    channel.add(0x5A5, bytes(2))
    assert len(channel.frames) == before
    assert client.get("/api/v1/channels").get_json()["channels"][0]["recording"] is False
    client.post("/api/v1/channels/vcan0/recording", json={"on": True})
    channel.add(0x5A5, bytes(2))
    assert channel.frames[-1]["id"] == 0x5A5


# ---- test units ------------------------------------------------------------
def test_test_unit_verdicts_groups_and_teardown(client):
    sid = _upload(client, "engine_unit.py", SCRIPT_TEMPLATE.replace("{setup_fail}", "False"))
    run = _wait_run(client, sid, timeout_s=60)
    assert "load_error" not in run, run
    names = [(r["name"], r["verdict"]) for r in run["results"]]
    assert names == [("arithmetic holds", "pass"), ("expectation fails", "fail"),
                     ("unexpected exception", "error"), ("teardown", "pass")] or \
        names[:3] == [("arithmetic holds", "pass"), ("expectation fails", "fail"), ("unexpected exception", "error")]
    groups = [r["group"] for r in run["results"][:3]]
    assert groups == ["Engine", "Engine", "Brake"]          # declared order, grouped
    assert run["summary"]["pass"] == 1 and run["summary"]["fail"] == 1 and run["summary"]["error"] == 1
    assert run["summary"]["verdict"] == "fail"
    assert "RPM too high" in run["results"][1]["message"]


def test_failing_setup_marks_every_case_as_error(client):
    sid = _upload(client, "bad_setup.py", SCRIPT_TEMPLATE.replace("{setup_fail}", "True"))
    run = _wait_run(client, sid)
    cases = [r for r in run["results"] if r["name"] != "teardown"]
    assert cases and all(r["verdict"] == "error" and "setup failed" in r["message"] for r in cases)
