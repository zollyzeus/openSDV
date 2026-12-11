"""CAPL-style script: LIN slave network for the cruise-control body bus.

Models the three slave nodes on the CC body LIN network:
  - WindowControl (NAD 0x20, frame 0x01) — unconditional
  - AmbientLight  (NAD 0x21, frame 0x02) — sporadic (responds only on change)
  - SeatControl   (NAD 0x22, frame 0x03) — event-triggered

The script ties these into a ``LinChannel`` driven by the cruise_control.ldf
Normal schedule.  Run standalone for a 3-second SIL demo:

    python cc_lin_slave.py

For HIL (Sabre Lite) pass --hil:

    python cc_lin_slave.py --hil

CAPL equivalent (Vector):
    on linMessage WindowStatus { ... }
    on linMessage AmbientLightFrame { ... }
"""
import argparse
import pathlib
import time

REPO_ROOT = pathlib.Path(__file__).resolve().parents[4]
LDF_PATH  = REPO_ROOT / "use_cases" / "cruise_control" / "02_network_db" / "cruise_control.ldf"

from opensdv.protocols.ldf import parse as ldf_parse
from opensdv.protocols.lin_slave import LinSlave, LinSlaveNetwork
from opensdv.core.lin_channel import LinChannel, LinSocketCanChannel


# ---------------------------------------------------------------------------
# CAPL on_start: build slave network
# ---------------------------------------------------------------------------

def build_network() -> LinSlaveNetwork:
    network = LinSlaveNetwork()

    # WindowControl — unconditional (window motor position feedback)
    win = LinSlave("WindowControl", nad=0x20)
    win.register(0x01, bytes([50, 90, 80, 75, 0, 0, 0, 0]), "unconditional")
    network.add(win)

    # AmbientLight — sporadic (colour changes only on user input)
    amb = LinSlave("AmbientLight", nad=0x21)
    amb.register(0x02, bytes([255, 0, 128, 1, 0, 0, 0, 0]), "sporadic")
    network.add(amb)

    # SeatControl — event-triggered (lumbar/position on button press)
    seat = LinSlave("SeatControl", nad=0x22)
    seat.register(0x03, bytes([30, 50, 2, 1, 0, 0, 0, 0]), "event_triggered")
    network.add(seat)

    return network


# ---------------------------------------------------------------------------
# CAPL on_message equivalents — called from the on_frame callback
# ---------------------------------------------------------------------------

def on_lin_frame(frame_id: int, data: bytes, network: LinSlaveNetwork):
    """Dispatches LIN frame callbacks, like CANoe's on linMessage handlers."""
    if frame_id == 0x01:
        # WindowStatus response from WindowControl
        driver_pos = data[0] if data else 0
        passenger_pos = data[1] if len(data) > 1 else 0
        print(f"[LIN 0x01] WindowStatus  driver={driver_pos}%  passenger={passenger_pos}%")
    elif frame_id == 0x02:
        # AmbientLight — sporadic, so only fires on colour change
        r, g, b = (data[0], data[1], data[2]) if len(data) >= 3 else (0, 0, 0)
        print(f"[LIN 0x02] AmbientLight  R={r} G={g} B={b}")
    elif frame_id == 0x03:
        # SeatControl event-triggered — first byte is NAD
        nad = data[0] if data else 0
        tilt = data[1] if len(data) > 1 else 0
        print(f"[LIN 0x03] SeatControl  NAD=0x{nad:02X}  tilt={tilt}")
    elif frame_id == 0x10:
        # CC_LIN_Status — master-published frame
        cc_active = bool(data[0] & 0x01) if data else False
        print(f"[LIN 0x10] CC_LIN_Status  cc_active={cc_active}")
    elif frame_id == 0x11:
        # BodyDiag — master-published DTC summary
        dtc_pending = bool(data[0] & 0x01) if data else False
        dtc_count   = (data[0] >> 1) & 0x0F if data else 0
        print(f"[LIN 0x11] BodyDiag  dtc_pending={dtc_pending}  dtc_count={dtc_count}")


# ---------------------------------------------------------------------------
# Simulate an ambient light colour change after 1 second
# ---------------------------------------------------------------------------

def simulate_ambient_change(network: LinSlaveNetwork, delay_s: float = 1.0):
    import threading
    def _change():
        time.sleep(delay_s)
        # New colour: warm white
        network.set_signal("AmbientLight", 0x02, bytes([255, 200, 100, 1, 0, 0, 0, 0]))
        print("[SIM] AmbientLight colour changed → warm white")
    threading.Thread(target=_change, daemon=True).start()


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CC LIN slave network demo")
    parser.add_argument("--hil", action="store_true", help="Use LinSocketCanChannel (Sabre Lite)")
    parser.add_argument("--iface", default="can0", help="SocketCAN interface for HIL")
    parser.add_argument("--duration", type=float, default=3.0, help="Run duration (s)")
    args = parser.parse_args()

    if not LDF_PATH.exists():
        print(f"LDF not found: {LDF_PATH}")
        raise SystemExit(1)

    ldf = ldf_parse(LDF_PATH.read_text())
    network = build_network()

    simulate_ambient_change(network, delay_s=1.0)

    cb = lambda fid, data: on_lin_frame(fid, data, network)

    if args.hil:
        ch = LinSocketCanChannel(args.iface, ldf, network, schedule="NormalTable", on_frame=cb)
    else:
        ch = LinChannel(ldf, network, schedule="NormalTable", on_frame=cb)

    print(f"Starting LIN channel ({'HIL ' + args.iface if args.hil else 'SIL'}) "
          f"for {args.duration}s …")
    ch.start()
    time.sleep(args.duration)
    ch.stop()

    stats = ch.stats()
    print(f"Done.  frames_sent={stats['frames_sent']}  "
          f"frames_received={stats['frames_received']}  errors={stats['errors']}")
