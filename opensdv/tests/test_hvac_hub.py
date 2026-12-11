"""tools/hvac_hub.py + hil_can_server.py: one shared climate state for panel, head unit, cluster."""
import json
import socket
import sys
import threading
import time
import urllib.request
from http.server import HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))
import hil_can_server as srv  # noqa: E402
from hvac_hub import EV_AC, EV_FAN, EV_SYNC, EV_TEMP, HvacHub, build_event  # noqa: E402


def make_hub(**kw):
    return HvacHub(group=None, port=0, bind="127.0.0.1", **kw)   # port 0: ephemeral, no multicast


def sink_socket():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0)); s.settimeout(1)
    return s


def test_panel_change_is_published_to_sinks():
    rx = sink_socket()
    hub = make_hub(sinks=[("127.0.0.1", rx.getsockname()[1])])
    try:
        assert hub.set_from_panel(temp=27, ac=True, fan=4)
        got = {}
        for _ in range(3):
            d = rx.recv(64)
            got[int.from_bytes(d[2:4], "big")] = d[16]
        assert got == {EV_TEMP: 27, EV_AC: 1, EV_FAN: 4}
        assert hub.snapshot()["source"] == "panel" and hub.snapshot()["rev"] == 1
        assert not hub.set_from_panel(temp=27, ac=True, fan=4)      # unchanged: not re-published
    finally:
        hub.close(); rx.close()


def test_head_unit_event_updates_state_and_notifies_cluster_path():
    seen = []
    hub = make_hub(on_change=seen.append)
    try:
        assert hub.apply_packet(build_event(EV_TEMP, 25), src_port=5000)
        assert hub.apply_packet(build_event(EV_FAN, 3), src_port=5000)
        s = hub.snapshot()
        assert (s["temp"], s["fan"], s["source"]) == (25, 3, "head-unit")
        assert len(seen) == 2 and seen[-1]["fan"] == 3
        assert not hub.apply_packet(build_event(EV_FAN, 3), src_port=5000)   # no change: no callback
        assert len(seen) == 2
    finally:
        hub.close()


def test_own_echo_and_garbage_ignored_and_values_clamped():
    hub = make_hub()
    try:
        assert not hub.apply_packet(build_event(EV_TEMP, 29), src_port=hub.tx_port)   # own multicast echo
        assert not hub.apply_packet(build_event(EV_TEMP, 29)[:16], src_port=1)
        bad = bytearray(build_event(EV_TEMP, 29)); bad[1] = 0x09
        assert not hub.apply_packet(bytes(bad), src_port=1)
        assert not hub.apply_packet(build_event(EV_TEMP, 0), src_port=1)               # 0 = no setpoint
        hub.apply_packet(build_event(EV_TEMP, 99), src_port=1)
        hub.apply_packet(build_event(EV_FAN, 0xFF), src_port=1)
        s = hub.snapshot()
        assert s["temp"] == 30 and s["fan"] == 5
    finally:
        hub.close()


def test_hvac_frame_matches_legacy_encoder():
    st = {"temp": 27, "fan": 4, "ac": 1, "ambient": 30}
    legacy = [f for f in srv.encode_signals({"hvac_setpoint": 27, "hvac_fan": 4, "hvac_ac_on": True,
                                             "ambient_temp": 30}) if f[0] == 590][0]
    assert srv.hvac_frame(st) == legacy


def test_http_post_get_roundtrip_with_hub(monkeypatch):
    sent = []
    monkeypatch.setattr(srv, "can_send", lambda i, d, iface=None: sent.append((i, d)))
    hub = make_hub(on_change=srv.send_hvac)
    monkeypatch.setattr(srv, "HUB", hub)
    httpd = HTTPServer(("127.0.0.1", 0), srv.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{httpd.server_address[1]}"
    post = lambda b: json.load(urllib.request.urlopen(urllib.request.Request(
        url, json.dumps(b).encode(), {"Content-Type": "application/json"})))
    try:
        r = post({"hvac_setpoint": 24, "hvac_fan": 2, "hvac_ac_on": True, "ambient_temp": 28})
        assert [f.split("#")[0] for f in r["frames"]] == ["24E"]
        assert json.load(urllib.request.urlopen(url))["hvac"]["temp"] == 24
        # a request without HVAC keys must not emit (or revert) climate
        r = post({"speed": 50})
        assert not any(f.startswith("24E") for f in r["frames"])
        # head-unit change lands in shared state and goes out as CAN 0x24E
        sent.clear()
        hub.apply_packet(build_event(EV_FAN, 5), src_port=1)
        assert sent and sent[-1][0] == 590 and (sent[-1][1][1] & 0xF) == 5
        g = json.load(urllib.request.urlopen(url))["hvac"]
        assert (g["fan"], g["source"]) == (5, "head-unit")
    finally:
        httpd.shutdown(); hub.close()


def test_head_unit_change_is_fanned_out_to_other_sinks():
    rx = sink_socket()
    hub = make_hub(sinks=[("127.0.0.1", rx.getsockname()[1])])
    try:
        assert hub.apply_packet(build_event(EV_FAN, 4), src_port=5000)
        got = {}
        for _ in range(3):
            d = rx.recv(64)
            got[int.from_bytes(d[2:4], "big")] = d[16]
        assert got[EV_FAN] == 4
    finally:
        hub.close(); rx.close()


def test_head_unit_keepalive_repeat_does_not_override_panel():
    hub = HvacHub(group=None, port=0, bind="127.0.0.1")
    try:
        assert hub.apply_packet(build_event(EV_TEMP, 21), src_port=5000, src_ip="10.0.0.9")   # user action
        hub.set_from_panel(temp=25)                                                           # panel wins
        assert not hub.apply_packet(build_event(EV_TEMP, 21), src_port=5000, src_ip="10.0.0.9")  # keepalive
        assert hub.snapshot()["temp"] == 25
        assert hub.apply_packet(build_event(EV_TEMP, 23), src_port=5000, src_ip="10.0.0.9")   # real change
        assert hub.snapshot()["temp"] == 23
    finally:
        hub.close()


def test_head_unit_cruise_commands_follow_the_cc_rules():
    from hvac_hub import EV_CC_CMD
    seen = []
    hub = make_hub(on_cc=lambda cmd, snap: seen.append((cmd, snap["cc_state"], snap["cc_set"])))
    session = [100]

    def press(cmd):
        session[0] += 1                              # every button press is a new SOME/IP session
        return hub.apply_packet(build_event(EV_CC_CMD, cmd, session[0]), src_port=5000, src_ip="10.0.0.9")

    try:
        hub.vehicle_kmh = 10
        press(1)                                     # SET below minimum speed: refused, but still reported
        assert seen[-1] == (1, 0, 0)
        hub.vehicle_kmh = 72.4
        assert press(1) and seen[-1] == (1, 1, 72)   # SET captures the current speed
        press(4); press(4)                           # two real presses
        assert hub.cc["set"] == 82
        press(5)
        assert hub.cc["set"] == 77
        pkt = build_event(EV_CC_CMD, 4, 500)         # the same datagram arriving via multicast and via the sink
        assert hub.apply_packet(pkt, src_port=5000, src_ip="10.0.0.9")
        assert not hub.apply_packet(pkt, src_port=5000, src_ip="10.0.0.9")
        assert not hub.apply_packet(pkt, src_port=6123, src_ip="127.0.0.1")   # copy via NAT: other source port
        assert hub.cc["set"] == 82
        press(3)
        assert hub.cc["state"] == 0
        press(5)
        assert hub.cc["set"] == 82                   # DECEL only acts while active
        press(2)
        assert hub.cc == {"state": 1, "set": 82}     # RESUME
        s = hub.snapshot()
        assert s["cc_state"] == 1 and s["cc_set"] == 82
    finally:
        hub.close()


def test_cc_frames_match_dbc_layout_and_ic_decoder():
    import cantools
    dbc = cantools.database.load_file(str(Path(__file__).parents[2] /
                                          "use_cases/cruise_control/02_network_db/cruise_control.dbc"))
    cid, data = srv.cc_command_frame({"cc_state": 1, "cc_set": 77})
    d = dbc.decode_message(cid, data[:4])
    assert d["CC_State"] in (1, "ACTIVE") and d["CC_SetSpeed"] == 77 and d["CCActive"] in (1, "ACTIVE", "Active")
    cid, data = srv.cc_hmi_frame(1, 72)
    d = dbc.decode_message(cid, data[:2])
    assert d["CC_HMI_Command"] in (1, "SET") and d["CC_HMI_SetSpeed"] == 72


def test_sync_request_makes_the_hub_republish_its_full_state_without_changing_it():
    rx = sink_socket()
    hub = make_hub(sinks=[("127.0.0.1", rx.getsockname()[1])])
    try:
        hub.set_from_panel(temp=19, ac=True, fan=2)
        for _ in range(5):
            rx.recv(64)                                   # drain the publish caused by the panel change
        rev = hub.snapshot()["rev"]
        assert hub.apply_packet(build_event(EV_SYNC, 0), src_port=5000) is False
        got = {}
        for _ in range(5):
            d = rx.recv(64)
            got[int.from_bytes(d[2:4], "big")] = d[16]
        assert got[EV_TEMP] == 19 and got[EV_AC] == 1 and got[EV_FAN] == 2
        assert hub.snapshot()["rev"] == rev               # a sync is not a state change
    finally:
        hub.close(); rx.close()
