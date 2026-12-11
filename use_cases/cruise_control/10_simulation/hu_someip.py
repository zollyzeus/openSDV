"""Receiver for the head unit's climate events (SOME/IP service 0x0007, NOTIFICATION).

The ClimateHU app (09_vecu/android_hu) sends one 17-byte datagram per event:
  16-byte SOME/IP header + 1 payload byte; events TEMP 0x8010 (deg C), AC 0x8011 (0/1),
  FAN 0x8012 (0..5). On the HIL board the Sabre Lite receives them on multicast
  239.0.0.1:30504. In SIL the Android emulator cannot deliver multicast to the host, so the app
  is started with `--es sink 10.0.2.2` and also sends unicast; this class receives that.
"""
import socket

SVC_ID, EV_TEMP, EV_AC, EV_FAN = 0x0007, 0x8010, 0x8011, 0x8012


class HuClimate:
    def __init__(self, port=30504, bind="0.0.0.0"):
        self.temp_c, self.ac_on, self.fan = 22, 0, 0
        self.received = 0
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((bind, port))
        self.sock.setblocking(False)

    def apply(self, data: bytes) -> bool:
        """Apply one datagram; returns True if it changed or confirmed a climate value."""
        if len(data) < 17 or data[14] != 0x02:          # NOTIFICATION with payload only
            return False
        svc, ev = int.from_bytes(data[0:2], "big"), int.from_bytes(data[2:4], "big")
        if svc != SVC_ID:
            return False
        v = data[16]
        if ev == EV_TEMP and v != 0:
            self.temp_c = v
        elif ev == EV_AC:
            self.ac_on = v & 1
        elif ev == EV_FAN:
            self.fan = v & 0x07
        else:
            return False
        self.received += 1
        return True

    def poll(self) -> None:
        while True:
            try:
                data, _ = self.sock.recvfrom(256)
            except BlockingIOError:
                return
            self.apply(data)

    def uart_fields(self) -> str:
        """Fields for ic_bridge's UART line (tasks.c parse_line: x=setpoint, z=fan, y bit1=A/C)."""
        return f" x:{self.temp_c} z:{self.fan} y:{self.ac_on << 1}"

    def close(self):
        self.sock.close()
