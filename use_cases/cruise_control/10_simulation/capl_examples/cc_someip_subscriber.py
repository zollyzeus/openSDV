"""CAPL-style script: SOME/IP VehicleDynamics event subscriber for cruise control.

Subscribes to the VehicleDynamics service (0x0101) eventgroup 0x0001 published by
the IC vECU and prints speed/RPM updates as they arrive.  Also supports ADAS_Status
(0x0106) for CC engage/disengage events.

Equivalent Vector CANoe CAPL:
    on sysvar sysvar::SOME_IP::VehicleDynamics::VehicleSpeed { ... }

Run standalone (SIL — connects to a local SOME/IP service):
    python cc_someip_subscriber.py

For HIL with the Sabre Lite board publishing:
    python cc_someip_subscriber.py --server 192.168.1.6
"""
import argparse
import struct
import time
import threading

from opensdv.protocols.someip import SomeIpEventGroup, SomeIpEventSubscriber

# ---------------------------------------------------------------------------
# Service definitions (from ic_services.json)
# ---------------------------------------------------------------------------
SVC_VEHICLE_DYNAMICS = 0x0101   # speed / RPM
SVC_ADAS_STATUS      = 0x0106   # CC state
EVENTGROUP_ID        = 0x0001
EVENT_ID             = 0x8001

DEFAULT_SERVER_HOST  = "127.0.0.1"
SD_PORT              = 30491


# ---------------------------------------------------------------------------
# CAPL on_message equivalents — triggered per received SOME/IP notification
# ---------------------------------------------------------------------------

def on_vehicle_dynamics(payload: bytes):
    """Decode VehicleDynamics notification: speed (u16 LE, 0.1 km/h) + RPM (u16 LE)."""
    if len(payload) < 4:
        print(f"[SOME/IP VehicleDynamics] short payload ({len(payload)} B): {payload.hex()}")
        return
    speed_raw, rpm_raw = struct.unpack_from("<HH", payload, 0)
    speed_kmh = speed_raw * 0.1
    rpm       = rpm_raw
    print(f"[SOME/IP 0x0101] VehicleSpeed={speed_kmh:.1f} km/h  RPM={rpm}")


def on_adas_status(payload: bytes):
    """Decode ADAS_Status notification: cc_active (u8) + cc_set_speed (u8, km/h)."""
    if len(payload) < 2:
        print(f"[SOME/IP ADAS_Status] short payload: {payload.hex()}")
        return
    cc_active    = bool(payload[0] & 0x01)
    cc_set_speed = payload[1]
    print(f"[SOME/IP 0x0106] CC_Active={cc_active}  CC_SetSpeed={cc_set_speed} km/h")


# ---------------------------------------------------------------------------
# Optional local publisher for SIL demo (mimics the IC vECU)
# ---------------------------------------------------------------------------

def _run_local_publisher(group_vd: SomeIpEventGroup, duration_s: float = 5.0):
    """Simulate VehicleDynamics events at 10 Hz for `duration_s` seconds."""
    t0 = time.time()
    speed = 0.0
    while time.time() - t0 < duration_s:
        elapsed = time.time() - t0
        speed = min(80.0, elapsed * 20.0)   # ramp to 80 km/h
        rpm   = speed * 50.0
        payload = struct.pack("<HH", int(speed * 10), int(rpm))
        group_vd.publish_event(payload)
        time.sleep(0.1)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CC SOME/IP VehicleDynamics subscriber demo")
    parser.add_argument("--server",   default=DEFAULT_SERVER_HOST,
                        help="SOME/IP server host (use 192.168.1.6 for HIL)")
    parser.add_argument("--sd-port",  type=int, default=SD_PORT)
    parser.add_argument("--sil",      action="store_true",
                        help="Start a local publisher for SIL testing")
    parser.add_argument("--duration", type=float, default=5.0)
    args = parser.parse_args()

    received_vd    = []
    received_adas  = []

    # VehicleDynamics subscriber
    sub_vd = SomeIpEventSubscriber(
        SVC_VEHICLE_DYNAMICS, EVENTGROUP_ID, EVENT_ID,
        host="0.0.0.0", port=0,
        on_event=lambda p: (received_vd.append(p), on_vehicle_dynamics(p)),
    )

    # ADAS_Status subscriber
    sub_adas = SomeIpEventSubscriber(
        SVC_ADAS_STATUS, EVENTGROUP_ID, EVENT_ID,
        host="0.0.0.0", port=0,
        on_event=lambda p: (received_adas.append(p), on_adas_status(p)),
    )

    # SIL mode: start a local publisher on 127.0.0.1
    group_vd = None
    if args.sil:
        group_vd = SomeIpEventGroup(SVC_VEHICLE_DYNAMICS, EVENTGROUP_ID, EVENT_ID,
                                    "127.0.0.1", 0)
        group_vd.start()
        # Register subscribers directly (bypass SD handshake timing)
        sub_vd._running = True
        threading.Thread(target=sub_vd._listen, daemon=True,
                         name="sub-vd").start()
        group_vd.subscribe("127.0.0.1", sub_vd.port)
        print(f"[SIL] VehicleDynamics publisher on port {group_vd.port}")
        threading.Thread(target=_run_local_publisher, args=(group_vd, args.duration),
                         daemon=True).start()
    else:
        sub_vd.start(args.server, args.sd_port)
        sub_adas.start(args.server, args.sd_port)
        print(f"Subscribed to {args.server}:{args.sd_port} — waiting {args.duration}s …")

    time.sleep(args.duration)

    sub_vd.stop()
    sub_adas.stop()
    if group_vd:
        group_vd.stop()

    print(f"\nSummary: VehicleDynamics events received = {len(received_vd)}, "
          f"ADAS_Status events received = {len(received_adas)}")
