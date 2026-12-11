"""XCP master against a vECU's XCP server (MPU on QEMU). A2L defines what is accessible: measurements are
readable but not writable, characteristics are both, and addresses outside the A2L are refused."""
import statistics
import time
from contextlib import contextmanager
from pathlib import Path

import pytest

from opensdv.config import find_qemu
from opensdv.protocols.xcp import (ERR_ACCESS_DENIED, ERR_SEQUENCE, RES_CAL, RES_DAQ, RES_STIM, XcpError,
                                   XcpMaster, XcpServer)
from opensdv.web.api_platform import manager

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "aarch64_virt_hello" / "aarch64_virt_hello.elf"
requires_qemu = pytest.mark.skipif(find_qemu("aarch64") is None, reason="qemu-system-aarch64 not installed")
A2L = """/begin MEASUREMENT tick_count "" ULONG NO_COMPU_METHOD 0 0 0 4294967295 ECU_ADDRESS 0x40080110 /end MEASUREMENT
/begin CHARACTERISTIC setpoint "" VALUE 0x4008010C 0 NO_COMPU_METHOD 0 0 DATATYPE ULONG /end CHARACTERISTIC
"""


@requires_qemu
@pytest.mark.timeout(60)
def test_xcp_master_reads_measurement_writes_calibration_and_is_refused_elsewhere():
    binary = manager.store.add("aarch64_virt_hello.elf", SAMPLE.read_bytes())
    ecu = manager.create("XCP_MPU", "MPU", binary["id"])
    manager.start(ecu.id)
    master = None
    try:
        time.sleep(2)
        manager.load_a2l(ecu.id, A2L)
        port = manager.start_xcp(ecu.id)["port"]
        master = XcpMaster("127.0.0.1", port)
        info = master.connect()
        assert info["max_cto"] == 16
        a = int.from_bytes(master.short_upload(0x40080110, 4), "little")
        time.sleep(0.5)
        b = int.from_bytes(master.short_upload(0x40080110, 4), "little")
        assert (b - a) % 2 ** 32 > 0                         # measurement is live
        master.unlock(RES_CAL)                               # CAL is locked until seed and key
        master.short_download(0x4008010C, (0).to_bytes(4, "little"))   # calibration write
        assert manager.read_variable(ecu.id, "setpoint")["value"] == 0
        with pytest.raises(XcpError) as err:
            master.short_download(0x40080110, (1).to_bytes(4, "little"))  # measurement: read-only
        assert err.value.code == ERR_ACCESS_DENIED
        with pytest.raises(XcpError) as err:
            master.short_upload(0x40000000, 4)                # not in the A2L: refused
        assert err.value.code == ERR_ACCESS_DENIED
    finally:
        if master:
            master.close()
        manager.stop(ecu.id)


@contextmanager
def _running_ecu():
    """A running MPU vECU with the test A2L and an XCP master connected."""
    binary = manager.store.add("aarch64_virt_hello.elf", SAMPLE.read_bytes())
    ecu = manager.create("XCP_MPU", "MPU", binary["id"])
    manager.start(ecu.id)
    master = None
    try:
        time.sleep(2)
        manager.load_a2l(ecu.id, A2L)
        port = manager.start_xcp(ecu.id)["port"]
        master = XcpMaster("127.0.0.1", port)
        master.connect()
        yield ecu, master
    finally:
        if master:
            master.close()
        manager.stop(ecu.id)


@requires_qemu
def test_seed_and_key_gate_calibration_daq_and_stim():
    with _running_ecu() as (ecu, master):
        with pytest.raises(XcpError) as err:
            master.short_download(0x4008010C, (0).to_bytes(4, "little"))
        assert err.value.code == ERR_ACCESS_DENIED         # CAL locked: write refused
        with pytest.raises(XcpError) as err:
            master.alloc_daq(1)
        assert err.value.code == ERR_ACCESS_DENIED         # DAQ locked
        with pytest.raises(XcpError) as err:               # wrong key is refused
            master.unlock(RES_CAL, key_fn=lambda seed: 0)
        assert err.value.code == ERR_ACCESS_DENIED
        assert master.unlock(RES_CAL) == RES_DAQ | RES_STIM  # right key: CAL unlocked, DAQ/STIM still locked
        master.short_download(0x4008010C, (0x55).to_bytes(4, "little"))
        assert manager.read_variable(ecu.id, "setpoint")["value"] == 0x55
        with pytest.raises(XcpError) as err:
            master.alloc_daq(1)
        assert err.value.code == ERR_ACCESS_DENIED         # unlocking CAL does not unlock DAQ


@requires_qemu
def test_daq_list_pushes_periodic_dtos_with_memory_values():
    """DAQ mechanics against a live vECU. Each sample is a GDB halt, read and resume on QEMU, so the
    samples are paced by that path (a few ms after the gdbrsp fix, not the configured 10 ms), and the
    guest counter does not move between back-to-back samples, so consecutive DTOs repeat one value.
    The checks are that the values are ordered and bounded by a later memory read, and that the counter
    advances across idle time."""
    with _running_ecu() as (ecu, master):
        master.unlock(RES_DAQ)
        master.free_daq()
        master.alloc_daq(1)
        master.alloc_odt(0, 1)
        master.alloc_odt_entry(0, 0, 1)
        master.set_daq_ptr(0, 0, 0)
        master.write_daq(0x40080110, 4)                    # tick_count, a MEASUREMENT
        master.set_daq_list_mode(0, event=0, prescaler=1)  # event channel 0: configured 10 ms
        pid = master.start_daq_list(0)
        master.wait_dtos(40, timeout=20)
        master.stop_daq_list(0)
        time.sleep(0.2)
        dtos = master.take_dtos()
        assert len(dtos) >= 40                              # a continuous stream of DTOs
        assert {p for _, p, _, _ in dtos} == {pid}         # all carry the list's ODT PID
        assert all(len(data) == 4 for _, _, data, _ in dtos)
        values = [int.from_bytes(data, "little") for _, _, data, _ in dtos]
        snapshot = int.from_bytes(master.short_upload(0x40080110, 4), "little")
        assert values == sorted(values)                    # samples arrive in order, never going backwards
        assert max(values) <= snapshot                     # every sample is a real memory value of the live counter
        gaps = [t2 - t1 for (t1, _, _, _), (t2, _, _, _) in zip(dtos, dtos[1:])]
        assert 0.005 < statistics.median(gaps) < 0.2       # bounded by the read latency, not a busy loop
        time.sleep(0.5)
        later = int.from_bytes(master.short_upload(0x40080110, 4), "little")
        assert (later - snapshot) % 2 ** 32 > 0            # the counter is live: it advances when idle


@requires_qemu
def test_stim_list_writes_calibration_into_the_running_vecu():
    with _running_ecu() as (ecu, master):
        master.unlock(RES_DAQ)
        master.free_daq()
        master.alloc_daq(1)
        master.alloc_odt(0, 1)
        master.alloc_odt_entry(0, 0, 1)
        master.set_daq_ptr(0, 0, 0)
        master.set_daq_list_mode(0, event=0, stim=True)
        with pytest.raises(XcpError) as err:
            master.write_daq(0x4008010C, 4)                 # STIM locked: configuration refused
        assert err.value.code == ERR_ACCESS_DENIED
        master.set_daq_ptr(0, 0, 0)
        assert master.unlock(RES_STIM) == RES_CAL           # STIM unlocked; CAL still locked
        master.write_daq(0x4008010C, 4)                     # setpoint, a CHARACTERISTIC: allowed
        master.set_daq_ptr(0, 0, 0)
        pid = master.start_daq_list(0)
        master.stim_send(pid, (0x1234).to_bytes(4, "little"))
        time.sleep(0.3)
        assert manager.read_variable(ecu.id, "setpoint")["value"] == 0x1234
        master.stop_daq_list(0)


@requires_qemu
def test_stim_refuses_measurements_at_configuration():
    with _running_ecu() as (ecu, master):
        master.unlock(RES_DAQ)
        master.unlock(RES_STIM)
        master.free_daq()
        master.alloc_daq(1)
        master.alloc_odt(0, 1)
        master.alloc_odt_entry(0, 0, 1)
        master.set_daq_list_mode(0, event=0, stim=True)
        master.set_daq_ptr(0, 0, 0)
        with pytest.raises(XcpError) as err:
            master.write_daq(0x40080110, 4)                 # tick_count is a MEASUREMENT: read-only
        assert err.value.code == ERR_ACCESS_DENIED


def test_stim_periodic_writes_calibration_at_configured_rate():
    """stim_periodic() uses rtsched to push STIM packets without QEMU: an in-process XcpServer
    with a plain dict-backed memory verifies the values land and the cadence is reasonable."""
    from opensdv.protocols.xcp import XcpServer, XcpMaster, RES_STIM

    mem = bytearray(8)

    def read(addr, size):
        return bytes(mem[addr:addr + size])

    def write(addr, data):
        mem[addr:addr + len(data)] = data

    server = XcpServer(read, write,
                       may_read=lambda a, s: True,
                       may_write=lambda a, s: True,
                       host="127.0.0.1", port=0,
                       event_periods_ms={0: 10})
    server.start()
    master = None
    task_name = None
    try:
        master = XcpMaster("127.0.0.1", server.port)
        master.connect()
        master.unlock(RES_DAQ)
        master.unlock(RES_STIM)
        master.free_daq()
        master.alloc_daq(1)
        master.alloc_odt(0, 1)
        master.alloc_odt_entry(0, 0, 1)
        master.set_daq_list_mode(0, event=0, stim=True)
        master.set_daq_ptr(0, 0, 0)
        master.write_daq(0, 4)                              # write to address 0, 4 bytes
        pid = master.start_daq_list(0)

        writes = []
        counter = [0]

        def data_fn():
            counter[0] += 1
            v = counter[0]
            writes.append(v)
            return v.to_bytes(4, "little")

        task_name = master.stim_periodic(pid, data_fn, period_ms=20)
        time.sleep(0.3)
        master.stim_periodic_stop(task_name)
        task_name = None
        time.sleep(0.05)

        # At 20 ms period over 300 ms we expect ~15 writes; relax to ≥5 to survive slow CI
        assert len(writes) >= 5, f"only {len(writes)} STIM packets in 300 ms"
        # The last value written should be in the memory
        last = writes[-1]
        assert int.from_bytes(mem[:4], "little") == last
    finally:
        if task_name:
            master.stim_periodic_stop(task_name)
        if master:
            master.close()
        server.stop()


def _make_xcp_pair(mem_size=256):
    """Return (server, master, mem) with an in-process XcpServer backed by a bytearray."""
    mem = bytearray(mem_size)

    def read(addr, size):
        return bytes(mem[addr:addr + size])

    def write(addr, data):
        mem[addr:addr + len(data)] = data

    server = XcpServer(read, write,
                       may_read=lambda a, s: True,
                       may_write=lambda a, s: True,
                       host="127.0.0.1", port=0)
    server.start()
    master = XcpMaster("127.0.0.1", server.port)
    master.connect()
    master.unlock(RES_CAL)
    return server, master, mem


def test_upload_reads_back_bytes_written_directly_to_mem():
    """upload() uses SET_MTA + UPLOAD commands and returns the correct bytes for a transfer
    larger than SHORT_UPLOAD could handle in one packet."""
    server, master, mem = _make_xcp_pair(256)
    try:
        payload = bytes(range(30))  # 30 bytes — spans two UPLOAD packets (MAX_CTO-1=15 each)
        mem[10:40] = payload
        result = master.upload(10, 30)
        assert result == payload, f"expected {payload.hex()}, got {result.hex()}"
    finally:
        master.close()
        server.stop()


def test_download_writes_bytes_and_upload_reads_them_back():
    """download() uses SET_MTA + DOWNLOAD commands; the written bytes survive a round-trip."""
    server, master, mem = _make_xcp_pair(256)
    try:
        payload = bytes(range(20, 45))  # 25 bytes — spans three DOWNLOAD packets
        master.download(50, payload)
        assert bytes(mem[50:75]) == payload
        # Verify round-trip via upload
        result = master.upload(50, 25)
        assert result == payload
    finally:
        master.close()
        server.stop()


def test_upload_advances_mta_across_chunks():
    """Each UPLOAD call advances the server's MTA so consecutive calls are contiguous."""
    server, master, mem = _make_xcp_pair(64)
    try:
        for i in range(64):
            mem[i] = i
        result = master.upload(0, 64)
        assert result == bytes(range(64))
    finally:
        master.close()
        server.stop()


def test_download_advances_mta_across_chunks():
    """Each DOWNLOAD call advances MTA so chunked writes are contiguous."""
    server, master, mem = _make_xcp_pair(64)
    try:
        payload = bytes(range(100, 164))
        master.download(0, payload)
        assert bytes(mem[:64]) == payload
    finally:
        master.close()
        server.stop()


def test_set_cal_page_and_get_cal_page_round_trip():
    """SET_CAL_PAGE stores (segment, mode) → page; GET_CAL_PAGE retrieves it."""
    server, master, mem = _make_xcp_pair()
    try:
        master.set_cal_page(segment=0, page=1)
        assert master.get_cal_page(segment=0) == 1
        master.set_cal_page(segment=1, page=3)
        assert master.get_cal_page(segment=1) == 3
        # Segment 0 is unchanged
        assert master.get_cal_page(segment=0) == 1
    finally:
        master.close()
        server.stop()


def test_get_cal_page_returns_zero_when_never_set():
    """Unset (segment, mode) defaults to page 0."""
    server, master, mem = _make_xcp_pair()
    try:
        assert master.get_cal_page(segment=7) == 0
    finally:
        master.close()
        server.stop()


def test_daq_read_many_batches_all_odt_entries_in_one_call():
    """When read_many is supplied, one DAQ sample issues a single read_many call instead
    of one read() per ODT entry — reducing GDB halt/resume cycles to one per tick."""
    mem = bytearray(256)
    mem[0x10:0x14] = bytes([1, 2, 3, 4])   # 4 bytes at addr 0x10
    mem[0x20:0x22] = bytes([5, 6])          # 2 bytes at addr 0x20

    read_calls = []
    read_many_calls = []

    def read(addr, size):
        read_calls.append((addr, size))
        return bytes(mem[addr:addr + size])

    def read_many(entries):
        read_many_calls.append(list(entries))
        return [bytes(mem[addr:addr + size]) for addr, size in entries]

    server = XcpServer(read, lambda a, d: None,
                       may_read=lambda a, s: True,
                       may_write=lambda a, s: True,
                       read_many=read_many)
    server.start()
    master = XcpMaster("127.0.0.1", server.port)
    try:
        master.connect()
        master.unlock(RES_DAQ)
        master.free_daq()
        master.alloc_daq(1)
        master.alloc_odt(0, 1)          # 1 ODT per list
        master.alloc_odt_entry(0, 0, 2) # 2 entry slots in ODT 0
        master.set_daq_ptr(0, 0, 0)
        master.write_daq(0x10, 4)       # entry 0: 4 bytes at 0x10
        master.write_daq(0x20, 2)       # entry 1: 2 bytes at 0x20 (pointer auto-advances)
        master.set_daq_list_mode(0, event=0, prescaler=1)
        master.start_daq_list(0)
        master.wait_dtos(3, timeout=5)
        master.stop_daq_list(0)
        dtos = master.take_dtos()
    finally:
        master.close()
        server.stop()

    assert len(dtos) >= 3
    for _, _, data, _ in dtos:
        assert data == bytes([1, 2, 3, 4, 5, 6]), f"unexpected DTO data: {data.hex()}"
    assert read_calls == [], "read() must not be called when read_many is provided"
    assert all(entries == [(0x10, 4), (0x20, 2)] for entries in read_many_calls), \
        "each read_many call must batch both ODT entries"


# ---------------------------------------------------------------------------
# Unit: VEcuManager XCP master methods (no QEMU needed)
# ---------------------------------------------------------------------------

import struct as _struct


def _make_manager_with_xcp():
    """A VEcuManager with a fake running vECU, A2L loaded, XCP server started."""
    from opensdv.targets.vecu import VEcuManager

    mem = bytearray(0x100)
    # tick_count @ 0x10 (MEASUREMENT, ULONG = 4 bytes)
    mem[0x10:0x14] = _struct.pack("<I", 42)
    # setpoint @ 0x0C (CHARACTERISTIC, ULONG = 4 bytes)
    mem[0x0C:0x10] = _struct.pack("<I", 7)

    class _FakeTarget:
        kind = "QEMU"
        def running(self): return True
        def read_memory(self, addr, size): return bytes(mem[addr:addr + size])
        def write_memory(self, addr, data): mem[addr:addr + len(data)] = data

    mgr = VEcuManager()
    binary = mgr.store.add("dummy.bin", bytes(64))
    ecu = mgr.create("XCP_unit", "MPU", binary["id"])
    ecu.target = _FakeTarget()
    a2l_text = ("/begin MEASUREMENT tick_count \"\" ULONG NO_COMPU_METHOD 0 0 0 4294967295 "
                "ECU_ADDRESS 0x10 /end MEASUREMENT\n"
                "/begin CHARACTERISTIC setpoint \"\" VALUE 0x0C 0 NO_COMPU_METHOD 0 0 "
                "DATATYPE ULONG /end CHARACTERISTIC\n")
    mgr.load_a2l(ecu.id, a2l_text)
    return mgr, ecu, mem


def test_xcp_master_connect_returns_port_and_max_cto():
    """xcp_master_connect() starts the XCP server and connects a master."""
    mgr, ecu, _ = _make_manager_with_xcp()
    try:
        info = mgr.xcp_master_connect(ecu.id)
        assert "port" in info and info["max_cto"] == 16
        assert ecu.xcp_master is not None
    finally:
        mgr.xcp_master_disconnect(ecu.id)
        mgr.stop_xcp(ecu.id)


def test_xcp_master_read_returns_measurement_value():
    """xcp_master_read() returns the current value of an A2L MEASUREMENT variable."""
    mgr, ecu, _ = _make_manager_with_xcp()
    try:
        mgr.xcp_master_connect(ecu.id)
        result = mgr.xcp_master_read(ecu.id, "tick_count")
        assert result["value"] == 42
        assert result["kind"] == "MEASUREMENT"
    finally:
        mgr.xcp_master_disconnect(ecu.id)
        mgr.stop_xcp(ecu.id)


def test_xcp_master_write_updates_characteristic():
    """xcp_master_write() writes an A2L CHARACTERISTIC variable via XCP."""
    mgr, ecu, mem = _make_manager_with_xcp()
    try:
        mgr.xcp_master_connect(ecu.id)
        mgr.xcp_master_write(ecu.id, "setpoint", 99)
        written = _struct.unpack("<I", bytes(mem[0x0C:0x10]))[0]
        assert written == 99
    finally:
        mgr.xcp_master_disconnect(ecu.id)
        mgr.stop_xcp(ecu.id)


def test_xcp_master_write_refuses_measurement():
    """xcp_master_write() raises ValueError when trying to write a MEASUREMENT."""
    import pytest
    mgr, ecu, _ = _make_manager_with_xcp()
    try:
        mgr.xcp_master_connect(ecu.id)
        with pytest.raises(ValueError, match="CHARACTERISTIC"):
            mgr.xcp_master_write(ecu.id, "tick_count", 0)
    finally:
        mgr.xcp_master_disconnect(ecu.id)
        mgr.stop_xcp(ecu.id)


# ---------------------------------------------------------------------------
# Unit: VEcuManager XCP DAQ (no QEMU needed)
# ---------------------------------------------------------------------------

def test_xcp_daq_setup_returns_list_id_and_pid():
    """xcp_daq_setup() configures a DAQ list and returns list_id, pid and var layout."""
    mgr, ecu, _ = _make_manager_with_xcp()
    try:
        mgr.xcp_master_connect(ecu.id)
        result = mgr.xcp_daq_setup(ecu.id, ["tick_count"], event=0, prescaler=1)
        assert result["list_id"] == 0
        assert isinstance(result["pid"], int)
        assert result["vars"] == [{"name": "tick_count", "type": "u32"}]
    finally:
        mgr.xcp_master_disconnect(ecu.id)
        mgr.stop_xcp(ecu.id)


def test_xcp_multiple_concurrent_daq_lists():
    """Two xcp_daq_setup() calls produce distinct list_ids and PIDs; both push samples."""
    import time as _time
    mgr, ecu, _ = _make_manager_with_xcp()
    try:
        mgr.xcp_master_connect(ecu.id)
        r0 = mgr.xcp_daq_setup(ecu.id, ["tick_count"], event=0)
        r1 = mgr.xcp_daq_setup(ecu.id, ["setpoint"], event=0)
        assert r0["list_id"] == 0
        assert r1["list_id"] == 1
        assert r0["pid"] != r1["pid"]          # different PIDs
        _time.sleep(0.15)
        s0 = mgr.xcp_daq_samples(ecu.id, 0)
        s1 = mgr.xcp_daq_samples(ecu.id, 1)
        assert len(s0["samples"]) > 0, "list 0 produced no samples"
        assert len(s1["samples"]) > 0, "list 1 produced no samples"
        assert "tick_count" in s0["samples"][0]
        assert "setpoint" in s1["samples"][0]
    finally:
        mgr.xcp_master_disconnect(ecu.id)
        mgr.stop_xcp(ecu.id)


def test_xcp_daq_samples_decodes_received_dtos():
    """xcp_daq_samples() decodes DTOs into named variable values."""
    import time as _time
    mgr, ecu, mem = _make_manager_with_xcp()
    try:
        mgr.xcp_master_connect(ecu.id)
        mgr.xcp_daq_setup(ecu.id, ["tick_count"], event=0, prescaler=1)
        _time.sleep(0.1)  # let the XCP server push a few DTOs
        result = mgr.xcp_daq_samples(ecu.id, 0)
        assert "samples" in result
        assert len(result["samples"]) > 0
        assert "tick_count" in result["samples"][0]
        assert result["samples"][0]["tick_count"] == 42  # mem[0x10:0x14] = 42
    finally:
        mgr.xcp_master_disconnect(ecu.id)
        mgr.stop_xcp(ecu.id)


def test_xcp_daq_stop_removes_list():
    """xcp_daq_stop() stops the DAQ list and removes it from xcp_daq_lists."""
    mgr, ecu, _ = _make_manager_with_xcp()
    try:
        mgr.xcp_master_connect(ecu.id)
        mgr.xcp_daq_setup(ecu.id, ["tick_count"])
        assert 0 in ecu.xcp_daq_lists
        mgr.xcp_daq_stop(ecu.id, 0)
        assert 0 not in ecu.xcp_daq_lists
    finally:
        mgr.xcp_master_disconnect(ecu.id)
        mgr.stop_xcp(ecu.id)


def test_get_daq_clock_returns_monotonic_microseconds():
    """GET_DAQ_CLOCK returns a non-negative µs counter that advances over time."""
    import time as _time
    mgr, ecu, _ = _make_manager_with_xcp()
    try:
        mgr.xcp_master_connect(ecu.id)
        t0 = ecu.xcp_master.get_daq_clock()
        assert isinstance(t0, int) and t0 >= 0
        _time.sleep(0.05)
        t1 = ecu.xcp_master.get_daq_clock()
        assert t1 >= t0   # clock advances (may wrap, but at 71-min wrap this won't happen in 50 ms)
    finally:
        mgr.xcp_master_disconnect(ecu.id)
        mgr.stop_xcp(ecu.id)


def test_xcp_master_clock_rest_endpoint():
    """xcp_master_clock() returns a dict with clock_us."""
    mgr, ecu, _ = _make_manager_with_xcp()
    try:
        mgr.xcp_master_connect(ecu.id)
        result = mgr.xcp_master_clock(ecu.id)
        assert "clock_us" in result
        assert isinstance(result["clock_us"], int)
        assert result["clock_us"] >= 0
    finally:
        mgr.xcp_master_disconnect(ecu.id)
        mgr.stop_xcp(ecu.id)


def test_daq_samples_include_host_arrival_timestamp():
    """Each sample in xcp_daq_samples() has a 't' field (host monotonic arrival time)."""
    import time as _time
    mgr, ecu, _ = _make_manager_with_xcp()
    try:
        mgr.xcp_master_connect(ecu.id)
        mgr.xcp_daq_setup(ecu.id, ["tick_count"], event=0, prescaler=1)
        _time.sleep(0.1)
        result = mgr.xcp_daq_samples(ecu.id, 0)
        assert len(result["samples"]) > 0
        s = result["samples"][0]
        assert "t" in s
        assert isinstance(s["t"], float) and s["t"] > 0
    finally:
        mgr.xcp_master_disconnect(ecu.id)
        mgr.stop_xcp(ecu.id)


def test_xcp_daq_setup_with_timestamp_flag():
    """xcp_daq_setup(timestamp=True) includes timestamp=True in the result."""
    mgr, ecu, _ = _make_manager_with_xcp()
    try:
        mgr.xcp_master_connect(ecu.id)
        result = mgr.xcp_daq_setup(ecu.id, ["tick_count"], event=0, prescaler=1, timestamp=True)
        assert result["timestamp"] is True
        assert result["list_id"] == 0
        assert isinstance(result["pid"], int)
    finally:
        mgr.xcp_master_disconnect(ecu.id)
        mgr.stop_xcp(ecu.id)


def test_xcp_daq_samples_with_ecu_timestamp():
    """When timestamp=True the ECU appends a 4-byte µs clock to each DTO.
    xcp_daq_samples() strips it from the payload and returns it as ts_us."""
    import time as _time
    mgr, ecu, _ = _make_manager_with_xcp()
    try:
        mgr.xcp_master_connect(ecu.id)
        mgr.xcp_daq_setup(ecu.id, ["tick_count"], event=0, prescaler=1, timestamp=True)
        _time.sleep(0.1)
        result = mgr.xcp_daq_samples(ecu.id, 0)
        assert len(result["samples"]) > 0
        s = result["samples"][0]
        assert "ts_us" in s, "ECU-side timestamp must appear as ts_us"
        assert isinstance(s["ts_us"], int) and s["ts_us"] >= 0
        assert "tick_count" in s                 # variable payload still decoded correctly
        assert s["tick_count"] == 42
    finally:
        mgr.xcp_master_disconnect(ecu.id)
        mgr.stop_xcp(ecu.id)


def test_xcp_daq_samples_without_timestamp_has_no_ts_us():
    """When timestamp=False (default), samples must not contain ts_us."""
    import time as _time
    mgr, ecu, _ = _make_manager_with_xcp()
    try:
        mgr.xcp_master_connect(ecu.id)
        mgr.xcp_daq_setup(ecu.id, ["tick_count"], event=0, prescaler=1, timestamp=False)
        _time.sleep(0.1)
        result = mgr.xcp_daq_samples(ecu.id, 0)
        assert len(result["samples"]) > 0
        assert "ts_us" not in result["samples"][0]
    finally:
        mgr.xcp_master_disconnect(ecu.id)
        mgr.stop_xcp(ecu.id)


def test_xcp_stim_list_tracks_active_tasks():
    """xcp_stim_start() adds to xcp_stim_tasks; xcp_stim_stop() removes it."""
    mgr, ecu, _ = _make_manager_with_xcp()
    try:
        mgr.xcp_master_connect(ecu.id)
        assert ecu.xcp_stim_tasks == {}
        info = mgr.xcp_stim_start(ecu.id, 0, "01020304", period_ms=50)
        task_name = info["task"]
        assert task_name in ecu.xcp_stim_tasks
        assert ecu.xcp_stim_tasks[task_name] == 0  # PID
        mgr.xcp_stim_stop(ecu.id, task_name)
        assert ecu.xcp_stim_tasks == {}
    finally:
        mgr.xcp_master_disconnect(ecu.id)
        mgr.stop_xcp(ecu.id)


def test_xcp_stim_list_rest_endpoint_returns_tasks():
    """GET /vecu/<id>/xcp/master/stim returns task list via REST using the global manager."""
    from opensdv.web.app import create_app
    from opensdv.web.api_platform import manager as gm

    mem = bytearray(0x100)
    mem[0x0C:0x10] = _struct.pack("<I", 7)

    class _FakeTarget:
        kind = "QEMU"
        def running(self): return True
        def stop(self): pass
        def read_memory(self, addr, size): return bytes(mem[addr:addr + size])
        def write_memory(self, addr, data): mem[addr:addr + len(data)] = data

    binary = gm.store.add("stim_list_test.bin", bytes(64))
    ecu = gm.create("StimList_REST", "MPU", binary["id"])
    ecu.target = _FakeTarget()
    a2l = "/begin CHARACTERISTIC setpoint \"\" VALUE 0x0C 0 NO_COMPU_METHOD 0 0 DATATYPE ULONG /end CHARACTERISTIC\n"
    gm.load_a2l(ecu.id, a2l)
    client = create_app().test_client()
    try:
        gm.xcp_master_connect(ecu.id)
        r = client.get(f"/api/v1/vecu/{ecu.id}/xcp/master/stim")
        assert r.status_code == 200
        assert r.get_json()["tasks"] == []
        info = gm.xcp_stim_start(ecu.id, 0, "01020304", period_ms=50)
        task_name = info["task"]
        r2 = client.get(f"/api/v1/vecu/{ecu.id}/xcp/master/stim")
        tasks = r2.get_json()["tasks"]
        assert any(t["name"] == task_name for t in tasks)
        gm.xcp_stim_stop(ecu.id, task_name)
        r3 = client.get(f"/api/v1/vecu/{ecu.id}/xcp/master/stim")
        assert r3.get_json()["tasks"] == []
    finally:
        gm.xcp_master_disconnect(ecu.id)
        gm.stop_xcp(ecu.id)
        gm.delete(ecu.id)


def test_xcp_stim_setup_by_a2l_name_writes_characteristic():
    """xcp_stim_setup() allocates a STIM list for A2L names and starts periodic writes."""
    import time as _time
    mgr, ecu, mem = _make_manager_with_xcp()
    try:
        mgr.xcp_master_connect(ecu.id)
        info = mgr.xcp_stim_setup(ecu.id, ["setpoint"], values={"setpoint": 0x5A5A}, period_ms=20)
        assert "task" in info
        assert "pid" in info
        assert info["names"] == ["setpoint"]
        task_name = info["task"]
        _time.sleep(0.1)  # let at least a few STIM packets fire
        # The fake target's write_memory records writes; verify setpoint was updated
        written = _struct.unpack("<I", bytes(mem[0x0C:0x10]))[0]
        assert written == 0x5A5A
        mgr.xcp_stim_stop(ecu.id, task_name)
    finally:
        mgr.xcp_master_disconnect(ecu.id)
        mgr.stop_xcp(ecu.id)


# ===========================================================================
# XCP GET_ID — ECU identification string
# ===========================================================================

def test_get_id_returns_default_string():
    """GET_ID returns the server's id_string in the response payload."""
    server, master, _ = _make_xcp_pair()
    try:
        result = master.get_id()
        assert result == "openSDV"
    finally:
        master.close()
        server.stop()


def test_get_id_respects_custom_id_string():
    """XcpServer id_string parameter is returned by GET_ID."""
    mem = bytearray(64)
    server = XcpServer(lambda a, s: bytes(mem[a:a + s]),
                       lambda a, d: mem.__setitem__(slice(a, a + len(d)), d),
                       may_read=lambda a, s: True,
                       may_write=lambda a, s: True,
                       host="127.0.0.1", port=0,
                       id_string="ECU-TEST-NODE")
    server.start()
    master = XcpMaster("127.0.0.1", server.port)
    master.connect()
    try:
        result = master.get_id()
        assert result == "ECU-TEST-NODE"
    finally:
        master.close()
        server.stop()


def test_get_id_embedded_longer_than_cto():
    """GET_ID works for strings longer than MAX_CTO bytes (embedded in response)."""
    mem = bytearray(64)
    long_id = "OPENSDV-VERY-LONG-IDENTIFICATION-STRING-FOR-TESTING"
    server = XcpServer(lambda a, s: bytes(mem[a:a + s]),
                       lambda a, d: mem.__setitem__(slice(a, a + len(d)), d),
                       may_read=lambda a, s: True,
                       may_write=lambda a, s: True,
                       host="127.0.0.1", port=0,
                       id_string=long_id)
    server.start()
    master = XcpMaster("127.0.0.1", server.port)
    master.connect()
    try:
        result = master.get_id()
        assert result == long_id
    finally:
        master.close()
        server.stop()
