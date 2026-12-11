"""Generic UART<->CAN vECU bridge (opensdv/targets/vecu_can_bridge.py). Uses a real DBC (the
cruise-control one) and a socketpair standing in for the QEMU UART chardev socket, so these
tests need neither QEMU nor a SocketCAN interface."""
import socket as socket_mod
import time
from pathlib import Path

import pytest

from opensdv.core.dbc import parse as dbc_parse
from opensdv.core.dbc import decode as dbc_decode
from opensdv.targets.vecu_can_bridge import VecuUartBridge

DBC_PATH = (Path(__file__).parents[2] / "use_cases" / "cruise_control" /
            "02_network_db" / "cruise_control.dbc")


@pytest.fixture
def messages():
    return dbc_parse(DBC_PATH.read_text())


@pytest.fixture
def resolver(messages):
    return lambda name: _by_name(messages, name)


def _by_name(messages, name):
    for msg in messages.values():
        if msg.name == name:
            return msg
    return None


@pytest.fixture
def bridge_with_vecu_end(resolver):
    """Returns (bridge, vecu_end_socket) where bridge._sock is already connected to the other
    end of a socketpair, standing in for the real QEMU UART chardev socket."""
    host_end, vecu_end = socket_mod.socketpair(socket_mod.AF_UNIX, socket_mod.SOCK_STREAM)
    bridge = VecuUartBridge("/unused", resolver,
                             tx_fields=[("V", "VehicleSpeed", "VehicleSpeed")],
                             rx_fields=[("ACT", "CC_Command", "CCActive"),
                                        ("SET", "CC_Command", "CC_SetSpeed"),
                                        ("ST", "CC_Command", "CC_State"),
                                        ("WARN", "CC_Command", "CC_WarningLevel")])
    bridge._sock = host_end
    yield bridge, vecu_end
    bridge.close()
    vecu_end.close()


def _encode_vehicle_speed(messages, kmh):
    from opensdv.core.dbc import encode
    msg = _by_name(messages, "VehicleSpeed")
    return msg.id, encode(msg, {"VehicleSpeed": kmh})


# ── publish() — host CAN signals -> UART line to the vECU ───────────────────

def test_publish_sends_latest_known_value(bridge_with_vecu_end, messages):
    bridge, vecu_end = bridge_with_vecu_end
    can_id, data = _encode_vehicle_speed(messages, 80.0)
    bridge.update_from_frame(can_id, data)
    line = bridge.publish()
    assert line == "V:80.00"
    received = vecu_end.recv(256).decode()
    assert received == "V:80.00\n"


def test_publish_defaults_to_zero_without_a_frame(bridge_with_vecu_end):
    bridge, vecu_end = bridge_with_vecu_end
    line = bridge.publish()
    assert line == "V:0"


def test_publish_requires_connection(resolver):
    bridge = VecuUartBridge("/unused", resolver, tx_fields=[("V", "VehicleSpeed", "VehicleSpeed")])
    with pytest.raises(RuntimeError):
        bridge.publish()


def test_publish_uses_external_value_source_when_given(resolver):
    host_end, vecu_end = socket_mod.socketpair(socket_mod.AF_UNIX, socket_mod.SOCK_STREAM)
    calls = []

    def fake_source(msg_name, sig_name, default=0):
        calls.append((msg_name, sig_name))
        return 42.5

    bridge = VecuUartBridge("/unused", resolver, tx_fields=[("V", "VehicleSpeed", "VehicleSpeed")],
                             value_source=fake_source)
    bridge._sock = host_end
    try:
        line = bridge.publish()
        assert line == "V:42.50"
        assert calls == [("VehicleSpeed", "VehicleSpeed")]
    finally:
        bridge.close()
        vecu_end.close()


def test_update_from_frame_ignores_unrelated_messages(bridge_with_vecu_end, messages):
    bridge, vecu_end = bridge_with_vecu_end
    brake_msg = _by_name(messages, "BrakePedal")
    from opensdv.core.dbc import encode
    bridge.update_from_frame(brake_msg.id, encode(brake_msg, {"BrakePedal": 1}))
    assert bridge.frames_in == 0  # BrakePedal is not a configured tx_field
    assert bridge.publish() == "V:0"


# ── pump_vecu_output() — vECU UART output -> real CAN frame ─────────────────

class _FakeBusSocket:
    def __init__(self):
        self.sent = []

    def send(self, frame):
        self.sent.append(frame)


def test_pump_vecu_output_encodes_a_frame(bridge_with_vecu_end, messages):
    bridge, vecu_end = bridge_with_vecu_end
    bus = _FakeBusSocket()
    bridge.pump_vecu_output(bus, poll_interval=0.02)
    vecu_end.sendall(b"ACT:1 SET:80 ST:1 WARN:0\n")

    deadline = time.monotonic() + 2.0
    while not bus.sent and time.monotonic() < deadline:
        time.sleep(0.02)

    assert len(bus.sent) == 1
    from opensdv.core.can_io import decode as can_decode
    can_id, data = can_decode(bus.sent[0])
    cc_msg = _by_name(messages, "CC_Command")
    assert can_id == cc_msg.id
    values = dbc_decode(cc_msg, data)
    assert values["CCActive"] == 1
    assert values["CC_SetSpeed"] == 80
    assert values["CC_State"] == 1
    assert values["CC_WarningLevel"] == 0
    bridge.stop_pump()


def test_pump_vecu_output_requires_rx_fields(resolver):
    bridge = VecuUartBridge("/unused", resolver, tx_fields=[("V", "VehicleSpeed", "VehicleSpeed")])
    with pytest.raises(RuntimeError):
        bridge.pump_vecu_output(_FakeBusSocket())


def test_pump_vecu_output_ignores_malformed_lines(bridge_with_vecu_end):
    bridge, vecu_end = bridge_with_vecu_end
    bus = _FakeBusSocket()
    bridge.pump_vecu_output(bus, poll_interval=0.02)
    vecu_end.sendall(b"not a valid line at all\n")
    time.sleep(0.1)
    assert bus.sent == []
    bridge.stop_pump()


def test_close_stops_pump(bridge_with_vecu_end):
    bridge, vecu_end = bridge_with_vecu_end
    bus = _FakeBusSocket()
    bridge.pump_vecu_output(bus, poll_interval=0.02)
    bridge.close()
    assert bridge._pump_thread is None
