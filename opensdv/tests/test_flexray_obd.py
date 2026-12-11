"""FlexRay dynamic segment (minislots sent only when pending) and OBD-II Mode 01/03/04 over ISO-TP on vcan0."""
import json
import os
import threading
import time
import urllib.request

import pytest
from werkzeug.serving import make_server

import opensdv.core.can_io as can_io
from opensdv.protocols.obdii import (FUNCTIONAL_ADDR, PIDS, ObdClient, ObdServer, decode_pid, encode_pid,
                                     supported_bitmap)
from opensdv.protocols.schedules import FLEXRAY_DYN_BASE, FLEXRAY_BASE, FlexRayCluster, classify

requires_vcan = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")


def _capture(seconds, start=None):
    """Every frame on vcan0 for `seconds`, as (can_id, data) in arrival order. The listener is open before
    `start()` runs, so frames from the first cycle are not missed."""
    sock = can_io.open_socket("vcan0", recv_own=False, timeout=0.02)
    if start:
        start()
    frames, end = [], time.time() + seconds
    try:
        while time.time() < end:
            try:
                frames.append(can_io.decode(sock.recv(can_io.RECV_SIZE)))
            except TimeoutError:
                continue
    finally:
        sock.close()
    return frames


# ---- FlexRay dynamic segment -------------------------------------------------

def test_dynamic_slot_ids_map_to_their_own_range_and_classify_as_flexray():
    assert FLEXRAY_DYN_BASE == 0x780
    assert classify(FLEXRAY_DYN_BASE + 5) == "FlexRay"
    assert classify(FLEXRAY_BASE + 1) == "FlexRay"


def test_dynamic_segment_must_fit_in_cycle_and_pending_must_target_configured_slot():
    with pytest.raises(ValueError):
        FlexRayCluster("vcan0", cycle_ms=1, slots=[], dynamic_slots=[1, 2, 3], minislot_ms=0.5)
    cluster = FlexRayCluster("vcan0", cycle_ms=20, slots=[], dynamic_slots=[4])
    with pytest.raises(ValueError):
        cluster.set_dynamic_pending(9, b"\x01")  # not a configured minislot
    with pytest.raises(ValueError):
        cluster.set_dynamic_pending(4, b"\x00" * 9)  # longer than a classic CAN frame


@requires_vcan
def test_dynamic_minislot_without_pending_data_sends_nothing_and_pending_one_does():
    """Minislots 4, 5 and 6 are all configured. Only slot 5 gets data, so only slot 5 may appear on the bus,
    exactly once (the pending frame is consumed by its transmission). Slots 4 and 6 must never appear, and the
    cluster's own counters must show those minislots were skipped rather than sent."""
    cluster = FlexRayCluster("vcan0", cycle_ms=20, slots=[{"slot": 1, "data": "aa"}],
                             dynamic_slots=[4, 5, 6], minislot_ms=0.5)
    cluster.set_dynamic_pending(5, b"\x55\x66")
    try:
        frames = _capture(0.25, start=cluster.start)  # about 12 cycles
    finally:
        cluster.stop()
    ids = [cid for cid, _ in frames]
    assert ids.count(FLEXRAY_DYN_BASE + 5) == 1, "pending minislot 5 should transmit exactly once"
    assert FLEXRAY_DYN_BASE + 4 not in ids, "minislot 4 had no data, so no frame may go out"
    assert FLEXRAY_DYN_BASE + 6 not in ids, "minislot 6 had no data, so no frame may go out"
    sent = [d for cid, d in frames if cid == FLEXRAY_DYN_BASE + 5]
    assert sent == [b"\x55\x66"]
    assert cluster.dynamic_frames == 1
    assert cluster.dynamic_skipped >= 2 * (cluster.cycles - 1)  # slots 4 and 6 were skipped every cycle
    assert cluster.cycles >= 10


@requires_vcan
def test_dynamic_frame_follows_static_segment_in_the_same_cycle():
    cluster = FlexRayCluster("vcan0", cycle_ms=20, slots=[{"slot": 1, "data": "aa"}],
                             dynamic_slots=[5], minislot_ms=0.5)
    cluster.set_dynamic_pending(5, b"\x01")
    try:
        ids = [cid for cid, _ in _capture(0.1, start=cluster.start)]
    finally:
        cluster.stop()
    assert FLEXRAY_BASE + 1 in ids and FLEXRAY_DYN_BASE + 5 in ids
    assert ids.index(FLEXRAY_BASE + 1) < ids.index(FLEXRAY_DYN_BASE + 5)  # static slot first, dynamic after


@requires_vcan
def test_static_only_cluster_is_unchanged_by_the_dynamic_code_path():
    cluster = FlexRayCluster("vcan0", cycle_ms=20, slots=[{"slot": 2, "data": "bb"}])
    try:
        ids = [cid for cid, _ in _capture(0.15, start=cluster.start)]
    finally:
        cluster.stop()
    assert ids.count(FLEXRAY_BASE + 2) >= 5
    assert not any(FLEXRAY_DYN_BASE <= cid < FLEXRAY_DYN_BASE + 0x80 for cid in ids)


# ---- OBD-II formulas (SAE J1979) ---------------------------------------------

@pytest.mark.parametrize("pid,raw,expected", [
    (0x0C, bytes([0x1A, 0xF8]), 1726.0),     # ((0x1A*256)+0xF8)/4
    (0x0C, bytes([0x1F, 0x40]), 2000.0),
    (0x0D, bytes([0x58]), 88),                # speed is the raw byte in km/h
    (0x05, bytes([0x7B]), 83),                # coolant A-40
    (0x0F, bytes([0x28]), 0),                 # intake air A-40 (0x28 = 40)
    (0x11, bytes([0xFF]), 100.0),             # throttle A*100/255
    (0x2F, bytes([0x80]), 128 * 100 / 255),   # fuel level A*100/255
    (0x04, bytes([0x00]), 0.0),               # engine load A*100/255
    (0x0A, bytes([0x55]), 0x55 * 3),          # fuel pressure A*3 kPa
    (0x0B, bytes([0x65]), 0x65),              # MAP is raw byte in kPa
    (0x0E, bytes([0x80]), 0.0),               # timing advance 0x80/2 - 64 = 0
    (0x10, bytes([0x03, 0xE8]), 10.0),        # MAF (0x03E8=1000)/100 = 10 g/s
])
def test_pid_decode_matches_sae_j1979_formula(pid, raw, expected):
    value, _unit = decode_pid(pid, raw)
    assert value == pytest.approx(expected)


def test_pid_encode_round_trips_within_resolution():
    samples = {0x0C: [0, 800, 3000, 16383.75], 0x05: [-40, 0, 90, 215], 0x0F: [-40, 30, 215],
               0x0D: [0, 88, 255], 0x11: [0, 20, 100], 0x2F: [0, 50, 100], 0x04: [0, 40, 100],
               0x0A: [0, 150, 765], 0x0B: [0, 101, 255], 0x0E: [-64, 0, 63.5], 0x10: [0, 10.0, 655.35]}
    assert set(samples) == set(PIDS)
    for pid, values in samples.items():
        if pid == 0x0C:
            resolution = 0.25
        elif pid == 0x10:
            resolution = 0.01
        elif pid == 0x0E:
            resolution = 0.5
        elif PIDS[pid]["unit"] == "%":
            resolution = 100 / 255
        else:
            resolution = 3.0 if pid == 0x0A else 1.0
        for value in values:
            decoded, _ = decode_pid(pid, encode_pid(pid, value))
            assert abs(decoded - value) <= resolution + 1e-9, (pid, value, decoded)


def test_supported_bitmap_marks_configured_pids():
    bitmap = int.from_bytes(supported_bitmap([0x05, 0x0C, 0x2F], base=0x00), "big")
    assert bitmap & (1 << (32 - 0x0C))
    assert bitmap & (1 << (32 - 0x05))
    assert not bitmap & (1 << (32 - 0x0D))


# ---- OBD-II over ISO-TP on vcan0 ---------------------------------------------

SET_VALUES = {0x0C: 3000, 0x0D: 88, 0x05: 90, 0x2F: 50, 0x11: 20, 0x04: 40, 0x0F: 30,
             0x0A: 150, 0x0B: 101, 0x0E: 10.0, 0x10: 14.5}


@requires_vcan
def test_obd_each_pid_round_trips_over_isotp_can():
    server = ObdServer("vcan0", req_id=0x7E2, resp_id=0x7EA, values=SET_VALUES)
    server.start()
    client = ObdClient("vcan0", req_id=0x7E2, resp_id=0x7EA, timeout=2.0)
    try:
        for pid, value in SET_VALUES.items():
            decoded, unit, raw = client.request(pid)
            assert unit == PIDS[pid]["unit"]
            resolution = 0.25 if pid == 0x0C else (100 / 255 if unit == "%" else 1.0)
            assert abs(decoded - value) <= resolution, f"PID 0x{pid:02X}: set {value}, decoded {decoded}"
        server.set_value(0x0C, 6904 / 4)  # change a value and read it back over the wire
        assert client.request(0x0C)[0] == 1726.0
        with pytest.raises(ValueError):
            client.request(0x1C)  # PID not configured on this ECU: negative response
    finally:
        client.close()
        server.stop()


@requires_vcan
def test_obd_pid_zero_bitmap_over_isotp_can():
    server = ObdServer("vcan0", req_id=0x7E4, resp_id=0x7EC, values={0x0C: 0, 0x0D: 0})
    server.start()
    client = ObdClient("vcan0", req_id=0x7E4, resp_id=0x7EC, timeout=2.0)
    try:
        bitmap = int.from_bytes(client.request_raw(0x00), "big")
        assert bitmap & (1 << (32 - 0x0C)) and bitmap & (1 << (32 - 0x0D))
        assert not bitmap & (1 << (32 - 0x05))
    finally:
        client.close()
        server.stop()


@pytest.fixture(scope="module")
def live_server():
    from opensdv.web.app import create_app
    from opensdv.runtime import trace
    trace.start()
    server = make_server("127.0.0.1", 0, create_app(), threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    trace.stop()


def _call(base, method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read() or b"{}")


@requires_vcan
def test_obd_rest_start_query_update_and_stop(live_server):
    base = live_server
    srv = _call(base, "POST", "/api/v1/obd/servers", {"req_id": "0x7E6", "resp_id": "0x7EE",
                                                      "pids": {"0x0C": 800, "0x05": 90}})
    sid = srv["id"]
    try:
        rpm = _call(base, "POST", "/api/v1/obd/request", {"server_id": sid, "pid": "0x0C"})
        assert rpm["value"] == 800 and rpm["unit"] == "rpm" and rpm["raw"] == "0c80"
        _call(base, "POST", f"/api/v1/obd/servers/{sid}/pids", {"pids": {"0x0C": 3000}})
        assert _call(base, "POST", "/api/v1/obd/request", {"server_id": sid, "pid": 0x0C})["value"] == 3000
        coolant = _call(base, "POST", "/api/v1/obd/request", {"server_id": sid, "pid": 5})
        assert coolant["value"] == 90
    finally:
        _call(base, "DELETE", f"/api/v1/obd/servers/{sid}")


@requires_vcan
def test_flexray_dynamic_rest_queue_and_status(live_server):
    base = live_server
    _call(base, "POST", "/api/v1/flexray/clusters", {"cycle_ms": 20, "slots": [{"slot": 1, "data": "aa"}],
                                                     "dynamic_slots": [4, 5], "minislot_ms": 0.5})
    try:
        out = _call(base, "POST", "/api/v1/flexray/clusters/dynamic", {"slot": 5, "data": "1234"})
        assert out["queued"] == 5
        time.sleep(0.1)
        status = _call(base, "GET", "/api/v1/flexray/clusters/dynamic")
        assert status["dynamic_frames_sent"] == 1 and status["pending"] == {}
        assert status["minislots_skipped"] > 0
        with pytest.raises(Exception):
            _call(base, "POST", "/api/v1/flexray/clusters/dynamic", {"slot": 9, "data": "00"})
    finally:
        _call(base, "DELETE", "/api/v1/flexray/clusters")


# ---- OBD-II Mode 03, Mode 04, functional addressing -------------------------

@requires_vcan
def test_obd_mode03_read_dtcs_and_mode04_clear():
    # Use distinct IDs (0x6E0/0x6E8) to avoid conflicts with other tests on 0x7E0/0x7E8
    server = ObdServer("vcan0", req_id=0x6E0, resp_id=0x6E8)
    server.start()
    client = ObdClient("vcan0", req_id=0x6E0, resp_id=0x6E8, timeout=2.0)
    try:
        assert client.read_dtcs() == []               # no DTCs initially
        server.set_dtc(0x0123)                        # P0123
        server.set_dtc(0x0456)                        # P0456
        dtcs = client.read_dtcs()
        assert set(dtcs) == {0x0123, 0x0456}
        server.set_dtc(0x0123)                        # duplicate — should not double-add
        assert len(client.read_dtcs()) == 2
        client.clear_dtcs()                           # Mode 04
        assert client.read_dtcs() == []
    finally:
        client.close()
        server.stop()


@requires_vcan
def test_obd_functional_addressing_0x7df():
    """Scan-tool broadcasts on 0x7DF; the ECU responds on its physical response address 0x6E8."""
    # Use distinct IDs (0x6E0/0x6E8) to avoid conflicts with other tests on 0x7E0/0x7E8
    server = ObdServer("vcan0", req_id=0x6E0, resp_id=0x6E8, values={0x0D: 60})
    server.start()
    # Client sends on functional address (0x7DF), listens on the ECU's physical response address (0x6E8)
    func_client = ObdClient("vcan0", req_id=FUNCTIONAL_ADDR, resp_id=0x6E8, timeout=2.0)
    try:
        speed, unit, _ = func_client.request(0x0D)
        assert speed == 60 and unit == "km/h"
    finally:
        func_client.close()
        server.stop()


@requires_vcan
def test_obd_dtc_rest_endpoints(live_server):
    base = live_server
    srv = _call(base, "POST", "/api/v1/obd/servers", {"req_id": "0x7E0", "resp_id": "0x7E8"})
    sid = srv["id"]
    try:
        assert srv["dtcs"] == []
        r = _call(base, "POST", f"/api/v1/obd/servers/{sid}/dtcs", {"dtcs": ["0x0123", "0x0456"]})
        assert set(r["dtcs"]) == {"0x0123", "0x0456"}
        r = _call(base, "DELETE", f"/api/v1/obd/servers/{sid}/dtcs")
        assert r["dtcs"] == []
    finally:
        _call(base, "DELETE", f"/api/v1/obd/servers/{sid}")
