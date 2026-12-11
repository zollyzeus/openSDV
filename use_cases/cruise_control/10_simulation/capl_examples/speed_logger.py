"""
speed_logger.py — CAPL-equivalent example script for openSDV event bus.

Load via Scripts tab → "Load→Bus" button.
Equivalent CAPL:
    on message VehicleSpeed { write("Speed = %g km/h", this.VehicleSpeed.phys); }
    on timer cyclic_1s      { write("Tick"); }
"""
from opensdv.core.event_bus import on_message, on_timer


@on_message("V")
def on_speed(name, value):
    print(f"[speed_logger] Speed = {value} km/h")


@on_message(0x200)
def on_can_speed(can_id, data):
    raw = int.from_bytes(data[:2], "little")
    print(f"[speed_logger] CAN 0x200 VehicleSpeed raw={raw} → {raw * 0.1:.1f} km/h")


@on_timer(1000)
def every_second():
    print("[speed_logger] 1 s tick")
