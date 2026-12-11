"""Phase 8.3 and 8.4 acceptance: DBC multiplexing, ASC export and replay with timing, CSV export."""
import os
import time

import pytest

from opensdv.core import can_io, dbc
from opensdv.runtime import channels, trace
from opensdv.testing.replay import parse_asc
from opensdv.web.app import create_app

requires_vcan = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")

MUX_DBC = '''BO_ 800 Climate: 8 HVAC
 SG_ Mode M : 0|4@1+ (1,0) [0|15] "" Dash
 SG_ SetpointA m0 : 8|8@1+ (0.5,10) [10|40] "C" Dash
 SG_ FanSpeed m1 : 8|8@1+ (1,0) [0|255] "rpm" Dash
 SG_ Plain : 16|8@1+ (1,0) [0|255] "" Dash
'''


def test_multiplexed_signals_present_only_for_their_switch_value():
    msg = dbc.parse(MUX_DBC)[800]
    mode0 = dbc.decode(msg, dbc.encode(msg, {"Mode": 0, "SetpointA": 22.5, "Plain": 7}))
    assert "SetpointA" in mode0 and "FanSpeed" not in mode0 and mode0["SetpointA"] == 22.5
    mode1 = dbc.decode(msg, dbc.encode(msg, {"Mode": 1, "FanSpeed": 120, "Plain": 9}))
    assert "FanSpeed" in mode1 and "SetpointA" not in mode1 and mode1["Plain"] == 9


def test_encoding_a_signal_for_the_wrong_switch_value_is_refused():
    msg = dbc.parse(MUX_DBC)[800]
    with pytest.raises(ValueError):
        dbc.encode(msg, {"Mode": 1, "SetpointA": 22.5})


@pytest.fixture
def client():
    return create_app().test_client()


@requires_vcan
def test_asc_export_round_trips_through_the_replay_parser(client):
    trace_obj = channels.get("vcan0")
    trace_obj.frames.clear()
    for i, cid in enumerate([0x321, 0x322, 0x7FF]):
        trace.add(cid, bytes([i, 0xAB, 0x10]))
    asc = client.get("/api/v1/can/export.asc?channel=vcan0").get_data(as_text=True)
    parsed = parse_asc(asc)
    assert [p[1] for p in parsed] == [0x321, 0x322, 0x7FF]
    assert parsed[1][2] == bytes([1, 0xAB, 0x10])


@requires_vcan
def test_csv_export_has_header_and_one_row_per_frame(client):
    trace_obj = channels.get("vcan0")
    trace_obj.frames.clear()
    trace.add(0x111, bytes([0xCA, 0xFE]))
    csv_text = client.get("/api/v1/can/export.csv?channel=vcan0").get_data(as_text=True)
    lines = csv_text.strip().splitlines()
    assert lines[0] == "time,channel,id,name,dlc,data,fd,brs,esi,signals"
    assert lines[1].split(",")[2] == "0x111" and lines[1].split(",")[5] == "cafe"


@requires_vcan
def test_replay_sends_frames_in_order_with_recorded_spacing(client):
    asc = "\n".join(f"{i * 0.02:.6f} 1  {0x200 + i:X}  Rx   d 2 0{i} AA" for i in range(5)) + "\n"
    listener = can_io.open_socket("vcan0", recv_own=True, timeout=0.05)
    received = []
    try:
        r = client.post("/api/v1/replay", json={"channel": "vcan0", "asc": asc, "speed": 1.0})
        assert r.status_code == 201
        job_id = r.get_json()["id"]
        t0 = time.time()
        while time.time() - t0 < 3 and len(received) < 5:
            try:
                raw = listener.recv(16)
                cid, _ = can_io.decode(raw)
                if 0x200 <= cid <= 0x204:
                    received.append((cid, time.time()))
            except TimeoutError:
                pass
        assert [c for c, _ in received] == [0x200, 0x201, 0x202, 0x203, 0x204]
        gap = received[4][1] - received[0][1]
        assert 0.06 < gap < 0.25  # 4 gaps of 20 ms = 80 ms, with scheduling slack
        assert client.get(f"/api/v1/replay/{job_id}").get_json()["state"] == "done"
    finally:
        listener.close()
