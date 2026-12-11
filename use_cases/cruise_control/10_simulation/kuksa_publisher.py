#!/usr/bin/env python3
"""
kuksa_publisher.py — drive-cycle signal publisher for the openSDV integrated test.

Publishes a scripted drive cycle (0→120 kph, cruise-control engage, telltales)
to the KUKSA Databroker.  The kuksa-ic-bridge docker container subscribes to these
signals and forwards them to the QEMU IC ECU's virtual UART in real time.

Full chain:  kuksa_publisher → Databroker → kuksa-ic-bridge → UART → QEMU IC ECU

Usage:
    pip install kuksa-client
    python3 kuksa_publisher.py [--broker 127.0.0.1:55555] [--steps 2000] [--dt 0.05]
"""
import argparse
import logging
import math
import time
import sys

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
log = logging.getLogger("kuksa-pub")

# VSS paths we publish
P_SPEED       = "Vehicle.Speed"
P_RPM         = "Vehicle.Powertrain.CombustionEngine.Speed"
P_CC_ACTIVE   = "Vehicle.ADAS.CruiseControl.IsActive"
P_CC_SET      = "Vehicle.ADAS.CruiseControl.SpeedSet"
P_BRAKE       = "Vehicle.Chassis.Brake.PedalPosition"
P_FUEL_LOW    = "Vehicle.Powertrain.FuelSystem.IsFuelLevelLow"
P_TURN_L      = "Vehicle.Body.Lights.DirectionIndicator.Left.IsSignaling"
P_TURN_R      = "Vehicle.Body.Lights.DirectionIndicator.Right.IsSignaling"
P_HIGH_BEAM   = "Vehicle.Body.Lights.Beam.High.IsOn"
P_DOOR        = "Vehicle.Cabin.Door.Row1.DriverSide.IsOpen"


def rpm_from_speed(speed_kph: float) -> float:
    """Rough engine RPM approximation for a 6-speed gearbox."""
    if speed_kph < 1:
        return 850.0
    gear_thresholds = [20, 40, 65, 90, 115]
    gear = sum(1 for t in gear_thresholds if speed_kph > t) + 1
    gear_ratios = [3.5, 2.1, 1.4, 1.0, 0.75, 0.62]
    ratio = gear_ratios[min(gear - 1, 5)]
    # ~rpm at wheel = speed_kph * constant; engine rpm = wheel_rpm * ratio
    return max(850.0, min(7000.0, speed_kph * ratio * 28.0))


def run(broker: str, steps: int, dt: float):
    try:
        from kuksa_client.grpc import VSSClient, Datapoint
    except ImportError:
        log.error("kuksa-client not installed: pip install kuksa-client")
        sys.exit(1)

    host, port = broker.rsplit(":", 1)
    log.info("Connecting to KUKSA Databroker at %s:%s …", host, port)

    with VSSClient(host, int(port)) as client:
        log.info("Connected — running %d-step drive cycle (dt=%.2fs, ~%.0fs total)",
                 steps, dt, steps * dt)

        speed = 0.0
        cc_active = False
        cc_set = 0.0
        high_beam = False
        left_turn = False
        right_turn = False
        door_open = False
        fuel_low = False
        brake = 0.0
        t = 0.0

        for step in range(steps):
            t = step * dt

            # ── Phase 0–10 s: door open at start ─────────────────────────────
            door_open = t < 3.0

            # ── Phase 0–30 s: accelerate to 80 kph ───────────────────────────
            if t < 30.0:
                speed = min(80.0, t * 2.7)

            # ── Phase 30–32 s: engage cruise control at 80 kph ───────────────
            elif t < 32.0:
                if not cc_active:
                    cc_active = True
                    cc_set = 80.0
                    log.info("t=%.1fs  Cruise Control ENGAGED  set=%.0f kph", t, cc_set)

            # ── Phase 32–60 s: CC holds 80 kph (small noise) ─────────────────
            elif t < 60.0:
                speed = 80.0 + math.sin(t * 0.5) * 0.8

            # ── Phase 60–62 s: accel command → set speed 100 kph ─────────────
            elif t < 62.0:
                cc_set = 100.0
                speed = min(100.0, speed + 0.5)

            # ── Phase 62–90 s: CC holds 100 kph ──────────────────────────────
            elif t < 90.0:
                speed = 100.0 + math.sin(t * 0.3) * 0.5

            # ── Phase 90–92 s: brake → CC cancelled ──────────────────────────
            elif t < 92.0:
                brake = 30.0
                if cc_active:
                    cc_active = False
                    cc_set = 0.0
                    log.info("t=%.1fs  Cruise Control CANCELLED (brake)", t)

            # ── Phase 92–110 s: coast down from 100 kph ──────────────────────
            elif t < 110.0:
                brake = 0.0
                speed = max(0.0, 100.0 - (t - 92.0) * 5.5)

            # ── Phase 110–130 s: stationary idle ─────────────────────────────
            else:
                speed = 0.0

            # ── Telltale events ───────────────────────────────────────────────
            # Left turn signal 20–25 s
            left_turn = 20.0 <= t < 25.0
            # Right turn signal 70–75 s
            right_turn = 70.0 <= t < 75.0
            # High beam 50–80 s
            high_beam = 50.0 <= t < 80.0
            # Fuel low warning after 95 s
            fuel_low = t >= 95.0

            rpm = rpm_from_speed(speed)

            # Publish batch
            client.set_current_values({
                P_SPEED:     Datapoint(float(speed)),
                P_RPM:       Datapoint(float(rpm)),
                P_CC_ACTIVE: Datapoint(cc_active),
                P_CC_SET:    Datapoint(float(cc_set)),
                P_BRAKE:     Datapoint(float(brake)),
                P_FUEL_LOW:  Datapoint(fuel_low),
                P_TURN_L:    Datapoint(left_turn),
                P_TURN_R:    Datapoint(right_turn),
                P_HIGH_BEAM: Datapoint(high_beam),
                P_DOOR:      Datapoint(door_open),
            })

            if step % 20 == 0:
                log.info("t=%5.1fs  spd=%5.1f kph  rpm=%5.0f  cc=%s  set=%.0f",
                         t, speed, rpm, "ON " if cc_active else "OFF", cc_set)

            time.sleep(dt)

        log.info("Drive cycle complete (%.0f s simulated)", t)


def main():
    p = argparse.ArgumentParser(description="KUKSA drive-cycle publisher")
    p.add_argument("--broker", default="127.0.0.1:55555")
    p.add_argument("--steps", type=int, default=2600,
                   help="Number of steps (default 2600 × 0.05 s = 130 s)")
    p.add_argument("--dt", type=float, default=0.05,
                   help="Time step in seconds (default 0.05)")
    args = p.parse_args()
    run(args.broker, args.steps, args.dt)


if __name__ == "__main__":
    main()
