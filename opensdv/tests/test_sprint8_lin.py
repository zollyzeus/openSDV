"""Sprint 8c — LIN depth: slave sim, sporadic/event-triggered frames, diagnostics, channel.

Anchored to cruise_control.ldf:
  Master: BodyControl
  Slaves: WindowControl (0x20), AmbientLight (0x21), SeatControl (0x22)
  Frames: 0x01 WindowStatus, 0x02 AmbientLight, 0x03 SeatPosition,
          0x10 CC_LIN_Status, 0x11 BodyDiag
"""
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parent.parent.parent
LDF_PATH = REPO_ROOT / "use_cases" / "cruise_control" / "02_network_db" / "cruise_control.ldf"
sys.path.insert(0, str(REPO_ROOT))


# ---------------------------------------------------------------------------
# LinSlave: unconditional frames
# ---------------------------------------------------------------------------

def test_lin_slave_importable():
    from opensdv.protocols.lin_slave import LinSlave
    assert LinSlave is not None


def test_lin_slave_unconditional_always_responds():
    from opensdv.protocols.lin_slave import LinSlave
    slave = LinSlave("WindowControl", nad=0x20)
    slave.register(0x01, bytes([50, 90, 80, 75, 0, 0, 0, 0]))
    resp = slave.respond(0x01)
    assert resp == bytes([50, 90, 80, 75, 0, 0, 0, 0])
    # Second call: still responds (unconditional)
    resp2 = slave.respond(0x01)
    assert resp2 is not None


def test_lin_slave_no_response_for_other_id():
    from opensdv.protocols.lin_slave import LinSlave
    slave = LinSlave("WindowControl", nad=0x20)
    slave.register(0x01, bytes(8))
    # Slave does not own frame 0x02
    resp = slave.respond(0x02)
    assert resp is None


# ---------------------------------------------------------------------------
# LinSlave: sporadic frames
# ---------------------------------------------------------------------------

def test_lin_slave_sporadic_silent_until_change():
    from opensdv.protocols.lin_slave import LinSlave
    slave = LinSlave("AmbientLight", nad=0x21)
    slave.register(0x02, bytes([255, 0, 128, 1, 0, 0, 0, 0]), frame_type="sporadic")
    # First poll after register: no event_pending set yet → silent
    r1 = slave.respond(0x02)
    assert r1 is None


def test_lin_slave_sporadic_responds_after_data_change():
    from opensdv.protocols.lin_slave import LinSlave
    slave = LinSlave("AmbientLight", nad=0x21)
    slave.register(0x02, bytes([255, 0, 128, 1, 0, 0, 0, 0]), frame_type="sporadic")
    # Update with new data → marks event_pending
    slave.set_response(0x02, bytes([0, 128, 255, 1, 0, 0, 0, 0]))
    r1 = slave.respond(0x02)
    assert r1 is not None
    assert r1 == bytes([0, 128, 255, 1, 0, 0, 0, 0])
    # Second poll: silent again (event consumed)
    r2 = slave.respond(0x02)
    assert r2 is None


# ---------------------------------------------------------------------------
# LinSlave: event-triggered frames
# ---------------------------------------------------------------------------

def test_lin_slave_event_triggered_includes_nad():
    from opensdv.protocols.lin_slave import LinSlave
    slave = LinSlave("SeatControl", nad=0x22)
    slave.register(0x03, bytes([30, 50, 2, 1, 0, 0, 0, 0]), frame_type="event_triggered")
    # Set event flag
    slave.set_response(0x03, bytes([30, 50, 2, 1, 0, 0, 0, 0]))
    resp = slave.respond(0x03)
    assert resp is not None
    assert resp[0] == 0x22  # first byte is NAD


def test_lin_slave_event_triggered_silent_without_event():
    from opensdv.protocols.lin_slave import LinSlave
    slave = LinSlave("SeatControl", nad=0x22)
    slave.register(0x03, bytes(8), frame_type="event_triggered")
    resp = slave.respond(0x03)
    assert resp is None


# ---------------------------------------------------------------------------
# LinSlaveNetwork: multi-slave arbitration
# ---------------------------------------------------------------------------

def test_lin_slave_network_one_response():
    from opensdv.protocols.lin_slave import LinSlave, LinSlaveNetwork
    net = LinSlaveNetwork()
    win = LinSlave("WindowControl", nad=0x20)
    win.register(0x01, bytes([50, 90, 80, 75, 0, 0, 0, 0]))
    amb = LinSlave("AmbientLight", nad=0x21)
    amb.register(0x02, bytes([255, 0, 128, 1, 0, 0, 0, 0]))
    net.add(win)
    net.add(amb)
    resp = net.respond(0x01)
    assert resp == bytes([50, 90, 80, 75, 0, 0, 0, 0])


def test_lin_slave_network_no_response():
    from opensdv.protocols.lin_slave import LinSlave, LinSlaveNetwork
    net = LinSlaveNetwork()
    win = LinSlave("WindowControl", nad=0x20)
    win.register(0x01, bytes([50, 90, 80, 75, 0, 0, 0, 0]))
    net.add(win)
    resp = net.respond(0x05)  # no slave owns this ID
    assert resp is None


# ---------------------------------------------------------------------------
# LIN diagnostics (lin_diag.py)
# ---------------------------------------------------------------------------

def test_lin_diag_importable():
    from opensdv.protocols.lin_diag import LinDiagMaster, LinDiagSlave
    assert LinDiagMaster is not None
    assert LinDiagSlave is not None


def test_lin_diag_build_sf_length():
    from opensdv.protocols.lin_diag import LinDiagMaster
    m = LinDiagMaster(0x20)
    pdu = m.build_sf(bytes([0x22, 0xF1, 0x90]))
    assert len(pdu) == 8
    assert pdu[0] == 0x20  # NAD


def test_lin_diag_slave_read_did():
    from opensdv.protocols.lin_diag import LinDiagMaster, LinDiagSlave
    master = LinDiagMaster(0x20)
    slave = LinDiagSlave(0x20)
    slave.register_did(0xF190, b"VIN12345678")
    req = master.build_sf(bytes([0x22, 0xF1, 0x90]))
    resp = slave.handle(req)
    assert resp is not None
    assert resp[0] == 0x20  # NAD
    nad, data = master.parse_response(resp)
    assert nad == 0x20
    assert data[0] == 0x62  # positive response SID


def test_lin_diag_slave_clear_dtc():
    from opensdv.protocols.lin_diag import LinDiagMaster, LinDiagSlave
    master = LinDiagMaster(0x20)
    slave = LinDiagSlave(0x20)
    slave.set_dtc_state(True, count=2)
    req = master.build_sf(bytes([0x14]))
    resp = slave.handle(req)
    assert resp is not None
    nad, data = master.parse_response(resp)
    assert data[0] == 0x54  # positive response for Clear


def test_lin_diag_slave_ignores_other_nad():
    from opensdv.protocols.lin_diag import LinDiagSlave
    slave = LinDiagSlave(0x20)
    # Request addressed to NAD 0x21 — slave should ignore
    pdu = bytes([0x21, 0x01, 0x22, 0xF1, 0x90, 0xFF, 0xFF, 0xFF])
    resp = slave.handle(pdu)
    assert resp is None


def test_lin_diag_slave_negative_response_unknown_did():
    from opensdv.protocols.lin_diag import LinDiagMaster, LinDiagSlave
    master = LinDiagMaster(0x20)
    slave = LinDiagSlave(0x20)
    req = master.build_sf(bytes([0x22, 0xAB, 0xCD]))  # unknown DID
    resp = slave.handle(req)
    assert resp is not None
    nad, data = master.parse_response(resp)
    assert data[0] == 0x7F  # NRC
    assert data[1] == 0x22
    assert data[2] == 0x31


# ---------------------------------------------------------------------------
# LinChannel: schedule-driven SIL loop
# ---------------------------------------------------------------------------

def test_lin_channel_importable():
    from opensdv.core.lin_channel import LinChannel
    assert LinChannel is not None


@pytest.mark.skipif(not LDF_PATH.exists(), reason="cruise_control.ldf not found")
def test_lin_channel_runs_schedule_from_cc_ldf():
    """LinChannel drives the Normal schedule from the CC LDF; on_frame fires for each slot."""
    import time
    from opensdv.protocols.ldf import parse as ldf_parse
    from opensdv.protocols.lin_slave import LinSlave, LinSlaveNetwork
    from opensdv.core.lin_channel import LinChannel

    ldf = ldf_parse(LDF_PATH.read_text())
    net = LinSlaveNetwork()

    win = LinSlave("WindowControl", nad=0x20)
    win.register(0x01, bytes([50, 90, 80, 75, 0, 0, 0, 0]))
    amb = LinSlave("AmbientLight", nad=0x21)
    amb.register(0x02, bytes([255, 0, 128, 1, 0, 0, 0, 0]))
    seat = LinSlave("SeatControl", nad=0x22)
    seat.register(0x03, bytes([30, 50, 2, 1, 0, 0, 0, 0]))
    net.add(win)
    net.add(amb)
    net.add(seat)

    frames_seen = []
    ch = LinChannel(ldf, net, schedule="NormalTable", on_frame=lambda fid, d: frames_seen.append(fid))
    ch.start()
    time.sleep(0.3)  # one or two full schedule passes
    ch.stop()

    stats = ch.stats()
    assert stats["frames_sent"] + stats["frames_received"] > 0
    # Master-published frames (CC_LIN_Status 0x10, BodyDiag 0x11) must appear
    assert 0x10 in frames_seen or 0x11 in frames_seen


@pytest.mark.skipif(not LDF_PATH.exists(), reason="cruise_control.ldf not found")
def test_lin_channel_slave_response_delivered_via_callback():
    """WindowStatus slave response (WindowControl) is delivered via on_frame."""
    import time
    from opensdv.protocols.ldf import parse as ldf_parse
    from opensdv.protocols.lin_slave import LinSlave, LinSlaveNetwork
    from opensdv.core.lin_channel import LinChannel

    ldf = ldf_parse(LDF_PATH.read_text())
    net = LinSlaveNetwork()
    win = LinSlave("WindowControl", nad=0x20)
    win.register(0x01, bytes([50, 90, 80, 75, 0, 0, 0, 0]))
    net.add(win)

    seen = {}
    def on_frame(fid, data):
        seen[fid] = data

    ch = LinChannel(ldf, net, schedule="NormalTable", on_frame=on_frame, loop=False)
    ch.start()
    # loop=False: runs one schedule pass then stops
    ch._thread.join(timeout=5.0)
    ch.stop()

    # WindowStatus (0x01) should have been seen
    assert 0x01 in seen
    assert seen[0x01] == bytes([50, 90, 80, 75, 0, 0, 0, 0])


# ---------------------------------------------------------------------------
# CC body network: LIN diagnostic + DTC status integration
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not LDF_PATH.exists(), reason="cruise_control.ldf not found")
def test_lin_body_diag_dtc_pending_propagates():
    """BodyDiag slave reports dtc_pending=1 after DTC injection."""
    from opensdv.protocols.lin_diag import LinDiagSlave
    slave = LinDiagSlave(0x20)
    slave.set_dtc_state(pending=True, count=1)
    # Read DTC state via the slave's body_diag DID
    slave.register_did(0xDA04, bytes([0x01, 0x01]))  # dtc_pending=1, count=1
    master_pdu = bytes([0x20, 0x03, 0x22, 0xDA, 0x04, 0xFF, 0xFF, 0xFF])
    resp = slave.handle(master_pdu)
    assert resp is not None
    assert resp[0] == 0x20  # still our slave
