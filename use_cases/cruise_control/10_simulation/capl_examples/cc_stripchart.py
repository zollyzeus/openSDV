"""CAPL-style script: feed cruise-control CAN signals into StripChart.

Simulates a CANoe measurement panel that shows live VehicleSpeed, CC_Active
and CC_SetSpeed as rolling time-window traces.  Run standalone:

    python cc_stripchart.py          # 5-second live feed, then dump snapshot
    python cc_stripchart.py --sse    # print SSE chunks to stdout

Signals sourced from CAN 0x2A0 (VehicleSpeed, CC_Active, CC_SetSpeed) and
0x320 (CC_SetSpeed_Display) as defined in cruise_control.dbc.
"""
import argparse
import time
import threading

from opensdv.core.stripchart import StripChart

# ---------------------------------------------------------------------------
# StripChart: 30-second rolling window
# ---------------------------------------------------------------------------
chart = StripChart(window_s=30.0)

# ---------------------------------------------------------------------------
# Simulated signal feed (mimics CAPL on_message handlers)
# ---------------------------------------------------------------------------

def _simulate_drive_cycle(duration_s: float = 5.0):
    """Push a simple cruise-control scenario: accelerate → set → hold → brake."""
    t0 = time.time()
    speed = 0.0
    cc_active = 0
    cc_set = 0.0

    while time.time() - t0 < duration_s:
        now = time.time()
        elapsed = now - t0

        # Phase 1 (0-2s): ramp speed from 0 → 80 km/h
        if elapsed < 2.0:
            speed = elapsed / 2.0 * 80.0
        # Phase 2 (2-3s): CC engages, hold at 80 km/h
        elif elapsed < 3.0:
            speed = 80.0
            cc_active = 1
            cc_set = 80.0
        # Phase 3 (3-5s): coast down
        else:
            speed = max(0.0, 80.0 - (elapsed - 3.0) * 20.0)
            cc_active = 0

        chart.push("VehicleSpeed", now, speed)
        chart.push("CC_Active",    now, float(cc_active))
        chart.push("CC_SetSpeed",  now, cc_set)
        chart.push("EngineRPM",    now, speed * 50.0)   # rough proxy

        time.sleep(0.05)


# ---------------------------------------------------------------------------
# CAPL on_start / on_message equivalents
# ---------------------------------------------------------------------------

def on_start():
    """CAPL on_start: kick off the measurement feed thread."""
    t = threading.Thread(target=_simulate_drive_cycle, args=(5.0,), daemon=True)
    t.start()
    return t


def on_message_0x2a0(raw: bytes):
    """CAPL on message 0x2A0: decode VehicleSpeed (byte 0, LSB = 0.5 km/h)."""
    if len(raw) < 2:
        return
    speed_raw = raw[0] | (raw[1] << 8)
    speed_kmh = speed_raw * 0.5
    chart.push("VehicleSpeed", time.time(), speed_kmh)


def on_message_0x320(raw: bytes):
    """CAPL on message 0x320: decode CC_Active (bit 0 of byte 0)."""
    if not raw:
        return
    cc_active = int(bool(raw[0] & 0x01))
    cc_set = ((raw[1] | (raw[2] << 8)) * 0.5) if len(raw) >= 3 else 0.0
    chart.push("CC_Active",   time.time(), float(cc_active))
    chart.push("CC_SetSpeed", time.time(), cc_set)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CC StripChart demo")
    parser.add_argument("--sse", action="store_true", help="Emit SSE stream to stdout")
    parser.add_argument("--duration", type=float, default=5.0, help="Run duration (s)")
    args = parser.parse_args()

    feed_thread = on_start()

    if args.sse:
        import sys
        end = time.time() + args.duration
        for chunk in chart.sse_stream():
            sys.stdout.buffer.write(chunk)
            sys.stdout.buffer.flush()
            if time.time() > end:
                break
    else:
        feed_thread.join()
        snap = chart.snapshot()
        for sig, info in snap.items():
            print(f"{sig:20s}  current={info['current']:6.1f}  "
                  f"min={info['min']:6.1f}  max={info['max']:6.1f}  "
                  f"samples={info['count']}")
