"""MVP exit test, step 2: a diagnostic flash runs from a test unit (UDS RequestDownload /
TransferData / RequestTransferExit over ISO-TP on vcan0), with session control and security unlock,
then verifies the written image by reading it back."""
from opensdv.testing.units import testcase
from opensdv.testkit import bus, expect

SERVER = {}


def _ok(hex_req):
    r = bus.uds(SERVER["id"], hex_req)
    expect(r["response"][:2] != "7f", f"negative response to {hex_req}: {r}")
    return r["response"]


@testcase("A UDS diagnostic server starts on the CAN bus", group="Diagnostics")
def start_server():
    r = bus._call("POST", "/api/v1/uds/servers", {"req_id": 0x7E0, "resp_id": 0x7E8})
    SERVER["id"] = r["id"]
    expect(r["session"] == "0x01", f"server did not start in the default session: {r}")


@testcase("RequestDownload is refused outside a programming session", group="Diagnostics")
def flash_requires_session():
    r = bus.uds(SERVER["id"], "340044" + "08000000" + "00000100")
    expect(r["response"] == "7f347f", f"expected 'not in programming session', got {r['response']}")


@testcase("Session control and security access unlock the ECU", group="Diagnostics")
def unlock_security():
    _ok("1002")                                        # programming session
    seed_resp = _ok("2701")
    seed = bytes.fromhex(seed_resp[4:8])
    key = (int.from_bytes(seed, "big") ^ 0x5A3C).to_bytes(2, "big")
    _ok("2702" + key.hex())


@testcase("A full flash sequence writes a 256-byte image and it reads back correctly", group="Diagnostics")
def flash_sequence():
    image = bytes((i * 7) & 0xFF for i in range(256))
    _ok("340044" + "08000000" + "00000100")            # RequestDownload: 0x08000000, 256 bytes
    seq = 1
    for off in range(0, len(image), 64):
        block = image[off:off + 64].hex()
        resp = _ok(f"36{seq:02x}{block}")
        expect(resp == f"76{seq:02x}", f"TransferData block {off} not acknowledged: {resp}")
        seq = (seq % 0xFF) + 1
    expect(_ok("37") == "77", "RequestTransferExit was not acknowledged")

    readback = bus._call("GET", f"/api/v1/uds/servers/{SERVER['id']}/flash?addr=0x08000000&size=256")
    expect(readback["data"] == image.hex(), "flash read-back does not match the image that was written")


@testcase("The UDS server is stopped", group="Diagnostics")
def stop_server():
    r = bus._call("DELETE", f"/api/v1/uds/servers/{SERVER['id']}")
    expect(r.get("deleted") == SERVER["id"], f"server was not reported as deleted: {r}")
