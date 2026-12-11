"""Tests for DEM (debounce, aging, freeze frame) and UDS 0x19/0x04 snapshot."""
import pytest


# ===========================================================================
# DEM — debounce
# ===========================================================================

def _dem(fail=3, pas=2, age=40):
    from opensdv.protocols.dem import DiagnosticEventManager
    return DiagnosticEventManager(fail_threshold=fail, pass_threshold=pas, age_threshold=age)


def test_dem_initial_not_active():
    dem = _dem()
    dem.register_dtc(0xC04387)
    assert not dem.is_active(0xC04387)
    assert not dem.is_confirmed(0xC04387)


def test_dem_single_failure_not_confirmed():
    dem = _dem(fail=3)
    dem.register_dtc(0xC04387)
    dem.report_event(0xC04387, "failed")
    assert not dem.is_confirmed(0xC04387)
    assert not dem.is_active(0xC04387)


def test_dem_threshold_confirms():
    dem = _dem(fail=3)
    dem.register_dtc(0xC04387)
    for _ in range(3):
        dem.report_event(0xC04387, "failed")
    assert dem.is_confirmed(0xC04387)
    assert dem.is_active(0xC04387)


def test_dem_pass_clears_active():
    dem = _dem(fail=3, pas=2)
    dem.register_dtc(0xC04387)
    for _ in range(3):
        dem.report_event(0xC04387, "failed")
    for _ in range(2):
        dem.report_event(0xC04387, "passed")
    # Healed: TF cleared, CDTC still set
    assert not dem.is_active(0xC04387)
    assert dem.is_confirmed(0xC04387)


def test_dem_pass_resets_fail_counter():
    dem = _dem(fail=3)
    dem.register_dtc(0xC04387)
    dem.report_event(0xC04387, "failed")
    dem.report_event(0xC04387, "failed")
    dem.report_event(0xC04387, "passed")  # resets fail counter
    dem.report_event(0xC04387, "failed")
    dem.report_event(0xC04387, "failed")
    assert not dem.is_confirmed(0xC04387)  # only 2 consecutive fails after reset


def test_dem_fail_resets_pass_counter():
    dem = _dem(fail=3, pas=2)
    dem.register_dtc(0xC04387)
    for _ in range(3):
        dem.report_event(0xC04387, "failed")
    dem.report_event(0xC04387, "passed")   # 1 pass
    dem.report_event(0xC04387, "failed")   # resets pass counter
    dem.report_event(0xC04387, "passed")   # only 1 pass again
    assert dem.is_active(0xC04387)         # TF still set


def test_dem_pending_set_on_first_fail():
    from opensdv.protocols.dem import PDTC
    dem = _dem(fail=3)
    dem.register_dtc(0xC04387)
    dem.report_event(0xC04387, "failed")
    assert dem.status(0xC04387) & PDTC


def test_dem_status_byte_confirmed():
    from opensdv.protocols.dem import TF, CDTC, PDTC, TFSLC
    dem = _dem(fail=3)
    dem.register_dtc(0xC04387)
    for _ in range(3):
        dem.report_event(0xC04387, "failed")
    s = dem.status(0xC04387)
    assert s & TF
    assert s & CDTC
    assert s & PDTC
    assert s & TFSLC


def test_dem_auto_register_on_report():
    dem = _dem()
    dem.report_event(0xAB1234, "failed")
    # Should not raise; DTC is auto-registered


def test_dem_on_confirm_callback():
    confirmed = []
    dem = _dem(fail=2)
    dem.register_dtc(0xC04387, on_confirm=lambda code: confirmed.append(code))
    dem.report_event(0xC04387, "failed")
    dem.report_event(0xC04387, "failed")
    assert confirmed == [0xC04387]


def test_dem_on_confirm_fires_once():
    fires = []
    dem = _dem(fail=2)
    dem.register_dtc(0xC04387, on_confirm=lambda c: fires.append(c))
    for _ in range(6):
        dem.report_event(0xC04387, "failed")
    assert len(fires) == 1


# ===========================================================================
# DEM — aging
# ===========================================================================

def test_dem_aging_removes_dtc():
    dem = _dem(fail=2, pas=1, age=3)
    dem.register_dtc(0xC04387)
    for _ in range(2):
        dem.report_event(0xC04387, "failed")
    dem.report_event(0xC04387, "passed")  # healed
    for _ in range(3):
        dem.new_drive_cycle()
    # After 3 passing drive cycles the DTC ages out
    assert not dem.is_confirmed(0xC04387)
    assert not dem.is_active(0xC04387)


def test_dem_aging_does_not_fire_while_active():
    dem = _dem(fail=2, pas=5, age=2)
    dem.register_dtc(0xC04387)
    for _ in range(2):
        dem.report_event(0xC04387, "failed")
    for _ in range(5):
        dem.new_drive_cycle()
    # Still active (not healed): should not age out
    assert dem.is_confirmed(0xC04387)


def test_dem_aging_resets_on_new_failure():
    dem = _dem(fail=2, pas=1, age=3)
    dem.register_dtc(0xC04387)
    for _ in range(2):
        dem.report_event(0xC04387, "failed")
    dem.report_event(0xC04387, "passed")  # healed
    dem.new_drive_cycle()                 # age=1
    dem.report_event(0xC04387, "failed")  # re-activates, resets age
    dem.report_event(0xC04387, "failed")
    dem.report_event(0xC04387, "passed")  # healed again
    dem.new_drive_cycle()                 # age=1 (reset)
    dem.new_drive_cycle()                 # age=2
    # Only 2 more cycles since re-activation — not yet aged out
    assert dem.is_confirmed(0xC04387)


# ===========================================================================
# DEM — server sync
# ===========================================================================

def test_dem_syncs_to_uds_server():
    from opensdv.protocols.uds import UdsServer
    server = UdsServer("vcan0")
    from opensdv.protocols.dem import DiagnosticEventManager
    dem = DiagnosticEventManager(server, fail_threshold=2)
    dem.register_dtc(0xC04387)
    dem.report_event(0xC04387, "failed")
    dem.report_event(0xC04387, "failed")
    assert 0xC04387 in server.dtcs


def test_dem_clears_from_server_after_aging():
    from opensdv.protocols.uds import UdsServer
    server = UdsServer("vcan0")
    from opensdv.protocols.dem import DiagnosticEventManager
    dem = DiagnosticEventManager(server, fail_threshold=2, pass_threshold=1, age_threshold=2)
    dem.register_dtc(0xC04387)
    for _ in range(2):
        dem.report_event(0xC04387, "failed")
    dem.report_event(0xC04387, "passed")
    for _ in range(2):
        dem.new_drive_cycle()
    assert 0xC04387 not in server.dtcs


# ===========================================================================
# Freeze frame capture
# ===========================================================================

def test_dem_captures_freeze_frame_on_confirm():
    from opensdv.protocols.uds import UdsServer
    server = UdsServer("vcan0")
    from opensdv.protocols.dem import DiagnosticEventManager
    dem = DiagnosticEventManager(server, fail_threshold=2)
    dem.register_dtc(0xC04387, did_snapshot={0xF190: b"VIN0000000001    "})
    for _ in range(2):
        dem.report_event(0xC04387, "failed")
    assert 0xC04387 in server.freeze_frames
    assert 0x01 in server.freeze_frames[0xC04387]
    assert server.freeze_frames[0xC04387][0x01][0xF190] == b"VIN0000000001    "


def test_dem_freeze_frame_captured_once():
    from opensdv.protocols.uds import UdsServer
    server = UdsServer("vcan0")
    from opensdv.protocols.dem import DiagnosticEventManager
    dem = DiagnosticEventManager(server, fail_threshold=2)
    dem.register_dtc(0xC04387, did_snapshot={0xF190: b"first_vin        "})
    for _ in range(2):
        dem.report_event(0xC04387, "failed")
    # Change the snapshot dict to simulate different conditions
    dem._dtcs[0xC04387].did_snapshot = {0xF190: b"second_vin       "}
    for _ in range(2):
        dem.report_event(0xC04387, "failed")
    # Should still have the first capture
    assert server.freeze_frames[0xC04387][0x01][0xF190] == b"first_vin        "


# ===========================================================================
# UDS 0x19 subfunction 0x04 (ReportDTCSnapshotRecordByDTCNumber)
# ===========================================================================

def _server_with_snapshot():
    from opensdv.protocols.uds import UdsServer
    server = UdsServer("vcan0")
    server.dtcs[0xC04387] = 0x09   # TF + CDTC
    server.freeze_frames[0xC04387] = {
        0x01: {0xF190: b"OPENSDVVIN000001 "}
    }
    return server


def test_uds_0x19_0x04_basic_response():
    server = _server_with_snapshot()
    req = bytes([0x19, 0x04]) + (0xC04387).to_bytes(3, "big") + bytes([0x01])
    resp = server.handle(req)
    assert resp[0] == 0x59
    assert resp[1] == 0x04
    dtc_code = int.from_bytes(resp[2:5], "big")
    assert dtc_code == 0xC04387


def test_uds_0x19_0x04_contains_status():
    server = _server_with_snapshot()
    req = bytes([0x19, 0x04]) + (0xC04387).to_bytes(3, "big") + bytes([0x01])
    resp = server.handle(req)
    assert resp[5] == 0x09  # status byte


def test_uds_0x19_0x04_contains_did_data():
    server = _server_with_snapshot()
    req = bytes([0x19, 0x04]) + (0xC04387).to_bytes(3, "big") + bytes([0x01])
    resp = server.handle(req)
    # Payload after [0x59, 0x04, dtc(3), status(1), record_num(1), num_dids(1), did(2), data...]
    assert len(resp) > 8
    # DID 0xF190 appears as [0xF1, 0x90] in the response
    assert bytes([0xF1, 0x90]) in resp


def test_uds_0x19_0x04_unknown_dtc_nrc():
    from opensdv.protocols.uds import UdsServer
    server = UdsServer("vcan0")
    req = bytes([0x19, 0x04]) + (0xDEAD01).to_bytes(3, "big") + bytes([0x01])
    resp = server.handle(req)
    assert resp[0] == 0x7F
    assert resp[2] == 0x31  # requestOutOfRange


def test_uds_0x19_0x04_all_records_0xff():
    """Record number 0xFF returns all stored records."""
    server = _server_with_snapshot()
    # Add a second record
    server.freeze_frames[0xC04387][0x02] = {0xF18C: b"SN-0001"}
    req = bytes([0x19, 0x04]) + (0xC04387).to_bytes(3, "big") + bytes([0xFF])
    resp = server.handle(req)
    assert resp[0] == 0x59
    # Both DIDs should appear somewhere in the response
    assert bytes([0xF1, 0x90]) in resp
    assert bytes([0xF1, 0x8C]) in resp


def test_uds_0x19_0x04_no_snapshot_still_responds():
    """DTC present but no freeze frame stored: response has no record body."""
    from opensdv.protocols.uds import UdsServer
    server = UdsServer("vcan0")
    server.dtcs[0xC04387] = 0x09
    req = bytes([0x19, 0x04]) + (0xC04387).to_bytes(3, "big") + bytes([0x01])
    resp = server.handle(req)
    assert resp[0] == 0x59
    assert resp[1] == 0x04


def test_uds_0x14_clears_freeze_frames():
    server = _server_with_snapshot()
    server.handle(bytes([0x14, 0xFF, 0xFF, 0xFF]))  # ClearAllDTC
    assert server.freeze_frames == {}


def test_dem_full_workflow():
    """End-to-end: DEM confirmed → freeze frame → UDS 0x04 reads it."""
    from opensdv.protocols.uds import UdsServer
    from opensdv.protocols.dem import DiagnosticEventManager
    from opensdv.protocols.diag_capl import DiagClient, DiagLoopback

    server = UdsServer("vcan0")
    dem = DiagnosticEventManager(server, fail_threshold=3)
    dem.register_dtc(0xC04387, did_snapshot={0xF190: server.dids[0xF190]})

    # Trigger 3 failures → confirmed
    for _ in range(3):
        dem.report_event(0xC04387, "failed")

    assert dem.is_confirmed(0xC04387)
    assert 0xC04387 in server.freeze_frames

    # Read via DiagClient
    client = DiagClient(DiagLoopback(server))
    dtcs = client.read_dtc_by_status(0xFF)
    codes = [c for c, _ in dtcs]
    assert 0xC04387 in codes

    # Read freeze frame via raw UDS request
    req = bytes([0x19, 0x04]) + (0xC04387).to_bytes(3, "big") + bytes([0x01])
    resp = server.handle(req)
    assert resp[0] == 0x59
    assert bytes([0xF1, 0x90]) in resp


# ===========================================================================
# UDS 0x31 RoutineControl — sub 0x02 (stop) and 0x03 (results)
# ===========================================================================

def _server_with_routine():
    from opensdv.protocols.uds import UdsServer
    server = UdsServer("vcan0")
    server.routines[0x0100] = lambda: b"\x01\x02"   # start → returns 0x01 0x02
    server.routine_stop_fn[0x0100] = lambda: b"\xAB"  # stop → returns 0xAB
    return server


def test_routine_start_returns_result():
    server = _server_with_routine()
    resp = server.handle(bytes([0x31, 0x01, 0x01, 0x00]))
    assert resp[0] == 0x71 and resp[1] == 0x01
    assert resp[4:] == b"\x01\x02"


def test_routine_stop_returns_result():
    server = _server_with_routine()
    server.handle(bytes([0x31, 0x01, 0x01, 0x00]))  # start first
    resp = server.handle(bytes([0x31, 0x02, 0x01, 0x00]))
    assert resp[0] == 0x71 and resp[1] == 0x02
    assert resp[4:] == b"\xAB"


def test_routine_stop_no_stop_fn_returns_empty():
    server = _server_with_routine()
    del server.routine_stop_fn[0x0100]
    resp = server.handle(bytes([0x31, 0x02, 0x01, 0x00]))
    assert resp[0] == 0x71 and resp[4:] == b""


def test_routine_results_returns_last_start():
    server = _server_with_routine()
    server.handle(bytes([0x31, 0x01, 0x01, 0x00]))  # start to cache result
    resp = server.handle(bytes([0x31, 0x03, 0x01, 0x00]))
    assert resp[0] == 0x71 and resp[1] == 0x03
    assert resp[4:] == b"\x01\x02"


def test_routine_results_before_start_returns_empty():
    server = _server_with_routine()
    resp = server.handle(bytes([0x31, 0x03, 0x01, 0x00]))
    assert resp[0] == 0x71 and resp[4:] == b""


def test_routine_unknown_id_nrc():
    server = _server_with_routine()
    resp = server.handle(bytes([0x31, 0x01, 0xFF, 0xFF]))
    assert resp[0] == 0x7F and resp[2] == 0x31


def test_routine_invalid_sub_nrc():
    server = _server_with_routine()
    resp = server.handle(bytes([0x31, 0x05, 0x01, 0x00]))
    assert resp[0] == 0x7F and resp[2] == 0x12


def test_diag_client_start_routine():
    from opensdv.protocols.uds import UdsServer
    from opensdv.protocols.diag_capl import DiagClient, DiagLoopback
    server = UdsServer("vcan0")
    server.routines[0x0100] = lambda: b"\xCA\xFE"
    client = DiagClient(DiagLoopback(server))
    resp = client.start_routine(0x0100)
    assert resp[0] == 0x71 and resp[1] == 0x01
    assert resp[4:] == b"\xCA\xFE"


def test_diag_client_stop_routine():
    from opensdv.protocols.uds import UdsServer
    from opensdv.protocols.diag_capl import DiagClient, DiagLoopback
    server = UdsServer("vcan0")
    server.routines[0x0100] = lambda: b""
    server.routine_stop_fn[0x0100] = lambda: b"\xBB"
    client = DiagClient(DiagLoopback(server))
    resp = client.stop_routine(0x0100)
    assert resp[0] == 0x71 and resp[1] == 0x02
    assert resp[4:] == b"\xBB"


def test_diag_client_get_routine_results():
    from opensdv.protocols.uds import UdsServer
    from opensdv.protocols.diag_capl import DiagClient, DiagLoopback
    server = UdsServer("vcan0")
    server.routines[0x0100] = lambda: b"\x11\x22"
    client = DiagClient(DiagLoopback(server))
    client.start_routine(0x0100)
    resp = client.get_routine_results(0x0100)
    assert resp[0] == 0x71 and resp[1] == 0x03
    assert resp[4:] == b"\x11\x22"


# ===========================================================================
# UDS 0x19 sub 0x09 — ReportSeverityInformationOfDTC
# ===========================================================================

def test_uds_0x19_0x09_basic():
    from opensdv.protocols.uds import UdsServer
    server = UdsServer("vcan0")
    server.dtcs[0xC04387] = 0x09
    server.severity[0xC04387] = (0x20, 0x01)
    req = bytes([0x19, 0x09]) + (0xC04387).to_bytes(3, "big")
    resp = server.handle(req)
    # Response: 59 09 FF [DTC:3] severity func_unit status
    assert resp[0] == 0x59 and resp[1] == 0x09
    assert resp[6] == 0x20   # severity byte
    assert resp[7] == 0x01   # functional unit
    assert resp[8] == 0x09   # status byte


def test_uds_0x19_0x09_default_severity():
    from opensdv.protocols.uds import UdsServer
    server = UdsServer("vcan0")
    server.dtcs[0xABCD01] = 0x08
    req = bytes([0x19, 0x09]) + (0xABCD01).to_bytes(3, "big")
    resp = server.handle(req)
    assert resp[0] == 0x59 and resp[8] == 0x08  # status preserved


def test_uds_0x19_0x09_unknown_dtc_nrc():
    from opensdv.protocols.uds import UdsServer
    server = UdsServer("vcan0")
    req = bytes([0x19, 0x09]) + (0xDEAD01).to_bytes(3, "big")
    resp = server.handle(req)
    assert resp[0] == 0x7F and resp[2] == 0x31
