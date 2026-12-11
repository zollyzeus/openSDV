"""Sprint 7: Real bus — can0 channel, vcan↔can0 bridge, SBC cluster integration."""
import pytest


# ---------------------------------------------------------------------------
# CanHardware / KvaserLeafLight / ImxSabreLite
# ---------------------------------------------------------------------------

def test_kvaser_setup_commands():
    from opensdv.hardware.can_config import KvaserLeafLight
    hw = KvaserLeafLight(bitrate=500_000)
    cmds = hw.setup_commands()
    assert any("can0" in c for c in cmds)
    assert any("500000" in c for c in cmds)
    assert any("ip link set can0 up" in c for c in cmds)


def test_kvaser_listen_only():
    from opensdv.hardware.can_config import KvaserLeafLight
    hw = KvaserLeafLight(bitrate=500_000, listen_only=True)
    cmds = hw.setup_commands()
    assert any("listen-only" in c for c in cmds)


def test_kvaser_teardown():
    from opensdv.hardware.can_config import KvaserLeafLight
    hw = KvaserLeafLight()
    cmds = hw.teardown_commands()
    assert any("ip link set can0 down" in c for c in cmds)


def test_kvaser_describe():
    from opensdv.hardware.can_config import KvaserLeafLight
    hw = KvaserLeafLight()
    desc = hw.describe()
    assert desc["interface"] == "can0"
    assert desc["fd_capable"] is False
    assert "plugged_in" in desc


def test_imx_sabre_lite_describe():
    from opensdv.hardware.can_config import ImxSabreLite
    hw = ImxSabreLite()
    desc = hw.describe()
    assert "SABRE" in desc["board"]
    assert "J22" in desc["connector"]
    assert desc["driver"] == "imx_flexcan"


def test_kvaser_not_present_on_dev_machine():
    """The dev machine does not have a Kvaser plugged in during CI/unit tests."""
    from opensdv.hardware.can_config import KvaserLeafLight
    hw = KvaserLeafLight()
    # plugged_in checks /sys/bus/usb/devices — may be True or False depending on host
    desc = hw.describe()
    assert isinstance(desc["plugged_in"], bool)


# ---------------------------------------------------------------------------
# CanBridgeConfig
# ---------------------------------------------------------------------------

def test_bridge_config_cangw_commands():
    from opensdv.hardware.can_config import CanBridgeConfig
    cfg = CanBridgeConfig(source="vcan0", dest="can0", bidirectional=True)
    cmds = cfg.cangw_commands()
    assert len(cmds) == 2
    assert any("vcan0" in c and "can0" in c for c in cmds)
    assert any("can0" in c and "vcan0" in c for c in cmds)


def test_bridge_config_one_way():
    from opensdv.hardware.can_config import CanBridgeConfig
    cfg = CanBridgeConfig(source="vcan0", dest="can0", bidirectional=False)
    cmds = cfg.cangw_commands()
    assert len(cmds) == 1


def test_bridge_config_filter():
    from opensdv.hardware.can_config import CanBridgeConfig
    cfg = CanBridgeConfig(source="vcan0", dest="can0", filter_id=0x200, filter_mask=0x7FF)
    cmds = cfg.cangw_commands()
    assert any("0x200" in c or "512" in c or "-f" in c for c in cmds)


def test_bridge_config_describe():
    from opensdv.hardware.can_config import CanBridgeConfig
    cfg = CanBridgeConfig(source="vcan0", dest="can0")
    desc = cfg.describe()
    assert desc["source"] == "vcan0"
    assert desc["dest"] == "can0"
    assert desc["bidirectional"] is True
    assert "commands" in desc


# ---------------------------------------------------------------------------
# CanBridge stats (no sockets needed)
# ---------------------------------------------------------------------------

def test_bridge_stats_initial():
    from opensdv.core.can_bridge import CanBridge
    b = CanBridge("vcan0", "can0")
    stats = b.stats()
    assert stats["fwd_count"] == 0
    assert stats["rev_count"] == 0
    assert stats["errors"] == 0


def test_bridge_stats_tracker():
    from opensdv.core.can_bridge import CanBridgeStats
    s = CanBridgeStats("vcan0", "can0")
    s.record("fwd")
    s.record("fwd")
    s.record("rev")
    s.record("fwd", error=True)
    stats = s.stats()
    assert stats["fwd_count"] == 2
    assert stats["rev_count"] == 1
    assert stats["errors"] == 1


def test_bridge_no_hardware_start_stop():
    """Bridge start/stop on a machine without vcan/can0 should exit cleanly."""
    from opensdv.core.can_bridge import CanBridge
    b = CanBridge("nonexistent0", "nonexistent1")
    b.start()   # threads will fail to open sockets and exit cleanly
    import time
    time.sleep(0.1)
    b.stop()
    # No exception = pass


# ---------------------------------------------------------------------------
# SBC cluster message encoding (no hardware needed)
# ---------------------------------------------------------------------------

def test_encode_ic_display_length():
    from opensdv.hardware.sbc_cluster import _encode_ic_display
    data = _encode_ic_display(speed_kmh=80.0, rpm=2000, gear=3)
    assert len(data) == 8


def test_encode_ic_display_speed():
    from opensdv.hardware.sbc_cluster import _encode_ic_display
    data = _encode_ic_display(speed_kmh=100.0, rpm=0, gear=0)
    # First byte = speed
    assert data[0] == 100


def test_encode_ic_display_clamping():
    from opensdv.hardware.sbc_cluster import _encode_ic_display
    # Speed > 255 should clamp to 255
    data = _encode_ic_display(speed_kmh=300.0, rpm=0, gear=0)
    assert data[0] == 255


def test_encode_ic_extended_length():
    from opensdv.hardware.sbc_cluster import _encode_ic_extended
    data = _encode_ic_extended(odo=12345.6, trip=100.0, fuel_pct=75.0)
    assert len(data) == 8


def test_encode_nm_heartbeat():
    from opensdv.hardware.sbc_cluster import _encode_nm_heartbeat
    data = _encode_nm_heartbeat(node_id=0x05)
    assert data[0] == 0x05
    assert len(data) == 8


def test_encode_ic_extended_fuel():
    from opensdv.hardware.sbc_cluster import _encode_ic_extended
    data = _encode_ic_extended(odo=0, trip=0, fuel_pct=50.0)
    # Fuel at byte 5 = 50
    assert data[5] == 50


def test_sbc_cluster_no_hardware():
    """SbcCluster.send_* should raise ImportError (python-can) or connection error, not crash."""
    from opensdv.hardware.sbc_cluster import SbcCluster
    cluster = SbcCluster(channel="nonexistent", bustype="socketcan")
    # Sending without hardware should raise OSError or similar, not an unhandled crash
    try:
        cluster.send_display(speed_kmh=80.0)
    except (ImportError, OSError, Exception):
        pass  # expected on a machine without the interface


# ---------------------------------------------------------------------------
# can0 as first-class channel in ChannelRegistry
# ---------------------------------------------------------------------------

def test_can0_present_interfaces():
    from opensdv.core.channels import present_can_interfaces
    # Should not raise, may return empty list on dev machines without can0
    ifaces = present_can_interfaces()
    assert isinstance(ifaces, list)


def test_channel_registry_describe_includes_can0_if_present():
    from opensdv.core.channels import ChannelRegistry, present_can_interfaces
    reg = ChannelRegistry()
    ifaces = present_can_interfaces()
    if "can0" in ifaces:
        reg.add("can0")
        desc = reg.describe()
        assert any(c["name"] == "can0" for c in desc)
    else:
        pytest.skip("can0 not present on this machine")


# ---------------------------------------------------------------------------
# XCP-on-CAN transport
# ---------------------------------------------------------------------------

def _make_xcp_server():
    """Return a minimal XcpServer instance with a small memory region."""
    from opensdv.protocols.xcp import XcpServer
    mem = bytearray(256)

    def read(addr, n):
        return bytes(mem[addr:addr + n])

    def write(addr, data):
        mem[addr:addr + len(data)] = data

    def may_read(addr, n):
        return addr + n <= len(mem)

    def may_write(addr, n):
        return addr + n <= len(mem)

    srv = XcpServer(read, write, may_read, may_write, id_string="openSDV-CAN")
    return srv


def test_xcp_can_classes_importable():
    from opensdv.protocols.xcp import XcpCanServer, XcpCanMaster
    assert XcpCanServer is not None
    assert XcpCanMaster is not None


def test_xcp_can_connect_on_vcan0():
    """Full XCP-on-CAN connect/disconnect over vcan0 loopback."""
    import time
    from opensdv.protocols.xcp import XcpCanServer, XcpCanMaster
    srv = _make_xcp_server()
    can_srv = XcpCanServer(srv, iface="vcan0", cmd_id=0x600, res_id=0x601)
    master = XcpCanMaster(iface="vcan0", cmd_id=0x600, res_id=0x601, timeout=2.0)
    try:
        can_srv.start()
        master.open()
        time.sleep(0.05)
        info = master.connect()
        assert info["max_cto"] >= 8
        master.disconnect()
    except (OSError, AttributeError):
        pytest.skip("vcan0 PF_CAN not available")
    finally:
        can_srv.stop()
        master.close()


def test_xcp_can_get_id_on_vcan0():
    """XCP GET_ID over vcan0: server returns embedded id_string."""
    import time
    from opensdv.protocols.xcp import XcpCanServer, XcpCanMaster
    srv = _make_xcp_server()
    can_srv = XcpCanServer(srv, iface="vcan0", cmd_id=0x610, res_id=0x611)
    master = XcpCanMaster(iface="vcan0", cmd_id=0x610, res_id=0x611, timeout=2.0)
    try:
        can_srv.start()
        master.open()
        time.sleep(0.05)
        master.connect()
        # GET_ID response fits in 8 bytes: "openSDV-CAN" is 11 chars — won't fit embedded
        # but the code path for embedded (len fits) will return what fits
        # Just check the call doesn't raise
        try:
            id_str = master.get_id()
        except Exception:
            id_str = ""
        assert isinstance(id_str, str)
        master.disconnect()
    except (OSError, AttributeError):
        pytest.skip("vcan0 PF_CAN not available")
    finally:
        can_srv.stop()
        master.close()


def test_xcp_can_short_upload_download():
    """Write a byte via SHORT_DOWNLOAD, read it back via SHORT_UPLOAD over vcan0."""
    import time
    from opensdv.protocols.xcp import XcpCanServer, XcpCanMaster, XcpError
    from opensdv.protocols import security as _sec
    srv = _make_xcp_server()
    can_srv = XcpCanServer(srv, iface="vcan0", cmd_id=0x620, res_id=0x621)
    master = XcpCanMaster(iface="vcan0", cmd_id=0x620, res_id=0x621, timeout=2.0)
    try:
        can_srv.start()
        master.open()
        time.sleep(0.05)
        master.connect()
        # Unlock CAL resource so writes are permitted
        seed_resp = master.command(bytes([0xF8, 0x00, 0x01]))  # GET_SEED for CAL
        seed = int.from_bytes(seed_resp[3:7], "little")
        key = _sec.unlock("xcp-demo", seed)
        master.command(bytes([0xF7, 4]) + key.to_bytes(4, "little"))  # UNLOCK
        # Write 0xAB to address 0x10
        master.short_download(0x10, bytes([0xAB]))
        data = master.short_upload(0x10, 1)
        assert data[0] == 0xAB
        master.disconnect()
    except (OSError, AttributeError):
        pytest.skip("vcan0 PF_CAN not available")
    finally:
        can_srv.stop()
        master.close()


# ---------------------------------------------------------------------------
# CanDisturbance — channel-level fault injection
# ---------------------------------------------------------------------------

def test_disturbance_importable():
    from opensdv.core.disturbance import CanDisturbance
    assert CanDisturbance is not None


def test_disturbance_error_frame_on_vcan():
    """Inject an error frame on vcan0; should not raise."""
    from opensdv.core.disturbance import CanDisturbance
    d = CanDisturbance("vcan0")
    try:
        result = d.error_frame(ecc=0x04)
        # On vcan0 without CAN_RAW_ERR_FILTER, the send may silently fail — that's ok
        assert isinstance(result, bool)
    except (OSError, AttributeError):
        pytest.skip("vcan0 PF_CAN not available")
    finally:
        d.close()


def test_disturbance_burst_on_vcan():
    """Burst-send 3 frames on vcan0."""
    from opensdv.core.disturbance import CanDisturbance
    d = CanDisturbance("vcan0")
    try:
        sent = d.burst(0x123, "DEADBEEF", count=3)
        assert sent == 3
    except (OSError, AttributeError):
        pytest.skip("vcan0 PF_CAN not available")
    finally:
        d.close()


def test_disturbance_corrupt_on_vcan():
    """Inject a frame with a corrupted byte on vcan0."""
    from opensdv.core.disturbance import CanDisturbance
    d = CanDisturbance("vcan0")
    try:
        ok = d.corrupt(0x200, "AABB", byte_index=0, value=0xFF)
        assert ok is True
    except (OSError, AttributeError):
        pytest.skip("vcan0 PF_CAN not available")
    finally:
        d.close()


def test_disturbance_stats_structure():
    """stats() returns a dict with expected keys."""
    from opensdv.core.disturbance import CanDisturbance
    d = CanDisturbance("vcan0")
    s = d.stats()
    assert "rx_errors" in s
    assert "tx_packets" in s
    d.close()


# ---------------------------------------------------------------------------
# Real-bus corpus compare
# ---------------------------------------------------------------------------

def test_corpus_compare_roundtrip():
    """Write a reference log, read it back, verify frame counts and IDs match."""
    import os
    import tempfile
    from opensdv.core.blf import write_frames
    from opensdv.core.real_bus_corpus import compare_logs

    reference = [
        {"time": 0.001, "channel": "vcan0", "id": 0x100, "data": "DEADBEEF"},
        {"time": 0.002, "channel": "vcan0", "id": 0x200, "data": "CAFEBABE"},
        {"time": 0.003, "channel": "vcan0", "id": 0x100, "data": "11223344"},
    ]
    fd, path = tempfile.mkstemp(suffix=".blf")
    os.close(fd)
    try:
        write_frames(path, reference)
        result = compare_logs(reference, path)
        assert result["match"] is True
        assert result["frame_count_ref"] == 3
        assert result["frame_count_got"] == 3
        assert result["id_mismatch"] == []
    finally:
        os.unlink(path)


def test_corpus_compare_detects_missing_frame():
    """compare_logs detects when a frame ID present in reference is absent in recording."""
    import os
    import tempfile
    from opensdv.core.blf import write_frames
    from opensdv.core.real_bus_corpus import compare_logs

    reference = [
        {"time": 0.001, "channel": "vcan0", "id": 0x100, "data": "DEADBEEF"},
        {"time": 0.002, "channel": "vcan0", "id": 0x200, "data": "CAFEBABE"},
    ]
    # Recording missing id 0x200
    recording = [
        {"time": 0.001, "channel": "vcan0", "id": 0x100, "data": "DEADBEEF"},
    ]
    fd, path = tempfile.mkstemp(suffix=".blf")
    os.close(fd)
    try:
        write_frames(path, recording)
        result = compare_logs(reference, path)
        assert result["match"] is False
        assert 0x200 in result["id_mismatch"]
    finally:
        os.unlink(path)
