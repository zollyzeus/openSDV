"""Phase 9.8 and 10.1 acceptance: LIN slave answers a master header, the gateway forwards and remaps
IDs between two channels and refuses loops, network management reaches bus-sleep and wakes, and UDS
flashing (with session, security and sequence checks), DTC read and clear, and the S3 timer work."""
import os
import time

import pytest

from opensdv.core import can_io
from opensdv.core.gateway import Gateway, validate
from opensdv.protocols.nm import BUS_SLEEP, AWAKE, NETWORK_AWAKE, NetworkManagement
from opensdv.protocols.schedules import LIN_RESP_BASE, LinMaster, LinSlave, classify
from opensdv.protocols.uds import UdsClient, UdsServer

vcan0 = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")
vcan1 = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan1"), reason="vcan1 not present")


@vcan0
def test_lin_master_receives_slave_response_and_trace_labels_it():
    slave = LinSlave("vcan0", {"0x10": "A1B2"})
    master = LinMaster("vcan0", [{"frame_id": 0x10, "slot_ms": 20}])
    slave.start()
    master.start()
    try:
        time.sleep(0.6)
        assert master.responses.get(0x10) == bytes.fromhex("A1B2")
        assert slave.answered > 3
    finally:
        master.stop()
        slave.stop()
    assert classify(0x610) == "LIN" and classify(LIN_RESP_BASE + 0x10) == "LIN"


def test_gateway_refuses_loops_and_self_forwarding():
    with pytest.raises(ValueError):
        validate([{"src": "vcan0", "dst": "vcan0"}])
    with pytest.raises(ValueError):
        validate([{"src": "vcan0", "dst": "vcan1"}, {"src": "vcan1", "dst": "vcan0"}])


@vcan0
@vcan1
def test_gateway_forwards_and_remaps_between_channels():
    gw = Gateway([{"src": "vcan0", "dst": "vcan1", "ids": [0x7AB], "map": {0x7AB: 0x7AC}}])
    listener = can_io.open_socket("vcan1", recv_own=False, timeout=0.05)
    gw.start()
    try:
        sender = can_io.open_socket("vcan0", recv_own=False, timeout=0.5)
        time.sleep(0.1)
        sender.send(can_io.encode(0x7AB, bytes([0xDE, 0xAD])))
        sender.send(can_io.encode(0x7AD, bytes([0x00])))  # not in the ID list: must not be forwarded
        got = []
        end = time.time() + 2.0
        while time.time() < end:
            try:
                cid, data = can_io.decode(listener.recv(can_io.RECV_SIZE))
                if cid == 0x7AC:
                    got.append((cid, data))
                    break
            except TimeoutError:
                pass
        assert (0x7AC, bytes([0xDE, 0xAD])) in got
        sender.close()
    finally:
        gw.stop()
        listener.close()


@vcan0
def test_network_management_reaches_bus_sleep_and_wakes():
    nm = NetworkManagement("vcan0", {"Engine": 1, "Brake": 2}, cycle_ms=20,
                           repeat_message_time_ms=200, sleep_timeout_ms=200)
    nm.start()
    try:
        time.sleep(0.1)
        assert nm.state == NETWORK_AWAKE and nm.sent > 0
        nm.request_sleep("Engine")
        nm.request_sleep("Brake")
        time.sleep(0.6)
        assert nm.state == BUS_SLEEP
        frozen = nm.sent
        time.sleep(0.2)
        assert nm.sent - frozen <= 1          # no NM traffic while asleep
        nm.request_bus("Brake")
        time.sleep(0.1)
        assert nm.state == NETWORK_AWAKE
    finally:
        nm.stop()


@pytest.fixture
def uds_pair():
    server = UdsServer("vcan0", req_id=0x7E2, resp_id=0x7EA, flash_base=0x08000000, flash_size=4096,
                       s3_timeout=0.3)
    server.start()
    client = UdsClient("vcan0", req_id=0x7E2, resp_id=0x7EA, timeout=2.0)
    yield server, client
    client.close()
    server.stop()


def _ok(client, hex_req):
    resp = client.request(bytes.fromhex(hex_req))
    assert resp[0] != 0x7F, f"negative response {resp.hex()}"
    return resp


@vcan0
def test_flash_download_requires_programming_session_and_security(uds_pair):
    server, client = uds_pair
    resp = client.request(bytes.fromhex("340044" + "08000000" + "00000100"))
    assert resp == bytes([0x7F, 0x34, 0x7F])                 # not in programming session
    _ok(client, "1002")
    resp = client.request(bytes.fromhex("340044" + "08000000" + "00000100"))
    assert resp == bytes([0x7F, 0x34, 0x33])                 # security not unlocked


@vcan0
def test_flash_sequence_writes_image_and_verifies_it(uds_pair):
    server, client = uds_pair
    _ok(client, "1002")
    seed = _ok(client, "2701")[2:4]
    key = (int.from_bytes(seed, "big") ^ 0x5A3C).to_bytes(2, "big")
    _ok(client, "2702" + key.hex())
    image = bytes((i * 7) & 0xFF for i in range(256))
    _ok(client, "340044" + "08000000" + "00000100")       # RequestDownload: 0x08000000, 256 bytes
    seq = 1
    for off in range(0, len(image), 64):
        block = image[off:off + 64]
        resp = client.request(bytes([0x36, seq]) + block)
        assert resp == bytes([0x76, seq])
        seq = (seq % 0xFF) + 1
    assert client.request(bytes([0x37])) == bytes([0x77])
    assert server.flash_read(0x08000000, 256) == image


@vcan0
def test_flash_rejects_wrong_sequence_and_early_exit(uds_pair):
    server, client = uds_pair
    _ok(client, "1002")
    seed = _ok(client, "2701")[2:4]
    _ok(client, "2702" + (int.from_bytes(seed, "big") ^ 0x5A3C).to_bytes(2, "big").hex())
    _ok(client, "340044" + "08000000" + "00000040")
    assert client.request(bytes([0x37])) == bytes([0x7F, 0x37, 0x24])     # exit before complete
    assert client.request(bytes([0x36, 2, 1, 2])) == bytes([0x7F, 0x36, 0x73])   # wrong counter


@vcan0
def test_read_and_clear_dtcs(uds_pair):
    server, client = uds_pair
    server.set_dtc(0x012345, 0x09)
    server.set_dtc(0x0ABCDE, 0x01)
    resp = _ok(client, "190209")
    assert bytes.fromhex("012345") in resp and bytes.fromhex("0ABCDE") in resp
    _ok(client, "14FFFFFF")
    assert _ok(client, "190209") == bytes([0x59, 0x02, 0xFF])


@vcan0
def test_s3_timeout_returns_to_default_session(uds_pair):
    server, client = uds_pair
    _ok(client, "1003")
    assert server.session == 0x03
    time.sleep(0.6)
    assert server.session == 0x01
