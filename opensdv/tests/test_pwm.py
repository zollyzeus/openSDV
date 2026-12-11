"""Phase 11.3 (PWM) on a Renode MCU vECU (RAMN board, TIM2 CH1 on PA0).

Renode's STM32 timer has no output pin, so the waveform is not sampled. The platform reads back the
registers the firmware programmed (PSC, ARR, CCR1, CCMR1, CCER, CR1) and derives period and duty from them.
The firmware programs 1 kHz and 25 % duty, which is what the API must report."""
from pathlib import Path

import pytest

from opensdv.config import find_renode
from opensdv.web.api_platform import manager

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "stm32l552_pwm" / "stm32l552_pwm.elf"
requires_renode = pytest.mark.skipif(find_renode() is None, reason="Renode not installed")


@requires_renode
def test_programmed_pwm_is_reported_through_the_api():
    import time
    from opensdv.web.app import create_app
    binary = manager.store.add("stm32l552_pwm.elf", SAMPLE.read_bytes())
    ecu = manager.create("PWM_MCU", "MCU", binary["id"], {"board": "platforms/boards/ramn.repl"})
    manager.start(ecu.id)
    try:
        time.sleep(2)
        state = manager.pwm_state(ecu.id, 1)
        assert state["enabled"] is True
        assert state["mode"] == 6                      # PWM mode 1
        assert state["registers"] == {"psc": 79, "arr": 999, "ccr": 250}
        assert state["period_us"] == pytest.approx(1000.0)
        assert state["frequency_hz"] == pytest.approx(1000.0)
        assert state["duty_percent"] == pytest.approx(25.0)
        # An unprogrammed channel is reported as disabled, not as an error.
        assert manager.pwm_state(ecu.id, 2)["enabled"] is False
        with pytest.raises(ValueError):
            manager.pwm_state(ecu.id, 5)

        client = create_app().test_client()
        resp = client.get(f"/api/v1/vecu/{ecu.id}/pwm/1")
        assert resp.status_code == 200
        assert resp.get_json()["duty_percent"] == pytest.approx(25.0)
        assert client.get(f"/api/v1/vecu/{ecu.id}/pwm/9").status_code == 409
        assert client.get("/api/v1/vecu/vecu_missing/pwm/1").status_code == 404
    finally:
        manager.stop(ecu.id)
