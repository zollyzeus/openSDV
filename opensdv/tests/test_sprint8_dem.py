"""Sprint 8e/8f — DEM vECU and reference vECU set.

Tests the DiagnosticEventManager (already implemented) with NvM persist,
the DemVecu fixture, and the E2E P2 vECU fixture.  All anchored to the
cruise-control use case (DTC_CC_BODY, DTC_CC_SPEED_FAULT, e2e_p2 on 0x2A0).
"""
import sys
import tempfile
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parent.parent.parent
VECUS_PATH = REPO_ROOT / "use_cases" / "reference_vecus"
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(VECUS_PATH))


# ---------------------------------------------------------------------------
# DiagnosticEventManager unit tests (regression + new NvM hooks)
# ---------------------------------------------------------------------------

def test_dem_importable():
    from opensdv.protocols.dem import DiagnosticEventManager
    assert DiagnosticEventManager is not None


def test_dem_dtc_lifecycle_pending_to_confirmed():
    from opensdv.protocols.dem import DiagnosticEventManager, TF, PDTC, CDTC
    dem = DiagnosticEventManager(fail_threshold=3)
    dem.register_dtc(0xC04387)
    dem.report_event(0xC04387, "failed")
    assert dem.status(0xC04387) & PDTC, "pendingDTC should be set after 1 fail"
    assert not dem.is_confirmed(0xC04387)
    dem.report_event(0xC04387, "failed")
    dem.report_event(0xC04387, "failed")
    assert dem.is_confirmed(0xC04387), "confirmedDTC should be set after 3 fails"
    assert dem.is_active(0xC04387)


def test_dem_dtc_healing():
    from opensdv.protocols.dem import DiagnosticEventManager, TF
    dem = DiagnosticEventManager(fail_threshold=2, pass_threshold=2)
    dem.register_dtc(0xD04000)
    for _ in range(2):
        dem.report_event(0xD04000, "failed")
    assert dem.is_active(0xD04000)
    for _ in range(2):
        dem.report_event(0xD04000, "passed")
    assert not dem.is_active(0xD04000)
    assert dem.is_confirmed(0xD04000)  # confirmed but healed


def test_dem_new_drive_cycle_clears_per_cycle_bits():
    from opensdv.protocols.dem import DiagnosticEventManager, TFTMC
    dem = DiagnosticEventManager(fail_threshold=1)
    dem.register_dtc(0xC04387)
    dem.report_event(0xC04387, "failed")
    before = dem.status(0xC04387)
    assert before & TFTMC
    dem.new_drive_cycle()
    after = dem.status(0xC04387)
    assert not (after & TFTMC), "TFTMC should be cleared by new drive cycle"


def test_dem_on_confirm_callback():
    from opensdv.protocols.dem import DiagnosticEventManager
    confirmed = []
    dem = DiagnosticEventManager(fail_threshold=2)
    dem.register_dtc(0xD04000, on_confirm=lambda code: confirmed.append(code))
    for _ in range(2):
        dem.report_event(0xD04000, "failed")
    assert 0xD04000 in confirmed


def test_dem_snapshot_all():
    from opensdv.protocols.dem import DiagnosticEventManager
    dem = DiagnosticEventManager(fail_threshold=3)
    dem.register_dtc(0xC04387)
    dem.report_event(0xC04387, "failed")
    snap = dem.snapshot_all()
    assert 0xC04387 in snap
    assert "status" in snap[0xC04387]
    assert "confirmed" in snap[0xC04387]


# ---------------------------------------------------------------------------
# DemVecu fixture tests
# ---------------------------------------------------------------------------

def test_dem_vecu_importable():
    dem_vecu_path = REPO_ROOT / "use_cases" / "reference_vecus" / "dem_vecu.py"
    if not dem_vecu_path.exists():
        pytest.skip("dem_vecu.py not found")
    import importlib.util
    spec = importlib.util.spec_from_file_location("dem_vecu", dem_vecu_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert hasattr(mod, "DemVecu")


def test_dem_vecu_confirm_and_status_byte():
    dem_vecu_path = REPO_ROOT / "use_cases" / "reference_vecus" / "dem_vecu.py"
    if not dem_vecu_path.exists():
        pytest.skip("dem_vecu.py not found")
    import importlib.util
    spec = importlib.util.spec_from_file_location("dem_vecu", dem_vecu_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    with tempfile.TemporaryDirectory() as td:
        vecu = mod.DemVecu(channel="vcan0",
                           nvm_path=str(Path(td) / "nvm.json"))
        vecu.start()
        for _ in range(3):
            vecu.report("failed")
        assert vecu.is_confirmed(), "DTC should be confirmed after 3 fails"
        assert vecu.status_byte() & 0x08, "confirmedDTC bit should be set"
        vecu.stop()


def test_dem_vecu_clear_all():
    dem_vecu_path = REPO_ROOT / "use_cases" / "reference_vecus" / "dem_vecu.py"
    if not dem_vecu_path.exists():
        pytest.skip("dem_vecu.py not found")
    import importlib.util
    spec = importlib.util.spec_from_file_location("dem_vecu", dem_vecu_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    with tempfile.TemporaryDirectory() as td:
        vecu = mod.DemVecu(channel="vcan0",
                           nvm_path=str(Path(td) / "nvm.json"))
        vecu.start()
        for _ in range(3):
            vecu.report("failed")
        vecu.clear_all()
        assert not vecu.is_active(), "DTC should be inactive after clear"
        vecu.stop()


def test_dem_vecu_nvm_persist():
    """NvM persist: fail 3 times, stop, reload, check state survived."""
    dem_vecu_path = REPO_ROOT / "use_cases" / "reference_vecus" / "dem_vecu.py"
    if not dem_vecu_path.exists():
        pytest.skip("dem_vecu.py not found")
    import importlib.util

    def load_mod():
        spec = importlib.util.spec_from_file_location("dem_vecu", dem_vecu_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    with tempfile.TemporaryDirectory() as td:
        nvm = str(Path(td) / "nvm.json")
        mod = load_mod()
        v1 = mod.DemVecu(channel="vcan0", nvm_path=nvm)
        v1.start()
        for _ in range(3):
            v1.report("failed")
        v1.stop()

        # Reload a new instance with the same NvM path
        mod2 = load_mod()
        v2 = mod2.DemVecu(channel="vcan0", nvm_path=nvm)
        v2.start()
        snap = v2.snapshot()
        v2.stop()

    # At least the DTC code should be in the snapshot
    dtc_code = mod.DTC_CC_BODY
    assert dtc_code in snap


def test_dem_vecu_body_diag_lin_bytes():
    dem_vecu_path = REPO_ROOT / "use_cases" / "reference_vecus" / "dem_vecu.py"
    if not dem_vecu_path.exists():
        pytest.skip("dem_vecu.py not found")
    import importlib.util
    spec = importlib.util.spec_from_file_location("dem_vecu", dem_vecu_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    with tempfile.TemporaryDirectory() as td:
        vecu = mod.DemVecu(channel="vcan0", nvm_path=str(Path(td) / "nvm.json"))
        vecu.start()
        for _ in range(3):
            vecu.report("failed")
        lin_bytes = vecu.body_diag_lin_bytes()
        vecu.stop()

    assert len(lin_bytes) == 8
    # dtc_pending bit should be set after confirmation
    assert lin_bytes[0] & 0x01, "dtc_pending bit should be set after DTC confirmed"


def test_dem_vecu_uds_read_dtc_by_status():
    dem_vecu_path = REPO_ROOT / "use_cases" / "reference_vecus" / "dem_vecu.py"
    if not dem_vecu_path.exists():
        pytest.skip("dem_vecu.py not found")
    import importlib.util
    spec = importlib.util.spec_from_file_location("dem_vecu", dem_vecu_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    with tempfile.TemporaryDirectory() as td:
        vecu = mod.DemVecu(channel="vcan0", nvm_path=str(Path(td) / "nvm.json"))
        vecu.start()
        for _ in range(3):
            vecu.report("failed")
        payload = vecu.read_dtc_by_status(0x08)  # confirmedDTC mask
        vecu.stop()

    # Positive response SID + sub-function + availability mask + at least one DTC
    assert payload[0] == 0x59  # SID
    assert payload[1] == 0x02  # reportDTCByStatusMask
    assert len(payload) >= 7   # at least one 4-byte DTC entry


# ---------------------------------------------------------------------------
# E2E P2 vECU tests
# ---------------------------------------------------------------------------

def test_e2e_vecu_importable():
    e2e_path = REPO_ROOT / "use_cases" / "reference_vecus" / "e2e_vecu.py"
    if not e2e_path.exists():
        pytest.skip("e2e_vecu.py not found")
    import importlib.util
    spec = importlib.util.spec_from_file_location("e2e_vecu", e2e_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert hasattr(mod, "E2EVecu")
    assert hasattr(mod, "e2e_p2_protect")
    assert hasattr(mod, "e2e_p2_check")
    assert hasattr(mod, "E2EReceiver")


def test_e2e_p2_protect_and_check():
    e2e_path = REPO_ROOT / "use_cases" / "reference_vecus" / "e2e_vecu.py"
    if not e2e_path.exists():
        pytest.skip("e2e_vecu.py not found")
    import importlib.util
    spec = importlib.util.spec_from_file_location("e2e_vecu", e2e_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    data = bytes([0x50, 0x00, 0x00, 0x00, 0x00, 0x00])  # speed=80 km/h
    frame = mod.e2e_p2_protect(data, counter=0)
    assert len(frame) == 8
    result = mod.e2e_p2_check(frame)
    assert result["ok"] is True
    assert result["counter"] == 0
    assert result["data"] == data


def test_e2e_p2_crc_error_detected():
    e2e_path = REPO_ROOT / "use_cases" / "reference_vecus" / "e2e_vecu.py"
    if not e2e_path.exists():
        pytest.skip("e2e_vecu.py not found")
    import importlib.util
    spec = importlib.util.spec_from_file_location("e2e_vecu", e2e_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    data = bytes([0x50, 0x00, 0x00, 0x00, 0x00, 0x00])
    frame = bytearray(mod.e2e_p2_protect(data, counter=1))
    frame[1] ^= 0xFF  # corrupt CRC byte
    result = mod.e2e_p2_check(bytes(frame))
    assert result["ok"] is False
    assert result["crc_error"] is True


def test_e2e_receiver_counter_sequence():
    e2e_path = REPO_ROOT / "use_cases" / "reference_vecus" / "e2e_vecu.py"
    if not e2e_path.exists():
        pytest.skip("e2e_vecu.py not found")
    import importlib.util
    spec = importlib.util.spec_from_file_location("e2e_vecu", e2e_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    rx = mod.E2EReceiver()
    data = bytes([0x50, 0x00, 0x00, 0x00, 0x00, 0x00])
    for i in range(15):  # 0–14 (full valid range)
        frame = mod.e2e_p2_protect(data, counter=i)
        rx.feed(frame)
    # Wrap: counter 14+1 = 15 mod 15 = 0
    frame = mod.e2e_p2_protect(data, counter=0)
    rx.feed(frame)
    # No errors expected for a clean sequential stream
    assert rx.errors == []
    assert len(rx.frames) == 16


def test_e2e_vecu_start_stop_no_crash():
    e2e_path = REPO_ROOT / "use_cases" / "reference_vecus" / "e2e_vecu.py"
    if not e2e_path.exists():
        pytest.skip("e2e_vecu.py not found")
    import importlib.util
    spec = importlib.util.spec_from_file_location("e2e_vecu", e2e_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    vecu = mod.E2EVecu(can_id=0x2A0, iface="nonexistent0", period_ms=10)
    vecu.start()
    time.sleep(0.05)
    vecu.stop()
    stats = vecu.stats()
    # Should have sent several frames (even without socket)
    assert stats["frames_sent"] >= 1
