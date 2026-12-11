"""Diagnostic test library: basic UDS conformance for a simulated ECU.

Runs as a test unit. The UDS server is chosen with the UDS_SERVER_ID environment variable (set by the
platform when the library is started against a server). Security uses the seed-to-key algorithm named
by UDS_SECURITY (default xor-demo).
"""
import os

from opensdv.protocols import security
from opensdv.testing.units import setup, teardown, testcase
from opensdv.testkit import bus, expect

SERVER = os.environ.get("UDS_SERVER_ID", "")
KEY = security.get(os.environ.get("UDS_SECURITY", "xor-demo"))
FLASH_ADDR = 0x08000000
IMAGE = bytes((i * 11) & 0xFF for i in range(256))


def req(payload_hex):
    return bus.uds(SERVER, payload_hex)


def expect_positive(payload_hex):
    r = req(payload_hex)
    expect(r.get("positive"), f"{payload_hex}: negative response {r.get('nrc')} ({r.get('meaning', '')})")
    return bytes.fromhex(r["response"])


def expect_negative(payload_hex, nrc):
    r = req(payload_hex)
    expect(not r.get("positive") and r.get("nrc", "").lower() == nrc.lower(),
           f"{payload_hex}: expected NRC {nrc}, got {r.get('nrc') or 'positive'}")


def unlock():
    seed = expect_positive("2701")[2:4]
    key = KEY(int.from_bytes(seed, "big")).to_bytes(2, "big")
    expect_positive("2702" + key.hex())


@setup
def start_default_session():
    expect(SERVER, "UDS_SERVER_ID is not set")
    expect_positive("1001")


@testcase("default session accepted", group="Session")
def default_session():
    expect_positive("1001")


@testcase("programming session accepted", group="Session")
def programming_session():
    expect_positive("1002")
    expect_positive("1001")


@testcase("unknown session refused", group="Session")
def unknown_session():
    expect_negative("1005", "0x12")


@testcase("VIN readable (17 characters)", group="Identification")
def read_vin():
    data = expect_positive("22F190")
    expect(len(data) - 3 == 17, f"VIN length {len(data) - 3}")


@testcase("unknown identifier refused", group="Identification")
def unknown_did():
    expect_negative("22ABCD", "0x31")


@testcase("security: correct key unlocks", group="Security")
def unlock_ok():
    unlock()


@testcase("security: wrong key refused", group="Security")
def unlock_wrong():
    seed = expect_positive("2701")[2:4]
    wrong = (int.from_bytes(seed, "big") ^ 0x1111).to_bytes(2, "big")
    expect_negative("2702" + wrong.hex(), "0x35")


@testcase("write identifier after unlock, read back", group="Write and routines")
def write_then_read():
    unlock()
    expect_positive("2EF18C" + b"TST1".hex())
    data = expect_positive("22F18C")
    expect(data[3:] == b"TST1", f"read back {data[3:]!r}")


@testcase("routine control returns a result", group="Write and routines")
def routine():
    data = expect_positive("310102" + "03")
    expect(data[0] == 0x71, "routine did not answer")


@testcase("flash: download, transfer and exit verified", group="Flashing")
def flash_sequence():
    expect_positive("1002")
    unlock()
    expect_positive("340044" + f"{FLASH_ADDR:08X}" + f"{len(IMAGE):08X}")
    seq = 1
    for off in range(0, len(IMAGE), 64):
        expect_positive(f"36{seq:02X}" + IMAGE[off:off + 64].hex())
        seq = (seq % 0xFF) + 1
    expect_positive("37")
    expect_positive("1001")


@testcase("DTC read returns the status list", group="Diagnostics")
def read_dtc():
    expect_positive("190209")


@testcase("DTC clear all", group="Diagnostics")
def clear_dtc():
    expect_positive("14FFFFFF")


@teardown
def back_to_default():
    try:
        req("1001")
    except Exception:
        pass
