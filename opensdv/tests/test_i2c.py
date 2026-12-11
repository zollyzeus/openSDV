"""Phase 11.3 (I2C) on a Renode MCU vECU (RAMN board, i2c1).

The firmware (samples/stm32l552_i2c) is the I2C master. The slave at 0x50 is a scripted Renode peripheral
(samples/stm32l552_i2c/i2c_slave.repl, Mocks.DummyI2CSlave), so the answers come from the platform, and the
master's outcome comes back from the firmware's ELF symbols. Only the slave at 0x50 exists: any other address
must NACK. The firmware uses the STM32F1-style register block that Renode models for i2c1 on the L552."""
from pathlib import Path

import pytest

from opensdv.config import find_renode
from opensdv.web.api_platform import manager

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "samples" / "stm32l552_i2c"
SAMPLE = SAMPLE_DIR / "stm32l552_i2c.elf"
requires_renode = pytest.mark.skipif(find_renode() is None, reason="Renode not installed")


@pytest.fixture
def i2c_ecu():
    import time
    binary = manager.store.add("stm32l552_i2c.elf", SAMPLE.read_bytes())
    ecu = manager.create("I2C_MCU", "MCU", binary["id"],
                         {"board": "platforms/boards/ramn.repl", "extra_platform": str(SAMPLE_DIR / "i2c_slave.repl")})
    manager.start(ecu.id)
    time.sleep(2)
    yield ecu
    manager.stop(ecu.id)


@requires_renode
def test_master_reads_the_slave_answer_and_writes_the_pattern(i2c_ecu):
    state = manager.i2c_drive(i2c_ecu.id, 0x50, [0x12, 0x34])
    assert state["last_error"] == "ok"
    assert state["address"] == "0x50"
    assert state["transmitted"] == [0x10, 0xA5, 0x5A]   # the firmware's fixed write pattern
    assert state["received"] == [0x12, 0x34]              # what the scripted slave answered
    assert state["pending"] is False
    before = state["transactions"]

    state = manager.i2c_drive(i2c_ecu.id, 0x50, [0xFF])   # short answer, padded with zero
    assert state["received"] == [0xFF, 0x00]
    assert state["transactions"] == before + 1


@requires_renode
def test_absent_address_nacks_and_the_bus_recovers(i2c_ecu):
    manager.i2c_drive(i2c_ecu.id, 0x50, [0x01, 0x02])
    nacked = manager.i2c_drive(i2c_ecu.id, 0x51, [])     # no device at 0x51
    assert nacked["last_error"] == "nack"
    assert nacked["errors"] == 1
    assert nacked["received"] == [0, 0]                   # no data after an error
    recovered = manager.i2c_drive(i2c_ecu.id, 0x50, [0xAB, 0xCD])
    assert recovered["last_error"] == "ok"
    assert recovered["received"] == [0xAB, 0xCD]


@requires_renode
def test_invalid_requests_are_rejected(i2c_ecu):
    with pytest.raises(ValueError):
        manager.i2c_drive(i2c_ecu.id, 0x80, [])          # not a 7-bit address
    with pytest.raises(ValueError):
        manager.i2c_drive(i2c_ecu.id, 0x50, [1, 2, 3])   # more than the 2 bytes the firmware reads
    with pytest.raises(ValueError):
        manager.i2c_drive(i2c_ecu.id, 0x50, [256])


@requires_renode
def test_i2c_is_reported_through_the_api(i2c_ecu):
    # The URL address is decimal: 80 = 0x50 (the slave), 81 = 0x51 (no device), 128 = 0x80 (not 7-bit).
    from opensdv.web.app import create_app
    client = create_app().test_client()
    base = f"/api/v1/vecu/{i2c_ecu.id}/i2c"
    assert client.put(f"{base}/128", json={"response": [1]}).status_code == 409
    assert client.put(f"{base}/80", json={"response": "x"}).status_code == 400
    assert client.put(f"{base}/80", json={"response": [1, 2, 3]}).status_code == 409
    assert client.put(f"{base}/80", json={"response": [256]}).status_code == 409
    nacked = client.put(f"{base}/81", json={"response": [1]})
    assert nacked.status_code == 200
    assert nacked.get_json()["last_error"] == "nack"
    ok = client.put(f"{base}/80", json={"response": [0x7E, 0x7F]})
    assert ok.status_code == 200
    body = ok.get_json()
    assert body["address"] == "0x50"
    assert body["received"] == [0x7E, 0x7F]
    assert body["transmitted"] == [0x10, 0xA5, 0x5A]
    got = client.get(base)
    assert got.status_code == 200
    assert got.get_json()["received"] == [0x7E, 0x7F]
    assert client.get("/api/v1/vecu/vecu_missing/i2c").status_code == 404
    assert client.put("/api/v1/vecu/vecu_missing/i2c/80", json={}).status_code == 404
