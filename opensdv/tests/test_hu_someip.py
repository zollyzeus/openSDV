"""hu_someip: SOME/IP climate events from the ClimateHU app -> cluster UART fields."""
import socket
import struct
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "use_cases/cruise_control/10_simulation"))
from hu_someip import HuClimate  # noqa: E402


def app_packet(event, value, session=1):
    """Byte-for-byte what MainActivity.send() builds."""
    return struct.pack(">HHIHHBBBBB", 0x0007, event, 9, 0x0001, session, 1, 1, 0x02, 0x00, value)


def free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]; s.close(); return p


def test_events_update_state_and_uart_fields():
    hu = HuClimate(port=free_port(), bind="127.0.0.1")
    try:
        assert hu.apply(app_packet(0x8010, 25))
        assert hu.apply(app_packet(0x8011, 1))
        assert hu.apply(app_packet(0x8012, 3))
        assert (hu.temp_c, hu.ac_on, hu.fan) == (25, 1, 3)
        assert hu.uart_fields() == " x:25 z:3 y:2"
    finally:
        hu.close()


def test_rejects_other_services_short_and_non_notification():
    hu = HuClimate(port=free_port(), bind="127.0.0.1")
    try:
        other = bytearray(app_packet(0x8010, 30)); other[1] = 0x09
        req = bytearray(app_packet(0x8010, 30)); req[14] = 0x00
        assert not hu.apply(bytes(other))
        assert not hu.apply(bytes(req))
        assert not hu.apply(app_packet(0x8010, 30)[:16])
        assert not hu.apply(app_packet(0x8099, 1))
        assert hu.temp_c == 22 and hu.received == 0
    finally:
        hu.close()


def test_zero_temperature_ignored_and_fan_masked():
    hu = HuClimate(port=free_port(), bind="127.0.0.1")
    try:
        hu.apply(app_packet(0x8010, 0)); hu.apply(app_packet(0x8012, 0xFD))
        assert hu.temp_c == 22 and hu.fan == 5
    finally:
        hu.close()


def test_poll_receives_over_udp():
    port = free_port()
    hu = HuClimate(port=port, bind="127.0.0.1")
    try:
        tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        tx.sendto(app_packet(0x8010, 27), ("127.0.0.1", port)); tx.close()
        for _ in range(50):
            hu.poll()
            if hu.received:
                break
            time.sleep(0.02)
        assert hu.temp_c == 27
    finally:
        hu.close()
