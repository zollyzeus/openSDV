"""Sprint 3: Simulation model — Interaction Layer, panel widgets, IL project config."""
import time
import pytest

from opensdv.protocols.il import (
    CYCLIC, ON_WRITE, ON_CHANGE, MIXED,
    ILSignal, ILMessage, ILNode,
)
from opensdv.panels.widgets import (
    Binding, Panel, LED, LCD, Bar, Graph, Button, TrackBar,
)
from opensdv.protocols.il_project import ILChannelConfig, ILProjectConfig


# ---------------------------------------------------------------------------
# ILSignal
# ---------------------------------------------------------------------------

def test_il_signal_init_value():
    s = ILSignal("RPM", init_value=1000.0)
    assert s.get() == 1000.0


def test_il_signal_set():
    s = ILSignal("Speed", init_value=0.0)
    s.set(60.0)
    assert s.get() == 60.0


def test_il_signal_sna():
    s = ILSignal("Temp", sna_value=0x7F)
    s.set_sna()
    assert s.get() == 0x7F


def test_il_signal_sna_clears_on_set():
    s = ILSignal("Temp", sna_value=0x7F)
    s.set_sna()
    s.set(25.0)
    assert s.get() == 25.0


# ---------------------------------------------------------------------------
# ILMessage
# ---------------------------------------------------------------------------

def test_il_message_cyclic_changed():
    sig = ILSignal("Speed", init_value=0.0)
    msg = ILMessage("VehicleData", 0x200, 8, period_ms=100.0, mode=CYCLIC,
                    signals={"Speed": sig})
    assert not msg._changed()
    sig.set(100.0)
    assert msg._changed()


def test_il_message_commit_clears_changed():
    sig = ILSignal("Speed", init_value=0.0)
    msg = ILMessage("VehicleData", 0x200, 8, signals={"Speed": sig})
    sig.set(50.0)
    assert msg._changed()
    msg._commit()
    assert not msg._changed()


# ---------------------------------------------------------------------------
# ILNode: cyclic mode
# ---------------------------------------------------------------------------

def test_il_node_cyclic_calls_send():
    transmitted = []

    def send(can_id, data):
        transmitted.append((can_id, data))

    sig = ILSignal("RPM", init_value=3000.0)
    msg = ILMessage("Engine", 0x100, 8, period_ms=10.0, mode=CYCLIC, signals={"RPM": sig})
    node = ILNode("vcan0", {"Engine": msg}, send_fn=send, tick_ms=1.0)
    node.start()
    time.sleep(0.05)
    node.stop()
    assert len(transmitted) >= 3


def test_il_node_set_signal():
    received = []

    def send(can_id, data):
        received.append((can_id, data))

    sig = ILSignal("Speed")
    msg = ILMessage("Vehicle", 0x200, 8, period_ms=10.0, mode=CYCLIC, signals={"Speed": sig})
    node = ILNode("vcan0", {"Vehicle": msg}, send_fn=received.append)
    node.set_signal("Vehicle", "Speed", 80.0)
    assert node.get_signal("Vehicle", "Speed") == 80.0


def test_il_node_get_signal_unknown():
    node = ILNode("vcan0", {})
    assert node.get_signal("NoSuchMessage", "Speed") is None


# ---------------------------------------------------------------------------
# ILNode: on_write mode
# ---------------------------------------------------------------------------

def test_il_node_on_write_pending():
    transmitted = []

    def send(can_id, data):
        transmitted.append(can_id)

    sig = ILSignal("Value")
    msg = ILMessage("Control", 0x300, 4, period_ms=100.0, mode=ON_WRITE, signals={"Value": sig})
    node = ILNode("vcan0", {"Control": msg}, send_fn=send, tick_ms=1.0)
    node.start()
    time.sleep(0.02)
    before = len(transmitted)
    node.set_signal("Control", "Value", 42.0)
    time.sleep(0.02)
    node.stop()
    after = len(transmitted)
    assert after > before


# ---------------------------------------------------------------------------
# ILNode: on_change mode
# ---------------------------------------------------------------------------

def test_il_node_on_change_no_tx_without_change():
    transmitted = []

    def send(can_id, data):
        transmitted.append(can_id)

    sig = ILSignal("Flag", init_value=0.0)
    msg = ILMessage("Status", 0x400, 1, period_ms=10.0, mode=ON_CHANGE, signals={"Flag": sig})
    node = ILNode("vcan0", {"Status": msg}, send_fn=send, tick_ms=1.0)
    node.start()
    time.sleep(0.03)
    node.stop()
    assert len(transmitted) == 0  # no change, nothing sent


# ---------------------------------------------------------------------------
# ILNode: timeout supervision
# ---------------------------------------------------------------------------

def test_il_node_rx_timeout_flag():
    sig = ILSignal("Speed")
    msg = ILMessage("Vehicle", 0x200, 8, period_ms=100.0, mode=CYCLIC,
                    rx_timeout_ms=20.0, signals={"Speed": sig})
    node = ILNode("vcan0", {"Vehicle": msg}, tick_ms=1.0)
    node.start()
    time.sleep(0.05)
    node.stop()
    flags = node.rx_timeout_flags()
    assert flags.get("Vehicle") is True


def test_il_node_rx_timeout_clears_on_rx():
    sig = ILSignal("Speed")
    msg = ILMessage("Vehicle", 0x200, 8, period_ms=100.0, mode=CYCLIC,
                    rx_timeout_ms=20.0, signals={"Speed": sig})
    node = ILNode("vcan0", {"Vehicle": msg}, tick_ms=1.0)
    node.start()
    time.sleep(0.05)
    node.notify_rx(0x200, b"\x00" * 8)
    flags = node.rx_timeout_flags()
    assert flags.get("Vehicle") is False
    node.stop()


# ---------------------------------------------------------------------------
# Panel widgets
# ---------------------------------------------------------------------------

def test_led_on_off():
    led = LED("power")
    led.set_value(True)
    assert led.is_on()
    led.set_value(False)
    assert not led.is_on()


def test_lcd_display_text():
    lcd = LCD("rpm", format_str="{:.0f}", unit="rpm")
    lcd.set_value(3000.0)
    assert lcd.display_text() == "3000 rpm"


def test_bar_fraction():
    bar = Bar("speed", min_val=0.0, max_val=200.0)
    bar.set_value(100.0)
    assert bar.fraction() == pytest.approx(0.5)


def test_bar_fraction_clamp():
    bar = Bar("speed", min_val=0.0, max_val=100.0)
    bar.set_value(150.0)
    assert bar.fraction() == 1.0


def test_graph_push_samples():
    graph = Graph("temp", max_samples=10)
    for i in range(5):
        graph.push(float(i))
    assert len(graph.samples()) == 5
    assert graph.get_value() == 4.0


def test_button_press_release():
    button = Button("brake", press_value=1.0, release_value=0.0)
    button.press()
    assert button.is_pressed()
    assert button.get_value() == 1.0
    button.release()
    assert not button.is_pressed()
    assert button.get_value() == 0.0


def test_trackbar_set_position():
    tb = TrackBar("throttle", min_val=0.0, max_val=100.0)
    tb.set_position(60.0)
    assert tb.get_value() == 60.0
    assert tb.fraction() == pytest.approx(0.6)


def test_trackbar_clamps():
    tb = TrackBar("throttle", min_val=0.0, max_val=100.0)
    tb.set_position(-10.0)
    assert tb.get_value() == 0.0
    tb.set_position(200.0)
    assert tb.get_value() == 100.0


def test_widget_on_change_listener():
    values_seen = []
    led = LED("status")
    led.on_change(lambda v: values_seen.append(v))
    led.set_value(True)
    led.set_value(False)
    assert values_seen == [True, False]


# ---------------------------------------------------------------------------
# Widget serialization
# ---------------------------------------------------------------------------

def test_led_roundtrip():
    led = LED("power", label="Power", color_on="#ff0000", threshold=0.5,
               binding=Binding(kind="sysvar", target="Engine::Running"))
    d = led.to_dict()
    assert d["kind"] == "led"
    led2 = LED.from_dict(d)
    assert led2.name == "power"
    assert led2.color_on == "#ff0000"
    assert led2.binding.target == "Engine::Running"


def test_lcd_roundtrip():
    lcd = LCD("speed_lcd", format_str="{:.1f}", unit="km/h",
               binding=Binding(kind="signal", target="VehicleData.Speed"))
    d = lcd.to_dict()
    lcd2 = LCD.from_dict(d)
    assert lcd2.unit == "km/h"
    assert lcd2.binding.kind == "signal"


def test_panel_roundtrip():
    panel = Panel("Main")
    panel.add(LED("power_led"))
    panel.add(LCD("rpm_lcd", format_str="{:.0f}", unit="rpm"))
    panel.add(Button("reset_btn"))
    d = panel.to_dict()
    panel2 = Panel.from_dict(d)
    assert len(panel2.widgets()) == 3
    assert panel2.get("power_led") is not None


# ---------------------------------------------------------------------------
# Panel sysvar binding
# ---------------------------------------------------------------------------

def test_panel_connect_sysvars_read():
    store = {"Engine::Running": 1.0, "Engine::RPM": 3000.0}
    panel = Panel("test")
    panel.add(LED("running", binding=Binding(kind="sysvar", target="Engine::Running",
                                              read_only=True)))
    panel.add(LCD("rpm", binding=Binding(kind="sysvar", target="Engine::RPM", read_only=True)))
    panel.connect_sysvars(lambda k, d=None: store.get(k, d), lambda k, v: store.update({k: v}))
    panel.update_from_sysvars()
    assert panel.get("running").get_value() == 1.0
    assert panel.get("rpm").get_value() == 3000.0


def test_panel_connect_sysvars_write():
    store = {"Throttle": 0.0}
    panel = Panel("control")
    panel.add(TrackBar("thr", min_val=0.0, max_val=100.0,
                       binding=Binding(kind="sysvar", target="Throttle")))
    panel.connect_sysvars(lambda k, d=None: store.get(k, d), lambda k, v: store.update({k: v}))
    panel.get("thr").set_value(75.0)
    assert store["Throttle"] == pytest.approx(75.0)


# ---------------------------------------------------------------------------
# IL project config
# ---------------------------------------------------------------------------

def test_il_project_config_roundtrip():
    cfg = ILProjectConfig(
        name="cruise_control",
        channels=[
            ILChannelConfig(
                channel="vcan0",
                tick_ms=1.0,
                tx_messages={
                    "EngineStatus": {"mode": CYCLIC, "period_ms": 20.0, "dlc": 8, "can_id": 0x100},
                    "VehicleData": {"mode": MIXED, "period_ms": 100.0, "fast_period_ms": 10.0,
                                    "fast_cycles": 5, "dlc": 8, "can_id": 0x200},
                },
            )
        ],
        panels=[Panel("Main").to_dict()],
    )
    d = cfg.to_dict()
    cfg2 = ILProjectConfig.from_dict(d)
    assert cfg2.name == "cruise_control"
    assert len(cfg2.channels) == 1
    assert "EngineStatus" in cfg2.channels[0].tx_messages


def test_il_project_build_il_node():
    cfg = ILProjectConfig(
        name="test",
        channels=[
            ILChannelConfig(
                channel="vcan0",
                tx_messages={
                    "Engine": {"mode": CYCLIC, "period_ms": 50.0, "dlc": 8, "can_id": 0x100},
                },
            )
        ],
    )
    node = cfg.build_il_node("vcan0")
    assert node is not None
    assert "Engine" in node.messages
    assert node.messages["Engine"].mode == CYCLIC


def test_il_project_build_panel():
    panel = Panel("Dashboard")
    panel.add(LED("power"))
    cfg = ILProjectConfig(name="test", panels=[panel.to_dict()])
    p2 = cfg.build_panel("Dashboard")
    assert p2 is not None
    assert p2.get("power") is not None


def test_il_project_save_load(tmp_path):
    cfg = ILProjectConfig(
        name="saved_project",
        channels=[ILChannelConfig(channel="vcan0", tx_messages={
            "Msg": {"mode": ON_WRITE, "period_ms": 100.0, "can_id": 0x1, "dlc": 4},
        })],
    )
    path = tmp_path / "project.json"
    cfg.save(path)
    cfg2 = ILProjectConfig.load(path)
    assert cfg2.name == "saved_project"
    assert cfg2.channels[0].tx_messages["Msg"]["mode"] == ON_WRITE
