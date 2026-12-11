"""Phase 2 item 1: BodyControl/SteeringController/HeadUnit as real DBC-driven Nodes on a real
CAN bus, instead of one process sharing a single CanBus struct.

Driver logic is tested directly against mock Node/BusMirror doubles (fast, no CAN hardware
needed) for exact parity with cc_model.py's reference algorithms. One end-to-end test exercises
the real vcan0 bus end to end, skipped if vcan0 is not present.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from multi_node_simulation import (  # noqa: E402
    BodyControlDriver, BusMirror, HeadUnitDriver, SteeringControllerDriver,
    build_nodes, load_resolver, run,
)

requires_vcan = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")


class _FakeNode:
    def __init__(self):
        self.signals = {}

    def set_signals(self, index, values):
        self.signals.setdefault(index, {}).update(values)


class _FakeMirror:
    def __init__(self, values=None):
        self._values = values or {}

    def get(self, message_name, signal_name, default=0.0):
        return self._values.get((message_name, signal_name), default)


# ── BodyControl driver — must match cc_model.BodyControl.run() exactly ──────

def test_bodycontrol_ramps_up_before_ramp_end():
    node = _FakeNode()
    driver = BodyControlDriver(node, _FakeMirror())
    for _ in range(400):
        driver.step()
    assert node.signals[0]["VehicleSpeed"] == pytest.approx(40.0, abs=0.1)
    assert node.signals[1]["BrakePedal"] == 0


def test_bodycontrol_tracks_actual_speed_after_ramp_end():
    mirror = _FakeMirror({("ActualSpeed", "ActualSpeed"): 55.0})
    node = _FakeNode()
    driver = BodyControlDriver(node, mirror)
    for _ in range(900):  # past RAMP_END_TICK = 800
        driver.step()
    assert node.signals[0]["VehicleSpeed"] == 55.0


def test_bodycontrol_brake_event_reduces_speed():
    mirror = _FakeMirror({("ActualSpeed", "ActualSpeed"): 60.0})
    node = _FakeNode()
    driver = BodyControlDriver(node, mirror)
    for _ in range(1500):  # enters the BRAKE_START_TICK..BRAKE_END_TICK window on tick 1500
        driver.step()
    assert node.signals[1]["BrakePedal"] == 1
    assert node.signals[0]["VehicleSpeed"] == pytest.approx(55.0, abs=0.1)


# ── SteeringController driver — must match cc_model.SteeringController.run() exactly ─

def test_steering_stays_at_zero_when_cc_inactive():
    node = _FakeNode()
    driver = SteeringControllerDriver(node, _FakeMirror())
    for _ in range(50):
        driver.step()
    assert node.signals[0]["ActualSpeed"] == 0.0


def test_steering_accelerates_toward_setpoint_when_cc_active():
    mirror = _FakeMirror({("CC_Command", "CCActive"): 1, ("CC_Command", "CC_SetSpeed"): 80.0})
    node = _FakeNode()
    driver = SteeringControllerDriver(node, mirror)
    for _ in range(500):
        driver.step()
    assert 0.0 < node.signals[0]["ActualSpeed"] < 80.0


def test_steering_brakes_decelerate_even_when_cc_active():
    mirror = _FakeMirror({("CC_Command", "CCActive"): 1, ("CC_Command", "CC_SetSpeed"): 80.0,
                           ("BrakePedal", "BrakePedal"): 1})
    node = _FakeNode()
    driver = SteeringControllerDriver(node, mirror)
    driver.speed_mps = 80.0 / 3.6
    for _ in range(50):
        driver.step()
    assert node.signals[0]["ActualSpeed"] < 80.0


# ── HeadUnit driver — must match cc_model.HeadUnit.run() / SCRIPT exactly ───

def test_headunit_sends_nop_before_first_scripted_event():
    node = _FakeNode()
    driver = HeadUnitDriver(node)
    driver.step()
    assert node.signals[0]["CC_HMI_Command"] == 0  # NOP


def test_headunit_sends_set_at_scripted_tick():
    node = _FakeNode()
    driver = HeadUnitDriver(node)
    for _ in range(50):
        driver.step()
    assert node.signals[0]["CC_HMI_Command"] == 1  # SET
    assert node.signals[0]["CC_HMI_SetSpeed"] == 80.0


def test_headunit_runs_full_script_in_order():
    node = _FakeNode()
    driver = HeadUnitDriver(node)
    seen = []
    for _ in range(200):
        driver.step()
        seen.append(node.signals[0]["CC_HMI_Command"])
    # SET(50)=1, ACCEL(100)=4, DECEL(120)=5, CANCEL(180)=3 must each appear in order
    fired = [c for c in seen if c != 0]
    assert fired[:4] == [1, 4, 5, 3]


# ── Wiring sanity (no bus needed) ───────────────────────────────────────────

def test_load_resolver_finds_all_cc_messages():
    _, resolver = load_resolver()
    for name in ("VehicleSpeed", "BrakePedal", "CC_Command", "CC_HMI", "ActualSpeed", "IC_Display"):
        assert resolver(name) is not None, f"missing DBC message {name}"


def test_build_nodes_creates_three_dbc_driven_nodes():
    messages_by_id, resolver = load_resolver()
    from opensdv.core.nodes import NodeRegistry
    registry = NodeRegistry("vcan0", resolver=resolver)
    bodycontrol, steering, headunit = build_nodes(registry)
    assert bodycontrol.name == "BodyControl"
    assert steering.name == "SteeringController"
    assert headunit.name == "HeadUnit"
    tx = {m["id"]: m for m in bodycontrol.to_dict()["tx_messages"]}
    assert set(tx) == {200, 300, 561}, "VehicleSpeed, BrakePedal and IC_Extended"
    assert tx[561]["period_ms"] == 10, "SW-BCM-006: IC_Extended every 10 ms"
    assert len(steering.to_dict()["tx_messages"]) == 1
    assert len(headunit.to_dict()["tx_messages"]) == 1


# ── End-to-end on the real bus ───────────────────────────────────────────────

@requires_vcan
def test_run_produces_real_can_traffic_on_vcan0():
    """A short real-time run of the actual simulation entry point: VehicleSpeed must ramp up for
    real on the wire (observed by an independent BusMirror), proving BodyControl is a real
    transmitting node on a real CAN bus, not an in-memory stub."""
    import threading
    import time

    messages_by_id, _ = load_resolver()
    observer = BusMirror("vcan0", messages_by_id)
    observer.start()

    sim_thread = threading.Thread(
        target=run, kwargs={"channel": "vcan0", "steps": 150, "fast": False, "csv_path": None},
        daemon=True,
    )
    sim_thread.start()
    try:
        time.sleep(1.0)
        assert observer.get("VehicleSpeed", "VehicleSpeed", default=0.0) > 0.0
    finally:
        sim_thread.join(timeout=5.0)
        observer.stop()
