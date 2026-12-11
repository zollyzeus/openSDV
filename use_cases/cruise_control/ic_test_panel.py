#!/usr/bin/env python3
"""
ic_test_panel.py — openSDV IC ECU test panel.

Mirrors the structure of PyQtClusterDemo's test_runner3_1.py:
  Tab 1  Cruise Control   — speed, RPM, CC state, set-speed, brake
  Tab 2  Vehicle Signals  — gear, door, fuel, turns, high beam
  Tab 3  Deck Activations — nav arrow, music, ECO, weather (all 18 decks)
  Tab 4  Telltale Activations (Zone → TT) — all 11 HMI_CLUSTER_TELLTALES

Sends IC signals as CAN frames on vcan0 (Phase A architecture).
The bridge (run_multi_node_e2e.py) translates CAN → IC UART → IC vECU.

CAN messages used:
  ID 200 VehicleSpeed, ID 201 ActualSpeed, ID 300 BrakePedal,
  ID 100 CC_Command, ID 500 CC_HMI,
  ID 560 IC_HMI_Status (D/F/L/R/X/M/E/Z),
  ID 561 IC_Extended  (N/G/K)

Usage:
  python3 ic_test_panel.py [--channel vcan0]
"""
import sys
import os
import json
import socket
import argparse
from pathlib import Path

_HERE = Path(__file__).parent.resolve()
_PROJ = (_HERE / "../..").resolve()

try:
    from PyQt5.QtWidgets import (
        QApplication, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
        QSlider, QLineEdit, QScrollArea, QTabWidget, QGroupBox, QMessageBox,
        QCheckBox, QComboBox, QSpinBox,
    )
    from PyQt5.QtCore import Qt, QTimer
except ImportError:
    print("PyQt5 required: pip install PyQt5")
    sys.exit(1)

# ── Telltale table (matches HMI_CLUSTER_TELLTALES in pyqt_cluster_layout.c) ──
# (index, name, zone, blinking, chime, chime_type, duration_s)
TELLTALES = [
    (0,  "TT001 Low Oil Level",   2, False, "engine_check",        "twice",      0),
    (1,  "TT003 Airbag Enabled",  1, False, None,                  "once",       0),
    (2,  "TT005 Battery Low",     2, True,  "engine_check",        "once",       0),
    (3,  "TT007 Hazard",          4, False, "blinker",             "continuous", -1),
    (4,  "TT008 Seatbelt",        1, False, "jeep_seatbelt_alert", "continuous", 90),
    (5,  "TT010 Low Fuel",        2, False, "low_fuel",            "once",       0),
    (6,  "TT013 Low Beam",        7, False, None,                  "once",       0),
    (7,  "TT014 High Beam",       6, False, None,                  "once",       0),
    (8,  "TT016 Left Turn",       3, True,  "blinker",             "continuous", -1),
    (9,  "TT017 Right Turn",      5, True,  "blinker",             "continuous", -1),
    (10, "TT018 Engine Temp Low", 2, True,  None,                  "once",       0),
]

# Signal-wired TTs (also driven by vehicle signals, not just the test panel bitmask)
TT_SIGNAL_NOTE = {
    3: "Also active when L+R turn both on",
    4: "Also active when door_open=1",
    5: "Also active when fuel_low=1",
    7: "Also active when high_beam=1",
    8: "Also active when left_turn=1",
    9: "Also active when right_turn=1",
}

ZONE_COORDS = {1: (400,40), 2: (550,40), 3: (700,40), 4: (850,40),
               5: (1000,40), 6: (1150,40), 7: (1300,40),
               8: (400,90), 9: (550,90), 10: (700,90), 11: (850,90),
               12: (1000,90), 13: (1150,90)}

# ── Expanded tell-tale pack (TelltaleMask2, CAN 0x232) — VF-016/017/024/026/041/042 ──
TELLTALES2 = [
    (0, "VF-016 ABS Telltale",        11),
    (1, "VF-017 ESC Telltale",        12),
    (2, "VF-024 TPMS System Fault",   13),
    (3, "VF-026 Hill Start Assist",   14),
    (4, "VF-041 Rear Fog Lamp",       15),
    (5, "VF-042 Front Fog Lamp",      16),
]

# ── Nav maneuvers (NavExtended, CAN 0x23A) — VF-064 upgrade ──
NAV_MODES = [
    (0, "Straight"), (1, "Left"), (2, "Right"),
    (3, "Roundabout"), (4, "U-Turn"), (5, "Merge"),
]


_HMI_TO_NUM = {"IDLE": 0, "NOP": 0, "SET": 1, "RESUME": 2, "CANCEL": 3, "ACCEL": 4, "DECEL": 5}
_DBC_PATH = _HERE / "02_network_db" / "cruise_control.dbc"
_DBC_CACHE = None
_OVERRIDE_SOCK = "/tmp/cc_signal_override.sock"
_BUS_CFG_PATH = _HERE / ".sdv_bus_config.json"


def _get_override_sock() -> str:
    """Read override socket path from shared bus config, fall back to default."""
    try:
        cfg = json.loads(_BUS_CFG_PATH.read_text())
        return cfg.get("override_sock", _OVERRIDE_SOCK)
    except Exception:
        return _OVERRIDE_SOCK


def _get_dbc():
    global _DBC_CACHE
    if _DBC_CACHE is None:
        try:
            sys.path.insert(0, str(_PROJ))
            from opensdv.core.dbc import parse as dbc_parse
            _DBC_CACHE = dbc_parse(_DBC_PATH.read_text()) if _DBC_PATH.exists() else {}
        except Exception:
            _DBC_CACHE = {}
    return _DBC_CACHE


class IcTestPanel(QWidget):
    def __init__(self, channel: str = "vcan0", profile: str = None):
        super().__init__()
        self._channel = channel
        self._netcfg = None
        if profile:
            sys.path.insert(0, str(_PROJ))
            from opensdv.core import netconfig
            self._netcfg = netconfig.load(profile)
        self._can_bus = None
        self._ipc_sock = None

        # Signal state
        self.state = {
            "V": 0.0, "A": 0.0, "S": 0, "B": 0,
            "T": 60.0, "H": "IDLE",
            "D": 0, "F": 0, "L": 0, "R": 0, "X": 0, "N": 0.0,
            "G": -1,   # -1 = auto
            "K": 0,    # tt_mask (11-bit)
            "Z": -1,   # -1 = auto from L/R
            "M": 1,    # music on
            "E": 1,    # eco on

            # Expanded tell-tale pack (VF-016/017/024/026/041/042)
            "K2": 0,   # tt_mask2 (6-bit)

            # Turn-by-turn nav upgrade (VF-064/065/067)
            "NM2": 0,       # nav mode 0-5
            "SL": 0,        # speed limit km/h, 0=hide badge
            "ETA": 0,       # eta seconds, 0=hide

            # EV / battery status (VF-103/104/105)
            "ER": 212,      # electric range km
            "EY": 1,        # ev ready
            "RG": 0,        # regen power kW, signed

            # HVAC / climate (VF-130/131/132)
            "HT": 22,       # setpoint C
            "HF": 2,        # fan speed 0-7
            "HAC": 1,       # ac on
        }

        self.setWindowTitle("openSDV IC Test Panel")
        self.setGeometry(100, 100, 1100, 800)

        layout = QVBoxLayout(self)

        # Connection status bar
        status_row = QHBoxLayout()
        self.status_label = QLabel(f"CAN {channel}  —  Opening…")
        self.status_label.setStyleSheet("color: #f5b942; font-weight: bold;")
        status_row.addWidget(self.status_label)
        btn_connect = QPushButton("Reconnect")
        btn_connect.setFixedWidth(90)
        btn_connect.clicked.connect(self._open_can)
        status_row.addWidget(btn_connect)
        layout.addLayout(status_row)

        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)

        self._build_cc_tab()
        self._build_vehicle_tab()
        self._build_deck_tab()
        self._build_telltale_tab()
        self._build_telltale2_tab()
        self._build_nav_tab()
        self._build_ev_tab()
        self._build_hvac_tab()

        btn_row = QHBoxLayout()
        btn_all_off = QPushButton("Reset All Signals")
        btn_all_off.setStyleSheet("background-color: #e74c3c; color: white; font-weight: bold;")
        btn_all_off.clicked.connect(self._reset_all)
        btn_row.addWidget(btn_all_off)
        layout.addLayout(btn_row)

        # Open CAN bus and start heartbeat
        self._open_can()
        self._heartbeat = QTimer(self)
        self._heartbeat.timeout.connect(self._send_can)
        self._heartbeat.start(500)

    # ── CAN bus ──────────────────────────────────────────────────────────────

    def _open_can(self):
        try:
            import can as _can
            if self._can_bus is not None:
                try: self._can_bus.shutdown()
                except Exception: pass
            self._can_bus = _can.Bus(channel=self._channel, bustype="socketcan")
            self.status_label.setText(f"CAN {self._channel}  —  Active")
            self.status_label.setStyleSheet("color: #27ae60; font-weight: bold;")
        except Exception as e:
            self.status_label.setText(f"CAN {self._channel}  —  {e}")
            self.status_label.setStyleSheet("color: #c0392b; font-weight: bold;")
            self._can_bus = None

    def _connect_ipc(self):
        sock_path = _get_override_sock()
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(0.5)
            s.connect(sock_path)
            s.settimeout(None)
            self._ipc_sock = s
        except Exception:
            self._ipc_sock = None

    def _send_override(self, signals: dict):
        """Inject into bridge simulation drivers — one CAN sender per message, no race."""
        if self._ipc_sock is None:
            self._connect_ipc()
            if self._ipc_sock is None:
                return
        try:
            self._ipc_sock.sendall((json.dumps(signals) + "\n").encode())
        except Exception:
            self._ipc_sock = None

    def _send_can(self):
        """Transmit IC signals following the CANoe signal-injection model.

        HeadUnit-owned (direct CAN — workbench is HeadUnit, no competing sender):
          CC_HMI (500), IC_HMI_Status (560)

        BodyControl/SC-owned (IPC → source node transmits on next cycle):
          V/B → BodyControlDriver, A → SteeringControllerDriver, N/G/K → BodyControlDriver"""
        st = self.state

        # ── HeadUnit-owned: direct CAN ────────────────────────────────────────
        if self._can_bus is None:
            self._open_can()
        if self._can_bus:
            db = _get_dbc()
            if db:
                sys.path.insert(0, str(_PROJ))
                from opensdv.core.dbc import encode as _dbc_enc
                import can as _can
                _hmi_msgs = {
                    500: {"CC_HMI_Command": _HMI_TO_NUM.get(str(st["H"]), 0)},
                    560: {"DoorOpen": st["D"], "FuelLow": st["F"], "LeftTurn": st["L"],
                          "RightTurn": st["R"], "HighBeam": st["X"], "MusicOn": st["M"],
                          "EcoOn": st["E"],
                          "NavMode": 15 if int(st["Z"]) < 0 else int(st["Z"])},
                    # New features — no competing CAN sender exists for these yet, so
                    # the test panel (the CANoe-Panel equivalent) can drive them directly.
                    562: {"ABSFault": (st["K2"] >> 0) & 1, "ESCActive": (st["K2"] >> 1) & 1,
                          "TPMSFault": (st["K2"] >> 2) & 1, "HSAActive": (st["K2"] >> 3) & 1,
                          "RearFog": (st["K2"] >> 4) & 1, "FrontFog": (st["K2"] >> 5) & 1},
                    570: {"NavMode2": st["NM2"], "SpeedLimit": st["SL"], "ETASeconds": st["ETA"]},
                    580: {"ERange_km": st["ER"], "EVReady": st["EY"], "RegenPower_kW": st["RG"]},
                    # 590 (HVAC) is NOT sent here: the shared HVAC hub owns it so that
                    # the panel, the head unit and the cluster stay in sync.
                }
                for msg_id, sig_vals in _hmi_msgs.items():
                    msg_obj = db.get(msg_id)
                    if msg_obj is None: continue
                    # Single-writer rule (network_config.json): only frames this panel owns.
                    if self._netcfg is not None and self._netcfg.writer(msg_id) != "panel":
                        continue
                    try:
                        full = {s: 0 for s in msg_obj.signals}
                        full.update(sig_vals)
                        data = _dbc_enc(msg_obj, full)
                        self._can_bus.send(_can.Message(
                            arbitration_id=msg_id, data=data, is_extended_id=False))
                    except Exception:
                        pass

        # ── BodyControl/SC-owned: inject into source node via IPC ─────────────
        self._send_override({
            "V": st["V"], "B": st["B"], "A": st["A"],
            "N": st["N"],
            "G": 15 if int(st["G"]) < 0 else int(st["G"]),
            "K": st["K"],
        })

    def _set(self, key, value):
        self.state[key] = value
        self._send_can()

    # ── Tab 1: Cruise Control ────────────────────────────────────────────────

    def _build_cc_tab(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)

        # Speed
        lay.addWidget(QLabel("Vehicle Speed (km/h):"))
        spd_row = QHBoxLayout()
        self.spd_slider = QSlider(Qt.Horizontal)
        self.spd_slider.setRange(0, 200)
        self.spd_slider.setValue(0)
        self.spd_lbl = QLabel("0 km/h")
        self.spd_slider.valueChanged.connect(lambda v: (
            self._set("V", float(v)), self._set("A", float(v)),
            self.spd_lbl.setText(f"{v} km/h")))
        spd_row.addWidget(self.spd_slider)
        spd_row.addWidget(self.spd_lbl)
        lay.addLayout(spd_row)

        # RPM
        lay.addWidget(QLabel("Engine RPM:"))
        rpm_row = QHBoxLayout()
        self.rpm_slider = QSlider(Qt.Horizontal)
        self.rpm_slider.setRange(0, 8000)
        self.rpm_slider.setValue(0)
        self.rpm_lbl = QLabel("0 rpm")
        self.rpm_slider.valueChanged.connect(lambda v: (
            self._set("N", float(v)), self.rpm_lbl.setText(f"{v} rpm")))
        rpm_row.addWidget(self.rpm_slider)
        rpm_row.addWidget(self.rpm_lbl)
        lay.addLayout(rpm_row)

        # CC State
        lay.addWidget(QLabel("Cruise Control State:"))
        cc_row = QHBoxLayout()
        for label, val in [("OFF (0)", 0), ("ACTIVE (1)", 1), ("OVERRIDE (2)", 2)]:
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.clicked.connect(lambda _, v=val: self._set("S", v))
            cc_row.addWidget(btn)
        lay.addLayout(cc_row)

        # Set speed
        ss_row = QHBoxLayout()
        ss_row.addWidget(QLabel("CC Set Speed (km/h):"))
        self.ss_spin = QSpinBox()
        self.ss_spin.setRange(0, 200)
        self.ss_spin.setValue(60)
        self.ss_spin.valueChanged.connect(lambda v: self._set("T", float(v)))
        ss_row.addWidget(self.ss_spin)
        lay.addLayout(ss_row)

        # Brake
        brk_chk = QCheckBox("Brake pressed (B:1)")
        brk_chk.toggled.connect(lambda v: self._set("B", int(v)))
        lay.addWidget(brk_chk)

        # Quick scenarios
        lay.addWidget(QLabel("Quick Scenarios:"))
        sc_row = QHBoxLayout()
        def _scenario_cc_active():
            self.spd_slider.setValue(80)
            self.rpm_slider.setValue(2200)
            self._set("S", 1)
            self._set("T", 80.0)
        def _scenario_cc_off():
            self.spd_slider.setValue(0)
            self.rpm_slider.setValue(0)
            self._set("S", 0)
        for lbl, fn in [("CC Active 80 km/h", _scenario_cc_active),
                        ("Stopped / CC Off", _scenario_cc_off)]:
            b = QPushButton(lbl)
            b.clicked.connect(fn)
            sc_row.addWidget(b)
        lay.addLayout(sc_row)

        lay.addStretch()
        self.tabs.addTab(tab, "Cruise Control")

    # ── Tab 2: Vehicle Signals ───────────────────────────────────────────────

    def _build_vehicle_tab(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)

        # Gear selector
        gear_row = QHBoxLayout()
        gear_row.addWidget(QLabel("Gear (G:):"))
        for lbl, val in [("Auto", -1), ("P", 0), ("D", 1), ("N", 2), ("R", 3)]:
            btn = QPushButton(lbl)
            btn.setFixedWidth(60)
            btn.clicked.connect(lambda _, v=val: self._set("G", v))
            gear_row.addWidget(btn)
        lay.addLayout(gear_row)

        # Boolean signals
        bools = [
            ("Door Open (D:)",   "D"),
            ("Fuel Low (F:)",    "F"),
            ("Left Turn (L:)",   "L"),
            ("Right Turn (R:)",  "R"),
            ("High Beam (X:)",   "X"),
        ]
        for lbl, key in bools:
            chk = QCheckBox(lbl)
            chk.toggled.connect(lambda v, k=key: self._set(k, int(v)))
            lay.addWidget(chk)

        # Quick scenarios
        lay.addWidget(QLabel("Quick Scenarios:"))
        sc_row = QHBoxLayout()
        def _hazard():
            self._set("L", 1); self._set("R", 1)
        def _clear_lights():
            self._set("L", 0); self._set("R", 0)
            self._set("X", 0); self._set("D", 0); self._set("F", 0)
        for lbl, fn in [("Hazard (L+R)", _hazard), ("Clear Lights", _clear_lights)]:
            b = QPushButton(lbl)
            b.clicked.connect(fn)
            sc_row.addWidget(b)
        lay.addLayout(sc_row)

        lay.addStretch()
        self.tabs.addTab(tab, "Vehicle Signals")

    # ── Tab 3: Deck Activations ──────────────────────────────────────────────

    def _build_deck_tab(self):
        """
        Controls for the 18 DECK_GRAPHICS decks — mirrors test_runner3_1.py Tab 1.

        Deck 0  Background        — always on
        Deck 1  Nav overlay       — always on
        Deck 2  Music background  — M: field
        Deck 3  Music cover       — M: field
        Deck 4  Mini car          — always on
        Deck 5  ECO badge         — E: field
        Deck 6  Weather icon      — always on
        Deck 7  Gear P            — G: field → 0
        Deck 8  Gear D            — G: field → 1
        Deck 9  Gear N            — G: field → 2
        Deck 10 Gear R            — G: field → 3
        Deck 11 Clock text        — always on (animated)
        Deck 12 Temperature       — always on
        Deck 13 Speed number      — V: field
        Deck 14 Range / fuel bar  — always on
        Deck 15 Nav distance text — always on
        Deck 16 Music title       — M: field
        Deck 17 Music artist      — M: field
        Deck 18 Nav arrow         — Z: field
        """
        tab = QWidget()
        lay = QVBoxLayout(tab)

        # Music player on/off
        music_grp = QGroupBox("Deck 2/3/16/17 — Music Player")
        mg_lay = QHBoxLayout(music_grp)
        for lbl, val in [("Show (default)", 1), ("Hide", 0)]:
            b = QPushButton(lbl)
            b.clicked.connect(lambda _, v=val: self._set("M", v))
            mg_lay.addWidget(b)
        lay.addWidget(music_grp)

        # ECO badge
        eco_grp = QGroupBox("Deck 5 — ECO Badge")
        eg_lay = QHBoxLayout(eco_grp)
        for lbl, val in [("Show (default)", 1), ("Hide", 0)]:
            b = QPushButton(lbl)
            b.clicked.connect(lambda _, v=val: self._set("E", v))
            eg_lay.addWidget(b)
        lay.addWidget(eco_grp)

        # Gear selector
        gear_grp = QGroupBox("Deck 7-10 — Gear Indicator")
        gg_lay = QHBoxLayout(gear_grp)
        for lbl, val in [("Auto", -1), ("P (Deck 7)", 0), ("D (Deck 8)", 1),
                          ("N (Deck 9)", 2), ("R (Deck 10)", 3)]:
            b = QPushButton(lbl)
            b.clicked.connect(lambda _, v=val: self._set("G", v))
            gg_lay.addWidget(b)
        lay.addWidget(gear_grp)

        # Nav arrow mode
        nav_grp = QGroupBox("Deck 18 — Navigation Arrow")
        ng_lay = QHBoxLayout(nav_grp)
        for lbl, val in [("Auto (from L/R)", -1), ("Straight (0)", 0),
                          ("Left (1)", 1), ("Right (2)", 2)]:
            b = QPushButton(lbl)
            b.clicked.connect(lambda _, v=val: self._set("Z", v))
            ng_lay.addWidget(b)
        lay.addWidget(nav_grp)

        # Always-on decks note
        always = QLabel(
            "Always-on decks (no control needed):\n"
            "  Deck 0 Background · Deck 1 Nav overlay · Deck 4 Mini car\n"
            "  Deck 6 Weather · Deck 11 Clock · Deck 12 Temp · "
            "Deck 13 Speed (V:) · Deck 14 Range · Deck 15 Nav dist"
        )
        always.setStyleSheet("color: #666; font-size: 11px;")
        lay.addWidget(always)

        lay.addStretch()
        self.tabs.addTab(tab, "Deck Activations")

    # ── Tab 4: Telltale Activations (Zone → TT) ──────────────────────────────

    def _build_telltale_tab(self):
        """Zone-grouped layout matching test_runner3_1.py's create_telltale_tab()."""
        tab = QWidget()
        lay = QVBoxLayout(tab)

        # Bulk controls
        bulk_row = QHBoxLayout()
        btn_all = QPushButton("Activate All Telltales")
        btn_all.setStyleSheet("background-color: #e67e22; color: white; font-weight: bold;")
        btn_all.clicked.connect(self._activate_all_tts)
        btn_none = QPushButton("Deactivate All Telltales")
        btn_none.setStyleSheet("background-color: #2980b9; color: white; font-weight: bold;")
        btn_none.clicked.connect(self._deactivate_all_tts)
        bulk_row.addWidget(btn_all)
        bulk_row.addWidget(btn_none)
        lay.addLayout(bulk_row)

        # Scroll area — zone-grouped like test_runner3_1.py
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        sl = QVBoxLayout(content)

        # Group TTs by zone
        by_zone: dict[int, list] = {}
        for tt in TELLTALES:
            by_zone.setdefault(tt[2], []).append(tt)

        for zone_id in sorted(by_zone.keys()):
            zx, zy = ZONE_COORDS.get(zone_id, (0, 0))
            zgrp = QGroupBox(f"Zone {zone_id}  —  Position ({zx}, {zy})")
            zgrp.setStyleSheet("QGroupBox { font-weight: bold; font-size: 12px; }")
            zl = QVBoxLayout(zgrp)

            for tt in by_zone[zone_id]:
                idx, name, zone, blink, chime, chime_type, dur = tt
                row = QHBoxLayout()

                # Description label
                desc = name
                if blink:
                    desc += "  [Blink]"
                if chime:
                    dur_str = "∞" if dur == -1 else (f"{dur}s" if dur else "1×")
                    desc += f"  [Chime: {chime} / {chime_type} / {dur_str}]"
                else:
                    desc += "  [No Chime]"
                note = TT_SIGNAL_NOTE.get(idx, "")
                if note:
                    desc += f"  ({note})"

                lbl = QLabel(desc)
                lbl.setFixedWidth(620)
                row.addWidget(lbl)

                btn_on = QPushButton("Activate")
                btn_off = QPushButton("Deactivate")
                btn_on.setFixedWidth(80)
                btn_off.setFixedWidth(80)
                btn_on.setStyleSheet("background-color: #27ae60; color: white;")
                btn_off.setStyleSheet("background-color: #c0392b; color: white;")
                btn_on.clicked.connect(lambda _, i=idx: self._tt_set(i, True))
                btn_off.clicked.connect(lambda _, i=idx: self._tt_set(i, False))
                row.addWidget(btn_on)
                row.addWidget(btn_off)
                zl.addLayout(row)

            sl.addWidget(zgrp)

        content.setLayout(sl)
        scroll.setWidget(content)
        lay.addWidget(scroll)
        self.tabs.addTab(tab, "Telltale Activations (Zone → TT)")

    # ── Telltale helpers ─────────────────────────────────────────────────────

    def _tt_set(self, idx: int, on: bool):
        if on:
            self.state["K"] |= (1 << idx)
        else:
            self.state["K"] &= ~(1 << idx)
        self._send_can()

    def _activate_all_tts(self):
        self.state["K"] = (1 << 11) - 1  # all 11 bits
        self._send_can()

    def _deactivate_all_tts(self):
        self.state["K"] = 0
        self._send_can()

    # ── Tab 5: Expanded Tell-Tale Pack (VF-016/017/024/026/041/042) ──────────

    def _build_telltale2_tab(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)

        bulk_row = QHBoxLayout()
        btn_all = QPushButton("Activate All")
        btn_all.setStyleSheet("background-color: #e67e22; color: white; font-weight: bold;")
        btn_all.clicked.connect(lambda: self._set("K2", (1 << len(TELLTALES2)) - 1))
        btn_none = QPushButton("Deactivate All")
        btn_none.setStyleSheet("background-color: #2980b9; color: white; font-weight: bold;")
        btn_none.clicked.connect(lambda: self._set("K2", 0))
        bulk_row.addWidget(btn_all)
        bulk_row.addWidget(btn_none)
        lay.addLayout(bulk_row)

        for idx, name, zone_id in TELLTALES2:
            zx, zy = ZONE_COORDS.get(zone_id, (0, 0))
            row = QHBoxLayout()
            lbl = QLabel(f"{name}  —  Zone {zone_id} ({zx}, {zy})")
            lbl.setFixedWidth(500)
            row.addWidget(lbl)
            btn_on = QPushButton("Activate")
            btn_off = QPushButton("Deactivate")
            btn_on.setStyleSheet("background-color: #27ae60; color: white;")
            btn_off.setStyleSheet("background-color: #c0392b; color: white;")
            btn_on.clicked.connect(lambda _, i=idx: self._tt2_set(i, True))
            btn_off.clicked.connect(lambda _, i=idx: self._tt2_set(i, False))
            row.addWidget(btn_on)
            row.addWidget(btn_off)
            lay.addLayout(row)
        lay.addStretch()
        self.tabs.addTab(tab, "Tell-Tale Pack 2 (new)")

    def _tt2_set(self, idx: int, on: bool):
        if on:
            self.state["K2"] |= (1 << idx)
        else:
            self.state["K2"] &= ~(1 << idx)
        self._send_can()

    # ── Tab 6: Turn-by-turn Nav Upgrade (VF-064/065/067) ─────────────────────

    def _build_nav_tab(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)

        row = QHBoxLayout()
        row.addWidget(QLabel("Maneuver:"))
        combo = QComboBox()
        for _, label in NAV_MODES:
            combo.addItem(label)
        combo.currentIndexChanged.connect(lambda i: self._set("NM2", i))
        row.addWidget(combo)
        lay.addLayout(row)

        sl_row = QHBoxLayout()
        sl_row.addWidget(QLabel("Speed Limit (km/h, 0=hide):"))
        sl_spin = QSpinBox(); sl_spin.setRange(0, 250); sl_spin.setValue(self.state["SL"])
        sl_spin.valueChanged.connect(lambda v: self._set("SL", v))
        sl_row.addWidget(sl_spin)
        lay.addLayout(sl_row)

        eta_row = QHBoxLayout()
        eta_row.addWidget(QLabel("ETA (seconds, 0=hide):"))
        eta_spin = QSpinBox(); eta_spin.setRange(0, 65535); eta_spin.setValue(self.state["ETA"])
        eta_spin.valueChanged.connect(lambda v: self._set("ETA", v))
        eta_row.addWidget(eta_spin)
        lay.addLayout(eta_row)

        lay.addStretch()
        self.tabs.addTab(tab, "Nav Upgrade (new)")

    # ── Tab 7: EV / Battery Status (VF-103/104/105) ──────────────────────────

    def _build_ev_tab(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)

        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Electric Range (km):"))
        er = QSpinBox(); er.setRange(0, 4095); er.setValue(self.state["ER"])
        er.valueChanged.connect(lambda v: self._set("ER", v))
        r1.addWidget(er)
        lay.addLayout(r1)

        r2 = QHBoxLayout()
        ready = QCheckBox("EV Ready")
        ready.setChecked(bool(self.state["EY"]))
        ready.stateChanged.connect(lambda v: self._set("EY", 1 if v else 0))
        r2.addWidget(ready)
        lay.addLayout(r2)

        r3 = QHBoxLayout()
        r3.addWidget(QLabel("Regen Power (kW, -50..+50):"))
        rg = QSpinBox(); rg.setRange(-50, 50); rg.setValue(self.state["RG"])
        rg.valueChanged.connect(lambda v: self._set("RG", v))
        r3.addWidget(rg)
        lay.addLayout(r3)

        lay.addStretch()
        self.tabs.addTab(tab, "EV / Battery (new)")

    # ── Tab 8: HVAC / Climate (VF-130/131/132) ───────────────────────────────

    HUB_URL = os.environ.get("OPENSDV_HVAC_HUB", "http://127.0.0.1:9201")

    def _hub_post(self, payload):
        """POST an HVAC change to the shared hub (tools/hil_can_server.py)."""
        import urllib.request
        try:
            req = urllib.request.Request(
                self.HUB_URL, data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=0.5).read()
            return True
        except Exception:
            return False

    def _hvac_changed(self, key, hub_key, value):
        self._set(key, value)
        self._hub_post({hub_key: value})

    def _poll_hvac(self):
        """Adopt hub state (head-unit changes) into the spinboxes without echoing."""
        import urllib.request
        try:
            with urllib.request.urlopen(self.HUB_URL, timeout=0.5) as r:
                h = json.loads(r.read()).get("hvac") or {}
        except Exception:
            return
        for key, hkey, w in (("HT", "temp", self._hvac_ht),
                             ("HF", "fan", self._hvac_hf),
                             ("HAC", "ac", self._hvac_ac)):
            if hkey not in h:
                continue
            v = int(h[hkey])
            if int(self.state[key]) != v:
                self.state[key] = v
                w.blockSignals(True)
                if key == "HAC":
                    w.setChecked(bool(v))
                else:
                    w.setValue(v)
                w.blockSignals(False)

    def _build_hvac_tab(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)

        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Setpoint (16-30 C):"))
        ht = self._hvac_ht = QSpinBox(); ht.setRange(16, 30); ht.setValue(self.state["HT"])
        ht.valueChanged.connect(lambda v: self._hvac_changed("HT", "hvac_setpoint", v))
        r1.addWidget(ht)
        lay.addLayout(r1)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("Fan Speed (0-5):"))
        hf = self._hvac_hf = QSpinBox(); hf.setRange(0, 5); hf.setValue(min(5, self.state["HF"]))
        hf.valueChanged.connect(lambda v: self._hvac_changed("HF", "hvac_fan", v))
        r2.addWidget(hf)
        lay.addLayout(r2)

        r3 = QHBoxLayout()
        ac = self._hvac_ac = QCheckBox("A/C On")
        ac.setChecked(bool(self.state["HAC"]))
        ac.stateChanged.connect(
            lambda v: self._hvac_changed("HAC", "hvac_ac_on", 1 if v else 0))
        r3.addWidget(ac)
        lay.addLayout(r3)

        lay.addStretch()
        self.tabs.addTab(tab, "HVAC / Climate (new)")
        self._hvac_timer = QTimer(self)
        self._hvac_timer.timeout.connect(self._poll_hvac)
        self._hvac_timer.start(500)

    # ── Reset ────────────────────────────────────────────────────────────────

    def _reset_all(self):
        self.state.update({
            "V": 0.0, "A": 0.0, "S": 0, "B": 0,
            "T": 60.0, "H": "IDLE",
            "D": 0, "F": 0, "L": 0, "R": 0, "X": 0, "N": 0.0,
            "G": -1, "K": 0, "Z": -1, "M": 1, "E": 1,
            "K2": 0, "NM2": 0, "SL": 0, "ETA": 0,
            "ER": 212, "EY": 1, "RG": 0,
            "HT": 22, "HF": 2, "HAC": 1,
        })
        self._send_can()
        # Reset slider positions
        self.spd_slider.setValue(0)
        self.rpm_slider.setValue(0)


def main():
    ap = argparse.ArgumentParser(description="openSDV IC ECU test panel")
    ap.add_argument("--channel", default=None,
                    help="SocketCAN channel (default: the profile's bus, else vcan0)")
    ap.add_argument("--profile", default="sil",
                    help="network_config.json profile: decides which frames this panel may write")
    args = ap.parse_args()

    app = QApplication(sys.argv)
    sys.path.insert(0, str(_PROJ))
    if args.channel is None:
        from opensdv.core import netconfig as _nc
        args.channel = _nc.load(args.profile).bus
    win = IcTestPanel(args.channel, args.profile)
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
