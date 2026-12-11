"""SBC instrument cluster integration: i.MX6Q SABRE Lite running PyQtClusterDemo.

The cluster receives CAN messages on its FlexCAN interface (can0, 500 kbit/s) and
updates its display. This module encodes the DBC messages defined in
`02_network_db/cruise_control.dbc` and sends them via python-can.

DBC messages (from cruise_control.dbc):
  IC_Display  0x200 (512)  — primary cluster display: VehicleSpeed, EngineRPM, Gear
  IC_Extended 0x231 (561)  — extended state: OdoCount, TripCount, FuelLevel
  IC_HMI_Status 0x230 (560) — HMI status: BacklightLevel, ThemeIndex
  NM_InstrumentCluster 0x7E0 (2016) — NM heartbeat (cluster announces itself)

Usage::

    cluster = SbcCluster(channel="can0", bitrate=500_000)
    cluster.send_display(speed_kmh=80.0, rpm=2000, gear=3)
    cluster.send_nm_heartbeat()
    cluster.close()
"""
from __future__ import annotations
import struct
import time
from typing import Optional


# DBC-derived signal encoding (manual, keeps the module dependency-free)
def _encode_ic_display(speed_kmh: float, rpm: int, gear: int) -> bytes:
    """Encode IC_Display (0x200, 8 bytes).

    Signals (little-endian):
      VehicleSpeed [0..255 km/h, factor 1.0, offset 0, byte 0]
      EngineRPM    [0..8191 rpm, factor 0.5, offset 0, bits 8..23 → uint16 BE / 2]
      Gear         [0..7, bits 24..26]
    """
    spd = max(0, min(255, int(speed_kmh)))
    rpml = max(0, min(16382, int(rpm * 2))) & 0xFFFF
    g = max(0, min(7, int(gear))) & 0x07
    return struct.pack(">BHBBBBB", spd, rpml, g << 5, 0, 0, 0, 0)


def _encode_ic_extended(odo: float, trip: float, fuel_pct: float) -> bytes:
    """Encode IC_Extended (0x231, 8 bytes).

    Signals:
      OdoCount  [0..999999 km, factor 0.1, bytes 0-2 uint24]
      TripCount [0..9999.9 km, factor 0.1, bytes 3-4 uint16]
      FuelLevel [0..100%, byte 5]
    """
    odo_raw = max(0, min(9999999, int(odo * 10)))
    trip_raw = max(0, min(99999, int(trip * 10)))
    fuel_raw = max(0, min(100, int(fuel_pct)))
    b0 = (odo_raw >> 16) & 0xFF
    b1 = (odo_raw >> 8) & 0xFF
    b2 = odo_raw & 0xFF
    b3 = (trip_raw >> 8) & 0xFF
    b4 = trip_raw & 0xFF
    return struct.pack("BBBBBBBBB"[:8], b0, b1, b2, b3, b4, fuel_raw, 0, 0)[:8]


def _encode_nm_heartbeat(node_id: int = 0x01) -> bytes:
    """Encode NM_InstrumentCluster (0x7E0, 8 bytes) — OSEK NM byte 0 = node_id."""
    return struct.pack("B7x", node_id)


class SbcCluster:
    """python-can sender for the i.MX6Q instrument cluster.

    Parameters
    ----------
    channel : str
        SocketCAN channel name (e.g. "can0", "vcan0").
    bitrate : int
        CAN bitrate (should match the cluster's configuration, 500 kBit/s by default).
    bustype : str
        python-can bus type. "socketcan" for Linux SocketCAN; "virtual" for loopback tests.
    """

    def __init__(self, channel: str = "can0", bitrate: int = 500_000, bustype: str = "socketcan"):
        self.channel = channel
        self.bitrate = bitrate
        self.bustype = bustype
        self._bus = None

    def _get_bus(self):
        if self._bus is None:
            import can
            self._bus = can.interface.Bus(channel=self.channel, interface=self.bustype,
                                          bitrate=self.bitrate)
        return self._bus

    def send_display(self, speed_kmh: float = 0.0, rpm: int = 0, gear: int = 0):
        """Send IC_Display (0x200)."""
        import can
        data = _encode_ic_display(speed_kmh, rpm, gear)
        msg = can.Message(arbitration_id=0x200, data=data, is_extended_id=False)
        self._get_bus().send(msg)

    def send_extended(self, odo_km: float = 0.0, trip_km: float = 0.0, fuel_pct: float = 50.0):
        """Send IC_Extended (0x231)."""
        import can
        data = _encode_ic_extended(odo_km, trip_km, fuel_pct)
        msg = can.Message(arbitration_id=0x231, data=data, is_extended_id=False)
        self._get_bus().send(msg)

    def send_nm_heartbeat(self, node_id: int = 0x01):
        """Send NM_InstrumentCluster (0x7E0) — announces cluster presence."""
        import can
        data = _encode_nm_heartbeat(node_id)
        msg = can.Message(arbitration_id=0x7E0, data=data, is_extended_id=False)
        self._get_bus().send(msg)

    def run_demo_loop(self, duration_s: float = 5.0, speed_kmh: float = 80.0,
                      rpm: int = 2000, gear: int = 3, interval_ms: float = 10.0):
        """Drive the cluster display in a simple demo loop."""
        import can
        t0 = time.monotonic()
        while time.monotonic() - t0 < duration_s:
            self.send_display(speed_kmh=speed_kmh, rpm=rpm, gear=gear)
            self.send_nm_heartbeat()
            time.sleep(interval_ms / 1000.0)

    def close(self):
        if self._bus is not None:
            self._bus.shutdown()
            self._bus = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
