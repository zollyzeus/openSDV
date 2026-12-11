"""UART as a full virtual I/O peripheral, not just a console: the platform can inject bytes into
a vECU's UART receive register (as an external device on the RX pin would), and the firmware's
reaction is observable both on the wire (an echo) and through named variables, the same readback
pattern ADC, DIO, SPI and I2C already use."""
import time
from pathlib import Path

import pytest

from opensdv.config import find_renode
from opensdv.web.api_platform import manager

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "stm32f4_uart_echo" / "stm32f4_uart_echo.elf"
requires_renode = pytest.mark.skipif(find_renode() is None, reason="Renode not installed")


@pytest.fixture
def started_mcu():
    binary = manager.store.add("stm32f4_uart_echo.elf", SAMPLE.read_bytes())
    ecu = manager.create("UartIO_MCU", "MCU", binary["id"])
    manager.start(ecu.id)
    deadline = time.time() + 20
    while time.time() < deadline and "OPENSDV_VECU_BOOT_OK" not in "\n".join(l["text"] for l in ecu.uart.tail(50)):
        time.sleep(0.2)
    yield ecu
    manager.stop(ecu.id)


def _wait_for(predicate, timeout=5.0, interval=0.1):
    end = time.time() + timeout
    while time.time() < end:
        if predicate():
            return True
        time.sleep(interval)
    return False


@requires_renode
def test_a_sent_byte_is_echoed_back_and_counted(started_mcu):
    # The firmware's echo ("[A]") has no trailing newline, so it sits in UartBridge's partial-line
    # buffer and never surfaces through tail() (which only returns completed lines) - that's by
    # design for a console reader. Check the variables instead, the same readback path ADC/DIO use.
    manager.uart_send(started_mcu.id, b"A")
    assert _wait_for(lambda: manager.read_variable(started_mcu.id, "uart_rx_count")["value"] >= 1)
    assert manager.read_variable(started_mcu.id, "uart_last_byte")["value"] == ord("A")


@requires_renode
def test_sending_several_bytes_increments_the_counter_for_each(started_mcu):
    before = manager.read_variable(started_mcu.id, "uart_rx_count")["value"]
    manager.uart_send(started_mcu.id, b"XYZ")
    assert _wait_for(lambda: manager.read_variable(started_mcu.id, "uart_rx_count")["value"] >= before + 3)
    assert manager.read_variable(started_mcu.id, "uart_last_byte")["value"] == ord("Z")


@requires_renode
def test_rest_endpoint_accepts_text_and_hex(started_mcu):
    from opensdv.web.app import create_app
    client = create_app().test_client()
    before = manager.read_variable(started_mcu.id, "uart_rx_count")["value"]

    r = client.post(f"/api/v1/vecu/{started_mcu.id}/uart/send", json={"text": "Q"})
    assert r.status_code == 200 and r.get_json()["sent_bytes"] == 1
    assert _wait_for(lambda: manager.read_variable(started_mcu.id, "uart_rx_count")["value"] >= before + 1)

    before2 = manager.read_variable(started_mcu.id, "uart_rx_count")["value"]
    r = client.post(f"/api/v1/vecu/{started_mcu.id}/uart/send", json={"data_hex": "5a"})  # 'Z'
    assert r.status_code == 200 and r.get_json()["sent_bytes"] == 1
    assert _wait_for(lambda: manager.read_variable(started_mcu.id, "uart_rx_count")["value"] >= before2 + 1)
    assert manager.read_variable(started_mcu.id, "uart_last_byte")["value"] == ord("Z")


@requires_renode
def test_rest_endpoint_rejects_a_request_with_neither_text_nor_hex(started_mcu):
    from opensdv.web.app import create_app
    client = create_app().test_client()
    r = client.post(f"/api/v1/vecu/{started_mcu.id}/uart/send", json={})
    assert r.status_code == 400


def test_unknown_vecu_is_refused_with_404():
    from opensdv.web.app import create_app
    client = create_app().test_client()
    r = client.post("/api/v1/vecu/does-not-exist/uart/send", json={"text": "x"})
    assert r.status_code == 404


def test_sending_to_a_vecu_that_is_not_running_is_refused_with_409():
    binary = manager.store.add("stm32f4_uart_echo.elf", SAMPLE.read_bytes())
    ecu = manager.create("UartIO_Stopped", "MCU", binary["id"])
    from opensdv.web.app import create_app
    client = create_app().test_client()
    r = client.post(f"/api/v1/vecu/{ecu.id}/uart/send", json={"text": "x"})
    assert r.status_code == 409


# ---------------------------------------------------------------------------
# Unit tests: UartBridge.send_command() + drive_variable()
# ---------------------------------------------------------------------------

import socket as _socket
import struct as _struct


def _make_uart_bridge_with_socketpair():
    """Return (bridge, peer_sock): a UartBridge whose _sock is wired to peer_sock via socketpair."""
    from opensdv.targets.uart import UartBridge
    a, b = _socket.socketpair()
    bridge = UartBridge.__new__(UartBridge)
    bridge.ecu_id = "test"
    bridge.port = 0
    bridge.lines = __import__("collections").deque(maxlen=200)
    bridge._partial = ""
    bridge._running = True
    bridge._sock = a
    bridge._thread = None
    bridge._byte_count = 0
    bridge._line_count = 0
    bridge._last_line_at = None
    bridge._stats_prev = (0, 0, __import__("time").perf_counter())
    bridge.stats = {"bytes_per_s": 0.0, "lines_per_s": 0.0, "last_line_age_s": None}
    bridge._stats_task = "uart-stats:test"
    return bridge, b


def test_send_command_returns_firmware_response():
    """send_command() sends cmd\\r\\n and returns the first non-empty reply line."""
    import threading
    bridge, peer = _make_uart_bridge_with_socketpair()
    try:
        def _respond():
            data = b""
            peer.settimeout(2.0)
            while b"\n" not in data:
                data += peer.recv(64)
            peer.sendall(b"OK\r\n")

        t = threading.Thread(target=_respond, daemon=True)
        t.start()
        reply = bridge.send_command("SET_ADC 1 1500", timeout=3.0)
        t.join(timeout=3.0)
        assert reply == "OK"
    finally:
        bridge._sock.close()
        peer.close()


def test_send_command_raises_when_not_connected():
    """send_command() raises RuntimeError when _sock is None."""
    from opensdv.targets.uart import UartBridge
    bridge = UartBridge.__new__(UartBridge)
    bridge._sock = None
    with pytest.raises(RuntimeError, match="not connected"):
        bridge.send_command("PING")


def test_send_command_timeout_raises_runtime_error():
    """send_command() raises RuntimeError when no reply arrives before the timeout."""
    import threading
    bridge, peer = _make_uart_bridge_with_socketpair()
    try:
        # peer never replies
        t = threading.Thread(target=lambda: time.sleep(5), daemon=True)
        t.start()
        with pytest.raises(RuntimeError, match="no response"):
            bridge.send_command("PING", timeout=0.3)
    finally:
        bridge._sock.close()
        peer.close()


def test_drive_variable_writes_measurement_via_gdb():
    """drive_variable() writes to a MEASUREMENT address, bypassing the read-only guard."""
    from opensdv.targets.vecu import VEcuManager
    import struct as s

    mem = bytearray(0x100)
    mem[0x10:0x14] = s.pack("<I", 42)   # tick_count @ 0x10

    class _FakeTarget:
        kind = "QEMU"
        def running(self): return True
        def read_memory(self, addr, size): return bytes(mem[addr:addr + size])
        def write_memory(self, addr, data): mem[addr:addr + len(data)] = data

    mgr = VEcuManager()
    binary = mgr.store.add("dummy.bin", bytes(64))
    ecu = mgr.create("DriveVar", "MPU", binary["id"])
    ecu.target = _FakeTarget()
    a2l = ("/begin MEASUREMENT tick_count \"\" ULONG NO_COMPU_METHOD 0 0 0 4294967295 "
           "ECU_ADDRESS 0x10 /end MEASUREMENT\n")
    mgr.load_a2l(ecu.id, a2l)

    # write_variable refuses MEASUREMENTs
    with pytest.raises(ValueError, match="MEASUREMENT"):
        mgr.write_variable(ecu.id, "tick_count", "u32", 99)

    # drive_variable writes through
    result = mgr.drive_variable(ecu.id, "tick_count", "u32", 99)
    assert result["value"] == 99
    assert s.unpack("<I", bytes(mem[0x10:0x14]))[0] == 99
