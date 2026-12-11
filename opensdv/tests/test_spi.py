"""Phase 11.3 (SPI) on a Renode MCU vECU (RAMN board, SPI2 master).

The firmware (samples/stm32l552_spi) runs one 4-byte transaction on SPI2 per host request. The slave is
Renode's Mocks.DummySPISlave, attached to spi2 by the vECU config {"spi_slave": "spi2"}: the host queues the
bytes it answers with, and the firmware receives them back in spi_rx. Both directions are checked end to end."""
from pathlib import Path

import pytest

from opensdv.config import find_renode
from opensdv.web.api_platform import manager

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "stm32l552_spi" / "stm32l552_spi.elf"
requires_renode = pytest.mark.skipif(find_renode() is None, reason="Renode not installed")
CONFIG = {"board": "platforms/boards/ramn.repl", "spi_slave": "spi2"}
SPE = 1 << 6   # CR1: SPI enable
MSTR = 1 << 2  # CR1: master


@requires_renode
@pytest.mark.timeout(60)
def test_spi_transaction_round_trips_through_the_slave_and_the_firmware():
    import time
    from opensdv.web.app import create_app
    binary = manager.store.add("stm32l552_spi.elf", SAMPLE.read_bytes())
    ecu = manager.create("SPI_MCU", "MCU", binary["id"], CONFIG)
    manager.start(ecu.id)
    try:
        time.sleep(2)
        # Master side: the firmware clocked out 0xA0..0xA3 and received nothing yet (no round requested).
        idle = manager.spi_state(ecu.id, 2)
        assert idle["transaction"]["rounds"] == 0
        assert idle["registers"]["cr1"] & SPE and idle["registers"]["cr1"] & MSTR

        # Round 1: the slave answers 0x11 0x22 0x33 0x44.
        state = manager.spi_drive(ecu.id, 2, [0x11, 0x22, 0x33, 0x44])
        assert state["transaction"]["rounds"] == 1
        assert state["transaction"]["tx"] == [0xA0, 0xA1, 0xA2, 0xA3]
        assert state["transaction"]["rx"] == [0x11, 0x22, 0x33, 0x44]
        # TX is ready every byte. RX never is: Renode's STM32SPI model does not raise RXNE for this path, so the
        # firmware's bounded RXNE wait times out once per byte and reads DR anyway (the data above is correct).
        # If a later Renode raises RXNE, this drops to 0 and the assertion should be updated to match.
        assert state["transaction"]["tx_timeouts"] == 0
        assert state["transaction"]["rx_timeouts"] == 4

        # Round 2: a short answer is padded with zeros; the counter advances.
        state = manager.spi_drive(ecu.id, 2, [0x5A])
        assert state["transaction"]["rounds"] == 2
        assert state["transaction"]["rx"] == [0x5A, 0, 0, 0]

        # Input validation and refusals.
        with pytest.raises(ValueError):
            manager.spi_drive(ecu.id, 2, [0x100])
        with pytest.raises(ValueError):
            manager.spi_drive(ecu.id, 2, [1, 2, 3, 4, 5])
        with pytest.raises(ValueError):
            manager.spi_drive(ecu.id, 1, [0x01])   # spi1 has no slave and no transaction
        with pytest.raises(ValueError):
            manager.spi_state(ecu.id, 4)

        # spi1 and spi3 are reported at register level: the firmware never configured them.
        assert manager.spi_state(ecu.id, 1)["registers"]["cr1"] & SPE == 0

        client = create_app().test_client()
        resp = client.get(f"/api/v1/vecu/{ecu.id}/spi/2")
        assert resp.status_code == 200
        assert resp.get_json()["transaction"]["rounds"] == 2
        resp = client.put(f"/api/v1/vecu/{ecu.id}/spi/2", json={"response": [0x7E, 0x7F]})
        assert resp.status_code == 200
        assert resp.get_json()["transaction"]["rx"] == [0x7E, 0x7F, 0, 0]
        assert client.put(f"/api/v1/vecu/{ecu.id}/spi/2", json={}).status_code == 400
        assert client.put(f"/api/v1/vecu/{ecu.id}/spi/1", json={"response": [1]}).status_code == 409
        assert client.get("/api/v1/vecu/vecu_missing/spi/2").status_code == 404
    finally:
        manager.stop(ecu.id)


@requires_renode
def test_spi_drive_refuses_a_vecu_without_a_slave():
    import time
    binary = manager.store.add("stm32l552_spi.elf", SAMPLE.read_bytes())
    ecu = manager.create("SPI_NOSLAVE", "MCU", binary["id"], {"board": "platforms/boards/ramn.repl"})
    manager.start(ecu.id)
    try:
        time.sleep(2)
        with pytest.raises(ValueError, match="no slave attached"):
            manager.spi_drive(ecu.id, 2, [0x11])
        assert manager.spi_state(ecu.id, 2)["slave"] is None
    finally:
        manager.stop(ecu.id)
