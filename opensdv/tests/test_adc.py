"""Phase 11.3 acceptance (analog input) on a Renode MCU vECU (RAMN board, STM32L552 ADC1).

The platform stimulates an ADC channel through Renode's `sysbus.adc1 SetVoltage <uV> <channel>`; the
firmware converts every channel and stores the 12-bit result in `adc_raw`, which the platform reads back.
Expected counts follow the model's transfer function: count = mV * 4095 / 3300."""
from pathlib import Path

import pytest

from opensdv.config import find_renode
from opensdv.web.api_platform import manager

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "stm32l552_adc" / "stm32l552_adc.elf"
requires_renode = pytest.mark.skipif(find_renode() is None, reason="Renode not installed")


def expected_counts(millivolts):
    return round(millivolts * 4095 / 3300)


@requires_renode
@pytest.mark.timeout(30)
def test_adc_stimulus_is_converted_by_firmware():
    import time
    binary = manager.store.add("stm32l552_adc.elf", SAMPLE.read_bytes())
    ecu = manager.create("ADC_MCU", "MCU", binary["id"], {"board": "platforms/boards/ramn.repl"})
    manager.start(ecu.id)
    try:
        time.sleep(2)
        with pytest.raises(ValueError):
            manager.adc_drive(ecu.id, 5, 3301)     # above the 3.3 V reference
        with pytest.raises(ValueError):
            manager.adc_drive(ecu.id, 19, 100)     # no such channel

        def raw(state, channel):
            return state["channels"][channel]["raw"]

        for mv in (0, 1650, 3000):
            state = manager.adc_drive(ecu.id, 5, mv)
            assert abs(raw(state, 5) - expected_counts(mv)) <= 2, (mv, raw(state, 5))
        # Only the driven channel moves; an undriven channel stays at zero.
        assert raw(state, 6) == 0
    finally:
        manager.stop(ecu.id)


@requires_renode
@pytest.mark.timeout(30)
def test_adc_rest_endpoints():
    import time
    from opensdv.web.app import create_app
    client = create_app().test_client()
    binary = manager.store.add("stm32l552_adc.elf", SAMPLE.read_bytes())
    ecu = manager.create("ADC_REST", "MCU", binary["id"], {"board": "platforms/boards/ramn.repl"})
    manager.start(ecu.id)
    try:
        time.sleep(2)
        resp = client.put(f"/api/v1/vecu/{ecu.id}/adc/5", json={"millivolts": 1650})
        assert resp.status_code == 200, resp.get_json()
        assert abs(resp.get_json()["raw"] - expected_counts(1650)) <= 2
        resp = client.get(f"/api/v1/vecu/{ecu.id}/adc")
        assert resp.status_code == 200
        assert abs(resp.get_json()["channels"][5]["raw"] - expected_counts(1650)) <= 2
        assert client.put(f"/api/v1/vecu/{ecu.id}/adc/5", json={}).status_code == 400
        assert client.put(f"/api/v1/vecu/{ecu.id}/adc/5", json={"millivolts": 9000}).status_code == 409
        assert client.get("/api/v1/vecu/vecu_missing/adc").status_code == 404
    finally:
        manager.stop(ecu.id)
