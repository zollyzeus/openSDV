"""Tests for AUTOSAR NM state machine (Repeat Message, Prepare Bus-Sleep) and
auto bus-off recovery in FaultConfinement."""
import time
import pytest


# ===========================================================================
# NmNode: state machine (no sockets needed)
# ===========================================================================

def test_nm_node_starts_bus_sleep():
    from opensdv.protocols.nm import NmNode, BUS_SLEEP
    n = NmNode(nm_id=1)
    assert n.state == BUS_SLEEP


def test_nm_node_request_enters_repeat_message():
    from opensdv.protocols.nm import NmNode, REPEAT_MESSAGE
    n = NmNode(nm_id=1)
    n.request_network()
    assert n.state == REPEAT_MESSAGE


def test_nm_node_cbv_rmr_set_in_repeat_message():
    from opensdv.protocols.nm import NmNode, CBV_RMR
    n = NmNode(nm_id=1)
    n.request_network()
    assert n.cbv() & CBV_RMR


def test_nm_node_active_wakeup_sets_awi():
    from opensdv.protocols.nm import NmNode, CBV_AWI
    n = NmNode(nm_id=1)
    n.request_network(active_wakeup=True)
    assert n.cbv() & CBV_AWI


def test_nm_node_repeat_message_to_normal_operation():
    from opensdv.protocols.nm import NmNode, NORMAL_OPERATION
    n = NmNode(nm_id=1, repeat_message_time_ms=50)
    n.request_network()
    # Tick before timeout — still Repeat Message
    n.tick(time.monotonic())
    time.sleep(0.06)
    n.tick(time.monotonic())
    assert n.state == NORMAL_OPERATION


def test_nm_node_no_rmr_in_normal_operation():
    from opensdv.protocols.nm import NmNode, CBV_RMR
    n = NmNode(nm_id=1, repeat_message_time_ms=50)
    n.request_network()
    time.sleep(0.06)
    n.tick(time.monotonic())
    assert not (n.cbv() & CBV_RMR)


def test_nm_node_normal_to_ready_sleep():
    from opensdv.protocols.nm import NmNode, READY_SLEEP
    n = NmNode(nm_id=1, repeat_message_time_ms=50)
    n.request_network()
    time.sleep(0.06)
    n.tick(time.monotonic())
    n.release_network()
    n.tick(time.monotonic())
    assert n.state == READY_SLEEP


def test_nm_node_ready_sleep_to_bus_sleep():
    from opensdv.protocols.nm import NmNode, BUS_SLEEP
    n = NmNode(nm_id=1, repeat_message_time_ms=50, wait_bus_sleep_time_ms=50)
    n.request_network()
    time.sleep(0.06)
    n.tick(time.monotonic())   # → Normal Operation
    n.release_network()
    n.tick(time.monotonic())   # → Ready Sleep
    time.sleep(0.06)
    n.tick(time.monotonic())   # → Bus-Sleep
    assert n.state == BUS_SLEEP


def test_nm_node_ready_sleep_wake_returns_to_normal():
    from opensdv.protocols.nm import NmNode, NORMAL_OPERATION
    n = NmNode(nm_id=1, repeat_message_time_ms=50, wait_bus_sleep_time_ms=200)
    n.request_network()
    time.sleep(0.06)
    n.tick(time.monotonic())   # → Normal Operation
    n.release_network()
    n.tick(time.monotonic())   # → Ready Sleep
    # Re-request before wait_bus_sleep expires
    n.request_network()
    n.tick(time.monotonic())   # → Normal Operation
    assert n.state == NORMAL_OPERATION


def test_nm_node_receive_rmr_forces_repeat_message():
    from opensdv.protocols.nm import NmNode, REPEAT_MESSAGE
    n = NmNode(nm_id=1, repeat_message_time_ms=50)
    n.request_network()
    time.sleep(0.06)
    n.tick(time.monotonic())   # → Normal Operation
    n.receive_rmr()
    assert n.state == REPEAT_MESSAGE


def test_nm_node_full_cycle_bus_sleep():
    """Full cycle: Bus-Sleep → RM → NO → RS → Bus-Sleep."""
    from opensdv.protocols.nm import NmNode, BUS_SLEEP, REPEAT_MESSAGE, NORMAL_OPERATION, READY_SLEEP
    n = NmNode(nm_id=2, repeat_message_time_ms=50, wait_bus_sleep_time_ms=50)
    assert n.state == BUS_SLEEP

    n.request_network()
    assert n.state == REPEAT_MESSAGE

    time.sleep(0.06)
    n.tick(time.monotonic())
    assert n.state == NORMAL_OPERATION

    n.release_network()
    n.tick(time.monotonic())
    assert n.state == READY_SLEEP

    time.sleep(0.06)
    n.tick(time.monotonic())
    assert n.state == BUS_SLEEP


# ===========================================================================
# NetworkManagement coordinator (no sockets, via snapshot)
# ===========================================================================

def test_nm_coordinator_node_states():
    from opensdv.protocols.nm import NetworkManagement, REPEAT_MESSAGE
    nm = NetworkManagement("vcan0", {"ecu1": 1, "ecu2": 2},
                           cycle_ms=20, repeat_message_time_ms=200)
    # Manually trigger node request without starting the socket thread
    nm._nm_nodes["ecu1"].request_network()
    assert nm._nm_nodes["ecu1"].state == REPEAT_MESSAGE


def test_nm_coordinator_network_state_awake():
    from opensdv.protocols.nm import NetworkManagement
    nm = NetworkManagement("vcan0", {"ecu1": 1},
                           cycle_ms=20, repeat_message_time_ms=50)
    nm._nm_nodes["ecu1"].request_network()
    assert nm.state == "network-awake"


def test_nm_coordinator_network_state_bus_sleep():
    from opensdv.protocols.nm import NetworkManagement
    nm = NetworkManagement("vcan0", {"ecu1": 1},
                           cycle_ms=20, repeat_message_time_ms=50, wait_bus_sleep_time_ms=50)
    n = nm._nm_nodes["ecu1"]
    n.request_network()
    time.sleep(0.06)
    n.tick(time.monotonic())
    n.release_network()
    n.tick(time.monotonic())
    time.sleep(0.06)
    n.tick(time.monotonic())
    assert nm.state == "bus-sleep"


def test_nm_coordinator_snapshot_keys():
    from opensdv.protocols.nm import NetworkManagement
    nm = NetworkManagement("vcan0", {"ecu1": 1})
    snap = nm.snapshot()
    assert "state" in snap
    assert "nodes" in snap
    assert "ecu1" in snap["nodes"]
    assert "cbv" in snap["nodes"]["ecu1"]


def test_nm_legacy_request_bus_sleep():
    """Legacy request_bus / request_sleep API still works."""
    from opensdv.protocols.nm import NetworkManagement, REPEAT_MESSAGE, BUS_SLEEP
    nm = NetworkManagement("vcan0", {"ecu1": 1},
                           repeat_message_time_ms=50, wait_bus_sleep_time_ms=50)
    nm.request_bus("ecu1")
    assert nm._nm_nodes["ecu1"].state == REPEAT_MESSAGE
    nm.request_sleep("ecu1")
    # Node is still in Repeat Message until timer expires; release_network() was set
    assert not nm._nm_nodes["ecu1"]._network_requested


# ===========================================================================
# FaultConfinement: manual + auto recovery
# ===========================================================================

def test_fc_initial_state():
    from opensdv.core.errors import FaultConfinement, ACTIVE
    fc = FaultConfinement()
    assert fc.state == ACTIVE
    assert fc.tec == 0
    assert fc.rec == 0


def test_fc_error_passive():
    from opensdv.core.errors import FaultConfinement, PASSIVE
    fc = FaultConfinement()
    for _ in range(17):  # 17 × 8 = 136 > 128
        fc.tx_error()
    assert fc.state == PASSIVE


def test_fc_bus_off():
    from opensdv.core.errors import FaultConfinement, BUS_OFF
    fc = FaultConfinement()
    for _ in range(33):  # 33 × 8 = 264 >= 256
        fc.tx_error()
    assert fc.state == BUS_OFF


def test_fc_manual_recover():
    from opensdv.core.errors import FaultConfinement, ACTIVE
    fc = FaultConfinement()
    for _ in range(33):
        fc.tx_error()
    fc.recover()
    assert fc.state == ACTIVE
    assert fc.tec == 0


def test_fc_no_tx_in_bus_off():
    from opensdv.core.errors import FaultConfinement, BUS_OFF
    fc = FaultConfinement()
    for _ in range(33):
        fc.tx_error()
    tec_before = fc.tec
    fc.tx_error()  # should not increment in BUS_OFF
    assert fc.tec == tec_before


def test_fc_auto_recovery():
    from opensdv.core.errors import FaultConfinement, ACTIVE
    recovered = []
    fc = FaultConfinement(recovery_time_ms=80, on_recovery=lambda: recovered.append(True))
    for _ in range(33):
        fc.tx_error()
    time.sleep(0.12)
    assert fc.state == ACTIVE
    assert recovered == [True]


def test_fc_auto_recovery_no_double_fire():
    """Recovery timer should not fire twice."""
    from opensdv.core.errors import FaultConfinement, ACTIVE
    fires = []
    fc = FaultConfinement(recovery_time_ms=60, on_recovery=lambda: fires.append(1))
    for _ in range(33):
        fc.tx_error()
    time.sleep(0.15)
    assert len(fires) == 1


def test_fc_snapshot_busoff_age():
    from opensdv.core.errors import FaultConfinement
    fc = FaultConfinement()
    for _ in range(33):
        fc.tx_error()
    time.sleep(0.02)
    snap = fc.snapshot()
    assert snap["busoff_age_s"] is not None
    assert snap["busoff_age_s"] >= 0.01


def test_fc_rx_ok_decrements():
    from opensdv.core.errors import FaultConfinement
    fc = FaultConfinement()
    fc.rx_error(5)
    before = fc.rec
    fc.rx_ok()
    assert fc.rec == before - 1
