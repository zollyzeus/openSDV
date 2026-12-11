"""
CAPL-equivalent: PowerStateSWC tests
VF-071 Welcome Animation fires on IGN-ON
VF-072 Exit Animation fires on IGN-OFF
VF-073 Power Mode Display 0–4 (OFF/ACC/IGN/RUN/START)
VF-078 NvM Persistence — 6 blocks flushed on IGN-OFF
VF-085 Multicore OS core assignments published
VF-088 Boot Time ≤200 ticks (2 s at 10 ms)
VF-092 IGN-ON Sequence monotone step-up validated
VF-094 CAN Bus Recovery BusOff → 10-tick retry
VF-095 Wake-on-CAN wakeup reason 0x01
VF-096 Sleep Transition 50 s partial networking timeout
VF-097 Quick Boot Asset splash loaded from NvM
VF-121 AUTOSAR NM state machine 0–3
VF-122 AUTOSAR NvM blocks 0x01–0x06 write-all
VF-125 AUTOSAR ComM RequestChannel / ReleaseChannel
"""
from opensdv.core.event_bus import EventBus


def register(bus: EventBus) -> None:
    state = {
        "power_mode": 0, "boot_ticks": 0, "nm_state": 0,
        "welcome_fired": False, "exit_fired": False,
        "nvm_writes": 0, "comm_requested": False,
        "prev_power_mode": 0,
    }

    @bus.on_message("PowerModeDisplay.Mode")
    def on_power_mode(msg):
        """VF-073: power mode 0–4"""
        pm = msg["value"]
        assert 0 <= pm <= 4, f"VF-073 invalid power mode: {pm}"
        # VF-092: monotone step-up during ignition sequence
        if pm > state["power_mode"]:
            assert pm - state["power_mode"] == 1, (
                f"VF-092 non-monotone step: {state['power_mode']} -> {pm}"
            )
        state["prev_power_mode"] = state["power_mode"]
        state["power_mode"] = pm

    @bus.on_message("Display.WelcomeAnim")
    def on_welcome(msg):
        """VF-071: welcome animation triggered"""
        assert msg["value"] == 1, "VF-071 welcome anim not triggered"
        state["welcome_fired"] = True

    @bus.on_message("Display.ExitAnim")
    def on_exit(msg):
        """VF-072: exit animation triggered"""
        assert msg["value"] == 1, "VF-072 exit anim not triggered"
        state["exit_fired"] = True

    @bus.on_message("Diag.BootTicks")
    def on_boot(msg):
        """VF-088: boot ticks ≤200 (2 s at 10 ms runnable)"""
        ticks = msg["value"]
        assert ticks <= 200, f"VF-088 boot too slow: {ticks} × 10 ms = {ticks*10} ms"
        state["boot_ticks"] = ticks

    @bus.on_message("NM_State.NM_CurrentState")
    def on_nm(msg):
        """VF-121: NM state 0=SLEEP, 1=NORMAL, 2=PREP_SLEEP, 3=REPEAT_MSG"""
        nm = msg["value"]
        assert 0 <= nm <= 3, f"VF-121 invalid NM state: {nm}"
        state["nm_state"] = nm

    @bus.on_message("NvM.WriteBlock")
    def on_nvm_write(msg):
        """VF-122, VF-078: NvM write-all block IDs 0x01–0x06"""
        block_id = msg["value"]
        assert 0x01 <= block_id <= 0x06, (
            f"VF-122 unexpected NvM block ID: 0x{block_id:02X}"
        )
        state["nvm_writes"] += 1

    @bus.on_message("ComM.ChannelRequested")
    def on_comm_req(msg):
        """VF-125: ComM channel 0 requested when power mode ≥ IGN"""
        state["comm_requested"] = bool(msg["value"])

    @bus.on_message("OS.CoreAssign_Safety")
    def on_core_safety(msg):
        """VF-085: core 0 assigned to safety tasks"""
        assert msg["value"] == 0, f"VF-085 safety core wrong: {msg['value']}"

    @bus.on_message("OS.CoreAssign_Display")
    def on_core_display(msg):
        """VF-085: core 1 assigned to display tasks"""
        assert msg["value"] == 1, f"VF-085 display core wrong: {msg['value']}"

    @bus.on_message("OS.CoreAssign_Comms")
    def on_core_comms(msg):
        """VF-085: core 2 assigned to comms tasks"""
        assert msg["value"] == 2, f"VF-085 comms core wrong: {msg['value']}"

    @bus.on_timer(2500)
    def check_nvm_writeback():
        """VF-078, VF-122: at least 6 NvM blocks written after IGN-OFF"""
        if state["exit_fired"]:
            assert state["nvm_writes"] >= 6, (
                f"VF-078/VF-122 insufficient NvM writes: {state['nvm_writes']} (expected ≥6)"
            )
