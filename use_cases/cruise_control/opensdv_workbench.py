#!/usr/bin/env python3
"""
opensdv_workbench.py — openSDV Unified Workbench  v2.8

1:1 mapping to the Vector toolchain (12 tabs):
  Tab 1  Network Setup    ≡ CANoe Network Config + CANdb++ / ODX / A2L / LDF / ARXML SWC / FIBEX
  Tab 2  Trace            ≡ CANoe Trace Window (UART + CAN/J1939 + LIN; 9 protocol badges)
  Tab 3  Signal Monitor   ≡ CANoe Measurement + CANape Trend (inject + live readback + oscilloscope)
  Tab 4  Diagnostics      ≡ CANoe Diagnostics + DiagRA / CANdela (ODX DID + ISO-TP toggle)
  Tab 5  Protocol Monitor ≡ CANoe Protocol Analyzer (UDS/SOME-IP/DoIP/LIN/XCP + FIBEX catalog)
  Tab 6  vECU Control     ≡ Vector vVirtualTarget (QEMU arm + TriCore; Start All / Stop All)
  Tab 7  Test Studio      ≡ Vector vTestStudio (coverage + HTML + JUnit XML + req tracing)
  Tab 8  Logger           ≡ CANoe Data Logger (CSV / MF4 / BLF + replay)
  Tab 9  Scripts / CAPL   ≡ CANoe CAPL Environment (script runner + on_message/on_timer hooks)
  Tab 10 Gateway / NM     ≡ CANoe Gateway routing + AUTOSAR NM coordinator + SIL-Kit bridge

Usage:
  python3 opensdv_workbench.py [--broker 127.0.0.1:55555] [--uart /tmp/cc_ic_uart.sock]
"""

import sys, os, json, threading, time, subprocess, csv, re, socket, struct
from pathlib import Path
from datetime import datetime
from collections import defaultdict

try:
    from PyQt5.QtWidgets import (
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
        QTabWidget, QLabel, QPushButton, QSlider, QCheckBox, QComboBox,
        QTreeWidget, QTreeWidgetItem, QTableWidget, QTableWidgetItem,
        QTextEdit, QSplitter, QGroupBox, QLineEdit, QSpinBox,
        QHeaderView, QStatusBar, QToolBar, QAction, QFileDialog,
        QScrollArea, QFrame, QAbstractItemView, QMessageBox, QPlainTextEdit,
        QDoubleSpinBox, QFormLayout, QListWidget, QGridLayout, QScrollBar,
    )
    from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal, QSize, QProcess, QRect, QPoint
    from PyQt5.QtGui import (QColor, QFont, QPainter, QPen, QBrush, QTextCursor,
                              QSyntaxHighlighter, QTextCharFormat, QFontMetrics, QPixmap)
except ImportError:
    print("PyQt5 required: pip install PyQt5"); sys.exit(1)

# ── Project paths ──────────────────────────────────────────────────────────
_HERE  = Path(__file__).parent.resolve()

# ── Bus Configuration (persisted to .sdv_bus_config.json) ─────────────────
_BUS_CFG_PATH = _HERE / ".sdv_bus_config.json"

_BUS_CFG_DEFAULTS = {
    "can_channel":   "vcan0",
    "lin_endpoint":  "127.0.0.1:19100",
    "eth_endpoint":  "239.0.0.1:30490",
    "override_sock": "/tmp/cc_signal_override.sock",
}

def _load_bus_cfg() -> dict:
    try:
        return {**_BUS_CFG_DEFAULTS, **json.loads(_BUS_CFG_PATH.read_text())}
    except Exception:
        return dict(_BUS_CFG_DEFAULTS)

def _save_bus_cfg(cfg: dict):
    try:
        _BUS_CFG_PATH.write_text(json.dumps(cfg, indent=2))
    except Exception:
        pass

_BUS_CFG: dict = _load_bus_cfg()
_PROJ  = (_HERE / "../..").resolve()
_SIM   = _HERE / "10_simulation"
_DB    = _HERE / "02_network_db"
_UNIT  = _HERE / "07_unit_tests"
_INT   = _HERE / "08_integration_tests"
_NET   = _PROJ / "opensdv" / "network"
_FEED  = _PROJ / "opensdv" / "network" / "kuksa" / "feed_ic_signals.py"
_DBC   = _DB / "cruise_control.dbc"
_A2L   = _DB / "cruise_control.a2l"
_LDF   = _DB / "cruise_control.ldf"
_ARXML = _HERE / "03_arxml" / "CruiseControl_System.arxml"
_DEMO  = _HERE / "start_demo.sh"
_PANEL = _HERE / "ic_test_panel.py"
_DIAG  = _SIM / "cc_diag_server.py"
_LIN   = _SIM / "lin_body_sim.py"

# ── Palette ───────────────────────────────────────────────────────────────
C = {
    "bg":"#0b0e14","surface":"#131720","surface2":"#1c2130","border":"#2a3245",
    "accent":"#4d9fff","green":"#3ecf6e","yellow":"#f5b942","red":"#e05252",
    "muted":"#7a8aaa","fg":"#d8e1f3","fg2":"#a8b6d4",
    "purple":"#b07aff","cyan":"#4dd9d9","orange":"#ff9f43","amber":"#ffb300",
}
PROTO_COLORS = {
    "UART":C["green"],"CAN":C["accent"],"UDS":C["yellow"],"SOME/IP":C["purple"],
    "DoIP":C["cyan"],"LIN":C["orange"],"XCP":"#ff6b9d","OBD":"#70d44f",
    "NM":"#9fa8da","VSS":"#80cbc4",
}

STYLESHEET = f"""
QMainWindow,QWidget{{background:{C['bg']};color:{C['fg']};font-family:'Segoe UI',system-ui,sans-serif;font-size:13px;}}
QTabWidget::pane{{border:1px solid {C['border']};background:{C['surface']};}}
QTabBar::tab{{background:{C['surface2']};color:{C['muted']};padding:7px 13px;border:1px solid {C['border']};border-bottom:none;font-size:11px;}}
QTabBar::tab:selected{{background:{C['surface']};color:{C['accent']};border-bottom:2px solid {C['accent']};}}
QTabBar::tab:hover{{color:{C['fg']};}}
QPushButton{{background:{C['surface2']};color:{C['fg']};border:1px solid {C['border']};border-radius:5px;padding:5px 11px;}}
QPushButton:hover{{background:{C['border']};}}
QPushButton:disabled{{color:{C['muted']};}}
QLineEdit,QSpinBox,QComboBox{{background:{C['surface2']};color:{C['fg']};border:1px solid {C['border']};border-radius:4px;padding:4px 8px;}}
QSlider::groove:horizontal{{height:4px;background:{C['border']};border-radius:2px;}}
QSlider::handle:horizontal{{width:14px;height:14px;background:{C['accent']};border-radius:7px;margin:-5px 0;}}
QSlider::sub-page:horizontal{{background:{C['accent']};border-radius:2px;}}
QTableWidget{{background:{C['surface']};color:{C['fg']};gridline-color:{C['border']};border:none;selection-background-color:{C['surface2']};}}
QTableWidget::item{{padding:2px 5px;}}
QHeaderView::section{{background:{C['surface2']};color:{C['muted']};border:1px solid {C['border']};padding:3px 6px;font-size:11px;font-weight:600;letter-spacing:.5px;}}
QTreeWidget{{background:{C['surface']};color:{C['fg']};border:none;}}
QTreeWidget::item:selected{{background:{C['surface2']};color:{C['accent']};}}
QTextEdit,QPlainTextEdit{{background:{C['surface']};color:{C['fg']};border:none;font-family:'JetBrains Mono','Consolas',monospace;font-size:11px;}}
QScrollBar:vertical{{background:{C['surface2']};width:8px;border-radius:4px;}}
QScrollBar::handle:vertical{{background:{C['border']};border-radius:4px;min-height:20px;}}
QGroupBox{{border:1px solid {C['border']};border-radius:6px;margin-top:10px;padding-top:8px;color:{C['muted']};font-size:11px;font-weight:600;letter-spacing:.6px;}}
QGroupBox::title{{subcontrol-origin:margin;padding:0 6px;}}
QStatusBar{{background:{C['surface2']};color:{C['muted']};border-top:1px solid {C['border']};font-size:11px;}}
QCheckBox{{color:{C['fg']};spacing:6px;}}
QCheckBox::indicator{{width:14px;height:14px;border:1px solid {C['border']};border-radius:3px;background:{C['surface2']};}}
QCheckBox::indicator:checked{{background:{C['accent']};border-color:{C['accent']};}}
QSplitter::handle{{background:{C['border']};}}
"""

def mk_label(text, muted=False, mono=False, bold=False, color=None):
    l = QLabel(text)
    c = color or ("#7a8aaa" if muted else "#d8e1f3")
    l.setStyleSheet(f"color:{c};{'font-family:monospace;' if mono else ''}{'font-weight:600;' if bold else ''}")
    return l

def section_label(text):
    l = QLabel(text.upper())
    l.setStyleSheet(f"color:{C['muted']};font-size:10px;font-weight:700;letter-spacing:1px;margin-top:8px;")
    return l

def colored_btn(text, color):
    b = QPushButton(text)
    b.setStyleSheet(f"QPushButton{{background:{color}20;color:{color};border:1px solid {color}60;border-radius:5px;padding:5px 11px;font-weight:600;}}QPushButton:hover{{background:{color}40;}}")
    return b

def _make_error_widget(msg: str) -> QWidget:
    w = QWidget(); lay = QVBoxLayout(w); lay.setAlignment(Qt.AlignCenter)
    lay.addWidget(mk_label(msg, muted=True))
    return w

def proto_badge(text, proto):
    color = PROTO_COLORS.get(proto, C["muted"])
    l = QLabel(text)
    l.setStyleSheet(f"background:{color}22;color:{color};border:1px solid {color}60;border-radius:3px;padding:1px 5px;font-size:10px;font-weight:700;")
    return l


# ── Protocol decode helpers ───────────────────────────────────────────────
UDS_SERVICES = {
    0x10:"DiagnosticSessionControl",0x11:"ECUReset",0x14:"ClearDTC",
    0x19:"ReadDTCInformation",0x22:"ReadDataByIdentifier",0x27:"SecurityAccess",
    0x2E:"WriteDataByIdentifier",0x31:"RoutineControl",0x34:"RequestDownload",
    0x36:"TransferData",0x3E:"TesterPresent",
    0x50:"PosResp(10)",0x51:"PosResp(11)",0x54:"PosResp(14)",0x59:"PosResp(19)",
    0x62:"PosResp(22)",0x67:"PosResp(27)",0x6E:"PosResp(2E)",0x71:"PosResp(31)",
    0x7E:"PosResp(3E)",0x7F:"NegativeResponse",
}
UDS_DIDS = {
    0xF190:"VIN",0xF18C:"SerialNumber",0xF195:"SW_Version",
    0xDA00:"CC_State",0xDA01:"VehicleSpeed",0xDA02:"SetSpeed",
    0xDA03:"CC_WarningLevel",0xDA04:"IC_TelltaleMask",0xDA10:"EngineTemp",
}
NRC_CODES = {
    0x11:"serviceNotSupported",0x12:"subFunctionNotSupported",
    0x22:"conditionsNotCorrect",0x31:"requestOutOfRange",
    0x33:"securityAccessDenied",0x35:"invalidKey",0x78:"responsePending",
}
# SAE J2012 / ISO 15031-6 DTC descriptions (subset — P0xxx powertrain + U0xxx network)
_DTC_DESCS = {
    "P0001":"Fuel Volume Regulator Control Circuit/Open","P0002":"Fuel Volume Regulator Control Circuit Range/Performance",
    "P0003":"Fuel Volume Regulator Control Circuit Low","P0004":"Fuel Volume Regulator Control Circuit High",
    "P0100":"Mass or Volume Air Flow Circuit","P0101":"MAF Circuit Range/Performance",
    "P0105":"Manifold Absolute Pressure Circuit","P0110":"Intake Air Temperature Circuit",
    "P0115":"Engine Coolant Temperature Circuit","P0120":"Throttle/Pedal Position Sensor A",
    "P0130":"O2 Sensor Circuit (B1 S1)","P0171":"Fuel System Too Lean (B1)",
    "P0172":"Fuel System Too Rich (B1)","P0300":"Random Cylinder Misfire Detected",
    "P0301":"Cylinder 1 Misfire","P0302":"Cylinder 2 Misfire","P0303":"Cylinder 3 Misfire",
    "P0304":"Cylinder 4 Misfire","P0335":"Crankshaft Position Sensor A Circuit",
    "P0400":"Exhaust Gas Recirculation Flow Malfunction","P0420":"Catalyst System Efficiency Below Threshold",
    "P0440":"Evaporative Emission System Malfunction","P0500":"Vehicle Speed Sensor",
    "P0505":"Idle Control System Malfunction","P0601":"Internal Control Module Memory Check Sum Error",
    "P0603":"Internal Control Module Keep Alive Memory (KAM) Error",
    "P0700":"Transmission Control System Malfunction",
    "P0A00":"Drive Motor A Performance","P0A01":"Drive Motor A Temperature Sensor Circuit",
    "U0001":"High Speed CAN Communication Bus","U0100":"Lost Communication With ECM/PCM",
    "U0101":"Lost Communication With TCM","U0121":"Lost Communication With ABS Control Module",
    "U0155":"Lost Communication With Instrument Panel Cluster",
    "U0164":"Lost Communication With HVAC Control Module",
    # CC-specific
    "P1001":"CC Set Speed Sensor Circuit","P1002":"CC Throttle Actuator Low",
    "P1003":"CC Brake Switch Disagreement","P1004":"CC Vehicle Speed Signal Lost",
    "P1050":"CC PID Controller Fault","P1100":"IC UART Communication Lost",
}

def _dtc_code_str(raw: int) -> str:
    """Convert 3-byte raw DTC integer to SAE P/B/C/U code string, e.g. 0x000100 → 'P0001'."""
    high = (raw >> 16) & 0xFF; mid = (raw >> 8) & 0xFF; low = raw & 0xFF
    prefix = "PCBU"[(high >> 6) & 0x3]
    code = f"{prefix}{(high>>4)&0x3:1X}{high&0xF:1X}{(mid>>4)&0xF:1X}{mid&0xF:1X}{(low>>4)&0xF:1X}{low&0xF:1X}"
    return code
SOMEIP_METHODS = {0x0001:"getCCStatus",0x0002:"setCCState",0x8001:"CCStatusEvent",0x8100:"SD"}

def decode_uds(data: bytes) -> str:
    if not data: return "(empty)"
    sid = data[0]
    name = UDS_SERVICES.get(sid, f"SID=0x{sid:02X}")
    if sid == 0x22 and len(data) >= 3:
        did = (data[1] << 8) | data[2]
        return f"ReadDID {UDS_DIDS.get(did, f'0x{did:04X}')}"
    if sid == 0x62 and len(data) >= 3:
        did = (data[1] << 8) | data[2]
        return f"ReadDID_Resp {UDS_DIDS.get(did, f'0x{did:04X}')} = {data[3:].hex().upper()}"
    if sid == 0x7F and len(data) >= 3:
        return f"NegResp({UDS_SERVICES.get(data[1],f'0x{data[1]:02X}')}) NRC={NRC_CODES.get(data[2],f'0x{data[2]:02X}')}"
    if sid == 0x10 and len(data) >= 2:
        sess = {1:"default",2:"programming",3:"extended"}.get(data[1], f"0x{data[1]:02X}")
        return f"SessionControl({sess})"
    return name

def decode_someip(data: bytes) -> str:
    if len(data) < 16: return f"SOME/IP ({len(data)}B)"
    service, method = struct.unpack(">HH", data[:4]); mtype = data[14]
    mname = SOMEIP_METHODS.get(method, f"0x{method:04X}")
    types = {0x00:"REQ",0x80:"RESP",0x81:"ERR",0x02:"EVENT"}
    return f"svc=0x{service:04X} {mname} [{types.get(mtype,f'0x{mtype:02X}')}]"

def decode_lin(obj: dict) -> str:
    sigs = obj.get("signals",{})
    return f"LIN {obj.get('frame_id','?')} {obj.get('name','')}  " + " ".join(f"{k}={v}" for k,v in list(sigs.items())[:3])

def decode_j1939(can_id: int, data: bytes) -> str:
    """Decode a 29-bit J1939 CAN ID into PGN / SA / DA."""
    try:
        sys.path.insert(0, str(_PROJ))
        from opensdv.core.j1939 import parse_29bit_id, is_29bit
        if not is_29bit(can_id):
            return f"CAN 0x{can_id:03X} [{data.hex().upper()}]"
        f = parse_29bit_id(can_id)
        da = f"DA=0x{f['da']:02X}" if f["da"] is not None else "broadcast"
        return f"J1939 PGN=0x{f['pgn']:04X} SA=0x{f['sa']:02X} pri={f['priority']} {da} [{data.hex().upper()}]"
    except Exception:
        return f"CAN 0x{can_id:08X} [{data.hex().upper()}]"

def _load_a2l() -> dict:
    """Parse cruise_control.a2l; returns {name: {addr, type, kind, unit}} or {}."""
    try:
        sys.path.insert(0, str(_PROJ))
        from opensdv.core import a2l
        return a2l.parse(_A2L.read_text())
    except Exception:
        return {}

# XCP SIGNAL_MAP name → A2L MEASUREMENT name
_SIGNAL_TO_A2L: dict[str, str] = {
    "VehicleSpeed": "v_speed",
    "ActualSpeed":  "v_speed",
    "CC_SetSpeed":  "set_speed",
    "CC_State":     "cc_state",
    "CCActive":     "cc_state",
}

def _load_a2l_scaling() -> dict[str, tuple[float, float, str]]:
    """Return {signal_name: (factor, offset, unit)} from A2L MEASUREMENT/CHARACTERISTIC.
    Scaling is 1:1 for this A2L (CM_Identity); unit string is the main value."""
    result: dict[str, tuple[float, float, str]] = {}
    try:
        vars_ = _load_a2l()
        # Direct name matches
        for name, info in vars_.items():
            unit = info.get("unit", "")
            result[name] = (1.0, 0.0, unit)
        # Bridge SIGNAL_MAP names to A2L names
        for sig_name, a2l_name in _SIGNAL_TO_A2L.items():
            if a2l_name in vars_:
                result[sig_name] = (1.0, 0.0, vars_[a2l_name].get("unit", ""))
    except Exception:
        pass
    return result

def _load_a2l_maps() -> dict[str, dict]:
    """Parse A2L CHARACTERISTIC MAP/CURVE objects (pya2l or regex fallback).
    Returns {name: {type, x_axis, y_axis, values, unit}}.
    Synthesises demo objects when no MAP/CURVE found."""
    result: dict = {}
    try:
        import pya2l
        db = pya2l.load(str(_A2L))
        for ch in db.session.query(pya2l.model.Characteristic).all():
            if ch.type not in ("MAP", "CURVE"):
                continue
            result[ch.name] = {"type": ch.type, "name": ch.name, "unit": "",
                                "x_axis": [], "y_axis": [], "values": []}
        if result:
            return result
    except Exception:
        pass
    # Regex fallback
    if _A2L.exists():
        text = _A2L.read_text(errors="replace")
        for m in re.finditer(r'/begin CHARACTERISTIC\s+(\w+).*?/end CHARACTERISTIC', text, re.DOTALL):
            block = m.group(0); name = m.group(1)
            type_m = re.search(r'\b(MAP|CURVE)\b', block)
            if type_m:
                result[name] = {"type": type_m.group(1), "name": name, "unit": "",
                                "x_axis": [], "y_axis": [], "values": []}
    # Synthesise demo objects when A2L has no MAP/CURVE
    if not result:
        result["CC_SpeedMap"] = {
            "type": "MAP", "name": "CC_SpeedMap", "unit": "Nm",
            "x_axis": [0.0, 50.0, 100.0],
            "y_axis": [0.0, 50.0, 100.0],
            "values": [[0.0, 50.0, 100.0], [0.0, 75.0, 150.0], [0.0, 100.0, 200.0]],
        }
        result["CC_ThrottleCurve"] = {
            "type": "CURVE", "name": "CC_ThrottleCurve", "unit": "%",
            "x_axis": [0.0, 20.0, 40.0, 60.0, 80.0, 100.0],
            "values": [0.0, 15.0, 32.0, 50.0, 70.0, 100.0],
        }
    return result


# Module-level DBC cache: loaded once, reused by CanTraceThread and the Trace table
_DBC_DB = None
def _get_dbc():
    """Return parsed DBC {msg_id: Message}; cached after first load."""
    global _DBC_DB
    if _DBC_DB is None:
        try:
            sys.path.insert(0, str(_PROJ))
            from opensdv.core.dbc import parse as dbc_parse
            _DBC_DB = dbc_parse(_DBC.read_text()) if _DBC.exists() else {}
        except Exception:
            _DBC_DB = {}
    return _DBC_DB

def _dbc_decode(can_id: int, data: bytes) -> str:
    """Decode a CAN frame using the DBC database; returns a human-readable signal string."""
    db = _get_dbc()
    msg = db.get(can_id)
    if msg is None:
        return f"CAN 0x{can_id:03X} [{data.hex().upper()}]"
    try:
        sys.path.insert(0, str(_PROJ))
        from opensdv.core.dbc import decode as dbc_decode_fn
        sigs = dbc_decode_fn(msg, data)
        sig_str = "  ".join(f"{k}={v:.2g}" if isinstance(v,float) else f"{k}={v}" for k,v in sigs.items())
        return f"{msg.name} [{data.hex().upper()}]  {sig_str}" if sigs else f"{msg.name} [{data.hex().upper()}]"
    except Exception:
        return f"{msg.name} [{data.hex().upper()}]"

def _load_ldf_frames() -> list:
    """Return [{id, name, publisher, length, signals:[{name,offset,size}]}] from the LDF file."""
    frames = []
    try:
        txt = _LDF.read_text()
        import re as _re
        in_frames = False; cur = None
        for line in txt.splitlines():
            line = line.strip()
            if line.startswith("Frames {"): in_frames = True; continue
            if not in_frames: continue
            if line == "}" and cur is None: break  # end of Frames block
            # Frame header: "Name : id, Publisher, length {"
            m = _re.match(r"(\w+)\s*:\s*(0x[0-9A-Fa-f]+|\d+),\s*(\w+),\s*(\d+)\s*\{?", line)
            if m and cur is None:
                cur = {"name":m.group(1),"id":int(m.group(2),0),
                       "publisher":m.group(3),"length":int(m.group(4)),"signals":[]}
                if line.endswith("{"): continue
            if cur is not None:
                # Signal within frame: "SignalName, bit_offset ;"
                sm = _re.match(r"(\w+)\s*,\s*(\d+)\s*;", line)
                if sm:
                    cur["signals"].append({"name":sm.group(1),"offset":int(sm.group(2))})
                if line.startswith("}"):
                    frames.append(cur); cur = None
    except Exception:
        pass
    return frames

def _load_ldf_schedules() -> list:
    """Return [{name, entries:[{frame,delay_ms}]}] from Schedule_tables block in LDF."""
    schedules = []
    try:
        txt = _LDF.read_text()
        import re as _re
        in_sched = False; cur = None
        for line in txt.splitlines():
            line = line.strip()
            if line.startswith("Schedule_tables {"): in_sched = True; continue
            if not in_sched: continue
            if line == "}" and cur is None: break
            m_hdr = _re.match(r"(\w+)\s*\{", line)
            if m_hdr and cur is None: cur = {"name": m_hdr.group(1), "entries": []}; continue
            if cur is not None:
                m_entry = _re.match(r"(\w+)\s+delay\s+([\d.]+)\s*ms\s*;", line, _re.IGNORECASE)
                if m_entry: cur["entries"].append({"frame": m_entry.group(1), "delay_ms": float(m_entry.group(2))})
                if line.startswith("}"): schedules.append(cur); cur = None
    except Exception:
        pass
    return schedules

def _load_ldf_full(path: str) -> dict:
    """Parse LDF for all frame types: unconditional, sporadic, event-triggered."""
    import re as _re
    result: dict = {}
    try:
        text = Path(path).read_text(errors="replace")
    except Exception:
        return result
    for m in _re.finditer(r'(\w+)\s*:\s*(0x[0-9A-Fa-f]+|\d+)\s*,\s*(\w+)\s*,\s*(\d+)\s*\{([^}]*)\}', text):
        fname, fid_raw, pub, length = m.group(1), m.group(2), m.group(3), int(m.group(4))
        sigs = _re.findall(r'(\w+)\s*,\s*(\d+)', m.group(5))
        try: fid = int(fid_raw, 0)
        except ValueError: fid = 0
        result[fname] = {"type": "unconditional", "id": fid, "length": length,
                         "signals": [(s, int(b)) for s, b in sigs], "associated": []}
    for m in _re.finditer(r'Sporadic_frames\s*\{([^}]*)\}', text, _re.IGNORECASE | _re.DOTALL):
        for fm in _re.finditer(r'(\w+)\s*:\s*([^;]+);', m.group(1)):
            sname = fm.group(1)
            assoc = [s.strip() for s in fm.group(2).split(',')]
            result[sname] = {"type": "sporadic", "id": None, "length": 0,
                             "signals": [], "associated": assoc}
    for m in _re.finditer(r'Event_triggered_frames\s*\{([^}]*)\}', text, _re.IGNORECASE | _re.DOTALL):
        for fm in _re.finditer(r'(\w+)\s*:\s*(\w+)\s*,\s*(\w+)\s*,\s*(0x[0-9A-Fa-f]+|\d+)\s*,\s*([^;]+);', m.group(1)):
            ename = fm.group(1)
            assoc = [s.strip() for s in fm.group(5).split(',')]
            try: eid = int(fm.group(4), 0)
            except ValueError: eid = 0
            result[ename] = {"type": "event_triggered", "id": eid, "length": 0,
                             "signals": [], "associated": assoc}
    return result

def _load_fibex_pdus(path: str) -> dict:
    """Parse FIBEX XML for PDU→signal mappings (FlexRay/Ethernet)."""
    import xml.etree.ElementTree as _ET
    result: dict = {}
    try:
        root = _ET.parse(path).getroot()
    except Exception:
        return result
    def _ns(tag): return tag.split("}")[-1] if "}" in tag else tag
    for el in root.iter():
        if _ns(el.tag) != "PDU": continue
        name_el = next((c for c in el if _ns(c.tag) == "SHORT-NAME"), None)
        pdu_name = name_el.text if name_el is not None else "?"
        length_el = next((c for c in el if _ns(c.tag) == "LENGTH"), None)
        length = int(length_el.text) if length_el is not None and length_el.text else 0
        signals = []
        for sig_inst in el.iter():
            if _ns(sig_inst.tag) != "I-SIGNAL-TO-PDU-MAPPING": continue
            sname_el = next((c for c in sig_inst if _ns(c.tag) == "SHORT-NAME"), None)
            spos_el  = next((c for c in sig_inst if _ns(c.tag) == "START-POSITION"), None)
            slen_el  = next((c for c in sig_inst if _ns(c.tag) == "LENGTH"), None)
            signals.append({
                "name":    sname_el.text if sname_el is not None else "?",
                "bit_pos": int(spos_el.text) if spos_el is not None and spos_el.text else 0,
                "length":  int(slen_el.text) if slen_el is not None and slen_el.text else 1,
            })
        result[pdu_name] = {"length": length, "signals": signals}
    return result

def _load_fibex_services() -> list:
    """Return [(service_id, frame_name, ecus)] from fibex if one exists near arxml."""
    # No fibex file yet — return a demonstration set for the SOME/IP service catalog
    return [
        {"service": "0xCC01", "instance": "0x0001", "method": "0x0001", "name": "getCCStatus",   "transport": "UDP"},
        {"service": "0xCC01", "instance": "0x0001", "method": "0x0002", "name": "setCCState",    "transport": "UDP"},
        {"service": "0xCC01", "instance": "0x0001", "method": "0x8001", "name": "CCStatusEvent", "transport": "UDP (cyclic 100ms)"},
    ]

def _load_odx_dids() -> dict:
    """Try to load DIDs from opensdv ODX sample; fall back to hardcoded UDS_DIDS."""
    try:
        sys.path.insert(0, str(_PROJ))
        from opensdv.core.odx import load as odx_load
        # Use the bundled odxtools somersault demo if present
        sample = _PROJ / "opensdv" / "samples" / "odx" / "somersault.pdx"
        if not sample.exists():
            return UDS_DIDS
        db = odx_load(str(sample))
        result = dict(UDS_DIDS)  # start with our CC-specific DIDs
        for svc in db.services.values():
            # Map service short-name to a fake DID for display only
            result[hash(svc.short_name) & 0xFFFF] = svc.short_name
        return result
    except Exception:
        return UDS_DIDS


# ── Background threads ────────────────────────────────────────────────────
# ── Oscilloscope / trend chart ────────────────────────────────────────────
class OscilloscopeWidget(QWidget):
    """CANape-style time-series trend chart — pure QPainter, no extra libs required.

    Call add_sample(signal_name, float_value) from the UI thread (via Qt signal).
    Keeps the last MAX_SAMPLES points per signal, repaints at ~5 Hz via timer.
    """
    SIG_COLORS = ["#4d9fff","#3ecf6e","#f5b942","#e05252","#b07aff","#4dd9d9","#ff9f43","#ff6b9d"]
    MAX_SAMPLES = 300

    def __init__(self, parent=None):
        super().__init__(parent)
        self._signals  = {}   # name → list[(t_ms_rel, value)]
        self._colors   = {}   # name → color string
        self._cidx     = 0
        self._t0_ms    = None
        self._y_min_override = None   # None = auto-scale
        self._y_max_override = None
        self.setMinimumHeight(180)
        self._repaint_timer = QTimer(); self._repaint_timer.timeout.connect(self.update); self._repaint_timer.start(200)

    def add_sample(self, name: str, value: float):
        t_ms = int(time.time() * 1000)
        if self._t0_ms is None:
            self._t0_ms = t_ms
        if name not in self._signals:
            self._signals[name] = []
            self._colors[name] = self.SIG_COLORS[self._cidx % len(self.SIG_COLORS)]
            self._cidx += 1
        pts = self._signals[name]
        pts.append((t_ms - self._t0_ms, value))
        if len(pts) > self.MAX_SAMPLES:
            del pts[0]

    def set_y_range(self, y_min, y_max):
        self._y_min_override = y_min; self._y_max_override = y_max
    def clear_y_range(self):
        self._y_min_override = None; self._y_max_override = None

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        pad_l, pad_r, pad_t, pad_b = 55, 10, 10, 30

        p.fillRect(0, 0, w, h, QColor(C["surface"]))
        p.fillRect(pad_l, pad_t, w - pad_l - pad_r, h - pad_t - pad_b, QColor(C["bg"]))

        if not self._signals:
            p.setPen(QColor(C["muted"]))
            f = QFont(); f.setPointSize(10); p.setFont(f)
            p.drawText(pad_l + 10, h // 2, "No data — connect UART / start trace to populate chart")
            p.end(); return

        all_vals = [v for pts in self._signals.values() for _,v in pts]
        all_ts   = [t for pts in self._signals.values() for t,_ in pts]
        if not all_vals: p.end(); return

        if self._y_min_override is not None:
            y_min, y_max = self._y_min_override, self._y_max_override
        else:
            y_min, y_max = min(all_vals), max(all_vals)
            if abs(y_max - y_min) < 1e-3: y_min -= 1.0; y_max += 1.0
        x_min, x_max = min(all_ts), max(all_ts)
        if x_max <= x_min: x_max = x_min + 1

        pw = w - pad_l - pad_r
        ph = h - pad_t - pad_b

        def to_px(t_ms, v):
            return (pad_l + (t_ms - x_min) / (x_max - x_min) * pw,
                    pad_t + (1.0 - (v - y_min) / (y_max - y_min)) * ph)

        # Grid
        grid_pen = QPen(QColor(C["border"]), 1)
        p.setPen(grid_pen)
        for i in range(5):
            gy = int(pad_t + i * ph / 4)
            p.drawLine(pad_l, gy, w - pad_r, gy)

        # Y labels
        f = QFont(); f.setPointSize(9); p.setFont(f); p.setPen(QColor(C["muted"]))
        for i in range(5):
            v = y_max - i * (y_max - y_min) / 4
            gy = int(pad_t + i * ph / 4)
            p.drawText(2, gy - 6, 50, 14, Qt.AlignRight | Qt.AlignVCenter, f"{v:.1f}")

        # X labels
        p.drawText(pad_l, h - 4, f"{x_min/1000:.1f}s")
        p.drawText(w - pad_r - 50, h - 4, f"{x_max/1000:.1f}s")

        # Signal lines
        for name, pts in self._signals.items():
            if len(pts) < 2: continue
            color = self._colors.get(name, C["accent"])
            p.setPen(QPen(QColor(color), 1.5))
            x0, y0 = to_px(*pts[0])
            for t_ms, v in pts[1:]:
                x1, y1 = to_px(t_ms, v)
                p.drawLine(int(x0), int(y0), int(x1), int(y1))
                x0, y0 = x1, y1

        # Legend (top-right)
        f.setPointSize(9); p.setFont(f)
        for i, (name, color) in enumerate(list(self._colors.items())[:6]):
            lx = w - pad_r - 130
            ly = pad_t + 4 + i * 18
            p.fillRect(lx, ly + 5, 14, 3, QColor(color))
            p.setPen(QColor(color))
            p.drawText(lx + 18, ly, 108, 14, Qt.AlignLeft | Qt.AlignVCenter, name)

        p.end()


class UartTraceThread(QThread):
    new_entry = pyqtSignal(str,str,str,str,str)
    def __init__(self, uart_path):
        super().__init__(); self._path = uart_path; self._running = False
    def run(self):
        self._running = True
        while self._running:
            try:
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                s.connect(self._path); s.settimeout(1.0); buf = ""
                while self._running:
                    try:
                        d = s.recv(256).decode(errors="replace")
                        if not d: break
                        buf += d
                        while "\n" in buf:
                            line, buf = buf.split("\n",1); line = line.strip()
                            if not line: continue
                            ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
                            for tok in line.split():
                                if ":" in tok:
                                    k,v = tok.split(":",1)
                                    self.new_entry.emit(ts,"UART","IC_UART",k,v)
                                    try:
                                        from opensdv.core.event_bus import EventBus
                                        EventBus.publish_signal(k, v)
                                    except Exception:
                                        pass
                                    try:
                                        from opensdv.core.xcp_slave import _SLAVE_INSTANCE
                                        if _SLAVE_INSTANCE:
                                            _SLAVE_INSTANCE.write_signal(k, float(v))
                                    except Exception:
                                        pass
                    except socket.timeout: pass
            except Exception as _e:
                import sys as _sys; print(f"[UartTraceThread] reconnect error: {_e}", file=_sys.stderr)
            if self._running: time.sleep(2)
    def stop(self): self._running = False; self.wait(2000)

class LinTraceThread(QThread):
    new_entry = pyqtSignal(str,str,str,str,str)
    def __init__(self, port=19100):
        super().__init__(); self._port = port; self._running = False
    def run(self):
        self._running = True
        while self._running:
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.connect(("127.0.0.1", self._port)); s.settimeout(1.0); buf = ""
                while self._running:
                    try:
                        d = s.recv(1024).decode(errors="replace")
                        if not d: break
                        buf += d
                        while "\n" in buf:
                            line, buf = buf.split("\n",1); line = line.strip()
                            if not line: continue
                            try:
                                obj = json.loads(line)
                                ts = obj.get("timestamp", datetime.now().strftime("%H:%M:%S.%f")[:-3])
                                self.new_entry.emit(ts,"LIN","LIN_body",obj.get("name",""),decode_lin(obj))
                            except (json.JSONDecodeError, KeyError): pass
                    except socket.timeout: pass
            except OSError: pass
            if self._running: time.sleep(3)
    def stop(self): self._running = False; self.wait(2000)

class CanTraceThread(QThread):
    """Read raw CAN frames from SocketCAN vcan0 via python-can; decode J1939 29-bit IDs."""
    new_entry = pyqtSignal(str,str,str,str,str)
    can_raw   = pyqtSignal(float, int, bytes)   # timestamp_s, arb_id, data
    def __init__(self, channel="vcan0"):
        super().__init__(); self._channel = channel; self._running = False
    def run(self):
        self._running = True
        while self._running:
            try:
                import can
                bus = can.Bus(channel=self._channel, bustype="socketcan")
                self.new_entry.emit(datetime.now().strftime("%H:%M:%S.%f")[:-3],"CAN","vcan0","[info]",f"SocketCAN bus opened: {self._channel}")
                while self._running:
                    msg = bus.recv(timeout=1.0)
                    if msg is None: continue
                    ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
                    if msg.is_extended_id:
                        decoded = decode_j1939(msg.arbitration_id, msg.data)
                        proto = "J1939"
                    else:
                        proto = "CAN"
                        decoded = _dbc_decode(msg.arbitration_id, msg.data)
                    self.new_entry.emit(ts, proto, self._channel, f"0x{msg.arbitration_id:03X}", decoded)
                    self.can_raw.emit(msg.timestamp or time.time(), msg.arbitration_id, bytes(msg.data))
                    try:
                        from opensdv.core.event_bus import EventBus
                        EventBus.publish_can(msg.arbitration_id, bytes(msg.data))
                    except Exception:
                        pass
                bus.shutdown()
                break
            except ImportError:
                self.new_entry.emit(datetime.now().strftime("%H:%M:%S.%f")[:-3],"CAN","vcan0","[warn]","python-can not installed (pip install python-can)")
                break
            except Exception as e:
                if self._running:
                    self.new_entry.emit(datetime.now().strftime("%H:%M:%S.%f")[:-3],"CAN","vcan0","[warn]",f"vcan0 unavailable: {e}")
                    time.sleep(5)
    def stop(self): self._running = False; self.wait(2000)

class LinTraceThread(QThread):
    """Read LIN frames from lin0 (SocketCAN) or emit stub frames when hardware unavailable."""
    new_entry = pyqtSignal(str, str, str, str, str)
    lin_raw   = pyqtSignal(float, int, bytes)   # timestamp_s, frame_id, data

    def __init__(self, channel: str = "lin0"):
        super().__init__(); self._channel = channel; self._running = False

    def run(self):
        self._running = True
        try:
            import can
            bus = can.Bus(channel=self._channel, bustype="socketcan")
            while self._running:
                msg = bus.recv(timeout=1.0)
                if msg is None: continue
                ts_wall = msg.timestamp or time.time()
                fid = msg.arbitration_id & 0x3F
                data = bytes(msg.data)
                ts_str = datetime.fromtimestamp(ts_wall).strftime("%H:%M:%S.%f")[:-3]
                self.lin_raw.emit(ts_wall, fid, data)
                self.new_entry.emit(ts_str, "LIN", self._channel, f"0x{fid:02X}", data.hex().upper())
            bus.shutdown()
        except Exception:
            import random
            while self._running:
                ts_wall = time.time()
                fid = random.choice([0x01, 0x02, 0x10])
                data = bytes([random.randint(0, 255) for _ in range(4)])
                ts_str = datetime.fromtimestamp(ts_wall).strftime("%H:%M:%S.%f")[:-3]
                self.lin_raw.emit(ts_wall, fid, data)
                self.new_entry.emit(ts_str, "LIN", "stub", f"0x{fid:02X}", data.hex().upper())
                time.sleep(0.05)

    def stop(self): self._running = False; self.wait(2000)

class UartMonitorThread(QThread):
    """Read UART TX echoes from the CC vECU socket and emit key→value pairs.

    NOTE: the IC vECU socket (/tmp/cc_ic_uart.sock) is write-only from the host
    side — the IC vECU never transmits UART back.  Connecting a read thread to
    that socket steals QEMU's single-accept chardev slot from the write path and
    causes a silent reconnect race.  This thread must only connect to a socket
    that actually sends data back (CC vECU or a dedicated monitor socket).
    For now it is a no-op until a CC-UART readback path is wired up.
    """
    values_updated = pyqtSignal(dict)
    def __init__(self, uart_path):
        super().__init__(); self._path = uart_path; self._running = False
    def run(self):
        self._running = True
        # IC vECU UART is receive-only from host — do not connect here.
        # If a future CC vECU readback socket is added, connect to that instead.
        while self._running:
            self.msleep(2000)
    def stop(self): self._running = False; self.wait(2000)


class StatusPollThread(QThread):
    """Probe service sockets in the background every 2 s and emit results via signal.

    Replaces the QTimer._poll() pattern that blocked the main event loop for up
    to 1.2 s per tick (8 × 0.15 s timeouts × sequential).  Qt equivalent of a
    .NET BackgroundWorker: DoWork runs here; RunWorkerCompleted fires via signal
    back to the UI thread which updates the status-bar labels.
    """
    endpoint_result = pyqtSignal(str, str, str)  # (name, label_text, css_color)

    def __init__(self, uart_path: str, parent=None):
        super().__init__(parent)
        self._uart_path = uart_path
        self._running = False

    def run(self):
        self._running = True
        while self._running:
            self._probe_all()
            # sleep in 200 ms increments so stop() is responsive
            for _ in range(10):
                if not self._running:
                    break
                self.msleep(200)

    def _probe_all(self):
        import os as _os
        endpoints = [
            (self._uart_path, "UART",    None,  "unix"),
            (None,            "UDS",     14229, "tcp"),
            (None,            "LIN",     19100, "tcp"),
            (None,            "SOME/IP", 30501, "udp"),
            (None,            "XCP",     17000, "udp"),
            (None,            "OBD",     14230, "tcp"),
            (None,            "API",     8766,  "tcp"),
            (None,            "DoIP",    13400, "tcp"),
        ]
        for path, name, port, proto in endpoints:
            try:
                if proto == "unix":
                    # Only check file existence — do NOT connect. QEMU chardev sockets accept
                    # only one client; connecting here would displace the Signal Monitor's write
                    # connection every 2 s, silently breaking the IC display link.
                    ok = _os.path.exists(path) and _os.stat(path).st_mode & 0o170000 == 0o140000
                elif proto == "udp":
                    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                    s.settimeout(0.15); s.sendto(b"\x00", ("127.0.0.1", port)); s.close()
                    ok = True
                else:
                    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    s.settimeout(0.15); s.connect(("127.0.0.1", port)); s.close()
                    ok = True
                self.endpoint_result.emit(name, f"{name}: ✓", C["green"] if ok else C["muted"])
            except Exception:
                self.endpoint_result.emit(name, f"{name}: ✗", C["muted"])

    def stop(self):
        self._running = False
        self.wait(3000)


# ══════════════════════════════════════════════════════════════════
# Tab 1: Network Setup
# ══════════════════════════════════════════════════════════════════
class NetworkSetupWidget(QWidget):
    bus_config_changed = pyqtSignal(dict)   # emitted when user applies a new bus config

    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self); lay.setSpacing(6)
        left = QWidget(); ll = QVBoxLayout(left); left.setFixedWidth(360)

        # ── Active Bus Configuration  ≡ CANoe "Network Hardware" / channel assign ──
        ll.addWidget(section_label("Active Bus Configuration  ≡ CANoe Channel Assign"))
        cfg_grid = QFormLayout(); cfg_grid.setSpacing(4)
        self._cfg_can  = QLineEdit(_BUS_CFG["can_channel"]);   self._cfg_can.setPlaceholderText("e.g. vcan0")
        self._cfg_lin  = QLineEdit(_BUS_CFG["lin_endpoint"]);  self._cfg_lin.setPlaceholderText("host:port")
        self._cfg_eth  = QLineEdit(_BUS_CFG["eth_endpoint"]);  self._cfg_eth.setPlaceholderText("host:port")
        self._cfg_ovr  = QLineEdit(_BUS_CFG["override_sock"]); self._cfg_ovr.setPlaceholderText("/tmp/…sock")
        cfg_grid.addRow("CAN channel:", self._cfg_can)
        cfg_grid.addRow("LIN endpoint:", self._cfg_lin)
        cfg_grid.addRow("Ethernet/SOME-IP:", self._cfg_eth)
        cfg_grid.addRow("Override socket:", self._cfg_ovr)
        ll.addLayout(cfg_grid)
        b_apply_cfg = colored_btn("Apply & Reconnect", C["accent"]); b_apply_cfg.clicked.connect(self._apply_bus_cfg)
        self._cfg_lbl = mk_label("", muted=True)
        cfg_row = QHBoxLayout(); cfg_row.addWidget(b_apply_cfg); cfg_row.addWidget(self._cfg_lbl, 1)
        ll.addLayout(cfg_row)

        ll.addWidget(section_label("Protocol Matrix  ≡ CANoe Channel Config"))
        self.proto_table = QTableWidget(0,4)
        self.proto_table.setHorizontalHeaderLabels(["Protocol","Channel / Port","ECUs","Status"])
        self.proto_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.proto_table.horizontalHeader().setSectionResizeMode(2,QHeaderView.Stretch)
        self.proto_table.verticalHeader().setVisible(False)
        self.proto_table.verticalHeader().setDefaultSectionSize(22)
        for proto,channel,ecus,status in [
            ("CAN / CAN-FD",   "vcan0 (SocketCAN)",     "5 nodes",        "active"),
            ("UDS (ISO 14229)","TCP :14229",             "CC ECU 0x7E0",   "active"),
            ("DoIP (ISO 13400)","TCP :13400",            "GW ECU",         "sim"),
            ("OBD-II (J1979)", "TCP :14230",             "CC ECU 0x7DF",   "active"),
            ("SOME/IP",        "UDP :30501 svc 0xCC01",  "CC Adaptive",    "active"),
            ("LIN 2.1",        "TCP :19100 (simulated)", "Body signals",   "active"),
            ("XCP / A2L",      "TCP :17000",             "CC PID gains",   "active"),
            ("VSS / KUKSA",    "gRPC :55555",            "IC Bridge",      "docker"),
            ("UART (custom)",  "/tmp/cc_ic_uart.sock",   "IC vECU",        "active"),
            ("AUTOSAR NM",     "vcan0 0x400–0x4FF",      "All nodes",      "sim"),
        ]:
            row = self.proto_table.rowCount(); self.proto_table.insertRow(row)
            color = PROTO_COLORS.get(proto.split()[0], C["muted"])
            pi = QTableWidgetItem(proto); pi.setForeground(QColor(color))
            self.proto_table.setItem(row,0,pi)
            self.proto_table.setItem(row,1,QTableWidgetItem(channel))
            self.proto_table.setItem(row,2,QTableWidgetItem(ecus))
            si = QTableWidgetItem(status)
            si.setForeground(QColor(C["green"] if status=="active" else C["yellow"] if status=="sim" else C["muted"]))
            self.proto_table.setItem(row,3,si)
        ll.addWidget(self.proto_table)

        ll.addWidget(section_label("Node Topology"))
        self.topo = QTreeWidget(); self.topo.setHeaderLabel("Node / Channel")
        self._build_topo()
        ll.addWidget(self.topo)

        ll.addWidget(section_label("Database  ≡ CANdb++ / ODX / A2L / LDF / ARXML / FIBEX"))
        self.db_combo = QComboBox()
        self.db_combo.addItems([
            "cruise_control.dbc",
            "cruise_control.a2l",
            "cruise_control.ldf",
            "CruiseControl_System.arxml",
            "cruise_control.fibex",
        ])
        self.db_combo.currentTextChanged.connect(self._load_db)
        ll.addWidget(self.db_combo)
        self.dbc_tree = QTreeWidget()
        self.dbc_tree.setHeaderLabels(["Name","ID / Type","Info"])
        self.dbc_tree.header().setSectionResizeMode(QHeaderView.ResizeToContents)
        self._load_db("cruise_control.dbc")
        ll.addWidget(self.dbc_tree)

        # Edit Signal panel ≡ CANdb++ signal editor (factor/offset/unit inline edit)
        ll.addWidget(section_label("Edit Signal  ≡ CANdb++ Signal Editor"))
        self._edit_msg_id: int = -1
        self._edit_sig_name: str = ""
        edit_row1 = QHBoxLayout()
        self._edit_factor = QLineEdit(); self._edit_factor.setPlaceholderText("factor"); self._edit_factor.setFixedWidth(60)
        self._edit_offset = QLineEdit(); self._edit_offset.setPlaceholderText("offset"); self._edit_offset.setFixedWidth(60)
        self._edit_unit   = QLineEdit(); self._edit_unit.setPlaceholderText("unit");   self._edit_unit.setFixedWidth(50)
        edit_row1.addWidget(QLabel("×")); edit_row1.addWidget(self._edit_factor)
        edit_row1.addWidget(QLabel("+")); edit_row1.addWidget(self._edit_offset)
        edit_row1.addWidget(QLabel('"')); edit_row1.addWidget(self._edit_unit)
        ll.addLayout(edit_row1)
        edit_row2 = QHBoxLayout()
        b_edit_apply = colored_btn("Apply", C["accent"]); b_edit_apply.clicked.connect(self._edit_apply)
        b_save_dbc   = colored_btn("Save .dbc", C["green"]); b_save_dbc.clicked.connect(self._do_save_dbc)
        self._edit_lbl = mk_label("(select a signal)", muted=True)
        edit_row2.addWidget(b_edit_apply); edit_row2.addWidget(b_save_dbc); edit_row2.addWidget(self._edit_lbl, 1)
        ll.addLayout(edit_row2)
        self.dbc_tree.currentItemChanged.connect(self._on_dbc_item_changed)

        # Send CAN Frame panel ≡ CANoe Direct Tx
        ll.addWidget(section_label("Send CAN Frame  ≡ CANoe Direct Tx"))
        tx_row1 = QHBoxLayout()
        self._tx_msg_combo = QComboBox()
        tx_row1.addWidget(QLabel("Msg:")); tx_row1.addWidget(self._tx_msg_combo, 1)
        ll.addLayout(tx_row1)
        tx_row2 = QHBoxLayout()
        self._tx_sigs_edit = QLineEdit()
        self._tx_sigs_edit.setPlaceholderText('{"VehicleSpeed": 80.0}')
        b_tx_send = colored_btn("Encode+Send", C["green"]); b_tx_send.clicked.connect(self._tx_send)
        tx_row2.addWidget(QLabel("Signals:")); tx_row2.addWidget(self._tx_sigs_edit, 1); tx_row2.addWidget(b_tx_send)
        ll.addLayout(tx_row2)
        self._tx_log = QPlainTextEdit(); self._tx_log.setReadOnly(True); self._tx_log.setMaximumHeight(70)
        ll.addWidget(self._tx_log)
        # Populate Tx combo now that the widget exists
        self._populate_tx_combo()

        b_comp = colored_btn("Generate COMPOSITION (DaVinci)", C["purple"])
        b_comp.setToolTip("Generate AUTOSAR COMPOSITION XML (≡ DaVinci Developer COMPOSITION element)")
        b_comp.clicked.connect(self._gen_composition); ll.addWidget(b_comp)
        b_rte = colored_btn("Generate RTE Stubs", C["accent"])
        b_rte.setToolTip("Generate Rte_<SWC>.h stubs from ARXML (≡ DaVinci Developer RTE Generator)")
        b_rte.clicked.connect(self._gen_rte_stubs); ll.addWidget(b_rte)
        b_arxml_regen = colored_btn("Regenerate IC ARXML (MBD Step 2)", C["purple"])
        b_arxml_regen.setToolTip("Re-run pipeline Step 2: ic_vf_requirements_extended.csv → IC_SWC_Composition.arxml (≡ DaVinci Developer model write-back)")
        b_arxml_regen.clicked.connect(self._regen_arxml); ll.addWidget(b_arxml_regen)
        self._rte_log = QPlainTextEdit(); self._rte_log.setReadOnly(True); self._rte_log.setMaximumHeight(80)
        ll.addWidget(self._rte_log)
        lay.addWidget(left)
        self.diagram = TopologyDiagram(); lay.addWidget(self.diagram,1)

    def _gen_rte_stubs(self):
        """Generate Rte_<SWC>.h stubs from ARXML (≡ DaVinci Developer RTE Generator)."""
        self._rte_log.clear()
        import xml.etree.ElementTree as ET
        AR = "http://autosar.org/schema/r4.0"
        arxml_path = _HERE / "03_arxml" / "IC_SWC_Composition.arxml"
        if not arxml_path.exists():
            arxml_path = _ARXML
        out_dir = _HERE / "06_embedded" / "ic_swc"
        try:
            root = ET.parse(str(arxml_path)).getroot()
        except Exception as e:
            self._rte_log.appendPlainText(f"ERROR: {e}"); return
        def _tag(el): return el.tag.split("}")[-1] if "}" in el.tag else el.tag
        generated = []
        for comp in root.iter():
            if _tag(comp) not in ("APPLICATION-SW-COMPONENT-TYPE", "COMPOSITION-SW-COMPONENT-TYPE"):
                continue
            name_el = comp.find(f"{{{AR}}}SHORT-NAME")
            if name_el is None: continue
            swc_name = name_el.text
            lines = [
                f"/* Rte_{swc_name}.h — AUTO-GENERATED by openSDV workbench */",
                f"/* Source: {arxml_path.name} */",
                "#pragma once", '#include "IC_Types.h"', "",
            ]
            for port in comp.iter():
                ptag = _tag(port)
                if ptag not in ("P-PORT-PROTOTYPE", "R-PORT-PROTOTYPE"): continue
                pname_el = port.find(f"{{{AR}}}SHORT-NAME")
                if pname_el is None: continue
                direction = "Write" if ptag == "P-PORT-PROTOTYPE" else "Read"
                lines.append(f"Std_ReturnType Rte_{direction}_{pname_el.text}(uint8 *value);")
            for runnable in comp.iter():
                if _tag(runnable) != "RUNNABLE-ENTITY": continue
                rname_el = runnable.find(f"{{{AR}}}SHORT-NAME")
                if rname_el is None: continue
                lines.append(f"void {rname_el.text}(void);")
            out_path = out_dir / f"Rte_{swc_name}.h"
            out_path.write_text("\n".join(lines) + "\n")
            generated.append(out_path.name)
        if generated:
            self._rte_log.appendPlainText(f"Generated {len(generated)} stubs → 06_embedded/ic_swc/")
            for f in generated: self._rte_log.appendPlainText(f"  {f}")
        else:
            self._rte_log.appendPlainText("No APPLICATION-SW-COMPONENT found in ARXML")

    def _regen_arxml(self):
        """Re-run pipeline Step 2: regenerate IC_SWC_Composition.arxml from requirements CSV."""
        def _t():
            import subprocess as _sp
            script = _HERE / "tools" / "02_generate_mbd.py"
            if not script.exists():
                self._rte_log.appendPlainText(f"ERROR: {script} not found"); return
            self._rte_log.appendPlainText("Running Step 2: 02_generate_mbd.py …")
            try:
                result = _sp.run(["python3", str(script)], capture_output=True, text=True,
                                 cwd=str(_HERE), timeout=60)
                if result.returncode == 0:
                    self._rte_log.appendPlainText("IC_SWC_Composition.arxml regenerated OK")
                    if result.stdout: self._rte_log.appendPlainText(result.stdout[:500])
                else:
                    self._rte_log.appendPlainText(f"Step 2 error (rc={result.returncode})")
                    if result.stderr: self._rte_log.appendPlainText(result.stderr[:500])
            except Exception as e:
                self._rte_log.appendPlainText(f"ERROR: {e}")
        threading.Thread(target=_t, daemon=True).start()

    def _apply_bus_cfg(self):
        """Persist edited bus configuration and notify connected widgets to reconnect."""
        global _BUS_CFG
        _BUS_CFG["can_channel"]   = self._cfg_can.text().strip() or "vcan0"
        _BUS_CFG["lin_endpoint"]  = self._cfg_lin.text().strip() or "127.0.0.1:19100"
        _BUS_CFG["eth_endpoint"]  = self._cfg_eth.text().strip() or "239.0.0.1:30490"
        _BUS_CFG["override_sock"] = self._cfg_ovr.text().strip() or "/tmp/cc_signal_override.sock"
        _save_bus_cfg(_BUS_CFG)
        self._cfg_lbl.setText(f"Saved — CAN={_BUS_CFG['can_channel']}")
        self._cfg_lbl.setStyleSheet(f"color:{C['green']}")
        self.bus_config_changed.emit(dict(_BUS_CFG))
        # Update topology tree to reflect new channel names
        self.topo.clear(); self._build_topo()

    def _build_topo(self):
        can_ch  = _BUS_CFG["can_channel"]
        lin_ep  = _BUS_CFG["lin_endpoint"]
        eth_ep  = _BUS_CFG["eth_endpoint"]
        for label, children, color in [
            (f"CAN  {can_ch}", ["BodyControl","SteeringController","HeadUnit","CruiseControl (QEMU TriCore)","IC Display (QEMU arm)"], C["accent"]),
            ("Diagnostics", ["UDS TCP:14229","OBD-II TCP:14230","DoIP TCP:13400","XCP TCP:17000"], C["yellow"]),
            (f"LIN  {lin_ep}", ["WindowControl","AmbientLight","SeatControl"], C["orange"]),
            (f"Ethernet/SOME-IP  {eth_ep}", ["CC Service 0xCC01"], C["purple"]),
            ("KUKSA VSS :55555", ["kuksa_publisher.py","feed_ic_signals.py"], C["purple"]),
        ]:
            item = QTreeWidgetItem(self.topo, [label]); item.setForeground(0, QColor(color))
            for c in children: QTreeWidgetItem(item, [c])
            item.setExpanded(True)

    def _load_db(self, name):
        self.dbc_tree.clear()
        path = _DB / name
        if not path.exists():
            QTreeWidgetItem(self.dbc_tree, [f"{name} — not found","",""]); return
        if name.endswith(".dbc"):
            msg_item = None
            try:
                with open(path) as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith("BO_ "):
                            parts = line.split(); mid = parts[1]; mname = parts[2].rstrip(":")
                            is_diag = int(mid) >= 1792
                            color = C["yellow"] if is_diag else C["accent"]
                            msg_item = QTreeWidgetItem(self.dbc_tree, [f"MSG {mname}",f"0x{int(mid):03X}",f"{parts[3]} bytes"])
                            msg_item.setForeground(0, QColor(color))
                        elif line.startswith("SG_ ") and msg_item:
                            parts = line.split()
                            sig_name = parts[1]
                            # SG_ Name : start|len@order(factor,offset) [min|max] "unit" receivers
                            # Extract factor/offset and unit via regex for CANdb++-style attribute display
                            m_enc = re.search(r'\(([^,]+),([^)]+)\)\s*\[([^\|]+)\|([^\]]+)\]\s*"([^"]*)"', line)
                            if m_enc:
                                factor, offset, mn, mx, unit = m_enc.group(1), m_enc.group(2), m_enc.group(3), m_enc.group(4), m_enc.group(5)
                                extra = f"×{factor}+{offset}  [{mn}…{mx}]  {unit}" if unit else f"×{factor}+{offset}  [{mn}…{mx}]"
                            else:
                                extra = parts[6] if len(parts) > 6 else ""
                            si_item = QTreeWidgetItem(msg_item, [f"  {sig_name}", parts[3], extra])
                            si_item.setForeground(0, QColor(C["muted"]))
                self.dbc_tree.expandAll()
                self._populate_tx_combo()
            except Exception as e:
                QTreeWidgetItem(self.dbc_tree, [f"Parse error: {e}","",""])
        elif name.endswith(".a2l"):
            try:
                vars_ = _load_a2l()
                chars = {n:v for n,v in vars_.items() if v.get("kind")=="CHARACTERISTIC"}
                meass = {n:v for n,v in vars_.items() if v.get("kind")=="MEASUREMENT"}
                ci = QTreeWidgetItem(self.dbc_tree, [f"CHARACTERISTIC ({len(chars)})","Calibration","A2L"])
                ci.setForeground(0, QColor(C["yellow"]))
                for n,v in sorted(chars.items()):
                    QTreeWidgetItem(ci, [n, f"0x{v.get('address',0):08X}", v.get("type","?")])
                mi = QTreeWidgetItem(self.dbc_tree, [f"MEASUREMENT ({len(meass)})","Live signal","A2L"])
                mi.setForeground(0, QColor(C["accent"]))
                for n,v in sorted(meass.items()):
                    QTreeWidgetItem(mi, [n, f"0x{v.get('address',0):08X}", v.get("type","?")])
                self.dbc_tree.expandAll()
            except Exception as e:
                QTreeWidgetItem(self.dbc_tree, [f"A2L parse error: {e}","",""])
        elif name.endswith(".ldf"):
            try:
                frames = _load_ldf_frames()
                for fr in frames:
                    color = C["orange"]
                    item = QTreeWidgetItem(self.dbc_tree, [
                        fr["name"], f"ID 0x{fr['id']:02X}", f"{fr['length']}B  {fr['publisher']}"
                    ])
                    item.setForeground(0, QColor(color))
                    for sig in fr.get("signals", []):
                        schild = QTreeWidgetItem(item, [
                            sig["name"], f"bit {sig['offset']}", "LIN signal"
                        ])
                        schild.setForeground(0, QColor(C["muted"]))
                self.dbc_tree.expandAll()
                if not frames:
                    QTreeWidgetItem(self.dbc_tree, ["(LDF parsed — no frames found)","",""])
                # Sporadic + event-triggered frames
                ldf_full = _load_ldf_full(str(_LDF))
                sporadic = {k: v for k, v in ldf_full.items() if v["type"] == "sporadic"}
                evt_trig = {k: v for k, v in ldf_full.items() if v["type"] == "event_triggered"}
                if sporadic:
                    sp_root = QTreeWidgetItem(self.dbc_tree, [f"Sporadic Frames ({len(sporadic)})", "≡ LIN sporadic", "LDF"])
                    sp_root.setForeground(0, QColor(C["yellow"]))
                    for sname, sf in sporadic.items():
                        si = QTreeWidgetItem(sp_root, [sname, "sporadic", ", ".join(sf["associated"])])
                        si.setForeground(0, QColor(C["muted"]))
                if evt_trig:
                    et_root = QTreeWidgetItem(self.dbc_tree, [f"Event-Triggered Frames ({len(evt_trig)})", "≡ LIN event-trig", "LDF"])
                    et_root.setForeground(0, QColor(C["orange"]))
                    for ename, ef in evt_trig.items():
                        ei = QTreeWidgetItem(et_root, [ename, f"ID 0x{ef['id']:02X}" if ef["id"] else "?", ", ".join(ef["associated"])])
                        ei.setForeground(0, QColor(C["muted"]))
                # LIN Schedule tables ≡ CANoe LIN schedule table editor
                schedules = _load_ldf_schedules()
                if schedules:
                    sched_root = QTreeWidgetItem(self.dbc_tree, [f"Schedule Tables ({len(schedules)})","≡ LIN schedule","LDF"])
                    sched_root.setForeground(0, QColor(C["purple"]))
                    for sched in schedules:
                        si = QTreeWidgetItem(sched_root, [sched["name"], f"{len(sched['entries'])} entries", "schedule"])
                        si.setForeground(0, QColor(C["accent"]))
                        for entry in sched["entries"]:
                            ei = QTreeWidgetItem(si, [entry["frame"], f"{entry['delay_ms']} ms", "frame slot"])
                            ei.setForeground(0, QColor(C["muted"]))
                    self.dbc_tree.expandAll()
            except Exception as e:
                QTreeWidgetItem(self.dbc_tree, [f"LDF parse error: {e}","",""])
        elif name.endswith(".arxml"):
            try:
                sys.path.insert(0, str(_PROJ))
                from opensdv.core import arxml_swc
                txt = _ARXML.read_text()
                swcs       = arxml_swc.parse_swcs(txt)        # list[Swc]
                interfaces = arxml_swc.parse_interfaces(txt)  # {name: Interface}
                for swc in swcs:
                    item = QTreeWidgetItem(self.dbc_tree, [swc.name, "APPLICATION-SW-COMPONENT", "ARXML SWC"])
                    item.setForeground(0, QColor(C["accent"]))
                    p_ports = [p for p in swc.ports if p.direction == "P"]
                    r_ports = [p for p in swc.ports if p.direction == "R"]
                    if p_ports:
                        p_root = QTreeWidgetItem(item, [f"P-Ports ({len(p_ports)})", "", ""])
                        p_root.setForeground(0, QColor(C["green"]))
                        for p in p_ports:
                            QTreeWidgetItem(p_root, [p.name, "P-PORT", p.interface_name or ""])
                    if r_ports:
                        r_root = QTreeWidgetItem(item, [f"R-Ports ({len(r_ports)})", "", ""])
                        r_root.setForeground(0, QColor(C["yellow"]))
                        for r in r_ports:
                            QTreeWidgetItem(r_root, [r.name, "R-PORT", r.interface_name or ""])
                    if swc.runnables:
                        rn_root = QTreeWidgetItem(item, [f"Runnables ({len(swc.runnables)})", "", ""])
                        rn_root.setForeground(0, QColor(C["muted"]))
                        for rn in swc.runnables:
                            period = f"{rn.period_s*1000:.0f} ms" if rn.period_s else "event"
                            QTreeWidgetItem(rn_root, [rn.name, rn.symbol or rn.name, period])
                if interfaces:
                    ifc_root = QTreeWidgetItem(self.dbc_tree, [f"SR-Interfaces ({len(interfaces)})", "", ""])
                    ifc_root.setForeground(0, QColor(C["purple"]))
                    for ifc in interfaces.values():
                        ii = QTreeWidgetItem(ifc_root, [ifc.name, "SENDER-RECEIVER", ""])
                        for de in ifc.data_elements:
                            QTreeWidgetItem(ii, [de.name, de.type_name or "?", "DATA-ELEMENT"])
                self.dbc_tree.expandAll()
                if not self.dbc_tree.topLevelItemCount():
                    QTreeWidgetItem(self.dbc_tree, ["(ARXML loaded — no APPLICATION-SW-COMPONENT found)","",""])
            except ImportError as e:
                QTreeWidgetItem(self.dbc_tree, [f"arxml_swc not available: {e}","",""])
            except Exception as e:
                QTreeWidgetItem(self.dbc_tree, [f"ARXML SWC parse error: {e}","",""])
        elif name.endswith(".fibex"):
            path_fibex = _DB / name
            if not path_fibex.exists():
                QTreeWidgetItem(self.dbc_tree, [f"{name} — not found (run: generate cruise_control.fibex)","",""]); return
            try:
                sys.path.insert(0, str(_PROJ))
                from opensdv.core import fibex as fibex_mod
                db = fibex_mod.parse(path_fibex.read_text())
                clusters_item = QTreeWidgetItem(self.dbc_tree, [f"Clusters ({len(db.clusters)})", "", "FIBEX"])
                clusters_item.setForeground(0, QColor(C["accent"]))
                for cl_name, cl_info in db.clusters.items():
                    baud = cl_info.get("baud_rate","?")
                    QTreeWidgetItem(clusters_item, [cl_name, f"{baud} baud" if baud else "?", "CLUSTER"])
                ecus_item = QTreeWidgetItem(self.dbc_tree, [f"ECUs ({len(db.ecus)})", "", "FIBEX"])
                ecus_item.setForeground(0, QColor(C["green"]))
                for ecu_name, ecu in db.ecus.items():
                    QTreeWidgetItem(ecus_item, [ecu_name, f"tx:{len(ecu.tx_frames)} rx:{len(ecu.rx_frames)}", "ECU"])
                frames_item = QTreeWidgetItem(self.dbc_tree, [f"Frames ({len(db.frames)})", "", "FIBEX"])
                frames_item.setForeground(0, QColor(C["yellow"]))
                for fr_name, fr in sorted(db.frames.items(), key=lambda kv: kv[1].can_id if kv[1].can_id is not None else 0):
                    cid = f"0x{fr.can_id:03X}" if fr.can_id is not None else "?"
                    fi = QTreeWidgetItem(frames_item, [fr.name or fr_name, cid, f"{fr.length}B"])
                    for sig in fr.signals:
                        QTreeWidgetItem(fi, [sig.name, f"bit {sig.bit_position}", f"{sig.bit_length}b"])
                # PDU-level signal decode
                pdus = _load_fibex_pdus(str(path_fibex))
                if pdus:
                    pdu_root = QTreeWidgetItem(self.dbc_tree, [f"PDUs ({len(pdus)})", "≡ FIBEX PDU catalog", "FIBEX"])
                    pdu_root.setForeground(0, QColor(C["purple"]))
                    for pdu_name, pdu in sorted(pdus.items()):
                        pi = QTreeWidgetItem(pdu_root, [pdu_name, f"{pdu['length']}B", f"{len(pdu['signals'])} signals"])
                        pi.setForeground(0, QColor(C["accent"]))
                        for sig in pdu["signals"]:
                            QTreeWidgetItem(pi, [sig["name"], f"bit {sig['bit_pos']}", f"{sig['length']}b"])
                self.dbc_tree.expandAll()
            except Exception as e:
                QTreeWidgetItem(self.dbc_tree, [f"FIBEX parse error: {e}","",""])


    def _gen_composition(self):
        """Generate AUTOSAR COMPOSITION stub (≡ DaVinci Developer COMPOSITION XML)."""
        try:
            sys.path.insert(0, str(_PROJ))
            from opensdv.core import arxml_swc
            txt = _ARXML.read_text() if _ARXML.exists() else ""
            swcs = arxml_swc.parse_swcs(txt) if txt else []
        except Exception:
            swcs = []
        swc_names = [s.name for s in swcs] if swcs else ["CruiseControl","InstrumentCluster","BodyControl","SteeringControl"]
        lines = [
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<AUTOSAR xmlns="http://autosar.org/schema/r4.0">',
            '  <AR-PACKAGES>',
            '    <AR-PACKAGE>',
            '      <SHORT-NAME>CruiseControl_System</SHORT-NAME>',
            '      <ELEMENTS>',
            '        <COMPOSITION-SW-COMPONENT-TYPE>',
            '          <SHORT-NAME>CruiseControlComposition</SHORT-NAME>',
            '          <COMPONENTS>',
        ]
        for swc in swc_names:
            lines += [
                f'            <SW-COMPONENT-PROTOTYPE>',
                f'              <SHORT-NAME>{swc}_inst</SHORT-NAME>',
                f'              <TYPE-TREF DEST="APPLICATION-SW-COMPONENT-TYPE">/CruiseControl/{swc}</TYPE-TREF>',
                f'            </SW-COMPONENT-PROTOTYPE>',
            ]
        lines += [
            '          </COMPONENTS>',
            '        </COMPOSITION-SW-COMPONENT-TYPE>',
            '      </ELEMENTS>',
            '    </AR-PACKAGE>',
            '  </AR-PACKAGES>',
            '</AUTOSAR>',
        ]
        xml = "\n".join(lines)
        path, _ = QFileDialog.getSaveFileName(self, "Save COMPOSITION ARXML", str(_HERE/"03_arxml"/"CruiseControlComposition.arxml"), "ARXML (*.arxml)")
        if path:
            with open(path, "w") as f: f.write(xml)
            self.dbc_tree.clear(); QTreeWidgetItem(self.dbc_tree, [f"COMPOSITION saved → {Path(path).name}","",""])

    def _populate_tx_combo(self):
        """Populate the Send CAN Frame message combo from the DBC cache."""
        if not hasattr(self, "_tx_msg_combo"): return
        self._tx_msg_combo.clear()
        db = _get_dbc()
        for msg in sorted(db.values(), key=lambda m: m.id):
            self._tx_msg_combo.addItem(msg.name)

    def _on_dbc_item_changed(self, current, _previous):
        """Populate Edit Signal fields when a signal row is selected in the DBC tree."""
        if current is None or current.parent() is None:
            self._edit_lbl.setText("(select a signal)"); return
        sig_name = current.text(0).strip()
        # find parent message text to determine msg_id
        parent = current.parent()
        msg_text = parent.text(1)  # "0x1C8" format
        try:
            msg_id = int(msg_text, 16)
        except (ValueError, TypeError):
            self._edit_lbl.setText("(select a signal)"); return
        db = _get_dbc()
        msg_obj = db.get(msg_id)
        if msg_obj is None:
            self._edit_lbl.setText("(message not in DBC cache)"); return
        sig = msg_obj.signals.get(sig_name)
        if sig is None:
            self._edit_lbl.setText(f"(signal {sig_name!r} not found)"); return
        self._edit_msg_id = msg_id
        self._edit_sig_name = sig_name
        self._edit_factor.setText(str(sig.factor))
        self._edit_offset.setText(str(sig.offset))
        self._edit_unit.setText(sig.unit)
        self._edit_lbl.setText(f"{msg_obj.name}.{sig_name}")

    def _edit_apply(self):
        """Apply edited factor/offset/unit to the in-memory DBC cache."""
        db = _get_dbc()
        msg_obj = db.get(self._edit_msg_id)
        if msg_obj is None or not self._edit_sig_name:
            self._edit_lbl.setText("[ERR] no signal selected"); return
        sig = msg_obj.signals.get(self._edit_sig_name)
        if sig is None:
            self._edit_lbl.setText("[ERR] signal not found"); return
        try:
            sig.factor = float(self._edit_factor.text())
            sig.offset = float(self._edit_offset.text())
            sig.unit   = self._edit_unit.text()
            self._edit_lbl.setText(f"Applied: {msg_obj.name}.{self._edit_sig_name}")
        except ValueError as e:
            self._edit_lbl.setText(f"[ERR] {e}")

    def _do_save_dbc(self):
        """Serialise the in-memory DBC back to cruise_control.dbc on disk."""
        db = _get_dbc()
        if not db:
            self._edit_lbl.setText("[ERR] DBC not loaded"); return
        try:
            lines = ['VERSION ""', '', 'NS_ :', '', 'BS_:', '', 'BU_:', '']
            for msg_id, msg in sorted(db.items()):
                lines.append(f"BO_ {msg_id} {msg.name}: {msg.dlc} {msg.sender or 'Vector__XXX'}")
                for sig_name, sig in msg.signals.items():
                    byte_order = "0" if sig.big_endian else "1"
                    sign = "-" if sig.signed else "+"
                    rcvr_str = ",".join(sig.receivers) if sig.receivers else "Vector__XXX"
                    mux_tag = ""
                    if sig.mux == "M":
                        mux_tag = " M"
                    elif sig.mux is not None:
                        mux_tag = f" m{sig.mux}"
                    lines.append(f" SG_ {sig_name}{mux_tag} : {sig.start}|{sig.length}@{byte_order}{sign} "
                                 f"({sig.factor},{sig.offset}) [{sig.minimum}|{sig.maximum}] "
                                 f'"{sig.unit}" {rcvr_str}')
                lines.append("")
            # ── BA_DEF_ attribute definitions ─────────────────────────
            lines += [
                '',
                'BA_DEF_ BO_  "GenMsgCycleTime" INT 0 10000;',
                'BA_DEF_ BO_  "GenMsgSendType" STRING ;',
                'BA_DEF_ SG_  "GenSigComment" STRING ;',
                'BA_DEF_ SG_  "SystemSignalLongSymbol" STRING ;',
                '',
                'BA_DEF_DEF_  "GenMsgCycleTime" 0;',
                'BA_DEF_DEF_  "GenMsgSendType" "";',
                'BA_DEF_DEF_  "GenSigComment" "";',
                'BA_DEF_DEF_  "SystemSignalLongSymbol" "";',
                '',
            ]
            # ── Per-message BA_ (cycle time, send type) ───────────────
            for msg_id, msg in sorted(db.items()):
                cycle = int(getattr(msg, "cycle_time", 0) or getattr(msg, "cycle_time_ms", 0) or 0)
                if cycle:
                    lines.append(f'BA_ "GenMsgCycleTime" BO_ {msg_id} {cycle};')
                send_type = getattr(msg, "send_type", "") or ""
                if send_type:
                    lines.append(f'BA_ "GenMsgSendType" BO_ {msg_id} "{send_type}";')
            # ── Per-signal BA_ (comment) ──────────────────────────────
            for msg_id, msg in sorted(db.items()):
                for sig_name, sig in msg.signals.items():
                    comment = getattr(sig, "comment", "") or ""
                    if comment:
                        lines.append(f'BA_ "GenSigComment" SG_ {msg_id} {sig_name} "{comment}";')
            # ── VAL_ enum tables ──────────────────────────────────────
            lines.append('')
            for msg_id, msg in sorted(db.items()):
                for sig_name, sig in msg.signals.items():
                    choices = getattr(sig, "choices", None) or {}
                    if choices:
                        val_str = " ".join(f'{k} "{v}"' for k, v in sorted(choices.items()))
                        lines.append(f"VAL_ {msg_id} {sig_name} {val_str} ;")
            lines.append('')
            _DBC.write_text("\n".join(lines))
            # invalidate cache so next load picks up the new file
            global _DBC_DB
            _DBC_DB = None
            self._edit_lbl.setText(f"Saved → {_DBC.name}")
        except Exception as e:
            self._edit_lbl.setText(f"[ERR] {e}")

    def _tx_send(self):
        """Encode DBC message from JSON signal values and send on vcan0."""
        def _t():
            try:
                import can
                import json as _json
                db = _get_dbc()
                msg_name = self._tx_msg_combo.currentText()
                msg_obj = next((m for m in db.values() if m.name == msg_name), None)
                if msg_obj is None:
                    self._tx_log.appendPlainText(f"[ERR] {msg_name!r} not in DBC"); return
                raw_text = self._tx_sigs_edit.text().strip()
                sigs = _json.loads(raw_text) if raw_text else {}
                sys.path.insert(0, str(_PROJ))
                from opensdv.core.dbc import encode as dbc_encode
                frame_bytes = dbc_encode(msg_obj, {k: float(v) for k, v in sigs.items()})
                bus = can.Bus(channel="vcan0", bustype="socketcan")
                bus.send(can.Message(arbitration_id=msg_obj.id, data=frame_bytes, is_extended_id=False))
                bus.shutdown()
                self._tx_log.appendPlainText(f"[TX] {msg_name} 0x{msg_obj.id:03X} [{frame_bytes.hex().upper()}]")
            except ImportError:
                self._tx_log.appendPlainText("[ERR] python-can not installed (pip install python-can)")
            except Exception as e:
                self._tx_log.appendPlainText(f"[ERR] {e}")
        threading.Thread(target=_t, daemon=True).start()

class TopologyDiagram(QWidget):
    def __init__(self): super().__init__(); self.setMinimumWidth(480)
    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(0,0,w,h, QColor(C["surface"]))
        def node(x,y,nw,nh,label,sub,color):
            p.setPen(QPen(QColor(color),1.5)); p.setBrush(QBrush(QColor(color+"22")))
            p.drawRoundedRect(x,y,nw,nh,5,5)
            p.setPen(QPen(QColor(color))); p.setFont(QFont("Segoe UI",8,QFont.Bold))
            p.drawText(x,y,nw,nh//2+4,Qt.AlignCenter,label)
            p.setPen(QPen(QColor(C["muted"]))); p.setFont(QFont("Segoe UI",7))
            p.drawText(x,y+nh//2,nw,nh//2,Qt.AlignCenter,sub)
        def wire(x1,y1,x2,y2,color,dash=False):
            p.setPen(QPen(QColor(color),1.5,Qt.DashLine if dash else Qt.SolidLine)); p.drawLine(x1,y1,x2,y2)
        def lbl(x,y,text,color):
            p.setPen(QPen(QColor(color))); p.setFont(QFont("Segoe UI",7)); p.drawText(x,y,text)
        bx,by=50,h//2-8
        p.setPen(QPen(QColor(C["accent"]),3)); p.drawLine(bx,by,w-50,by)
        lbl(bx,by+15,"CAN  vcan0",C["accent"])
        nm_w,nm_h=90,44
        for i,(l,sub) in enumerate([("BodyControl","0x1D"),("SteeringCtrl","0x2D"),("HeadUnit","0x3D")]):
            nx=bx+10+i*110; ny=by-nm_h-32
            node(nx,ny,nm_w,nm_h,l,sub,C["fg2"]); wire(nx+nm_w//2,ny+nm_h,nx+nm_w//2,by,C["accent"])
        for i,(l,sub,col) in enumerate([("CC vECU","TriCore",C["green"]),("IC vECU","arm virt",C["green"])]):
            nx=bx+10+i*130; ny=by+30
            node(nx,ny,100,nm_h,l,sub,col); wire(nx+50,by,nx+50,ny,col)
        kx,ky=w-160,20; node(kx,ky,140,42,"KUKSA Databroker",":55555 VSS",C["purple"])
        wire(kx,ky+21,bx+120+nm_w//2,by-nm_h-32+nm_h,C["purple"],dash=True)
        node(w-160,h//2+10,140,36,"DiagServers","UDS·OBD·DoIP·XCP",C["yellow"])
        node(w-160,h//2+58,140,36,"SOME/IP","svc 0xCC01 UDP",C["purple"])
        node(w-160,h//2+106,140,36,"LIN body sim",":19100 lin 2.1",C["orange"])
        p.end()


# ══════════════════════════════════════════════════════════════════
# Tab 2: Trace
# ══════════════════════════════════════════════════════════════════
class TraceWidget(QWidget):
    def __init__(self, uart_path):
        super().__init__(); self._uart_path = uart_path
        self._threads = []; self._running = False; self._row_count = 0
        lay = QVBoxLayout(self)
        tb = QHBoxLayout()
        self.btn_start = colored_btn("▶  Start Trace", C["green"]); self.btn_start.clicked.connect(self._start)
        self.btn_stop  = colored_btn("■  Stop",   C["red"]);        self.btn_stop.clicked.connect(self._stop); self.btn_stop.setEnabled(False)
        self.btn_clear = QPushButton("Clear");                       self.btn_clear.clicked.connect(self._clear)
        self.btn_export_csv = QPushButton("Export CSV"); self.btn_export_csv.clicked.connect(self._export_csv)
        self.btn_export_asc = QPushButton("Export ASC"); self.btn_export_asc.clicked.connect(self._export_asc)
        self.filter_edit = QLineEdit(); self.filter_edit.setPlaceholderText("Filter")
        self.filter_edit.setFixedWidth(200); self.filter_edit.textChanged.connect(self._filter)
        self._ts_mode = "abs"; self._ts_epoch = None
        self._ts_combo = QComboBox(); self._ts_combo.addItems(["Abs time","Rel time"]); self._ts_combo.setFixedWidth(80)
        self._ts_combo.currentIndexChanged.connect(lambda i: setattr(self,'_ts_mode','rel' if i else 'abs'))
        self.btn_find = QPushButton("Find ▾"); self.btn_find.setFixedWidth(60); self.btn_find.clicked.connect(self._find_next)
        self._find_idx = 0
        tb.addWidget(self.btn_start); tb.addWidget(self.btn_stop); tb.addWidget(self.btn_clear)
        tb.addWidget(self.btn_export_csv); tb.addWidget(self.btn_export_asc); tb.addWidget(self.btn_find); tb.addStretch()
        for proto in ["UART","CAN","UDS","SOME/IP","DoIP","LIN","XCP","VSS","J1939"]: tb.addWidget(proto_badge(proto,proto))
        tb.addStretch(); tb.addWidget(self._ts_combo); tb.addWidget(QLabel("Filter:")); tb.addWidget(self.filter_edit)
        lay.addLayout(tb)
        src = QHBoxLayout()
        self._src_cbs = {}
        for s in ["UART","CAN/J1939","LIN","SOME/IP"]:
            cb = QCheckBox(s); cb.setChecked(True); src.addWidget(cb); self._src_cbs[s] = cb
        src.addStretch(); self.row_lbl = mk_label("0 entries",muted=True); src.addWidget(self.row_lbl)
        lay.addLayout(src)
        self.table = QTableWidget(0,5)
        self.table.setHorizontalHeaderLabels(["Timestamp","Protocol","Channel","Signal / Frame","Value / Decoded"])
        for i,m in enumerate([QHeaderView.ResizeToContents]*4+[QHeaderView.Stretch]):
            self.table.horizontalHeader().setSectionResizeMode(i,m)
        self.table.horizontalHeader().setSectionResizeMode(3,QHeaderView.Stretch)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(20)
        lay.addWidget(self.table); self._ftext = ""

        # Stop-on-event  ≡ CANoe Trace Stop on Event / trigger stop
        soe_row = QHBoxLayout(); soe_row.addWidget(mk_label("Stop on:", muted=True))
        self._soe_sig = QLineEdit(); self._soe_sig.setPlaceholderText("signal/frame name"); self._soe_sig.setFixedWidth(140)
        self._soe_op  = QComboBox(); self._soe_op.addItems(["contains","==","!=",">","<"])
        self._soe_val = QLineEdit(); self._soe_val.setPlaceholderText("value"); self._soe_val.setFixedWidth(70)
        self._soe_cb  = QCheckBox("Enable"); self._soe_lbl = mk_label("", muted=True)
        soe_row.addWidget(self._soe_sig); soe_row.addWidget(self._soe_op); soe_row.addWidget(self._soe_val)
        soe_row.addWidget(self._soe_cb); soe_row.addWidget(self._soe_lbl); soe_row.addStretch()
        lay.addLayout(soe_row)

    def _start(self):
        if self._running: return
        self._running = True; self._ts_epoch = time.time()
        self.btn_start.setEnabled(False); self.btn_stop.setEnabled(True)
        if self._src_cbs.get("UART", QCheckBox()).isChecked():
            t1 = UartTraceThread(self._uart_path); t1.new_entry.connect(self._add); t1.start(); self._threads.append(t1)
        if self._src_cbs.get("LIN", QCheckBox()).isChecked():
            t2 = LinTraceThread(); t2.new_entry.connect(self._add); t2.start(); self._threads.append(t2)
        if self._src_cbs.get("CAN/J1939", QCheckBox()).isChecked():
            t3 = CanTraceThread(); t3.new_entry.connect(self._add); t3.start(); self._threads.append(t3)

    def _stop(self):
        self._running = False; self.btn_start.setEnabled(True); self.btn_stop.setEnabled(False)
        for t in self._threads: t.stop(); self._threads.clear()

    def _clear(self):
        self.table.setRowCount(0); self._row_count = 0; self.row_lbl.setText("0 entries")

    def _filter(self, text):
        self._ftext = text.lower()
        for r in range(self.table.rowCount()):
            texts = [(self.table.item(r,c) or QTableWidgetItem()).text().lower() for c in range(5)]
            self.table.setRowHidden(r, bool(self._ftext) and not any(self._ftext in t for t in texts))

    def _add(self, ts, proto, channel, name, value):
        if self._ts_mode == "rel" and self._ts_epoch:
            ts = f"+{time.time()-self._ts_epoch:9.3f}s"
        if self._row_count >= 2000: self.table.removeRow(0); self._row_count -= 1
        row = self.table.rowCount(); self.table.insertRow(row)
        color = PROTO_COLORS.get(proto, C["muted"])
        self.table.setItem(row,0,QTableWidgetItem(ts))
        pi = QTableWidgetItem(proto); pi.setForeground(QColor(color)); self.table.setItem(row,1,pi)
        self.table.setItem(row,2,QTableWidgetItem(channel))
        ni = QTableWidgetItem(name); ni.setForeground(QColor(C["fg"])); self.table.setItem(row,3,ni)
        vi = QTableWidgetItem(value); vi.setForeground(QColor(color)); self.table.setItem(row,4,vi)
        self._row_count += 1; self.row_lbl.setText(f"{self._row_count} entries")
        all_texts = [ts.lower(), proto.lower(), channel.lower(), name.lower(), value.lower()]
        if self._ftext and not any(self._ftext in t for t in all_texts):
            self.table.setRowHidden(row, True)
        else:
            self.table.scrollToBottom()
        if self._running: self._check_stop_on_event(name, value)

    def _check_stop_on_event(self, name, value):
        if not self._soe_cb.isChecked(): return
        sig = self._soe_sig.text().strip()
        if sig and sig.lower() not in name.lower(): return
        op = self._soe_op.currentText(); val_str = self._soe_val.text().strip()
        try:
            fv = float(value); rv = float(val_str)
            met = (op=="==" and fv==rv) or (op=="!=" and fv!=rv) or (op==">" and fv>rv) or (op=="<" and fv<rv) or (op=="contains")
        except (ValueError, TypeError):
            met = (op=="contains" and val_str.lower() in value.lower()) or (op=="==" and value==val_str)
        if met:
            self._stop()
            self._soe_lbl.setText(f"Stopped: {name}={value}"); self._soe_lbl.setStyleSheet(f"color:{C['yellow']}")

    def _find_next(self):
        """Jump to next visible row containing the filter text — ≡ CANoe Trace Find (Ctrl+F)."""
        text = self.filter_edit.text().lower()
        if not text: return
        total = self.table.rowCount()
        if total == 0: return
        start = (self._find_idx + 1) % total
        for i in range(total):
            row = (start + i) % total
            if self.table.isRowHidden(row): continue
            texts = [(self.table.item(row, c) or QTableWidgetItem()).text().lower() for c in range(5)]
            if any(text in t for t in texts):
                self.table.selectRow(row)
                self.table.scrollTo(self.table.model().index(row, 0))
                self._find_idx = row; return

    def _export_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export Trace CSV", str(_HERE), "CSV (*.csv)")
        if not path: return
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["Timestamp","Protocol","Channel","Signal/Frame","Value/Decoded"])
            for r in range(self.table.rowCount()):
                if self.table.isRowHidden(r): continue
                w.writerow([(self.table.item(r,c) or QTableWidgetItem()).text() for c in range(5)])

    def _export_asc(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export Trace ASC", str(_HERE), "ASC (*.asc)")
        if not path: return
        with open(path, "w") as f:
            f.write(f"date {datetime.now().strftime('%a %b %d %I:%M:%S %p %Y')}\n")
            f.write("base hex  timestamps absolute\n")
            f.write("no internal events logged\n")
            for r in range(self.table.rowCount()):
                if self.table.isRowHidden(r): continue
                ts = (self.table.item(r,0) or QTableWidgetItem()).text()
                proto = (self.table.item(r,1) or QTableWidgetItem()).text()
                ch = (self.table.item(r,2) or QTableWidgetItem()).text()
                sig = (self.table.item(r,3) or QTableWidgetItem()).text()
                val = (self.table.item(r,4) or QTableWidgetItem()).text()
                if proto in ("CAN","J1939"):
                    f.write(f"   {ts} 1  {sig}  Rx   d 8  {val}\n")
                else:
                    f.write(f"// {ts} [{proto}] {ch}  {sig}: {val}\n")


# ══════════════════════════════════════════════════════════════════
# Tab 3: Signal Monitor
# ══════════════════════════════════════════════════════════════════
_SMW_HMI_TO_NUM = {"IDLE": 0, "NOP": 0, "SET": 1, "RESUME": 2, "CANCEL": 3, "ACCEL": 4, "DECEL": 5}


_OVERRIDE_SOCK = "/tmp/cc_signal_override.sock"


class SignalMonitorWidget(QWidget):
    def __init__(self, uart_path):
        super().__init__(); self._uart_path = uart_path; self._can_bus = None; self._ipc_sock = None
        self._state = {"V":0.0,"A":0.0,"S":0,"B":0,"P":0.0,"T":60.0,"H":"IDLE","D":0,"F":0,"L":0,"R":0,"X":0,"N":0.0,"G":-1,"K":0,"Z":-1,"M":1,"E":1}
        lay = QVBoxLayout(self)
        cr = QHBoxLayout(); self._conn_lbl = mk_label("CAN vcan0 — Opening…",muted=True)
        b = QPushButton("Reconnect"); b.clicked.connect(self._open_can)
        cr.addWidget(self._conn_lbl); cr.addWidget(b); cr.addStretch(); lay.addLayout(cr)

        # ── Quick-send bar (always visible, above scroll) ─────────────────────
        qb = QHBoxLayout()
        qb.addWidget(mk_label("Speed km/h:", muted=True))
        self._qs_spd = QSpinBox(); self._qs_spd.setRange(0, 200); self._qs_spd.setFixedWidth(70)
        self._qs_spd.valueChanged.connect(lambda v: self._set("V", float(v)))
        qb.addWidget(self._qs_spd)
        qb.addWidget(mk_label("RPM:", muted=True))
        self._qs_rpm = QSpinBox(); self._qs_rpm.setRange(0, 8000); self._qs_rpm.setFixedWidth(70)
        self._qs_rpm.valueChanged.connect(lambda v: self._set("N", float(v)))
        qb.addWidget(self._qs_rpm)
        qb.addWidget(mk_label("CC:", muted=True))
        for lbl, v in [("OFF",0),("ON",1)]:
            _b = QPushButton(lbl); _b.setFixedWidth(44)
            _b.clicked.connect(lambda _, x=v: self._set("S", x)); qb.addWidget(_b)
        self._qs_lbl = mk_label("V:0  N:0  S:0", muted=True)
        qb.addWidget(self._qs_lbl); qb.addStretch()
        lay.addLayout(qb)

        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        inner = QWidget(); il = QVBoxLayout(inner)
        il.addWidget(section_label("Speed & Drivetrain"))
        self._slider(il,"Vehicle Speed (V:)","V",0,200,"km/h")
        self._slider(il,"Engine RPM (N:)","N",0,8000,"rpm")
        il.addWidget(section_label("Cruise Control"))
        cc = QGroupBox("CC State (S:)"); cgl = QHBoxLayout(cc)
        for lbl,v in [("OFF",0),("ACTIVE",1),("OVERRIDE",2),("FAULT",3)]:
            b2 = QPushButton(lbl); b2.clicked.connect(lambda _,x=v: self._set("S",x)); cgl.addWidget(b2)
        il.addWidget(cc)
        self._slider(il,"Set Speed (T:)","T",0,200,"km/h")
        il.addWidget(section_label("Vehicle Signals"))
        brow = QHBoxLayout()
        for lbl,k in [("Door","D"),("Fuel Low","F"),("Left","L"),("Right","R"),("High Beam","X"),("Brake","B")]:
            cb = QCheckBox(lbl); cb.toggled.connect(lambda v,key=k: self._set(key,int(v))); brow.addWidget(cb)
        il.addLayout(brow)
        il.addWidget(section_label("Extended"))
        gr = QHBoxLayout(); gr.addWidget(mk_label("Gear:",muted=True))
        for lbl,v in [("Auto",-1),("P",0),("D",1),("N",2),("R",3)]:
            b3 = QPushButton(lbl); b3.setFixedWidth(44); b3.clicked.connect(lambda _,x=v: self._set("G",x)); gr.addWidget(b3)
        gr.addStretch(); il.addLayout(gr)

        il.addWidget(section_label("Signal Force  ≡ CANoe Panel Stimuli / force.py"))
        fg = QGroupBox("Force a signal to a fixed value (overrides normal updates)")
        fgl = QVBoxLayout(fg)
        fr1 = QHBoxLayout(); fr1.addWidget(mk_label("Signal:",muted=True))
        self._force_sig = QComboBox()
        for k,desc in [("V","V: Vehicle Speed km/h"),("N","N: Engine RPM"),("T","T: Set Speed km/h"),
                       ("S","S: CC State 0-4"),("B","B: Brake 0/1"),("F","F: Fuel Low 0/1")]:
            self._force_sig.addItem(desc, k)
        fr1.addWidget(self._force_sig)
        fr1.addWidget(mk_label("Value:",muted=True))
        self._force_val = QLineEdit("0"); self._force_val.setFixedWidth(70)
        fr1.addWidget(self._force_val)
        self._force_btn = colored_btn("Force", C["yellow"]); self._force_btn.clicked.connect(self._force_start)
        self._force_rel = QPushButton("Release");              self._force_rel.clicked.connect(self._force_release)
        self._force_lbl = mk_label("",muted=True)
        fr1.addWidget(self._force_btn); fr1.addWidget(self._force_rel); fr1.addWidget(self._force_lbl)
        fr1.addStretch(); fgl.addLayout(fr1); il.addWidget(fg)
        self._force_timer = QTimer(); self._force_timer.timeout.connect(self._force_tick)
        self._force_active = False

        il.addWidget(section_label("Signal Groups  ≡ CANape Measurement Groups"))
        sg_row = QHBoxLayout()
        self._preset_combo = QComboBox(); self._preset_combo.setFixedWidth(130)
        self._preset_combo.addItems(["(select preset)", "Drivetrain", "CC Performance", "Thermal", "All Signals"])
        b_preset_load = QPushButton("Load"); b_preset_load.setFixedWidth(44); b_preset_load.clicked.connect(self._load_preset)
        b_preset_save = QPushButton("Save"); b_preset_save.setFixedWidth(44); b_preset_save.clicked.connect(self._save_preset)
        sg_row.addWidget(self._preset_combo); sg_row.addWidget(b_preset_load); sg_row.addWidget(b_preset_save); sg_row.addStretch()
        il.addLayout(sg_row)

        il.addWidget(section_label("Live Readback  ≡ CANoe Signal Monitor (ECU → Tester)"))
        self._live_table = QTableWidget(0,3)
        self._live_table.setHorizontalHeaderLabels(["Signal","Live Value","Updated"])
        self._live_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self._live_table.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch)
        self._live_table.verticalHeader().setVisible(False)
        self._live_table.verticalHeader().setDefaultSectionSize(20)
        self._live_table.setMaximumHeight(160)
        il.addWidget(self._live_table)
        self._live_rows = {}  # signal_key → row_index

        il.addWidget(section_label("Trend / Oscilloscope  ≡ CANape Measurement Window"))
        self._osc = OscilloscopeWidget()
        # Combo to pick which signals to plot (up to 4)
        osc_hdr = QHBoxLayout()
        self._osc_sigs = {}  # key → bool (plotted)
        for key, label in [("V","Speed km/h"),("N","RPM"),("T","SetSpeed"),("P","PID out %")]:
            cb = QCheckBox(label); cb.setChecked(key in ("V","N"))
            self._osc_sigs[key] = cb; osc_hdr.addWidget(cb)
        osc_hdr.addStretch()
        self._osc_yauto = QCheckBox("Auto Y"); self._osc_yauto.setChecked(True)
        self._osc_ymin = QDoubleSpinBox(); self._osc_ymin.setRange(-10000, 10000); self._osc_ymin.setValue(-10); self._osc_ymin.setFixedWidth(72); self._osc_ymin.setEnabled(False)
        self._osc_ymax = QDoubleSpinBox(); self._osc_ymax.setRange(-10000, 10000); self._osc_ymax.setValue(220); self._osc_ymax.setFixedWidth(72); self._osc_ymax.setEnabled(False)
        def _osc_y_toggle(checked):
            self._osc_ymin.setEnabled(not checked); self._osc_ymax.setEnabled(not checked)
            if checked: self._osc.clear_y_range()
            else: self._osc.set_y_range(self._osc_ymin.value(), self._osc_ymax.value())
        self._osc_yauto.toggled.connect(_osc_y_toggle)
        self._osc_ymin.valueChanged.connect(lambda _: self._osc.set_y_range(self._osc_ymin.value(), self._osc_ymax.value()) if not self._osc_yauto.isChecked() else None)
        self._osc_ymax.valueChanged.connect(lambda _: self._osc.set_y_range(self._osc_ymin.value(), self._osc_ymax.value()) if not self._osc_yauto.isChecked() else None)
        osc_hdr.addWidget(mk_label("Y:",muted=True)); osc_hdr.addWidget(self._osc_ymin)
        osc_hdr.addWidget(mk_label("–",muted=True)); osc_hdr.addWidget(self._osc_ymax)
        osc_hdr.addWidget(self._osc_yauto)
        b_osc_clear = QPushButton("Clear"); b_osc_clear.setFixedWidth(60)
        b_osc_clear.clicked.connect(lambda: (self._osc._signals.clear(), self._osc._colors.clear(),
                                              setattr(self._osc,'_cidx',0), setattr(self._osc,'_t0_ms',None)))
        osc_hdr.addWidget(b_osc_clear)
        il.addLayout(osc_hdr)
        il.addWidget(self._osc)

        il.addWidget(section_label("Statistics  ≡ CANape Statistics Window"))
        self._stats_table = QTableWidget(0, 7)
        self._stats_table.setHorizontalHeaderLabels(["Signal","Current","Min","Max","Mean","Std Dev","Alert"])
        self._stats_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self._stats_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self._stats_table.verticalHeader().setVisible(False)
        self._stats_table.verticalHeader().setDefaultSectionSize(22)
        self._stats_table.setMaximumHeight(160)
        il.addWidget(self._stats_table)
        self._stats  = {}   # signal_key → {min, max, sum, sum2, count, row}
        self._alerts = {}   # signal_key → (lo, hi)

        al = QHBoxLayout(); al.addWidget(mk_label("Alert threshold:", muted=True))
        self._alert_sig = QComboBox()
        for k, desc in [("V","V: Speed"),("N","N: RPM"),("T","T: SetSpeed"),("S","S: CC State")]:
            self._alert_sig.addItem(desc, k)
        self._alert_lo = QDoubleSpinBox(); self._alert_lo.setRange(-9999, 9999); self._alert_lo.setValue(0); self._alert_lo.setFixedWidth(72)
        self._alert_hi = QDoubleSpinBox(); self._alert_hi.setRange(-9999, 9999); self._alert_hi.setValue(200); self._alert_hi.setFixedWidth(72)
        b_set_alert = QPushButton("Set Alert"); b_set_alert.clicked.connect(self._set_alert)
        b_clr_alert = QPushButton("Clear Alerts"); b_clr_alert.clicked.connect(lambda: self._alerts.clear())
        al.addWidget(self._alert_sig); al.addWidget(mk_label("lo:", muted=True)); al.addWidget(self._alert_lo)
        al.addWidget(mk_label("hi:", muted=True)); al.addWidget(self._alert_hi)
        al.addWidget(b_set_alert); al.addWidget(b_clr_alert); al.addStretch()
        il.addLayout(al)

        il.addStretch()
        scroll.setWidget(inner); lay.addWidget(scroll)
        self._hb = QTimer(); self._hb.timeout.connect(self._send_can); self._hb.start(500); self._open_can()
        self._mon_thread = UartMonitorThread(self._uart_path)
        self._mon_thread.values_updated.connect(self._update_live)
        self._mon_thread.start()

    def _slider(self, layout, label, key, mn, mx, unit):
        row = QHBoxLayout(); row.addWidget(mk_label(label, muted=True), 1)
        sl = QSlider(Qt.Horizontal); sl.setRange(mn, mx)
        sp = QSpinBox(); sp.setRange(mn, mx); sp.setFixedWidth(70)
        sp.setSuffix(f" {unit}")
        # Spinbox → state (primary input method, works without dragging)
        sp.valueChanged.connect(lambda v, k=key: self._set(k, float(v)))
        # Slider → spinbox (keeps them in sync when slider is used)
        sl.valueChanged.connect(lambda v: sp.setValue(v))
        # Spinbox → slider (keeps them in sync when spinbox is used)
        sp.valueChanged.connect(lambda v: sl.setValue(v))
        row.addWidget(sl, 3); row.addWidget(sp); layout.addLayout(row)

    def on_bus_config_changed(self, cfg: dict):
        """Called by workbench when the Network Setup tab applies a new bus config."""
        self._open_can()
        # Drop IPC socket so next send reconnects to the (possibly new) override socket
        if self._ipc_sock is not None:
            try: self._ipc_sock.close()
            except Exception: pass
            self._ipc_sock = None

    def _open_can(self):
        ch = _BUS_CFG.get("can_channel", "vcan0")
        try:
            import can as _can
            if self._can_bus is not None:
                try: self._can_bus.shutdown()
                except Exception: pass
            self._can_bus = _can.Bus(channel=ch, bustype="socketcan")
            self._conn_lbl.setText(f"CAN {ch} — Active"); self._conn_lbl.setStyleSheet(f"color:{C['green']}")
        except Exception as e:
            self._conn_lbl.setText(f"CAN {ch} — {e}"); self._conn_lbl.setStyleSheet(f"color:{C['red']}")
            self._can_bus = None

    def _connect_ipc(self):
        sock_path = _BUS_CFG.get("override_sock", _OVERRIDE_SOCK)
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(0.5)
            s.connect(sock_path)
            s.settimeout(None)
            self._ipc_sock = s
        except Exception:
            self._ipc_sock = None

    def _send_override(self, signals: dict):
        """Inject signal values into bridge simulation drivers via IPC (CANoe PutSignal equivalent).
        The source node driver picks up the values and transmits them in its next CAN cycle."""
        if self._ipc_sock is None:
            self._connect_ipc()
            if self._ipc_sock is None:
                return
        try:
            self._ipc_sock.sendall((json.dumps(signals) + "\n").encode())
        except Exception:
            self._ipc_sock = None

    def _set(self, key, val):
        self._state[key] = val; self._send_can()

    def _force_start(self):
        try:
            key = self._force_sig.currentData()
            val = float(self._force_val.text())
            self._state[key] = val
            self._force_active = True
            self._force_timer.start(200)
            self._force_lbl.setText(f"Forcing {key}={val}"); self._force_lbl.setStyleSheet(f"color:{C['yellow']}")
        except ValueError:
            self._force_lbl.setText("Invalid value"); self._force_lbl.setStyleSheet(f"color:{C['red']}")

    def _force_tick(self):
        if self._force_active:
            try:
                key = self._force_sig.currentData()
                val = float(self._force_val.text())
                self._state[key] = val
            except ValueError:
                pass
            self._send_can()

    def _force_release(self):
        self._force_active = False
        self._force_timer.stop()
        self._force_lbl.setText("Released"); self._force_lbl.setStyleSheet(f"color:{C['muted']}")

    def _set_alert(self):
        k = self._alert_sig.currentData()
        self._alerts[k] = (self._alert_lo.value(), self._alert_hi.value())

    _PRESETS = {
        "Drivetrain":     ["V","N","G","M"],
        "CC Performance": ["V","T","P","S","B"],
        "Thermal":        ["T","E"],
        "All Signals":    ["V","N","T","P","S","B","D","F","L","R","X","H","G","M","E"],
    }

    def _load_preset(self):
        name = self._preset_combo.currentText()
        keys = self._PRESETS.get(name)
        if not keys: return
        for key, cb in self._osc_sigs.items():
            cb.setChecked(key in keys)

    def _save_preset(self):
        name = self._preset_combo.currentText()
        if name.startswith("(") or not name: return
        active = [k for k, cb in self._osc_sigs.items() if cb.isChecked()]
        self._PRESETS[name] = active

    def _update_live(self, vals: dict):
        SIG_LABELS = {"V":"V: Speed km/h","N":"N: RPM","T":"T: SetSpeed km/h","S":"S: CC State",
                      "B":"B: Brake","D":"D: Door","F":"F: Fuel Low","L":"L: Left Turn","R":"R: Right Turn",
                      "X":"X: High Beam","H":"H: CC HMI","K":"K: Telltale Mask","Q":"Q: DTC Active"}
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        for k, v in vals.items():
            if k not in self._live_rows:
                row = self._live_table.rowCount(); self._live_table.insertRow(row)
                label = SIG_LABELS.get(k, k)
                self._live_table.setItem(row,0,QTableWidgetItem(label))
                self._live_table.setItem(row,1,QTableWidgetItem(v))
                ti = QTableWidgetItem(ts); ti.setForeground(QColor(C["muted"])); self._live_table.setItem(row,2,ti)
                self._live_rows[k] = row
            else:
                row = self._live_rows[k]
                vi = QTableWidgetItem(v); vi.setForeground(QColor(C["accent"])); self._live_table.setItem(row,1,vi)
                ti = QTableWidgetItem(ts); ti.setForeground(QColor(C["muted"])); self._live_table.setItem(row,2,ti)
            # Feed oscilloscope for checked signals that have numeric values
            if self._osc_sigs.get(k, QCheckBox()).isChecked():
                try: self._osc.add_sample(SIG_LABELS.get(k,k), float(v))
                except (ValueError, TypeError): pass
            # Statistics + threshold alerts
            try:
                fv = float(v)
                if k not in self._stats:
                    nr = self._stats_table.rowCount(); self._stats_table.insertRow(nr)
                    self._stats_table.setItem(nr, 0, QTableWidgetItem(SIG_LABELS.get(k, k)))
                    for col in range(1, 7): self._stats_table.setItem(nr, col, QTableWidgetItem("—"))
                    self._stats[k] = {"min": fv, "max": fv, "sum": fv, "sum2": fv*fv, "count": 1, "row": nr}
                else:
                    s = self._stats[k]
                    s["min"] = min(s["min"], fv); s["max"] = max(s["max"], fv)
                    s["sum"] += fv; s["sum2"] += fv*fv; s["count"] += 1
                    mean = s["sum"] / s["count"]
                    stddev = max(0.0, s["sum2"]/s["count"] - mean*mean) ** 0.5
                    sr = s["row"]
                    for col, val_str in enumerate([f"{fv:.3g}", f"{s['min']:.3g}", f"{s['max']:.3g}", f"{mean:.3g}", f"{stddev:.3g}"], 1):
                        self._stats_table.setItem(sr, col, QTableWidgetItem(val_str))
                    alert_hit = k in self._alerts and (fv < self._alerts[k][0] or fv > self._alerts[k][1])
                    bg = QColor(C["red"] + "55") if alert_hit else QColor("transparent")
                    for col in range(7):
                        ci = self._stats_table.item(sr, col)
                        if ci: ci.setBackground(bg)
                    self._stats_table.setItem(sr, 6, QTableWidgetItem("⚠" if alert_hit else ""))
                    lr = self._live_rows.get(k)
                    if lr is not None:
                        li = self._live_table.item(lr, 1)
                        if li: li.setBackground(QColor(C["red"] + "44") if alert_hit else QColor("transparent"))
            except (ValueError, TypeError): pass

    def _send_can(self):
        """Transmit IC signals following the CANoe signal-injection model:

        HeadUnit-owned messages (workbench IS the HeadUnit, --no-headunit by default):
          - CC_HMI  (500): CC_HMI_Command — direct CAN, no competing sender
          - IC_HMI_Status (560): D/F/L/R/X/M/E/Z — direct CAN, no competing sender

        BodyControl/SteeringController-owned signals (source node runs in bridge):
          - V/B → BodyControlDriver   via SignalOverrideServer IPC
          - A   → SteeringControllerDriver via IPC
          - N/G/K → BodyControlDriver IC_Extended via IPC
          The source node driver picks up these values and transmits them on its next 10ms cycle.
          This matches CANoe PutSignal() — one transmitter per message, no race."""
        st = self._state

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
                    500: {"CC_HMI_Command": _SMW_HMI_TO_NUM.get(str(st["H"]), 0)},
                    560: {"DoorOpen": st["D"], "FuelLow": st["F"], "LeftTurn": st["L"],
                          "RightTurn": st["R"], "HighBeam": st["X"], "MusicOn": st["M"],
                          "EcoOn": st["E"],
                          "NavMode": 15 if int(st["Z"]) < 0 else int(st["Z"])},
                }
                for msg_id, sig_vals in _hmi_msgs.items():
                    msg_obj = db.get(msg_id)
                    if msg_obj is None: continue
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

        self._qs_lbl.setText(f"V:{st['V']:.0f}  N:{st['N']:.0f}  S:{st['S']}")


# ══════════════════════════════════════════════════════════════════
# Tab 4: Diagnostics  ≡ CANoe Diagnostics + DiagRA
# ══════════════════════════════════════════════════════════════════
class DiagnosticsWidget(QWidget):
    def __init__(self):
        super().__init__(); self._sock = None
        lay = QHBoxLayout(self)
        left = QWidget(); ll = QVBoxLayout(left); left.setFixedWidth(360)
        ll.addWidget(section_label("UDS Connection  ≡ Diagnostic Tester"))
        cr = QHBoxLayout()
        self.host_e = QLineEdit("127.0.0.1"); self.host_e.setFixedWidth(120)
        self.port_e = QLineEdit("14229"); self.port_e.setFixedWidth(60)
        b_conn = colored_btn("Connect", C["accent"]); b_conn.clicked.connect(self._connect)
        self._conn_lbl = mk_label("Disconnected",muted=True)
        cr.addWidget(QLabel("Host:")); cr.addWidget(self.host_e); cr.addWidget(QLabel(":")); cr.addWidget(self.port_e); cr.addWidget(b_conn)
        ll.addLayout(cr); ll.addWidget(self._conn_lbl)

        # ISO-TP transport mode toggle ≡ CANoe Diagnostic Transport Layer
        tp_row = QHBoxLayout()
        self._isotp_cb = QCheckBox("ISO-TP over CAN (vcan0)"); self._isotp_cb.setToolTip(
            "Route UDS through opensdv.protocols.isotp.IsoTpEndpoint instead of raw TCP.\n"
            "Requires vcan0 (SocketCAN) + python-can.")
        self._isotp_lbl = mk_label("Transport: raw TCP :14229", muted=True)
        self._isotp_cb.toggled.connect(self._isotp_toggled)
        tp_row.addWidget(self._isotp_cb); tp_row.addWidget(self._isotp_lbl); tp_row.addStretch()
        ll.addLayout(tp_row)
        self._isotp_ep = None   # IsoTpEndpoint when active

        ll.addWidget(section_label("Session Control  ≡ Diagnostic Session"))
        sr = QHBoxLayout()
        self._sess_lbl = mk_label("Session: Default (01)", muted=True)
        _sess_names = {0x01:"Default (01)", 0x02:"Programming (02)", 0x03:"Extended (03)"}
        for lbl,c in [("Default",0x01),("Extended",0x03),("Programming",0x02)]:
            b = QPushButton(lbl); b.setFixedHeight(26)
            b.clicked.connect(lambda _, x=c, n=_sess_names[c]: (self._send_uds(bytes([0x10,x])), self._sess_lbl.setText(f"Session: {n}"), self._sess_lbl.setStyleSheet(f"color:{C['green']}")))
            sr.addWidget(b)
        ll.addLayout(sr); ll.addWidget(self._sess_lbl)

        ll.addWidget(section_label("ECU Reset  ≡ SID 11"))
        rst_r = QHBoxLayout()
        for lbl, sub in [("11 01 Hard Reset", 0x01), ("11 02 Key Off/On", 0x02), ("11 03 Soft Reset", 0x03)]:
            b = QPushButton(lbl); b.setFixedHeight(26); b.clicked.connect(lambda _, s=sub: self._send_uds(bytes([0x11, s]))); rst_r.addWidget(b)
        rst_r.addStretch(); ll.addLayout(rst_r)

        ll.addWidget(section_label("Security Access"))
        secr = QHBoxLayout()
        b_seed = QPushButton("Request Seed"); b_seed.clicked.connect(lambda: self._send_uds(bytes([0x27,0x01])))
        b_key  = QPushButton("Send Key 0x496E"); b_key.clicked.connect(lambda: self._send_uds(bytes([0x27,0x02,0x49,0x6E])))
        secr.addWidget(b_seed); secr.addWidget(b_key); ll.addLayout(secr)

        ll.addWidget(section_label("Communication Control  ≡ SID 28"))
        comm_r = QHBoxLayout()
        b_cc_dis = QPushButton("28 01 Disable Tx"); b_cc_dis.clicked.connect(lambda: self._send_uds(bytes([0x28,0x01,0x01])))
        b_cc_ena = QPushButton("28 03 Enable All"); b_cc_ena.clicked.connect(lambda: self._send_uds(bytes([0x28,0x03,0x01])))
        comm_r.addWidget(b_cc_dis); comm_r.addWidget(b_cc_ena); comm_r.addStretch(); ll.addLayout(comm_r)

        ll.addWidget(section_label("Control DTC Setting  ≡ SID 85"))
        dtcset_r = QHBoxLayout()
        b_dtcset_on  = colored_btn("85 01 Enable DTCs",  C["green"]); b_dtcset_on.clicked.connect(lambda: self._send_uds(bytes([0x85,0x01])))
        b_dtcset_off = colored_btn("85 02 Disable DTCs", C["yellow"]); b_dtcset_off.clicked.connect(lambda: self._send_uds(bytes([0x85,0x02])))
        dtcset_r.addWidget(b_dtcset_on); dtcset_r.addWidget(b_dtcset_off); dtcset_r.addStretch(); ll.addLayout(dtcset_r)

        ll.addWidget(section_label("Write DID  ≡ DID Write (SID 2E)"))
        wr = QHBoxLayout(); self._wdid_e = QLineEdit("DA00"); self._wdid_e.setFixedWidth(60)
        self._wdid_val_e = QLineEdit("00"); self._wdid_val_e.setFixedWidth(100)
        self._wdid_val_e.setPlaceholderText("hex bytes e.g. 01")
        b_wdid = colored_btn("Write", C["purple"]); b_wdid.clicked.connect(self._write_did)
        wr.addWidget(QLabel("DID:")); wr.addWidget(self._wdid_e)
        wr.addWidget(QLabel("Data:")); wr.addWidget(self._wdid_val_e); wr.addWidget(b_wdid); wr.addStretch()
        ll.addLayout(wr)

        ll.addWidget(section_label("Read DID  ≡ DID Browser (ODX-driven)"))
        self.did_combo = QComboBox()
        self._dids = _load_odx_dids()
        self._populate_did_combo()
        did_row = QHBoxLayout()
        b_reload_odx = QPushButton("Reload ODX"); b_reload_odx.setFixedWidth(90)
        b_reload_odx.clicked.connect(self._reload_odx)
        did_row.addWidget(self.did_combo, 1); did_row.addWidget(b_reload_odx)
        ll.addLayout(did_row)
        b_read = QPushButton("Read DID"); b_read.clicked.connect(self._read_did); ll.addWidget(b_read)
        custom_r = QHBoxLayout(); self.did_e = QLineEdit("F190"); self.did_e.setFixedWidth(70)
        b_custom = QPushButton("Read Custom"); b_custom.clicked.connect(self._read_custom)
        custom_r.addWidget(QLabel("DID:")); custom_r.addWidget(self.did_e); custom_r.addWidget(b_custom)
        ll.addLayout(custom_r)

        ll.addWidget(section_label("ECU Info"))
        er = QHBoxLayout()
        for lbl,did in [("VIN",0xF190),("Serial",0xF18C),("SW Ver",0xF195)]:
            b = QPushButton(lbl); b.setFixedHeight(26); b.clicked.connect(lambda _,d=did: self._send_uds(bytes([0x22,d>>8,d&0xFF]))); er.addWidget(b)
        ll.addLayout(er)

        ll.addWidget(section_label("DTC Management  ≡ Fault Memory"))
        dr = QHBoxLayout()
        b_rd = colored_btn("Read DTC",C["yellow"]); b_rd.clicked.connect(self._read_dtc)
        b_snap = QPushButton("Read Snapshot"); b_snap.clicked.connect(lambda: self._send_uds(bytes([0x19,0x09,0xFF,0x00])))
        b_clr = colored_btn("Clear DTC",C["red"]); b_clr.clicked.connect(self._clear_dtc)
        for b in [b_rd,b_snap,b_clr]: dr.addWidget(b)
        ll.addLayout(dr)

        ll.addWidget(section_label("Routine Control"))
        b_self = QPushButton("Self Test (0x0203)"); b_self.clicked.connect(lambda: self._send_uds(bytes([0x31,0x01,0x02,0x03]))); ll.addWidget(b_self)
        b_tp = QPushButton("TesterPresent"); b_tp.clicked.connect(lambda: self._send_uds(bytes([0x3E,0x00]))); ll.addWidget(b_tp)

        ll.addWidget(section_label("Fault Injection  ≡ Error Simulation"))
        fi = QHBoxLayout()
        for lbl,did_val in [("P0001 CC",bytes([0x2E,0xDA,0x03,0x03])),("P0003 Brake",bytes([0x2E,0xDA,0x00,0x03])),("ECU Reset",bytes([0x11,0x01]))]:
            b = QPushButton(lbl); b.setFixedHeight(26); b.clicked.connect(lambda _,p=did_val: self._send_uds(p)); fi.addWidget(b)
        ll.addLayout(fi)

        ll.addWidget(section_label("Flash Programming  ≡ SID 34/36/37  RequestDownload / TransferData / Exit"))
        fp1 = QHBoxLayout(); self._fp_addr_e = QLineEdit("0x08000000"); self._fp_addr_e.setFixedWidth(100)
        self._fp_len_e  = QLineEdit("0x10000"); self._fp_len_e.setFixedWidth(70)
        b_fp_req = colored_btn("SID 34 RequestDownload", C["purple"]); b_fp_req.clicked.connect(self._flash_req_download)
        b_fp_exit = QPushButton("SID 37 Exit"); b_fp_exit.clicked.connect(lambda: self._send_uds(bytes([0x37])))
        fp1.addWidget(QLabel("Addr:")); fp1.addWidget(self._fp_addr_e)
        fp1.addWidget(QLabel("Len:")); fp1.addWidget(self._fp_len_e)
        fp1.addWidget(b_fp_req); fp1.addWidget(b_fp_exit); fp1.addStretch(); ll.addLayout(fp1)
        fp2 = QHBoxLayout(); self._fp_data_e = QLineEdit(); self._fp_data_e.setPlaceholderText("hex data for SID 36 TransferData …")
        b_fp_xfer = colored_btn("SID 36 TransferData", C["accent"]); b_fp_xfer.clicked.connect(self._flash_transfer)
        fp2.addWidget(self._fp_data_e, 1); fp2.addWidget(b_fp_xfer); ll.addLayout(fp2)

        ll.addStretch()
        lay.addWidget(left)

        right = QWidget(); rl = QVBoxLayout(right)
        rl.addWidget(section_label("Response Log  ≡ CANoe Diagnostic Console"))
        self.resp_log = QPlainTextEdit(); self.resp_log.setReadOnly(True); self.resp_log.setMaximumHeight(240)
        rl.addWidget(self.resp_log)
        rl.addWidget(section_label("Active DTCs  ≡ Fault Memory Table"))
        self.dtc_table = QTableWidget(0,4)
        self.dtc_table.setHorizontalHeaderLabels(["Code","Description","Status","Time"])
        self.dtc_table.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch)
        self.dtc_table.verticalHeader().setVisible(False)
        self.dtc_table.verticalHeader().setDefaultSectionSize(22)
        rl.addWidget(self.dtc_table)
        rl.addWidget(section_label("ECU State  (Status API :8766)"))
        self.ecu_table = QTableWidget(0,2)
        self.ecu_table.setHorizontalHeaderLabels(["Signal","Value"])
        self.ecu_table.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch)
        self.ecu_table.verticalHeader().setVisible(False)
        self.ecu_table.verticalHeader().setDefaultSectionSize(20)
        self.ecu_table.setMaximumHeight(200)
        rl.addWidget(self.ecu_table)
        lay.addWidget(right,1)
        self._poll_timer = QTimer(); self._poll_timer.timeout.connect(self._poll_api); self._poll_timer.start(1000)

    def _isotp_toggled(self, checked: bool):
        if checked:
            try:
                sys.path.insert(0, str(_PROJ))
                from opensdv.protocols.isotp import IsoTpEndpoint
                # Standard OBD/UDS addresses: tester=0x7DF → ECU=0x7E0, response=0x7E8
                self._isotp_ep = IsoTpEndpoint(channel="vcan0", tx_id=0x7DF, rx_id=0x7E8)
                self._isotp_lbl.setText("Transport: ISO-TP  vcan0  tx=0x7DF rx=0x7E8")
                self._isotp_lbl.setStyleSheet(f"color:{C['green']}")
                self._log("[ISO-TP] transport active  (vcan0  tx=0x7DF  rx=0x7E8)")
            except ImportError as e:
                self._isotp_cb.setChecked(False)
                self._isotp_lbl.setText(f"ISO-TP: {e}"); self._isotp_lbl.setStyleSheet(f"color:{C['yellow']}")
            except Exception as e:
                self._isotp_cb.setChecked(False)
                self._isotp_lbl.setText(f"ISO-TP error: {e}"); self._isotp_lbl.setStyleSheet(f"color:{C['red']}")
        else:
            self._isotp_ep = None
            self._isotp_lbl.setText("Transport: raw TCP :14229"); self._isotp_lbl.setStyleSheet(f"color:{C['muted']}")
            self._log("[ISO-TP] transport disabled — raw TCP :14229")

    def _connect(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(3.0)  # must be set BEFORE connect, not after
            s.connect((self.host_e.text().strip(), int(self.port_e.text().strip())))
            self._sock = s; self._conn_lbl.setText("Connected"); self._conn_lbl.setStyleSheet(f"color:{C['green']}")
            self._log("[UDS] Connected")
        except Exception as e:
            self._conn_lbl.setText(f"Failed: {e}"); self._conn_lbl.setStyleSheet(f"color:{C['red']}"); self._sock = None

    def _send_uds(self, pdu: bytes, done: "callable[[bytes], None] | None" = None) -> None:
        """Fire-and-forget UDS send — runs in a background thread (never blocks the UI).
        Qt equivalent of BackgroundWorker.RunWorkerAsync(): done(resp) is called on the
        main thread via QTimer.singleShot(0) when the response arrives."""
        def _work():
            resp = self._send_uds_sync(pdu)
            if done:
                QTimer.singleShot(0, lambda: done(resp))
        threading.Thread(target=_work, daemon=True).start()

    def _send_uds_sync(self, pdu: bytes) -> bytes:
        """Blocking UDS send — only called from worker threads, never from the UI thread."""
        # ISO-TP path: use IsoTpEndpoint over vcan0 when toggled on
        if self._isotp_cb.isChecked() and self._isotp_ep:
            try:
                self._log(f"[REQ/ISO-TP]  {pdu.hex().upper()}  ({decode_uds(pdu)})")
                self._isotp_ep.send(pdu)
                resp = self._isotp_ep.recv(timeout=2.0)
                self._log(f"[RESP/ISO-TP] {resp.hex().upper()}  ({decode_uds(resp)})"); return resp
            except Exception as e:
                self._log(f"[ISO-TP ERR] {e}"); return b""
        # Raw TCP path (default)
        if not self._sock: self._connect()
        if not self._sock: self._log("[UDS] Not connected"); return b""
        try:
            self._sock.sendall(struct.pack(">H", len(pdu)) + pdu)
            self._log(f"[REQ]  {pdu.hex().upper()}  ({decode_uds(pdu)})")
            hdr = self._sock.recv(2)
            if len(hdr) < 2: return b""
            rlen = struct.unpack(">H", hdr)[0]
            resp = self._sock.recv(rlen)
            self._log(f"[RESP] {resp.hex().upper()}  ({decode_uds(resp)})"); return resp
        except Exception as e:
            self._log(f"[ERR] {e}"); self._sock = None; return b""

    def _log(self, text):
        self.resp_log.appendPlainText(f"{datetime.now().strftime('%H:%M:%S.%f')[:-3]}  {text}")

    def _populate_did_combo(self) -> None:
        self.did_combo.clear()
        for did_id, did_name in sorted(self._dids.items()):
            self.did_combo.addItem(f"0x{did_id:04X}  {did_name}", did_id)
        if self.did_combo.count() == 0:
            for did_id, did_name in [(0xF190, "VIN"), (0xF101, "SW Version"), (0xDA11, "SecOC counters")]:
                self.did_combo.addItem(f"0x{did_id:04X}  {did_name}", did_id)

    def _reload_odx(self) -> None:
        self._dids = _load_odx_dids()
        self._populate_did_combo()
        self._log(f"[ODX] Reloaded — {len(self._dids)} DIDs")

    def _flash_req_download(self):
        try:
            addr = int(self._fp_addr_e.text().strip(), 0)
            length = int(self._fp_len_e.text().strip(), 0)
            # SID 34: 00 44 (mem addr 4B + len 4B = compression/encryp 0x00, addrLen 0x44)
            pdu = bytes([0x34, 0x00, 0x44]) + addr.to_bytes(4, 'big') + length.to_bytes(4, 'big')
            self._send_uds(pdu)
        except (ValueError, TypeError) as e:
            self._log(f"[Flash] RequestDownload: {e}")

    def _flash_transfer(self):
        try:
            data = bytes.fromhex(self._fp_data_e.text().strip().replace(" ",""))
            self._send_uds(bytes([0x36, 0x01]) + data)   # block seq 0x01
        except (ValueError, TypeError) as e:
            self._log(f"[Flash] TransferData: {e}")

    def _write_did(self):
        try:
            did = int(self._wdid_e.text().strip(), 16)
            data = bytes.fromhex(self._wdid_val_e.text().strip().replace(" ",""))
            self._send_uds(bytes([0x2E, did>>8, did&0xFF]) + data)
        except (ValueError, TypeError) as e:
            self._log(f"[ERR] Write DID: {e}")

    def _read_did(self):
        did = self.did_combo.currentData()
        self._send_uds(bytes([0x22, did >> 8, did & 0xFF]))

    def _read_custom(self):
        try: did = int(self.did_e.text().strip(), 16); self._send_uds(bytes([0x22, did>>8, did&0xFF]))
        except: self._log("[ERR] Invalid DID (hex)")

    def _read_dtc(self):
        self.dtc_table.setRowCount(0)
        self._send_uds(bytes([0x19, 0x02, 0xFF]), done=self._populate_dtc_table)

    def _populate_dtc_table(self, resp: bytes):
        if len(resp) >= 3 and resp[0] == 0x59:
            i = 3
            while i + 3 <= len(resp):
                raw_code = (resp[i]<<16)|(resp[i+1]<<8)|resp[i+2]
                status = resp[i+3] if i+3 < len(resp) else 0
                code_str = _dtc_code_str(raw_code)
                desc = _DTC_DESCS.get(code_str, f"0x{raw_code:06X}")
                status_bits = []
                if status & 0x01: status_bits.append("testFailed")
                if status & 0x08: status_bits.append("confirmedDTC")
                if status & 0x20: status_bits.append("testNotCompletedThisCycle")
                status_str = ", ".join(status_bits) or f"0x{status:02X}"
                row = self.dtc_table.rowCount(); self.dtc_table.insertRow(row)
                ci = QTableWidgetItem(code_str); ci.setForeground(QColor(C["red"]))
                self.dtc_table.setItem(row,0,ci)
                self.dtc_table.setItem(row,1,QTableWidgetItem(desc))
                si = QTableWidgetItem(status_str); si.setForeground(QColor(C["yellow"]))
                self.dtc_table.setItem(row,2,si)
                self.dtc_table.setItem(row,3,QTableWidgetItem(datetime.now().strftime("%H:%M:%S")))
                i += 4

    def _clear_dtc(self):
        self.dtc_table.setRowCount(0); self._send_uds(bytes([0x14, 0xFF, 0xFF, 0xFF]))

    def _poll_api(self):
        def _t():
            for endpoint, table, key in [("/ecu", self.ecu_table, None), ("/dtcs", None, None)]:
                try:
                    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    s.settimeout(0.5); s.connect(("127.0.0.1",8766))
                    s.sendall(f"GET {endpoint} HTTP/1.0\r\n\r\n".encode())
                    resp = b""
                    while True:
                        c = s.recv(1024)
                        if not c: break
                        resp += c
                    s.close()
                    body = resp.split(b"\r\n\r\n",1)[-1]
                    data = json.loads(body)
                    if endpoint == "/ecu":
                        self.ecu_table.setRowCount(0)
                        for k,v in data.items():
                            row = self.ecu_table.rowCount(); self.ecu_table.insertRow(row)
                            self.ecu_table.setItem(row,0,QTableWidgetItem(k))
                            vi = QTableWidgetItem(str(v)); vi.setForeground(QColor(C["accent"]))
                            self.ecu_table.setItem(row,1,vi)
                except Exception: pass
        threading.Thread(target=_t, daemon=True).start()


# ══════════════════════════════════════════════════════════════════
# Tab 5: Protocol Monitor  ≡ SOME/IP + XCP + OBD-II + DoIP
# ══════════════════════════════════════════════════════════════════
class ProtocolMonitorWidget(QWidget):
    daq_value_received = pyqtSignal(str, str)

    def __init__(self):
        super().__init__()
        self._daq_recv_running = False
        self._daq_recv_sock = None
        self._a2l_scaling: dict[str, tuple[float, float, str]] = _load_a2l_scaling()
        lay = QVBoxLayout(self)
        split = QSplitter(Qt.Vertical)

        # SOME/IP
        sg = QGroupBox("SOME/IP  — Service 0xCC01  (getCCStatus / CCStatusEvent)  ≡ AUTOSAR Adaptive")
        sgl = QVBoxLayout(sg); sbr = QHBoxLayout()
        b_sub = colored_btn("Subscribe Events", C["purple"]); b_sub.clicked.connect(self._subscribe)
        b_call = colored_btn("getCCStatus", C["purple"]); b_call.clicked.connect(self._call_getccs)
        b_on = colored_btn("CC On (cmd=1)", C["green"]); b_on.clicked.connect(lambda: self._set_cc(1))
        b_off = colored_btn("CC Off (cmd=0)", C["red"]); b_off.clicked.connect(lambda: self._set_cc(0))
        b_sd = colored_btn("SD Find Service", C["cyan"]); b_sd.clicked.connect(self._someip_sd_find)
        for b in [b_sub,b_call,b_on,b_off,b_sd]: sbr.addWidget(b)
        sbr.addStretch(); sgl.addLayout(sbr)
        self.someip_log = QPlainTextEdit(); self.someip_log.setReadOnly(True); self.someip_log.setMaximumHeight(70)
        sgl.addWidget(self.someip_log)
        # Structured SOME/IP event table ≡ CANoe Protocol Analyzer decoded events
        sgl.addWidget(mk_label("Events  ≡ SOME/IP decoded event monitor (Service / Method / Type / Payload)", muted=True))
        self._someip_events = QTableWidget(0, 5)
        self._someip_events.setHorizontalHeaderLabels(["Time","Service","Method","Type","Payload (hex)"])
        self._someip_events.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self._someip_events.verticalHeader().setVisible(False)
        self._someip_events.verticalHeader().setDefaultSectionSize(20)
        self._someip_events.setMaximumHeight(90)
        b_someip_clear = QPushButton("Clear Events"); b_someip_clear.setFixedWidth(90)
        b_someip_clear.clicked.connect(self._someip_events.setRowCount)
        sgl.addWidget(self._someip_events); sgl.addWidget(b_someip_clear)
        # SOME/IP eventgroup subscription state ≡ CANoe Protocol Analyzer subscription status
        sgl.addWidget(mk_label("Subscription State  ≡ SOME/IP SubscribeEventgroup / Ack", muted=True))
        self._someip_subs = QTableWidget(1, 4)
        self._someip_subs.setHorizontalHeaderLabels(["Service","EventGroup","Client","State"])
        self._someip_subs.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._someip_subs.verticalHeader().setVisible(False)
        self._someip_subs.verticalHeader().setDefaultSectionSize(20)
        self._someip_subs.setMaximumHeight(60)
        for col, val in enumerate(["0xCC01","0x0001","0x0E00","unsubscribed"]):
            item = QTableWidgetItem(val)
            item.setForeground(QColor(C["muted"] if val=="unsubscribed" else C["accent"]))
            self._someip_subs.setItem(0, col, item)
        sgl.addWidget(self._someip_subs)
        split.addWidget(sg)

        # XCP / A2L
        xg = QGroupBox("XCP / A2L  — UDP :17000 (CC PID calibration)  ≡ CANape  A2L parameter map")
        xgl = QVBoxLayout(xg)
        a2l_note = "cruise_control.a2l" + (" ✓" if _A2L.exists() else " (not found)")
        xgl.addWidget(mk_label(f"A2L: {a2l_note}  |  Live values via XCP UDP:17000  (double-click Value to edit)",muted=True))
        self.xcp_table = QTableWidget(0,4)
        self.xcp_table.setHorizontalHeaderLabels(["Parameter","Value","Type / Address","Description"])
        self.xcp_table.horizontalHeader().setSectionResizeMode(3,QHeaderView.Stretch)
        self.xcp_table.verticalHeader().setVisible(False)
        self.xcp_table.verticalHeader().setDefaultSectionSize(22); self.xcp_table.setMaximumHeight(160)
        self.xcp_table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.SelectedClicked)
        xgl.addWidget(self.xcp_table)
        xcpr = QHBoxLayout()
        b_xcp_slave = colored_btn("Start XCP Slave", C["green"]); b_xcp_slave.clicked.connect(self._xcp_start_slave)
        b_xcp_read = colored_btn("XCP Read All (UPLOAD)", C["accent"]); b_xcp_read.clicked.connect(self._xcp_read_all)
        b_xcp_write = colored_btn("XCP Write Selected (DOWNLOAD)", C["purple"]); b_xcp_write.clicked.connect(self._xcp_write_sel)
        b_a2l = QPushButton("Load from A2L"); b_a2l.clicked.connect(self._load_xcp_a2l)
        b_daq_start = colored_btn("Start DAQ Push", C["yellow"]); b_daq_start.clicked.connect(self._xcp_daq_start)
        b_daq_stop  = colored_btn("Stop DAQ",       C["red"]);    b_daq_stop.clicked.connect(self._xcp_daq_stop)
        xcpr.addWidget(b_xcp_slave); xcpr.addWidget(b_xcp_read); xcpr.addWidget(b_xcp_write)
        xcpr.addWidget(b_a2l); xcpr.addWidget(b_daq_start); xcpr.addWidget(b_daq_stop); xcpr.addStretch()
        xgl.addLayout(xcpr); split.addWidget(xg)
        self._xcp_status_lbl = mk_label("",muted=True); xgl.addWidget(self._xcp_status_lbl)
        # 500ms DAQ poll timer
        self._xcp_poll_timer = QTimer(); self._xcp_poll_timer.setInterval(500)
        self._xcp_poll_timer.timeout.connect(self._xcp_poll_signals)
        # Connect DAQ push→table signal
        self.daq_value_received.connect(self._on_daq_value)
        # Pre-populate from A2L on startup
        QTimer.singleShot(500, self._load_xcp_a2l)

        # OBD-II
        og = QGroupBox("OBD-II  — TCP :14230  ≡ SAE J1979 / ISO 15031  (full PID table)")
        ogl = QVBoxLayout(og); obdr = QHBoxLayout()
        self._obd_combo = QComboBox()
        _obd_pids = [
            (0x00,"00 Supported PIDs [01-20]"),(0x01,"01 Monitor Status"),
            (0x03,"03 Fuel System Status"),(0x04,"04 Calc Engine Load %"),
            (0x05,"05 Coolant Temp °C"),(0x06,"06 Short Fuel Trim B1 %"),
            (0x07,"07 Long Fuel Trim B1 %"),(0x0B,"0B Manifold Press kPa"),
            (0x0C,"0C Engine RPM"),(0x0D,"0D Vehicle Speed km/h"),
            (0x0E,"0E Timing Advance °"),(0x0F,"0F Intake Air Temp °C"),
            (0x10,"10 MAF g/s"),(0x11,"11 Throttle Pos %"),
            (0x12,"12 Commanded Sec Air"),(0x13,"13 O2 Sensors Present"),
            (0x1C,"1C OBD Standards"),(0x1E,"1E Aux Input Status"),
            (0x1F,"1F Time Since Engine Start s"),(0x21,"21 MIL Distance km"),
            (0x2F,"2F Fuel Tank Level %"),(0x33,"33 Abs Barometric kPa"),
            (0x46,"46 Ambient Air Temp °C"),(0x4D,"4D Time MIL On min"),
        ]
        for pid, name in _obd_pids: self._obd_combo.addItem(name, pid)
        b_query = colored_btn("Query PID", C["accent"]); b_query.clicked.connect(lambda: self._obd(self._obd_combo.currentData()))
        b_dtc = colored_btn("Mode 03 Read DTC",C["yellow"]); b_dtc.clicked.connect(self._obd_dtc)
        b_clr = colored_btn("Mode 04 Clear",C["red"]);     b_clr.clicked.connect(self._obd_clear)
        b_vin = colored_btn("Mode 09 VIN", C["cyan"]); b_vin.clicked.connect(self._obd_vin)
        obdr.addWidget(self._obd_combo,1); obdr.addWidget(b_query)
        obdr.addWidget(b_dtc); obdr.addWidget(b_clr); obdr.addWidget(b_vin); obdr.addStretch(); ogl.addLayout(obdr)
        obdr2 = QHBoxLayout()
        b_frz = colored_btn("Mode 02 Freeze",C["purple"]); b_frz.clicked.connect(self._obd_freeze)
        b_o2  = QPushButton("Mode 05 O₂ Tests"); b_o2.clicked.connect(self._obd_o2)
        b_evap= QPushButton("Mode 06 EVAP/OBDMID"); b_evap.clicked.connect(self._obd_evap)
        b_pend= colored_btn("Mode 07 Pending DTC",C["amber"]); b_pend.clicked.connect(self._obd_pending)
        obdr2.addWidget(b_frz); obdr2.addWidget(b_o2); obdr2.addWidget(b_evap); obdr2.addWidget(b_pend); obdr2.addStretch(); ogl.addLayout(obdr2)
        self.obd_log = QPlainTextEdit(); self.obd_log.setReadOnly(True); self.obd_log.setMaximumHeight(100)
        ogl.addWidget(self.obd_log); split.addWidget(og)

        # DoIP
        dg = QGroupBox("DoIP  — TCP :13400  ≡ ISO 13400 (Ethernet diagnostic gateway)")
        dgl = QVBoxLayout(dg); doipr = QHBoxLayout()
        b_vi = QPushButton("Vehicle Identify"); b_vi.clicked.connect(self._doip_vi)
        b_ra = QPushButton("Routing Activate"); b_ra.clicked.connect(self._doip_ra)
        b_diag = colored_btn("DiagnosticMessage (10 01)", C["accent"]); b_diag.clicked.connect(self._doip_diag)
        b_read_dtc = colored_btn("Read DTC (19 02 FF)", C["yellow"]); b_read_dtc.clicked.connect(self._doip_read_dtc)
        doipr.addWidget(b_vi); doipr.addWidget(b_ra); doipr.addWidget(b_diag); doipr.addWidget(b_read_dtc)
        doipr.addStretch(); dgl.addLayout(doipr)
        self.doip_log = QPlainTextEdit(); self.doip_log.setReadOnly(True); self.doip_log.setMaximumHeight(80)
        dgl.addWidget(self.doip_log); split.addWidget(dg)

        # FIBEX service catalog
        fg_box = QGroupBox("FIBEX / SOME-IP Service Catalog  ≡ FIBEX browser in CANoe")
        fgl = QVBoxLayout(fg_box)
        self.fibex_table = QTableWidget(0,5)
        self.fibex_table.setHorizontalHeaderLabels(["Service","Instance","Method","Name","Transport"])
        self.fibex_table.horizontalHeader().setSectionResizeMode(3,QHeaderView.Stretch)
        self.fibex_table.verticalHeader().setVisible(False)
        self.fibex_table.verticalHeader().setDefaultSectionSize(22)
        self.fibex_table.setMaximumHeight(100)
        fgl.addWidget(self.fibex_table)
        split.addWidget(fg_box)
        self._populate_fibex()

        lay.addWidget(split)

    def _populate_fibex(self):
        self.fibex_table.setRowCount(0)
        for entry in _load_fibex_services():
            row = self.fibex_table.rowCount(); self.fibex_table.insertRow(row)
            self.fibex_table.setItem(row,0,QTableWidgetItem(entry["service"]))
            self.fibex_table.setItem(row,1,QTableWidgetItem(entry["instance"]))
            mi = QTableWidgetItem(entry["method"]); mi.setForeground(QColor(C["purple"])); self.fibex_table.setItem(row,2,mi)
            self.fibex_table.setItem(row,3,QTableWidgetItem(entry["name"]))
            self.fibex_table.setItem(row,4,QTableWidgetItem(entry["transport"]))

    def _log(self, widget, msg):
        widget.appendPlainText(f"{datetime.now().strftime('%H:%M:%S.%f')[:-3]}  {msg}")

    def _someip_add_event(self, data: bytes):
        """Parse a received SOME/IP frame and add a row to the structured events table."""
        if len(data) < 16: return
        svc_id  = struct.unpack(">H", data[0:2])[0]
        meth_id = struct.unpack(">H", data[2:4])[0]
        mtype   = data[14]
        mname   = SOMEIP_METHODS.get(meth_id, f"0x{meth_id:04X}")
        t_str   = {0x00:"REQ", 0x80:"RESP", 0x81:"ERR", 0x02:"EVENT"}.get(mtype, f"0x{mtype:02X}")
        payload = data[16:24].hex().upper()
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        row = self._someip_events.rowCount(); self._someip_events.insertRow(row)
        self._someip_events.setItem(row, 0, QTableWidgetItem(ts))
        si = QTableWidgetItem(f"0x{svc_id:04X}"); si.setForeground(QColor(C["purple"])); self._someip_events.setItem(row, 1, si)
        mi = QTableWidgetItem(mname); mi.setForeground(QColor(C["accent"])); self._someip_events.setItem(row, 2, mi)
        ti = QTableWidgetItem(t_str); ti.setForeground(QColor(C["cyan"])); self._someip_events.setItem(row, 3, ti)
        self._someip_events.setItem(row, 4, QTableWidgetItem(payload))
        if self._someip_events.rowCount() > 200: self._someip_events.removeRow(0)
        self._someip_events.scrollToBottom()

    def _subscribe(self):
        def _t():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(0.5)
                sd = struct.pack(">HHIHHBBBB",0xFFFF,0x8100,8+4,0x0001,1,0x01,0x01,0x01,0x00)+b"\x00"*4
                s.sendto(sd,("127.0.0.1",30501)); self._log(self.someip_log,"[SD] Subscribed to 0xCC01")
                # Update subscription state table
                si = QTableWidgetItem("subscribed"); si.setForeground(QColor(C["green"])); self._someip_subs.setItem(0,3,si)
                for _ in range(30):
                    try:
                        data,_ = s.recvfrom(1024)
                        if len(data) >= 16:
                            self._log(self.someip_log,f"[EVT] {decode_someip(data)}  pl={data[16:].hex().upper()}")
                            self._someip_add_event(data)
                    except socket.timeout: pass
            except Exception as e: self._log(self.someip_log,f"[ERR] {e}")
        threading.Thread(target=_t,daemon=True).start()

    def _call_getccs(self):
        def _t():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(2.0)
                req = struct.pack(">HHIHHBBBB",0xCC01,0x0001,8,0x0001,1,0x01,0x01,0x00,0x00)
                s.sendto(req,("127.0.0.1",30501))
                self._log(self.someip_log,f"[REQ] getCCStatus")
                data,_ = s.recvfrom(1024)
                self._log(self.someip_log,f"[RESP] {decode_someip(data)}  pl={data[16:].hex().upper()}")
                self._someip_add_event(data)
            except Exception as e: self._log(self.someip_log,f"[ERR] {e}")
        threading.Thread(target=_t,daemon=True).start()

    def _set_cc(self, cmd):
        def _t():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(2.0)
                req = struct.pack(">HHIHHBBBB",0xCC01,0x0002,9,0x0001,1,0x01,0x01,0x00,0x00)+bytes([cmd])
                s.sendto(req,("127.0.0.1",30501))
                data,_ = s.recvfrom(1024)
                self._log(self.someip_log,f"[RESP] setCCState(cmd={cmd})  {decode_someip(data)}")
            except Exception as e: self._log(self.someip_log,f"[ERR] {e}")
        threading.Thread(target=_t,daemon=True).start()

    def _obd(self, pid):
        def _t():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.connect(("127.0.0.1",14230)); s.settimeout(2.0)
                pdu = bytes([0x01,pid]); s.sendall(struct.pack(">H",len(pdu))+pdu)
                hdr = s.recv(2); resp = s.recv(struct.unpack(">H",hdr)[0]); s.close()
                _obd_decode = {
                    0x04: lambda d: f"{round(d[2]*100/255,1)}%" if len(d)>2 else "?",
                    0x05: lambda d: f"{d[2]-40}°C" if len(d)>2 else "?",
                    0x06: lambda d: f"{round((d[2]-128)*100/128,1)}%" if len(d)>2 else "?",
                    0x07: lambda d: f"{round((d[2]-128)*100/128,1)}%" if len(d)>2 else "?",
                    0x0B: lambda d: f"{d[2]} kPa" if len(d)>2 else "?",
                    0x0C: lambda d: f"{((d[2]<<8)|d[3])/4:.1f} rpm" if len(d)>3 else "?",
                    0x0D: lambda d: f"{d[2]} km/h" if len(d)>2 else "?",
                    0x0E: lambda d: f"{d[2]/2-64:.1f}°" if len(d)>2 else "?",
                    0x0F: lambda d: f"{d[2]-40}°C" if len(d)>2 else "?",
                    0x10: lambda d: f"{((d[2]<<8)|d[3])/100:.2f} g/s" if len(d)>3 else "?",
                    0x11: lambda d: f"{round(d[2]*100/255,1)}%" if len(d)>2 else "?",
                    0x1F: lambda d: f"{(d[2]<<8)|d[3]} s" if len(d)>3 else "?",
                    0x2F: lambda d: f"{round(d[2]*100/255,1)}%" if len(d)>2 else "?",
                    0x33: lambda d: f"{d[2]} kPa" if len(d)>2 else "?",
                    0x46: lambda d: f"{d[2]-40}°C" if len(d)>2 else "?",
                }
                decoded = _obd_decode[pid](resp) if pid in _obd_decode else resp.hex().upper()
                self._log(self.obd_log, f"[OBD] Mode01 PID 0x{pid:02X} → {resp.hex().upper()}  ({decoded})")
            except Exception as e: self._log(self.obd_log,f"[ERR] {e}")
        threading.Thread(target=_t,daemon=True).start()

    def _obd_dtc(self):
        def _t():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.connect(("127.0.0.1",14230)); s.settimeout(2.0)
                pdu = bytes([0x03,0x00]); s.sendall(struct.pack(">H",len(pdu))+pdu)
                hdr = s.recv(2); resp = s.recv(struct.unpack(">H",hdr)[0]); s.close()
                self._log(self.obd_log,f"[OBD] Mode03 DTCs → {resp.hex().upper()}")
            except Exception as e: self._log(self.obd_log,f"[ERR] {e}")
        threading.Thread(target=_t,daemon=True).start()

    def _obd_clear(self):
        def _t():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.connect(("127.0.0.1",14230)); s.settimeout(2.0)
                pdu = bytes([0x04,0x00]); s.sendall(struct.pack(">H",len(pdu))+pdu)
                hdr = s.recv(2); resp = s.recv(struct.unpack(">H",hdr)[0]); s.close()
                self._log(self.obd_log,f"[OBD] Mode04 Clear → {resp.hex().upper()}")
            except Exception as e: self._log(self.obd_log,f"[ERR] {e}")
        threading.Thread(target=_t,daemon=True).start()

    def _obd_vin(self):
        def _query09(pid):
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.connect(("127.0.0.1",14230)); s.settimeout(2.0)
            pdu = bytes([0x09, pid]); s.sendall(struct.pack(">H",len(pdu))+pdu)
            hdr = s.recv(2); resp = s.recv(struct.unpack(">H",hdr)[0]); s.close()
            return resp
        def _t():
            try:
                # PID 0x02 — VIN (17 ASCII bytes)
                r02 = _query09(0x02)
                vin = "?"
                if len(r02) >= 4 and r02[0] == 0x49 and r02[1] == 0x02:
                    vin = (r02[3:] if len(r02) > 3 else r02[2:]).decode("ascii", errors="replace").rstrip("\x00")
            except Exception as e: self._log(self.obd_log, f"[ERR] Mode09 VIN: {e}"); return
            try:
                # PID 0x04 — Calibration ID (16 ASCII bytes per supported ECU)
                r04 = _query09(0x04)
                cal_id = "?"
                if len(r04) >= 3 and r04[0] == 0x49 and r04[1] == 0x04:
                    cal_id = r04[2:].decode("ascii", errors="replace").rstrip("\x00") or "?"
            except Exception: cal_id = "N/A"
            try:
                # PID 0x06 — CVN (4-byte checksum per ECU)
                r06 = _query09(0x06)
                cvn = "?"
                if len(r06) >= 6 and r06[0] == 0x49 and r06[1] == 0x06:
                    cvn = "0x" + r06[2:6].hex().upper()
            except Exception: cvn = "N/A"
            self._log(self.obd_log, f"[OBD] Mode09  VIN: {vin}  |  CalID: {cal_id}  |  CVN: {cvn}")
        threading.Thread(target=_t, daemon=True).start()

    def _obd_freeze(self):
        """OBD-II Mode 02: freeze frame data for DTC P0001 (PID 0x00 = all supported)."""
        def _t():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.connect(("127.0.0.1",14230)); s.settimeout(2.0)
                pdu = bytes([0x02, 0x00, 0x00]); s.sendall(struct.pack(">H",len(pdu))+pdu)
                hdr = s.recv(2); resp = s.recv(struct.unpack(">H",hdr)[0]); s.close()
                self._log(self.obd_log, f"[OBD] Mode02 Freeze → {resp.hex().upper()}")
            except Exception as e: self._log(self.obd_log, f"[ERR] Mode02 Freeze: {e}")
        threading.Thread(target=_t, daemon=True).start()

    def _obd_o2(self):
        """OBD-II Mode 05: O2 sensor monitoring test results (test ID 0x01 bank1 sensor1)."""
        def _t():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.connect(("127.0.0.1",14230)); s.settimeout(2.0)
                pdu = bytes([0x05, 0x01, 0x11]); s.sendall(struct.pack(">H",len(pdu))+pdu)
                hdr = s.recv(2); resp = s.recv(struct.unpack(">H",hdr)[0]); s.close()
                parts = []
                if len(resp) >= 5 and resp[0] == 0x45:
                    v_rich = resp[2] * 0.005; v_lean = resp[3] * 0.005
                    parts.append(f"sensor=0x{resp[1]:02X}  Vrich={v_rich:.3f}V  Vlean={v_lean:.3f}V")
                self._log(self.obd_log, f"[OBD] Mode05 O2 → {resp.hex().upper()}  {' '.join(parts)}")
            except Exception as e: self._log(self.obd_log, f"[ERR] Mode05 O2: {e}")
        threading.Thread(target=_t, daemon=True).start()

    def _obd_evap(self):
        """OBD-II Mode 06: EVAP / OBDMID on-board monitoring test results (MID 0x00 = supported)."""
        def _t():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.connect(("127.0.0.1",14230)); s.settimeout(2.0)
                pdu = bytes([0x06, 0x00]); s.sendall(struct.pack(">H",len(pdu))+pdu)
                hdr = s.recv(2); resp = s.recv(struct.unpack(">H",hdr)[0]); s.close()
                self._log(self.obd_log, f"[OBD] Mode06 EVAP/OBDMID → {resp.hex().upper()}")
            except Exception as e: self._log(self.obd_log, f"[ERR] Mode06 EVAP: {e}")
        threading.Thread(target=_t, daemon=True).start()

    def _obd_pending(self):
        """OBD-II Mode 07: pending DTCs (emission-related, not yet in permanent fault mem)."""
        def _t():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.connect(("127.0.0.1",14230)); s.settimeout(2.0)
                pdu = bytes([0x07, 0x00]); s.sendall(struct.pack(">H",len(pdu))+pdu)
                hdr = s.recv(2); resp = s.recv(struct.unpack(">H",hdr)[0]); s.close()
                count = resp[1] if len(resp) > 1 else 0
                dtcs = []
                for i in range(count):
                    base = 2 + i*2
                    if base+1 < len(resp):
                        raw = (resp[base] << 8) | resp[base+1]
                        pref = ["P","C","B","U"][(raw>>14)&0x3]
                        dtcs.append(f"{pref}{(raw&0x3FFF):04X}")
                self._log(self.obd_log, f"[OBD] Mode07 Pending ({count}) → {' '.join(dtcs) or resp.hex().upper()}")
            except Exception as e: self._log(self.obd_log, f"[ERR] Mode07 Pending: {e}")
        threading.Thread(target=_t, daemon=True).start()

    def _someip_sd_find(self):
        def _t():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(0.5)
                # SOME/IP-SD FindService for service 0xCC01, instance 0x0001
                # Header: svc=0xFFFF, method=0x8100, length=12+opt, client=0, session=1
                # SD: flags=0xC0 + 3B reserved + entries-len=16 + FindService entry
                sd_entry = struct.pack(">BBBBHHHBBBB",
                    0x00,     # type=FindService
                    0x00,     # idx1
                    0x00,     # idx2
                    0x01,     # #opt1=0, #opt2=0 | numOpts=1
                    0xCC01,   # service ID
                    0x0001,   # instance ID
                    0x0001,   # major version | TTL high
                    0x00,0x00,0x01,  # TTL
                    0x00,     # minor version (unused here)
                )
                flags = bytes([0xC0, 0x00, 0x00, 0x00])
                entries = flags + struct.pack(">I", len(sd_entry)) + sd_entry + struct.pack(">I", 0)
                hdr = struct.pack(">HHIHHBBBB", 0xFFFF, 0x8100, 8+len(entries), 0x0000, 0x0001, 0x01,0x01,0x00,0x00)
                s.sendto(hdr+entries, ("127.0.0.1", 30501))
                self._log(self.someip_log, f"[SOME/IP-SD] FindService 0xCC01 sent ({len(hdr+entries)}B)")
                try:
                    data, addr = s.recvfrom(512)
                    # Parse SD response entries
                    if len(data) >= 8:
                        # Skip SOME/IP header (8B) + SD flags (4B) + entries-length (4B)
                        offset = 8 + 4 + 4
                        entry_type = data[offset] if offset < len(data) else 0xFF
                        entry_names = {0x00:"FindService", 0x01:"OfferService", 0x06:"Subscribe", 0x07:"SubscribeAck"}
                        self._log(self.someip_log, f"[SOME/IP-SD] Reply from {addr[0]}: {entry_names.get(entry_type,'unknown')} raw={data[:20].hex().upper()}")
                except socket.timeout:
                    self._log(self.someip_log, "[SOME/IP-SD] No SD reply (server not running)")
                s.close()
            except Exception as e:
                self._log(self.someip_log, f"[SOME/IP-SD] {e}")
        threading.Thread(target=_t, daemon=True).start()

    def _doip_vi(self):
        def _t():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.connect(("127.0.0.1",13400)); s.settimeout(2.0)
                s.sendall(struct.pack(">BBHI",0x02,0xFD,0x0001,0))
                resp = s.recv(256); s.close()
                self._log(self.doip_log,f"[DoIP] VehicleIdentResponse: {resp.hex().upper()}")
            except Exception as e: self._log(self.doip_log,f"[ERR] {e}")
        threading.Thread(target=_t,daemon=True).start()

    def _doip_ra(self):
        def _t():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.connect(("127.0.0.1",13400)); s.settimeout(2.0)
                # Routing Activation Request: src_addr=0x0001, activation_type=0x00
                payload = struct.pack(">HB5s",0x0001,0x00,b"\x00"*5)
                s.sendall(struct.pack(">BBHI",0x02,0xFD,0x0005,len(payload))+payload)
                resp = s.recv(256); s.close()
                self._log(self.doip_log,f"[DoIP] RoutingActivationResp: {resp.hex().upper()}")
            except Exception as e: self._log(self.doip_log,f"[ERR] {e}")
        threading.Thread(target=_t,daemon=True).start()

    @staticmethod
    def _doip_session(src=0x0E00, tgt=0x0001, timeout=2.0):
        """Open DoIP connection: RoutingActivate then return socket (caller must close)."""
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout); s.connect(("127.0.0.1", 13400))
        payload = struct.pack(">HB5s", src & 0xFFFF, 0x00, b"\x00"*5)
        s.sendall(struct.pack(">BBHI", 0x02, 0xFD, 0x0005, len(payload)) + payload)
        s.recv(256)  # RoutingActivationResponse
        return s

    @staticmethod
    def _doip_send_diag(s, src, tgt, uds_pdu: bytes) -> bytes:
        """Wrap uds_pdu in a DoIP DiagnosticMessage (type 0x8001) and return raw response."""
        payload = struct.pack(">HH", src & 0xFFFF, tgt & 0xFFFF) + uds_pdu
        s.sendall(struct.pack(">BBHI", 0x02, 0xFD, 0x8001, len(payload)) + payload)
        resp = s.recv(1024)
        return resp

    def _doip_diag(self):
        """Send UDS DiagnosticSessionControl (10 01 — Default Session) over DoIP."""
        def _t():
            try:
                s = self._doip_session()
                resp = self._doip_send_diag(s, 0x0E00, 0x0001, bytes([0x10, 0x01]))
                s.close()
                # Parse DoIP header: 8 bytes, then payload
                if len(resp) >= 8:
                    ptype = struct.unpack(">H", resp[2:4])[0]
                    plen  = struct.unpack(">I", resp[4:8])[0]
                    uds_resp = resp[8:8+plen]
                    self._log(self.doip_log, f"[DoIP] DiagMsg response type=0x{ptype:04X} UDS={uds_resp.hex().upper()}")
                else:
                    self._log(self.doip_log, f"[DoIP] Raw: {resp.hex().upper()}")
            except Exception as e:
                self._log(self.doip_log, f"[ERR] DoIP DiagMsg: {e}")
        threading.Thread(target=_t, daemon=True).start()

    def _doip_read_dtc(self):
        """Send UDS ReadDTCInformation (19 02 FF) over DoIP."""
        def _t():
            try:
                s = self._doip_session()
                resp = self._doip_send_diag(s, 0x0E00, 0x0001, bytes([0x19, 0x02, 0xFF]))
                s.close()
                if len(resp) >= 8:
                    plen  = struct.unpack(">I", resp[4:8])[0]
                    uds_resp = resp[8:8+plen]
                    n_dtcs = max(0, (len(uds_resp) - 3) // 4)
                    self._log(self.doip_log, f"[DoIP] ReadDTCInfo: {uds_resp.hex().upper()}  ({n_dtcs} DTCs)")
                else:
                    self._log(self.doip_log, f"[DoIP] Raw: {resp.hex().upper()}")
            except Exception as e:
                self._log(self.doip_log, f"[ERR] DoIP ReadDTC: {e}")
        threading.Thread(target=_t, daemon=True).start()

    def _load_xcp_a2l(self):
        """Populate XCP table from A2L CHARACTERISTIC entries; store address in UserRole."""
        try:
            vars_ = _load_a2l()
            chars = {n:v for n,v in vars_.items() if v.get("kind")=="CHARACTERISTIC"}
            self.xcp_table.setRowCount(0)
            for name,v in sorted(chars.items()):
                row = self.xcp_table.rowCount(); self.xcp_table.insertRow(row)
                pi = QTableWidgetItem(name)
                pi.setData(Qt.UserRole, v.get("address", 0))  # address for XCP use
                pi.setFlags(pi.flags() & ~Qt.ItemIsEditable)
                self.xcp_table.setItem(row,0,pi)
                vi = QTableWidgetItem("—"); vi.setForeground(QColor(C["muted"]))
                self.xcp_table.setItem(row,1,vi)
                addr_str = f"0x{v.get('address',0):08X}  {v.get('type','?')}  {v.get('unit','')}"
                ai = QTableWidgetItem(addr_str); ai.setFlags(ai.flags() & ~Qt.ItemIsEditable)
                self.xcp_table.setItem(row,2,ai)
                di = QTableWidgetItem(v.get("description","") or ""); di.setFlags(di.flags() & ~Qt.ItemIsEditable)
                self.xcp_table.setItem(row,3,di)
        except Exception as e:
            self.xcp_table.setRowCount(0); r=0; self.xcp_table.insertRow(r)
            self.xcp_table.setItem(r,0,QTableWidgetItem(f"A2L load error: {e}"))

    def _refresh_xcp(self):
        def _t():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.settimeout(1.0); s.connect(("127.0.0.1",8766))
                s.sendall(b"GET /calib HTTP/1.0\r\n\r\n"); resp = b""
                while True:
                    c = s.recv(1024)
                    if not c: break
                    resp += c
                s.close(); calib = json.loads(resp.split(b"\r\n\r\n",1)[-1])
                # Merge live values into the A2L-populated table
                a2l_vars = _load_a2l()
                a2l_desc = {n: a2l_vars[n].get("description","") for n in a2l_vars if a2l_vars[n].get("kind")=="CHARACTERISTIC"}
                self.xcp_table.setRowCount(0)
                for k,v in calib.items():
                    row = self.xcp_table.rowCount(); self.xcp_table.insertRow(row)
                    self.xcp_table.setItem(row,0,QTableWidgetItem(k))
                    vi = QTableWidgetItem(str(v)); vi.setForeground(QColor(C["accent"])); self.xcp_table.setItem(row,1,vi)
                    self.xcp_table.setItem(row,2,QTableWidgetItem("live"))
                    self.xcp_table.setItem(row,3,QTableWidgetItem(a2l_desc.get(k,"")))
            except Exception as e:
                self.xcp_table.setRowCount(0); row=0; self.xcp_table.insertRow(row)
                self.xcp_table.setItem(row,0,QTableWidgetItem(f"Status API offline: {e}"))
                self._load_xcp_a2l()  # fall back to static A2L
        threading.Thread(target=_t,daemon=True).start()

    # ── XCP helpers (XCP-on-UDP, no transport framing) ───────────────

    @staticmethod
    def _xcp_cmd_udp(sock, pdu: bytes, timeout: float = 0.5) -> bytes:
        """Send one XCP PDU over UDP and return the response."""
        sock.settimeout(timeout)
        sock.sendto(pdu, ("127.0.0.1", 17000))
        return sock.recv(256)

    @staticmethod
    def _xcp_connect_udp(sock) -> bool:
        """Send XCP CONNECT and return True on success."""
        resp = ProtocolMonitorWidget._xcp_cmd_udp(sock, bytes([0xFF, 0x00]))
        return len(resp) >= 2 and resp[0] == 0xFF

    @staticmethod
    def _xcp_upload_udp(sock, addr: int, n: int = 4) -> bytes:
        """SHORT_UPLOAD: read n bytes at addr; return data bytes."""
        pdu = bytes([0xF4, n, 0x00, 0x00]) + struct.pack("<I", addr)
        resp = ProtocolMonitorWidget._xcp_cmd_udp(sock, pdu)
        if len(resp) < 2 or resp[0] != 0xFF:
            raise IOError(f"XCP SHORT_UPLOAD NACK: {resp.hex()}")
        return resp[1:1+n]

    @staticmethod
    def _xcp_download_udp(sock, addr: int, data: bytes) -> None:
        """SHORT_DOWNLOAD: write data at addr."""
        pdu = bytes([0xED, len(data), 0x00, 0x00]) + struct.pack("<I", addr) + data
        resp = ProtocolMonitorWidget._xcp_cmd_udp(sock, pdu)
        if len(resp) < 1 or resp[0] != 0xFF:
            raise IOError(f"XCP SHORT_DOWNLOAD NACK: {resp.hex()}")

    def _xcp_start_slave(self):
        """Start the XCP-on-UDP slave on port 17000."""
        def _t():
            try:
                sys.path.insert(0, str(_PROJ))
                from opensdv.core.xcp_slave import XcpSlave, _SLAVE_INSTANCE
                if _SLAVE_INSTANCE and _SLAVE_INSTANCE._running:
                    self._xcp_status_lbl.setText("XCP slave already running on UDP :17000")
                    self._xcp_status_lbl.setStyleSheet(f"color:{C['yellow']}")
                    return
                slave = XcpSlave(port=17000)
                slave.start()
                self._xcp_status_lbl.setText("XCP slave started — UDP :17000")
                self._xcp_status_lbl.setStyleSheet(f"color:{C['green']}")
                self._xcp_poll_timer.start()
            except Exception as e:
                self._xcp_status_lbl.setText(f"XCP slave error: {e}")
                self._xcp_status_lbl.setStyleSheet(f"color:{C['red']}")
        threading.Thread(target=_t, daemon=True).start()

    def _xcp_poll_signals(self):
        """500ms DAQ poll: SHORT_UPLOAD all rows with known addresses."""
        def _t():
            try:
                sys.path.insert(0, str(_PROJ))
                from opensdv.core.xcp_slave import SIGNAL_MAP, _MEM, _MEM_LOCK
                import struct as _s
                results = {}
                with _MEM_LOCK:
                    mem_snap = bytes(_MEM)
                for sig, (offset, fmt) in SIGNAL_MAP.items():
                    size = _s.calcsize(fmt)
                    val = _s.unpack_from(fmt, mem_snap, offset)[0]
                    factor, a2l_off, unit = self._a2l_scaling.get(sig, (1.0, 0.0, ""))
                    phys = float(val) * factor + a2l_off
                    raw_str = f"{phys:.3f} {unit}".strip() if unit else (f"{phys:.4g}" if fmt == "f" else str(int(val)))
                    results[sig] = raw_str
                for row in range(self.xcp_table.rowCount()):
                    pi = self.xcp_table.item(row, 0)
                    if pi is None: continue
                    name = pi.text()
                    if name in results:
                        vi = QTableWidgetItem(results[name]); vi.setForeground(QColor(C["accent"]))
                        self.xcp_table.setItem(row, 1, vi)
            except Exception:
                pass
        threading.Thread(target=_t, daemon=True).start()

    def _xcp_read_all(self):
        """SHORT_UPLOAD all CHARACTERISTIC rows via XCP UDP:17000."""
        def _t():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.settimeout(2.0)
                if not self._xcp_connect_udp(s):
                    raise IOError("XCP CONNECT refused")
                results = {}
                for row in range(self.xcp_table.rowCount()):
                    pi = self.xcp_table.item(row, 0)
                    if pi is None: continue
                    addr = pi.data(Qt.UserRole)
                    if not addr: continue
                    raw = self._xcp_upload_udp(s, addr, 4)
                    val = struct.unpack("<f", raw[:4])[0]
                    results[row] = f"{val:.4g}"
                s.close()
                for row, val_str in results.items():
                    vi = QTableWidgetItem(val_str); vi.setForeground(QColor(C["accent"]))
                    self.xcp_table.setItem(row, 1, vi)
                self._xcp_status_lbl.setText(f"XCP UPLOAD OK — {len(results)} params read")
                self._xcp_status_lbl.setStyleSheet(f"color:{C['green']}")
            except Exception as e:
                self._xcp_status_lbl.setText(f"XCP UPLOAD error: {e}")
                self._xcp_status_lbl.setStyleSheet(f"color:{C['red']}")
        threading.Thread(target=_t, daemon=True).start()

    def _xcp_write_sel(self):
        """SHORT_DOWNLOAD the selected row's current Value cell via XCP UDP:17000."""
        rows = self.xcp_table.selectionModel().selectedRows()
        if not rows:
            self._xcp_status_lbl.setText("Select a row first"); return
        row = rows[0].row()
        pi = self.xcp_table.item(row, 0)
        vi = self.xcp_table.item(row, 1)
        if pi is None or vi is None:
            return
        addr = pi.data(Qt.UserRole)
        try:
            val = float(vi.text())
        except ValueError:
            self._xcp_status_lbl.setText(f"Invalid value: {vi.text()!r}"); return
        name = pi.text()
        def _t():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.settimeout(2.0)
                if not self._xcp_connect_udp(s):
                    raise IOError("XCP CONNECT refused")
                data = struct.pack("<f", val)
                self._xcp_download_udp(s, addr, data)
                s.close()
                self._xcp_status_lbl.setText(f"XCP DOWNLOAD OK — {name} ← {val:.4g}")
                self._xcp_status_lbl.setStyleSheet(f"color:{C['green']}")
            except Exception as e:
                self._xcp_status_lbl.setText(f"XCP DOWNLOAD error: {e}")
                self._xcp_status_lbl.setStyleSheet(f"color:{C['red']}")
        threading.Thread(target=_t, daemon=True).start()

    def _xcp_daq_start(self):
        """Configure DAQ list 0 for all SIGNAL_MAP signals and start cyclic push."""
        def _t():
            try:
                sys.path.insert(0, str(_PROJ))
                from opensdv.core.xcp_slave import SIGNAL_MAP
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.settimeout(2.0)
                if not self._xcp_connect_udp(s):
                    self._xcp_status_lbl.setText("DAQ: XCP CONNECT failed"); return
                # CLEAR_DAQ_LIST for list 0
                self._xcp_cmd_udp(s, bytes([0xE3, 0x00, 0x00, 0x00]))
                for odt_idx, (sig_name, (offset, fmt)) in enumerate(SIGNAL_MAP.items()):
                    import struct as _st
                    size = _st.calcsize(fmt)
                    # SET_DAQ_PTR: list=0, odt=odt_idx
                    self._xcp_cmd_udp(s, bytes([0xE2, 0x00, 0x00, odt_idx]))
                    # WRITE_DAQ: bit_offset=0, size, ext=0, addr (LE 4 bytes)
                    pdu = bytes([0xE1, 0x00, size, 0x00]) + _st.pack("<I", offset)
                    self._xcp_cmd_udp(s, pdu)
                # SET_DAQ_LIST_MODE: mode=0x10(no stim), daq=0, event=0, prescaler=1, prio=0
                self._xcp_cmd_udp(s, bytes([0xE0, 0x10, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00]))
                # START_STOP_DAQ_LIST: start list 0
                self._xcp_cmd_udp(s, bytes([0xDE, 0x01, 0x00]))
                # START_STOP_SYNCH: start all armed lists
                self._xcp_cmd_udp(s, bytes([0xDD, 0x01]))
                s.close()
                self._xcp_status_lbl.setText(f"[DAQ] push started — {len(SIGNAL_MAP)} signals @ 100ms")
                self._xcp_status_lbl.setStyleSheet(f"color:{C['yellow']}")
                self._start_daq_recv()
            except Exception as e:
                self._xcp_status_lbl.setText(f"DAQ start error: {e}")
                self._xcp_status_lbl.setStyleSheet(f"color:{C['red']}")
        threading.Thread(target=_t, daemon=True).start()

    def _xcp_daq_stop(self):
        """Send START_STOP_SYNCH mode=0 to stop all DAQ lists."""
        self._stop_daq_recv()
        def _t():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.settimeout(2.0)
                if self._xcp_connect_udp(s):
                    self._xcp_cmd_udp(s, bytes([0xDD, 0x00]))
                s.close()
                self._xcp_status_lbl.setText("[DAQ] push stopped")
                self._xcp_status_lbl.setStyleSheet(f"color:{C['muted']}")
            except Exception as e:
                self._xcp_status_lbl.setText(f"DAQ stop error: {e}")
        threading.Thread(target=_t, daemon=True).start()

    def _start_daq_recv(self) -> None:
        """Bind an ephemeral UDP socket and start a thread to receive 0xFD DAQ push packets."""
        self._daq_recv_running = True
        try:
            self._daq_recv_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._daq_recv_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._daq_recv_sock.bind(("127.0.0.1", 0))
            self._daq_recv_sock.settimeout(1.0)
            threading.Thread(target=self._daq_recv_worker, daemon=True, name="xcp-daq-recv").start()
        except Exception as e:
            self._xcp_status_lbl.setText(f"[DAQ recv] socket error: {e}")

    def _daq_recv_worker(self) -> None:
        import struct as _st
        try:
            sys.path.insert(0, str(_PROJ))
            from opensdv.core.xcp_slave import SIGNAL_MAP
            sig_list = sorted(SIGNAL_MAP.items(), key=lambda x: x[1][0])
        except Exception:
            sig_list = []
        while self._daq_recv_running:
            try:
                data, _ = self._daq_recv_sock.recvfrom(512)
            except socket.timeout:
                continue
            except OSError:
                break
            if not data or data[0] != 0xFD:
                continue
            payload = data[2:]
            offset = 0
            for name, (mem_off, fmt) in sig_list:
                size = _st.calcsize(fmt)
                if offset + size > len(payload):
                    break
                val = _st.unpack_from(fmt, payload, offset)[0]
                offset += size
                self.daq_value_received.emit(name, str(round(float(val), 3)))

    def _stop_daq_recv(self) -> None:
        self._daq_recv_running = False
        if self._daq_recv_sock:
            try: self._daq_recv_sock.close()
            except OSError: pass
            self._daq_recv_sock = None

    def _on_daq_value(self, name: str, value: str) -> None:
        """Update xcp_table row matching name with scaled+unit value from DAQ push."""
        try:
            raw = float(value)
            factor, offset, unit = self._a2l_scaling.get(name, (1.0, 0.0, ""))
            phys = raw * factor + offset
            display = f"{phys:.3f} {unit}".strip() if unit else f"{phys:.4g}"
        except (ValueError, TypeError):
            display = value
        for row in range(self.xcp_table.rowCount()):
            item = self.xcp_table.item(row, 0)
            if item and item.text() == name:
                vi = QTableWidgetItem(display)
                vi.setForeground(QColor(C["cyan"]))
                self.xcp_table.setItem(row, 1, vi)
                break


# ══════════════════════════════════════════════════════════════════
# ProcessConsole
# ══════════════════════════════════════════════════════════════════
class ProcessConsole(QWidget):
    def __init__(self, title, cmd, cwd=None):
        super().__init__(); self._cmd = cmd; self._cwd = cwd or str(_HERE)
        lay = QVBoxLayout(self)
        hdr = QHBoxLayout(); hdr.addWidget(mk_label(title,bold=True),1)
        self.btn = QPushButton("▶ Start"); self.btn.setFixedWidth(80); self.btn.clicked.connect(self._toggle)
        self.sl = mk_label("Stopped",muted=True); hdr.addWidget(self.sl); hdr.addWidget(self.btn); lay.addLayout(hdr)
        self.console = QTextEdit(); self.console.setReadOnly(True); self.console.setMaximumHeight(120); lay.addWidget(self.console)
        self._qp = QProcess(self)
        self._qp.readyReadStandardOutput.connect(lambda: (self.console.moveCursor(QTextCursor.End),self.console.insertPlainText(self._qp.readAllStandardOutput().data().decode(errors="replace"))))
        self._qp.readyReadStandardError.connect(lambda: (self.console.moveCursor(QTextCursor.End),self.console.insertPlainText(self._qp.readAllStandardError().data().decode(errors="replace"))))
        self._qp.finished.connect(lambda c,_: (self.btn.setText("▶ Start"),self.sl.setText(f"Exited ({c})"),self.sl.setStyleSheet(f"color:{C['muted']}")))
    def _toggle(self):
        if self._qp.state() == QProcess.Running: self._qp.terminate()
        else:
            self._qp.setWorkingDirectory(self._cwd); self._qp.start(self._cmd[0],self._cmd[1:])
            self.btn.setText("■ Stop"); self.sl.setText("Running"); self.sl.setStyleSheet(f"color:{C['green']}")


# ══════════════════════════════════════════════════════════════════
# Tab 6: vECU Control
# ══════════════════════════════════════════════════════════════════
class vECUWidget(QWidget):
    def __init__(self):
        super().__init__(); lay = QVBoxLayout(self)
        mr = QHBoxLayout()
        self.btn_all  = colored_btn("▶  Start All (≡ Start Measurement)",C["green"]); self.btn_all.clicked.connect(self._start_all)
        self.btn_stop = colored_btn("■  Stop All",C["red"]);                           self.btn_stop.clicked.connect(self._stop_all)
        mr.addWidget(self.btn_all); mr.addWidget(self.btn_stop); mr.addStretch(); lay.addLayout(mr)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); inner = QWidget(); il = QVBoxLayout(inner)
        il.addWidget(section_label("Signal Bus  ≡ KUKSA Databroker"))
        self.kuksa = ProcessConsole("KUKSA (docker compose up)",["bash","-c","docker compose up"],cwd=str(_NET)); il.addWidget(self.kuksa)
        il.addWidget(section_label("IC Display vECU  ≡ vVirtualTarget arm"))
        self.ic = ProcessConsole("IC Display (QEMU arm virt)",["bash",str(_DEMO)],cwd=str(_HERE)); il.addWidget(self.ic)
        il.addWidget(section_label("KUKSA → UART Bridge"))
        self.bridge = ProcessConsole("feed_ic_signals.py",["python3",str(_FEED)],cwd=str(_HERE)); il.addWidget(self.bridge)
        il.addWidget(section_label("Multi-node CAN Simulation"))
        self.sim = ProcessConsole("multi_node_simulation.py",["python3",str(_SIM/"multi_node_simulation.py")],cwd=str(_SIM)); il.addWidget(self.sim)
        il.addWidget(section_label("Diagnostic Servers  ≡ UDS + DoIP + SOME/IP + XCP + OBD"))
        self.diag = ProcessConsole("cc_diag_server.py",["python3",str(_DIAG)],cwd=str(_SIM)); il.addWidget(self.diag)
        il.addWidget(section_label("LIN Body Simulation"))
        self.lin = ProcessConsole("lin_body_sim.py",["python3",str(_LIN)],cwd=str(_SIM)); il.addWidget(self.lin)
        il.addWidget(section_label("CC vECU — TriCore  ≡ vVirtualTarget AURIX TC277 (QEMU)"))
        _TC_ELF = _HERE / "09_vecu" / "cc_vecu_tricore" / "cc_vecu_tricore.elf"
        _tc_note = "✓ ELF found" if _TC_ELF.exists() else "⚠ ELF not built — run run_cc_vecu_tricore.sh first"
        tc_hdr = QHBoxLayout()
        tc_hdr.addWidget(mk_label(f"  {_tc_note}  |  QEMU KIT_AURIX_TC277_TRB", muted=True))
        self._gdb_lbl = mk_label("GDB-RSP :1234 ✗  :1235 ✗", muted=True)
        tc_hdr.addWidget(self._gdb_lbl); tc_hdr.addStretch(); il.addLayout(tc_hdr)
        self.tricore = ProcessConsole(
            "QEMU TriCore (KIT_AURIX_TC277_TRB)",
            ["qemu-system-tricore","-M","KIT_AURIX_TC277_TRB","-nographic",
             "-kernel",str(_TC_ELF),"-gdb","tcp::1235","-S","-monitor","none"],
            cwd=str(_HERE)
        ); il.addWidget(self.tricore)
        il.addWidget(section_label("QEMU QMP  ≡ vVirtualTarget Memory View + Snapshot"))
        qmp_row = QHBoxLayout()
        self._qmp_addr = QLineEdit("0x08000000"); self._qmp_addr.setFixedWidth(100); self._qmp_addr.setPlaceholderText("addr hex")
        self._qmp_len  = QLineEdit("16"); self._qmp_len.setFixedWidth(44); self._qmp_len.setPlaceholderText("bytes")
        b_qmp_rd = colored_btn("Read Guest RAM", C["accent"]); b_qmp_rd.clicked.connect(self._qmp_read_mem)
        b_qmp_save = colored_btn("Save Snapshot", C["purple"]); b_qmp_save.clicked.connect(lambda: self._qmp_snapshot("save"))
        b_qmp_load = QPushButton("Load Snapshot"); b_qmp_load.clicked.connect(lambda: self._qmp_snapshot("load"))
        qmp_row.addWidget(QLabel("Addr:")); qmp_row.addWidget(self._qmp_addr)
        qmp_row.addWidget(QLabel("Len:")); qmp_row.addWidget(self._qmp_len)
        qmp_row.addWidget(b_qmp_rd); qmp_row.addWidget(b_qmp_save); qmp_row.addWidget(b_qmp_load); qmp_row.addStretch()
        il.addLayout(qmp_row)
        self._qmp_log = QPlainTextEdit(); self._qmp_log.setReadOnly(True); self._qmp_log.setMaximumHeight(60); il.addWidget(self._qmp_log)

        il.addStretch(); scroll.setWidget(inner); lay.addWidget(scroll)
        self._gdb_timer = QTimer(); self._gdb_timer.timeout.connect(self._poll_gdb); self._gdb_timer.start(3000)

    def _poll_gdb(self):
        """Probe GDB-RSP ports in a thread — 2×0.2 s timeouts must not block the UI."""
        def _check(port):
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(0.2); s.connect(("127.0.0.1", port)); s.close(); return True
            except Exception: return False
        def _t():
            p1234 = _check(1234); p1235 = _check(1235)
            parts = [f":{p} {'✓' if ok else '✗'}" for p, ok in [(1234, p1234), (1235, p1235)]]
            text = "GDB-RSP " + "  ".join(parts)
            color = C["green"] if (p1234 or p1235) else C["muted"]
            QTimer.singleShot(0, lambda: (self._gdb_lbl.setText(text),
                                          self._gdb_lbl.setStyleSheet(f"color:{color}")))
        threading.Thread(target=_t, daemon=True).start()

    def _start_all(self):
        self.kuksa._toggle()
        QTimer.singleShot(3000, self.ic._toggle)
        QTimer.singleShot(5000, self.bridge._toggle)
        QTimer.singleShot(5500, self.diag._toggle)
        QTimer.singleShot(5500, self.lin._toggle)

    def _stop_all(self):
        for w in [self.bridge,self.diag,self.lin,self.ic,self.sim,self.kuksa]:
            if w._qp.state() == QProcess.Running: w._qp.terminate()

    def _qmp_send(self, port: int, cmd: dict) -> dict:
        """Send a single QMP command and return the parsed JSON response."""
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.settimeout(2.0)
        s.connect(("127.0.0.1", port))
        # QMP handshake: receive greeting, send capabilities
        greeting = b""
        while b"\n" not in greeting: greeting += s.recv(512)
        s.sendall(b'{"execute":"qmp_capabilities"}\n')
        ack = b""
        while b"\n" not in ack: ack += s.recv(512)
        s.sendall((json.dumps(cmd) + "\n").encode())
        resp = b""
        while b"\n" not in resp: resp += s.recv(4096)
        s.close()
        return json.loads(resp.strip())

    def _qmp_read_mem(self):
        def _t():
            try:
                addr = int(self._qmp_addr.text().strip(), 0)
                length = int(self._qmp_len.text().strip())
                import tempfile, os
                tmp = tempfile.mktemp(suffix=".bin")
                resp = self._qmp_send(4444, {"execute": "memsave", "arguments": {"val": addr, "size": length, "filename": tmp}})
                if "error" in resp:
                    self._qmp_log.appendPlainText(f"QMP error: {resp['error']}")
                else:
                    data = open(tmp, "rb").read() if os.path.exists(tmp) else b""
                    hex_str = " ".join(f"{b:02X}" for b in data)
                    self._qmp_log.appendPlainText(f"0x{addr:08X} [{length}B]: {hex_str}")
                    try: os.unlink(tmp)
                    except OSError: pass
            except Exception as e:
                self._qmp_log.appendPlainText(f"QMP read: {e}")
        threading.Thread(target=_t, daemon=True).start()

    def _qmp_snapshot(self, action: str):
        def _t():
            try:
                if action == "save":
                    resp = self._qmp_send(4444, {"execute": "savevm", "arguments": {"name": "opensdv_snap"}})
                else:
                    resp = self._qmp_send(4444, {"execute": "loadvm", "arguments": {"name": "opensdv_snap"}})
                if "error" in resp:
                    self._qmp_log.appendPlainText(f"QMP {action}: {resp['error']}")
                else:
                    self._qmp_log.appendPlainText(f"QMP {action}vm: OK — {resp}")
            except Exception as e:
                self._qmp_log.appendPlainText(f"QMP {action}: {e}")
        threading.Thread(target=_t, daemon=True).start()


# ══════════════════════════════════════════════════════════════════
# Tab 7: Test Studio
# ══════════════════════════════════════════════════════════════════
class TestStudioWidget(QWidget):
    def __init__(self):
        super().__init__(); lay = QHBoxLayout(self)
        left = QWidget(); ll = QVBoxLayout(left); left.setFixedWidth(280)
        ll.addWidget(section_label("Test Suites  ≡ vTestStudio"))
        self.tt = QTreeWidget(); self.tt.setHeaderLabel("Test file")
        for d,label in [(_UNIT,"Unit Tests (07)"),(_INT,"Integration Tests (08)")]:
            if d.exists():
                folder = QTreeWidgetItem(self.tt,[label]); folder.setForeground(0,QColor(C["accent"]))
                for f in sorted(d.glob("test_*.py")): QTreeWidgetItem(folder,[f.name])
                folder.setExpanded(True)
        ll.addWidget(self.tt)
        br = QHBoxLayout()
        self.btn_run = colored_btn("▶ Run Selected",C["green"]); self.btn_run.clicked.connect(self._run)
        b_all = QPushButton("Run All"); b_all.clicked.connect(self._run_all)
        self.cov_cb   = QCheckBox("Coverage");    self.cov_cb.setToolTip("Add --cov to pytest (requires pytest-cov)")
        self.html_cb  = QCheckBox("HTML Report"); self.html_cb.setToolTip("Generate pytest-html report")
        self.junit_cb = QCheckBox("JUnit XML");   self.junit_cb.setToolTip("Generate --junitxml report for CI")
        br.addWidget(self.btn_run); br.addWidget(b_all); br.addWidget(self.cov_cb); br.addWidget(self.html_cb); br.addWidget(self.junit_cb)
        ll.addLayout(br)
        b_gen = colored_btn("Generate CAPL Test Script", C["purple"]); b_gen.clicked.connect(self._gen_capl); ll.addWidget(b_gen)
        b_imp_req = QPushButton("Import Reqs CSV"); b_imp_req.clicked.connect(self._import_reqs_csv); ll.addWidget(b_imp_req)
        lay.addWidget(left)
        right = QWidget(); rl = QVBoxLayout(right)
        splitter = QSplitter(Qt.Vertical)

        # ── Results panel ──────────────────────────────────────────
        res_w = QWidget(); res_l = QVBoxLayout(res_w); res_l.setContentsMargins(0,0,0,0)
        res_l.addWidget(section_label("Results  ≡ vTestStudio"))
        self._pl = mk_label("PASS: 0",bold=True,color=C["green"]); self._fl = mk_label("FAIL: 0",bold=True,color=C["red"]); self._sl = mk_label("SKIP: 0",muted=True)
        self._cov_lbl = mk_label("",muted=True,color=C["cyan"])
        sr = QHBoxLayout()
        for w in [self._pl,self._fl,self._sl,self._cov_lbl]: sr.addWidget(w)
        self._report_btn = QPushButton("Open HTML Report"); self._report_btn.clicked.connect(self._open_report)
        self._report_btn.setVisible(False); sr.addWidget(self._report_btn)
        sr.addStretch(); res_l.addLayout(sr)
        # Verdict summary bar ≡ vTestStudio verdict panel
        self._verdict_bar = QWidget(); self._verdict_bar.setFixedHeight(10)
        self._verdict_bar.setStyleSheet(f"background:{C['surface2']};border-radius:5px;")
        res_l.addWidget(self._verdict_bar)
        self.rt = QTableWidget(0,3); self.rt.setHorizontalHeaderLabels(["Status","Test","Duration"])
        self.rt.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch)
        self.rt.verticalHeader().setVisible(False); self.rt.verticalHeader().setDefaultSectionSize(22); res_l.addWidget(self.rt)
        res_l.addWidget(section_label("Console"))
        self.console = QTextEdit(); self.console.setReadOnly(True); self.console.setMaximumHeight(160); res_l.addWidget(self.console)
        splitter.addWidget(res_w)

        # ── Requirement tracing ≡ vTestStudio req coverage ────────
        req_w = QWidget(); req_l = QVBoxLayout(req_w); req_l.setContentsMargins(0,0,0,0)
        req_l.addWidget(section_label("Requirement Tracing  ≡ vTestStudio / reqforge"))
        req_hdr = QHBoxLayout()
        b_load_req = QPushButton("Load Requirements"); b_load_req.clicked.connect(self._load_reqs)
        self._req_cov_lbl = mk_label("Coverage: —", muted=True, color=C["cyan"])
        req_hdr.addWidget(b_load_req); req_hdr.addWidget(self._req_cov_lbl); req_hdr.addStretch()
        req_l.addLayout(req_hdr)
        self._req_table = QTableWidget(0, 4)
        self._req_table.setHorizontalHeaderLabels(["Req ID", "Description", "Status", "Test"])
        self._req_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self._req_table.verticalHeader().setVisible(False)
        self._req_table.verticalHeader().setDefaultSectionSize(22)
        req_l.addWidget(self._req_table)
        splitter.addWidget(req_w)
        splitter.setSizes([420, 240])
        rl.addWidget(splitter); lay.addWidget(right,1)

        self._qp = QProcess(self)
        self._qp.readyReadStandardOutput.connect(self._out)
        self._qp.readyReadStandardError.connect(lambda: self.console.insertPlainText(self._qp.readAllStandardError().data().decode(errors="replace")))
        self._qp.finished.connect(self._fin); self._buf = ""; self._report_path = None
        self._load_reqs()   # populate on start if reqforge is available

    def _run(self):
        sel = self.tt.selectedItems(); paths = []
        for item in sel:
            txt = item.text(0)
            if txt.endswith(".py"):
                p = item.parent(); base = _UNIT if "Unit" in (p.text(0) if p else "") else _INT
                paths.append(str(base/txt))
        if paths: self._launch(paths)

    def _run_all(self): self._launch([str(_UNIT),str(_INT)])

    def _launch(self, paths):
        self.console.clear(); self.rt.setRowCount(0); self._buf = ""
        self._report_path = None; self._report_btn.setVisible(False)
        cmd = ["python3","-m","pytest","-v","--tb=short"]
        if self.cov_cb.isChecked():
            cmd += ["--cov=.", "--cov-report=term-missing"]
        if self.html_cb.isChecked():
            rp = _HERE/f"test_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
            cmd += [f"--html={rp}", "--self-contained-html"]
            self._report_path = str(rp)
        if self.junit_cb.isChecked():
            jp = _HERE/f"junit_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xml"
            cmd += [f"--junitxml={jp}"]
        cmd += paths
        self._qp.setWorkingDirectory(str(_HERE)); self._qp.start(cmd[0],cmd[1:])

    def _open_report(self):
        if self._report_path and Path(self._report_path).exists():
            import subprocess as _sp
            _sp.Popen(["xdg-open", self._report_path])

    def _out(self):
        txt = self._qp.readAllStandardOutput().data().decode(errors="replace")
        self.console.moveCursor(QTextCursor.End); self.console.insertPlainText(txt); self._buf += txt
        for line in txt.splitlines():
            m = re.match(r"(PASSED|FAILED|ERROR|SKIPPED)\s+(.*?)\s+\[",line)
            if m:
                row = self.rt.rowCount(); self.rt.insertRow(row); s = m.group(1)
                si = QTableWidgetItem(s); si.setForeground(QColor(C["green"] if s=="PASSED" else C["red"] if s in ("FAILED","ERROR") else C["muted"]))
                self.rt.setItem(row,0,si); self.rt.setItem(row,1,QTableWidgetItem(m.group(2)))

    def _fin(self, code, _):
        m = re.search(r"(\d+) passed(?:.*?(\d+) failed)?(?:.*?(\d+) skipped)?",self._buf)
        if m:
            passed = int(m.group(1) or 0); failed = int(m.group(2) or 0)
            self._pl.setText(f"PASS: {passed}"); self._fl.setText(f"FAIL: {failed}"); self._sl.setText(f"SKIP: {m.group(3) or 0}")
            # Update requirement coverage based on test pass/fail
            self._update_req_coverage(passed, failed)
        mc = re.search(r"TOTAL\s+\d+\s+\d+\s+(\d+)%", self._buf)
        if mc: self._cov_lbl.setText(f"Coverage: {mc.group(1)}%")
        if self._report_path and Path(self._report_path).exists():
            self._report_btn.setVisible(True)

    def _load_reqs(self):
        """Load requirements from opensdv.core.reqforge; fall back to static list."""
        self._req_table.setRowCount(0)
        reqs = []
        try:
            sys.path.insert(0, str(_PROJ))
            from opensdv.core.reqforge import list_requirements
            for r in list_requirements():
                reqs.append({
                    "id": r.get("id","?"),
                    "description": r.get("description",""),
                    "status": r.get("status","draft"),
                    "test": ", ".join(r.get("links",{}).get("test_function",[])),
                })
        except (ImportError, AttributeError, TypeError):
            # Static fallback: typical CC requirements
            reqs = [
                {"id":"CC-REQ-001","description":"CC shall activate when speed >= min_speed","status":"verified","test":"test_cc_activation"},
                {"id":"CC-REQ-002","description":"CC shall deactivate on brake press","status":"verified","test":"test_brake_override"},
                {"id":"CC-REQ-003","description":"UDS DID 0xDA00 shall return CC state","status":"verified","test":"test_uds_did_cc_state"},
                {"id":"CC-REQ-004","description":"PID output shall not exceed ±100%","status":"implemented","test":"test_pid_limits"},
                {"id":"CC-REQ-005","description":"NM: all nodes shall enter BUS-SLEEP within timeout","status":"draft","test":""},
                {"id":"CC-REQ-006","description":"LIN body signals shall be published at 20ms cycle","status":"implemented","test":""},
                {"id":"CC-REQ-007","description":"XCP DOWNLOAD shall persist calibration across sessions","status":"draft","test":""},
                {"id":"CC-REQ-008","description":"DTC P0001 shall set when CC enters FAULT state","status":"verified","test":"test_dtc_fault"},
            ]
        except Exception:
            pass

        for r in reqs:
            row = self._req_table.rowCount(); self._req_table.insertRow(row)
            ri = QTableWidgetItem(r.get("id","?")); ri.setForeground(QColor(C["accent"])); self._req_table.setItem(row,0,ri)
            self._req_table.setItem(row,1,QTableWidgetItem(r.get("description","")))
            st = r.get("status","draft")
            si = QTableWidgetItem(st)
            color = C["green"] if st=="verified" else C["yellow"] if st=="implemented" else C["muted"]
            si.setForeground(QColor(color)); self._req_table.setItem(row,2,si)
            self._req_table.setItem(row,3,QTableWidgetItem(r.get("test","")))

        total = self._req_table.rowCount()
        verified = sum(1 for r in range(total)
                       if (self._req_table.item(r,2) or QTableWidgetItem()).text() == "verified")
        pct = int(100*verified/total) if total else 0
        self._req_cov_lbl.setText(f"Coverage: {verified}/{total} ({pct}%)")

    def _update_req_coverage(self, passed: int, failed: int):
        """After a test run, mark reqs whose test name appeared in the passing/failing output."""
        for row in range(self._req_table.rowCount()):
            test_name = (self._req_table.item(row,3) or QTableWidgetItem()).text()
            if not test_name: continue
            if test_name in self._buf:
                # Check if it passed or failed
                if re.search(rf"PASSED.*{re.escape(test_name)}", self._buf):
                    si = QTableWidgetItem("verified"); si.setForeground(QColor(C["green"])); self._req_table.setItem(row,2,si)
                elif re.search(rf"FAILED.*{re.escape(test_name)}", self._buf):
                    si = QTableWidgetItem("failed"); si.setForeground(QColor(C["red"])); self._req_table.setItem(row,2,si)
        # Update verdict summary bar
        total = passed + failed
        pct = passed / total if total else 0
        bar_w = max(1, int(self._verdict_bar.width() * pct))
        green = C["green"] if pct >= 0.9 else C["yellow"] if pct >= 0.5 else C["red"]
        self._verdict_bar.setStyleSheet(
            f"background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            f"stop:0 {green}, stop:{pct:.3f} {green}, "
            f"stop:{min(pct+0.001,1):.3f} {C['surface2']}, stop:1 {C['surface2']});border-radius:5px;"
        )

    def _import_reqs_csv(self):
        """Import requirements from a CSV file — ≡ vTestStudio external requirement file import."""
        path, _ = QFileDialog.getOpenFileName(self, "Import Requirements CSV", str(_HERE), "CSV (*.csv);;All Files (*)")
        if not path: return
        try:
            self._req_table.setRowCount(0)
            with open(path, newline="") as f:
                reader = csv.DictReader(f)
                for r in reader:
                    # Accept columns: id/req_id, description/desc, status, test/test_function
                    rid   = r.get("id") or r.get("req_id") or r.get("ID","?")
                    desc  = r.get("description") or r.get("desc") or r.get("Description","")
                    st    = r.get("status") or r.get("Status","draft")
                    test  = r.get("test") or r.get("test_function") or r.get("Test","")
                    row = self._req_table.rowCount(); self._req_table.insertRow(row)
                    ri = QTableWidgetItem(rid); ri.setForeground(QColor(C["accent"])); self._req_table.setItem(row,0,ri)
                    self._req_table.setItem(row,1,QTableWidgetItem(desc))
                    si = QTableWidgetItem(st)
                    color = C["green"] if st=="verified" else C["yellow"] if st=="implemented" else C["muted"]
                    si.setForeground(QColor(color)); self._req_table.setItem(row,2,si)
                    self._req_table.setItem(row,3,QTableWidgetItem(test))
            total = self._req_table.rowCount()
            verified = sum(1 for r in range(total) if (self._req_table.item(r,2) or QTableWidgetItem()).text()=="verified")
            pct = int(100*verified/total) if total else 0
            self._req_cov_lbl.setText(f"Coverage: {verified}/{total} ({pct}%)  — {Path(path).name}")
        except Exception as e:
            self._req_cov_lbl.setText(f"Import error: {e}")

    def _gen_capl(self):
        """Generate CAPL skeleton test script from requirements in the req table."""
        lines = [
            '/*@!Encoding:UTF-8*/',
            '// Auto-generated CAPL test script — openSDV  ≡ Vector vTestStudio CAPL',
            f'// Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}',
            '',
            'includes { }',
            '',
            'variables {',
            '  testcase_id tc;',
            '}',
            '',
        ]
        for row in range(self._req_table.rowCount()):
            req_id  = (self._req_table.item(row,0) or QTableWidgetItem()).text() or f"REQ_{row+1:03d}"
            desc    = (self._req_table.item(row,1) or QTableWidgetItem()).text() or "requirement"
            safe_id = re.sub(r'\W+','_', req_id)
            lines += [
                f'testcase TC_{safe_id}() {{',
                f'  // {desc}',
                f'  tc = testcaseId();',
                f'  testStep("TC_{safe_id}", "{desc}");',
                f'  // TODO: add stimulus and check here',
                f'  testStepPass("TC_{safe_id}", "placeholder — not yet implemented");',
                '}',
                '',
            ]
        lines += [
            'void MainTest() {',
        ]
        for row in range(self._req_table.rowCount()):
            req_id  = (self._req_table.item(row,0) or QTableWidgetItem()).text() or f"REQ_{row+1:03d}"
            safe_id = re.sub(r'\W+','_', req_id)
            lines.append(f'  TC_{safe_id}();')
        lines += ['}', '']

        out_path = _UNIT / "tc_requirements.can"
        try:
            out_path.write_text("\n".join(lines))
            self.console.append(f"CAPL script generated: {out_path}")
            self.console.append(f"  {self._req_table.rowCount()} test cases")
        except Exception as e:
            self.console.append(f"[ERR] CAPL gen: {e}")


# ══════════════════════════════════════════════════════════════════
# Tab 8: Logger
# ══════════════════════════════════════════════════════════════════
class LoggerWidget(QWidget):
    def __init__(self, uart_path):
        super().__init__(); self._uart_path = uart_path
        self._lf = None; self._wr = None; self._st = None; self._rows = 0
        self._thread = None; self._csv_path = None; self._frames_buf = []; self._msg_state = {}
        self._frames_lock = threading.Lock()
        self._lin_thread_log = None   # LinTraceThread for logger
        lay = QVBoxLayout(self)
        hdr = QHBoxLayout()
        self.btn_start = colored_btn("⏺ Start Logging",C["green"]); self.btn_start.clicked.connect(self._start)
        self.btn_stop  = colored_btn("■ Stop",C["red"]);             self.btn_stop.clicked.connect(self._stop); self.btn_stop.setEnabled(False)
        self._ch_uart = QCheckBox("UART"); self._ch_uart.setChecked(True)
        self._ch_can  = QCheckBox("CAN");  self._ch_can.setChecked(True)
        self._ch_lin  = QCheckBox("LIN");  self._ch_lin.setChecked(False)
        hdr.addWidget(self.btn_start); hdr.addWidget(self.btn_stop)
        hdr.addWidget(mk_label("Channels:", muted=True))
        hdr.addWidget(self._ch_uart); hdr.addWidget(self._ch_can); hdr.addWidget(self._ch_lin)
        hdr.addStretch(); lay.addLayout(hdr)
        self._can_thread_log = None   # CanTraceThread for logger
        info = QGroupBox("Log File  ≡ CANoe Logger (CSV / MF4 / BLF)"); ig = QVBoxLayout(info)
        self.pl = mk_label("Not started",muted=True); self.rl = mk_label("0 rows",muted=True); self.dl = mk_label("",muted=True)
        for w in [self.pl,self.rl,self.dl]: ig.addWidget(w)
        er = QHBoxLayout()
        self.btn_mf4 = QPushButton("Export MF4"); self.btn_mf4.clicked.connect(self._export_mf4); self.btn_mf4.setEnabled(False)
        self.btn_blf = QPushButton("Export BLF"); self.btn_blf.clicked.connect(self._export_blf); self.btn_blf.setEnabled(False)
        er.addWidget(self.btn_mf4); er.addWidget(self.btn_blf); er.addStretch(); ig.addLayout(er)
        lay.addWidget(info)

        # Trigger-based logging ≡ CANoe Trigger / Start Condition
        tg = QGroupBox("Trigger  ≡ CANoe Logger Start Condition"); tgl = QHBoxLayout(tg)
        self._trig_sig = QComboBox()
        for k,desc in [("V","V: Speed km/h"),("N","N: RPM"),("S","S: CC State"),("B","B: Brake"),("F","F: Fuel Low")]:
            self._trig_sig.addItem(desc, k)
        self._trig_op = QComboBox(); self._trig_op.addItems([">","<","==","!=",">=","<="])
        self._trig_val = QLineEdit("30"); self._trig_val.setFixedWidth(60)
        self._trig_cb = QCheckBox("Start on Trigger"); self._trig_cb.setToolTip("Log starts automatically when condition is met")
        self._trig_lbl = mk_label("Trigger: off", muted=True)
        tgl.addWidget(self._trig_cb); tgl.addWidget(QLabel("  when"))
        tgl.addWidget(self._trig_sig); tgl.addWidget(self._trig_op); tgl.addWidget(self._trig_val)
        tgl.addWidget(self._trig_lbl); tgl.addStretch()
        lay.addWidget(tg)
        self._trig_active = False  # True once condition was met and logging started via trigger

        # Replay section
        rg = QGroupBox("Replay  ≡ CANoe Replay Block"); rgl = QHBoxLayout(rg)
        self.replay_path = QLineEdit(); self.replay_path.setPlaceholderText("CSV log file path …")
        b_browse = QPushButton("Browse"); b_browse.clicked.connect(self._browse_replay)
        self.btn_replay = colored_btn("▶ Replay", C["accent"]); self.btn_replay.clicked.connect(self._replay)
        self.replay_speed = QComboBox(); self.replay_speed.addItems(["1×","2×","5×","10×"])
        rgl.addWidget(QLabel("File:")); rgl.addWidget(self.replay_path,1); rgl.addWidget(b_browse)
        rgl.addWidget(QLabel("Speed:")); rgl.addWidget(self.replay_speed); rgl.addWidget(self.btn_replay)
        lay.addWidget(rg)

        lay.addWidget(section_label("Preview (last 50)  ≡ CANoe Logger"))
        self.preview = QTableWidget(0,3); self.preview.setHorizontalHeaderLabels(["Timestamp","Signal","Value"])
        self.preview.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch)
        self.preview.verticalHeader().setVisible(False); self.preview.verticalHeader().setDefaultSectionSize(20)
        lay.addWidget(self.preview)
        # Session statistics ≡ CANoe Logger statistics panel
        self._stats_lbl = mk_label("", muted=True); lay.addWidget(self._stats_lbl)
        self._timer = QTimer(); self._timer.timeout.connect(self._update_stats)
        self._bytes_written = 0

    def _start(self):
        path = _HERE/f"log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        self._csv_path = path; self._frames_buf = []
        self._lf = open(path,"w",newline=""); self._wr = csv.writer(self._lf)
        self._wr.writerow(["timestamp_ms","protocol","channel","signal","value"])
        self._st = time.time(); self._rows = 0; self._bytes_written = 0
        self.pl.setText(str(path)); self.pl.setStyleSheet(f"color:{C['accent']}")
        self.btn_start.setEnabled(False); self.btn_stop.setEnabled(True); self._timer.start(1000)
        if self._ch_uart.isChecked():
            self._thread = UartTraceThread(self._uart_path); self._thread.new_entry.connect(self._log); self._thread.start()
        if self._ch_can.isChecked():
            self._can_thread_log = CanTraceThread()
            self._can_thread_log.can_raw.connect(self._on_can_frame)
            self._can_thread_log.start()
        if self._ch_lin.isChecked():
            self._lin_thread_log = LinTraceThread()
            self._lin_thread_log.lin_raw.connect(self._on_lin_frame)
            self._lin_thread_log.start()

    def _stop(self):
        if self._thread: self._thread.stop(); self._thread = None
        if self._can_thread_log: self._can_thread_log.stop(); self._can_thread_log = None
        if self._lin_thread_log: self._lin_thread_log.stop(); self._lin_thread_log = None
        if self._lf: self._lf.close(); self._lf = None
        self._timer.stop(); self.btn_start.setEnabled(True); self.btn_stop.setEnabled(False)
        self._trig_active = False; self._trig_lbl.setText("Trigger: off"); self._trig_lbl.setStyleSheet(f"color:{C['muted']}")
        if self._csv_path: self.btn_mf4.setEnabled(True); self.btn_blf.setEnabled(True)

    def _update_stats(self):
        if not self._st: return
        dur = int(time.time() - self._st)
        rate = self._rows / dur if dur else 0
        kb = self._bytes_written / 1024
        self.rl.setText(f"Rows: {self._rows}")
        self.dl.setText(f"Duration: {dur}s")
        self._stats_lbl.setText(f"Rate: {rate:.1f} frames/s  |  {kb:.1f} KB written  |  {dur}s elapsed")

    def _check_trigger(self, name, value):
        if not self._trig_cb.isChecked() or self._trig_active: return
        sig_key = self._trig_sig.currentData()
        if name != sig_key: return
        try:
            lv = float(value); rv = float(self._trig_val.text())
            op = self._trig_op.currentText()
            met = (op==">" and lv>rv) or (op=="<" and lv<rv) or (op=="==" and lv==rv) or \
                  (op=="!=" and lv!=rv) or (op==">=" and lv>=rv) or (op=="<=" and lv<=rv)
            if met:
                self._trig_active = True
                self._trig_lbl.setText(f"Triggered! {sig_key}{op}{rv}"); self._trig_lbl.setStyleSheet(f"color:{C['green']}")
                if not self._wr: self._start()
        except (ValueError, TypeError): pass

    def _log(self, ts, proto, _ch, name, value):
        self._check_trigger(name, value)
        if not self._wr: return
        if not self._ch_uart.isChecked(): return
        t_ms = int((time.time()-self._st)*1000)
        channel = "UART_src"
        row_str = f"{t_ms},{proto},{channel},{name},{value}\n"
        self._bytes_written += len(row_str.encode())
        self._wr.writerow([t_ms,proto,channel,name,value]); self._rows += 1
        # Accumulate CAN frames for MF4/BLF using DBC encoding where possible
        _UART_TO_DBC: dict = {
            "V": (200, "VehicleSpeed", 10.0),
            "A": (201, "ActualSpeed",  10.0),
            "S": (100, "CC_State",      1.0),
            "T": (100, "CC_SetSpeed",   1.0),
            "B": (300, "BrakePedal",    1.0),
            "K": (100, "CCActive",      1.0),
        }
        frame_data = None
        can_id = hash(name) & 0x7FF
        if name in _UART_TO_DBC:
            msg_id, sig_name, raw_factor = _UART_TO_DBC[name]
            can_id = msg_id
            try:
                raw_val = float(value) * raw_factor
                self._msg_state.setdefault(msg_id, {})[sig_name] = raw_val
                db = _get_dbc()
                dbc_msg = db.get(msg_id)
                if dbc_msg is not None:
                    sys.path.insert(0, str(_PROJ))
                    from opensdv.core.dbc import encode as dbc_encode
                    frame_data = dbc_encode(dbc_msg, self._msg_state[msg_id])
            except Exception:
                frame_data = None
        if frame_data is None:
            try:
                frame_data = struct.pack("<f", float(value)).ljust(8, b"\x00")
            except (ValueError, struct.error):
                frame_data = b"\x00" * 8
        with self._frames_lock:
            self._frames_buf.append({
                "time": self._st + t_ms/1000.0,
                "channel": "uart0",
                "id": can_id,
                "data": frame_data.hex(),
            })
        if self.preview.rowCount() >= 50: self.preview.removeRow(0)
        row = self.preview.rowCount(); self.preview.insertRow(row)
        self.preview.setItem(row,0,QTableWidgetItem(ts)); self.preview.setItem(row,1,QTableWidgetItem(name))
        vi = QTableWidgetItem(value); vi.setForeground(QColor(C["green"])); self.preview.setItem(row,2,vi)
        self.preview.scrollToBottom()

    def _on_can_frame(self, ts_s: float, arb_id: int, data: bytes) -> None:
        """Handle CAN_vcan0 raw frame for multi-channel logging."""
        if not self._wr or not self._ch_can.isChecked(): return
        t_ms = int((ts_s - self._st) * 1000) if self._st else 0
        decoded = _dbc_decode(arb_id, data)
        channel = "CAN_vcan0"
        # Write raw frame as one row; decoded signals as individual rows
        row_str = f"{t_ms},CAN,{channel},0x{arb_id:03X},{decoded}\n"
        self._bytes_written += len(row_str.encode())
        self._wr.writerow([t_ms, "CAN", channel, f"0x{arb_id:03X}", decoded]); self._rows += 1
        # Buffer CAN frame for MF4/BLF export
        with self._frames_lock:
            self._frames_buf.append({
                "time": ts_s,
                "channel": channel,
                "id": arb_id,
                "data": data.hex(),
            })
        # Update preview
        ts_str = datetime.fromtimestamp(ts_s).strftime("%H:%M:%S.%f")[:-3]
        if self.preview.rowCount() >= 50: self.preview.removeRow(0)
        pr = self.preview.rowCount(); self.preview.insertRow(pr)
        self.preview.setItem(pr, 0, QTableWidgetItem(ts_str))
        self.preview.setItem(pr, 1, QTableWidgetItem(f"0x{arb_id:03X}"))
        vi = QTableWidgetItem(decoded); vi.setForeground(QColor(C["accent"])); self.preview.setItem(pr, 2, vi)
        self.preview.scrollToBottom()

    def _on_lin_frame(self, ts_s: float, frame_id: int, data: bytes) -> None:
        """Handle LIN raw frame for multi-channel logging."""
        if not self._wr or not self._ch_lin.isChecked(): return
        t_ms = int((ts_s - self._st) * 1000) if self._st else 0
        channel = "LIN_lin0"
        self._wr.writerow([t_ms, "LIN", channel, f"0x{frame_id:02X}", data.hex().upper()])
        self._rows += 1
        self._bytes_written += len(f"{t_ms},LIN,{channel},0x{frame_id:02X},{data.hex().upper()}\n")
        # Buffer per-byte signals for MF4/BLF export
        with self._frames_lock:
            for i, b in enumerate(data):
                self._frames_buf.append({
                    "time": ts_s,
                    "channel": channel,
                    "id": frame_id,
                    "signal": f"LIN_0x{frame_id:02X}_B{i}",
                    "value": float(b),
                })
        # Update preview
        ts_str = datetime.fromtimestamp(ts_s).strftime("%H:%M:%S.%f")[:-3]
        if self.preview.rowCount() >= 50: self.preview.removeRow(0)
        pr = self.preview.rowCount(); self.preview.insertRow(pr)
        self.preview.setItem(pr, 0, QTableWidgetItem(ts_str))
        self.preview.setItem(pr, 1, QTableWidgetItem(f"LIN 0x{frame_id:02X}"))
        vi = QTableWidgetItem(data.hex().upper()); vi.setForeground(QColor(C["orange"])); self.preview.setItem(pr, 2, vi)
        self.preview.scrollToBottom()

    def _export_mf4(self):
        def _t():
            try:
                sys.path.insert(0, str(_PROJ))
                from opensdv.core import mf4
                out = str(self._csv_path).replace(".csv", ".mf4")
                with self._frames_lock:
                    frames_copy = list(self._frames_buf)
                mf4.write_frames(out, frames_copy)
                self.pl.setText(f"MF4 → {out}"); self.pl.setStyleSheet(f"color:{C['cyan']}")
            except ImportError:
                self.pl.setText("MF4 export: install asammdf (pip install asammdf)"); self.pl.setStyleSheet(f"color:{C['yellow']}")
            except Exception as e:
                self.pl.setText(f"MF4 error: {e}"); self.pl.setStyleSheet(f"color:{C['red']}")
        threading.Thread(target=_t, daemon=True).start()

    def _export_blf(self):
        def _t():
            try:
                sys.path.insert(0, str(_PROJ))
                from opensdv.core import blf
                out = str(self._csv_path).replace(".csv", ".blf")
                with self._frames_lock:
                    frames_copy = list(self._frames_buf)
                blf.write_frames(out, frames_copy)
                self.pl.setText(f"BLF → {out}"); self.pl.setStyleSheet(f"color:{C['cyan']}")
            except Exception as e:
                self.pl.setText(f"BLF error: {e}"); self.pl.setStyleSheet(f"color:{C['red']}")
        threading.Thread(target=_t, daemon=True).start()

    def _browse_replay(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open CSV log", str(_HERE), "CSV files (*.csv)")
        if path: self.replay_path.setText(path)

    def _replay(self):
        path = self.replay_path.text().strip()
        if not path or not Path(path).exists():
            self.replay_path.setStyleSheet(f"border:1px solid {C['red']};"); return
        self.replay_path.setStyleSheet("")
        speeds = {"1×":1.0,"2×":2.0,"5×":5.0,"10×":10.0}
        speed = speeds.get(self.replay_speed.currentText(), 1.0)
        def _t():
            try:
                # Group rows by timestamp_ms to build full UART state per tick
                rows = []
                with open(path, newline="") as f:
                    rdr = csv.DictReader(f)
                    for row in rdr: rows.append(row)
                if not rows: return
                # Build ordered list of (ts_ms, {signal:value}) snapshots
                ticks = defaultdict(dict)
                for row in rows:
                    t_ms = row.get("timestamp_ms","0")
                    ticks[t_ms][row.get("signal","?")] = row.get("value","0")
                sorted_ticks = sorted(ticks.items(), key=lambda x: float(x[0]))

                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                s.connect(self._uart_path); s.setblocking(False)
                # Running state dict — carry values across ticks
                state = {"V":"0.0","A":"0.0","S":"0","B":"0","P":"0.0","T":"60.0",
                         "H":"IDLE","D":"0","F":"0","L":"0","R":"0","X":"0","N":"0.0","M":"1","E":"1"}
                t0_ms = float(sorted_ticks[0][0])
                for t_ms_str, sigs in sorted_ticks:
                    t_ms = float(t_ms_str)
                    delay = (t_ms - t0_ms) / 1000.0 / speed
                    if delay > 0: time.sleep(delay)
                    t0_ms = t_ms
                    state.update(sigs)
                    # Build complete UART line from merged state
                    uart_line = (f"V:{state['V']} A:{state['A']} S:{state['S']} B:{state['B']} "
                                 f"P:{state['P']} T:{state['T']} H:{state['H']} D:{state['D']} "
                                 f"F:{state['F']} L:{state['L']} R:{state['R']} X:{state['X']} "
                                 f"N:{state['N']} M:{state.get('M','1')} E:{state.get('E','1')}\n")
                    try: s.sendall(uart_line.encode())
                    except Exception: break
                s.close()
            except Exception:
                pass
        threading.Thread(target=_t, daemon=True).start()


# ══════════════════════════════════════════════════════════════════
# CAPL inline IDE helpers
# ══════════════════════════════════════════════════════════════════
class PythonHighlighter(QSyntaxHighlighter):
    """Minimal Python syntax highlighter — VS Code Dark+ palette."""
    def __init__(self, document):
        super().__init__(document)
        kw_fmt = QTextCharFormat(); kw_fmt.setForeground(QColor("#4d9fff")); kw_fmt.setFontWeight(QFont.Bold)
        str_fmt = QTextCharFormat(); str_fmt.setForeground(QColor("#ce9178"))
        cmt_fmt = QTextCharFormat(); cmt_fmt.setForeground(QColor("#6a9955")); cmt_fmt.setFontItalic(True)
        dec_fmt = QTextCharFormat(); dec_fmt.setForeground(QColor("#dcdcaa"))
        num_fmt = QTextCharFormat(); num_fmt.setForeground(QColor("#b5cea8"))
        blt_fmt = QTextCharFormat(); blt_fmt.setForeground(QColor("#4ec9b0"))
        kws = r"\b(False|None|True|and|as|assert|async|await|break|class|continue|def|del|elif|else|except|finally|for|from|global|if|import|in|is|lambda|nonlocal|not|or|pass|raise|return|try|while|with|yield)\b"
        blts = r"\b(print|len|range|int|float|str|list|dict|tuple|set|bool|type|isinstance|hasattr|getattr|setattr|open|zip|map|filter|enumerate|sorted|reversed|any|all|sum|min|max|abs)\b"
        self._rules = [
            (re.compile(kws),                              kw_fmt),
            (re.compile(blts),                             blt_fmt),
            (re.compile(r"@\w+"),                          dec_fmt),
            (re.compile(r"\b\d+(\.\d+)?\b"),               num_fmt),
            (re.compile(r'"[^"\\]*(\\.[^"\\]*)*"'),        str_fmt),
            (re.compile(r"'[^'\\]*(\\.[^'\\]*)*'"),        str_fmt),
            (re.compile(r"#[^\n]*"),                        cmt_fmt),
        ]
    def highlightBlock(self, text: str) -> None:
        for pattern, fmt in self._rules:
            for m in pattern.finditer(text):
                self.setFormat(m.start(), m.end() - m.start(), fmt)


class _LineNumberArea(QWidget):
    def __init__(self, editor):
        super().__init__(editor); self._editor = editor
    def sizeHint(self): return QSize(self._editor._gutter_width(), 0)
    def paintEvent(self, event): self._editor.paintLineNumbers(event)


class _CodeEditor(QPlainTextEdit):
    """QPlainTextEdit with line-number gutter and Python syntax highlighting."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._gutter = _LineNumberArea(self)
        self.blockCountChanged.connect(self._update_gutter_width)
        self.updateRequest.connect(self._update_gutter)
        self._update_gutter_width()
        self.setFont(QFont("Monospace", 9))
        self._highlighter = PythonHighlighter(self.document())
        fm = QFontMetrics(self.font())
        self.setTabStopDistance(fm.horizontalAdvance(' ') * 4)

    def _gutter_width(self):
        digits = max(1, len(str(self.blockCount())))
        return 6 + self.fontMetrics().horizontalAdvance('9') * digits

    def _update_gutter_width(self):
        self.setViewportMargins(self._gutter_width(), 0, 0, 0)

    def _update_gutter(self, rect, dy):
        if dy:
            self._gutter.scroll(0, dy)
        else:
            self._gutter.update(0, rect.y(), self._gutter.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_gutter_width()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cr = self.contentsRect()
        self._gutter.setGeometry(QRect(cr.left(), cr.top(), self._gutter_width(), cr.height()))

    def paintLineNumbers(self, event):
        painter = QPainter(self._gutter)
        painter.fillRect(event.rect(), QColor("#1e1e1e"))
        block = self.firstVisibleBlock()
        num = block.blockNumber()
        top = int(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + int(self.blockBoundingRect(block).height())
        h = self.fontMetrics().height()
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                painter.setPen(QColor("#555"))
                painter.drawText(0, top, self._gutter.width() - 3, h, Qt.AlignRight, str(num + 1))
            block = block.next()
            top = bottom
            bottom = top + int(self.blockBoundingRect(block).height())
            num += 1


# ══════════════════════════════════════════════════════════════════
# Tab 9: Scripts / CAPL
# ══════════════════════════════════════════════════════════════════
class ScriptsWidget(QWidget):
    def __init__(self):
        super().__init__(); lay = QHBoxLayout(self)
        left = QWidget(); ll = QVBoxLayout(left); left.setFixedWidth(320)
        ll.addWidget(section_label("Scripts  ≡ CAPL Environment"))
        self.st = QTreeWidget(); self.st.setHeaderLabels(["Script","≡ CAPL Role"])
        self.st.header().setSectionResizeMode(QHeaderView.Stretch)
        self.st.setMaximumHeight(170)
        for path,capl in [
            (str(_SIM/"simulation.py"),          "on start { simulate(); }"),
            (str(_SIM/"multi_node_simulation.py"),"on message / on timer loop"),
            (str(_SIM/"kuksa_publisher.py"),      "sysSetVariable equivalent"),
            (str(_SIM/"cc_diag_server.py"),       "on diagRequest / on udsRequest"),
            (str(_SIM/"lin_body_sim.py"),         "on linFrame / LIN schedule"),
            (str(_SIM/"ic_panel.py"),             "Panel Designer (browser)"),
            (str(_PANEL),                         "Panel Designer (PyQt5)"),
            (str(_SIM/"ic_live_viewer.py"),       "Graphics Window"),
        ]:
            exists = Path(path).exists()
            item = QTreeWidgetItem(self.st,[Path(path).name,capl])
            item.setData(0,Qt.UserRole,path)
            item.setForeground(0,QColor(C["fg"] if exists else C["muted"]))
            item.setForeground(1,QColor(C["muted"]))
        self.st.itemClicked.connect(lambda item,_: (self.dl.setText(item.data(0,Qt.UserRole) or ""),
                                                     self._scan_hooks(item.data(0,Qt.UserRole) or ""),
                                                     self._editor_load_selected()))
        ll.addWidget(self.st)
        self.dl = mk_label("",muted=True); self.dl.setWordWrap(True); ll.addWidget(self.dl)
        br = QHBoxLayout()
        self.br_run  = colored_btn("▶ Run",C["green"]); self.br_run.clicked.connect(self._run)
        self.br_stop = colored_btn("■ Stop",C["red"]);  self.br_stop.clicked.connect(self._stop); self.br_stop.setEnabled(False)
        self.br_sr   = colored_btn("▶ ScriptRunner",C["accent"]); self.br_sr.clicked.connect(self._sr_start)
        self.br_sr_stop = colored_btn("■ SR Stop",C["orange"]); self.br_sr_stop.clicked.connect(self._sr_stop); self.br_sr_stop.setEnabled(False)
        br.addWidget(self.br_run); br.addWidget(self.br_stop)
        br.addWidget(self.br_sr); br.addWidget(self.br_sr_stop); ll.addLayout(br)
        self._sr_runner = None
        # EventBus row ≡ CAPL "Load into Bus" / "Clear Bus"
        br2 = QHBoxLayout()
        b_bus_load  = colored_btn("Load→Bus", C["yellow"]); b_bus_load.clicked.connect(self._bus_load)
        b_bus_clear = colored_btn("Clear Bus", C["red"]);   b_bus_clear.clicked.connect(self._bus_clear)
        self._bus_status = mk_label("Bus: 0 handlers", muted=True)
        br2.addWidget(b_bus_load); br2.addWidget(b_bus_clear); br2.addWidget(self._bus_status, 1)
        ll.addLayout(br2)
        # Loaded Scripts list ≡ CAPL "loaded modules" panel
        ll.addWidget(mk_label("Loaded Scripts:", muted=True))
        self._loaded_scripts_list = QListWidget(); self._loaded_scripts_list.setMaximumHeight(70)
        self._loaded_scripts_list.setSelectionMode(QListWidget.NoSelection)
        ll.addWidget(self._loaded_scripts_list)

        # CAPL event hooks panel ≡ CANoe CAPL on_message / on_timer / on_signal
        ll.addWidget(section_label("Event Hooks  ≡ CAPL on_message / on_timer / on_signal"))
        self._hooks_table = QTableWidget(0, 3)
        self._hooks_table.setHorizontalHeaderLabels(["Type", "Trigger", "Handler"])
        self._hooks_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._hooks_table.verticalHeader().setVisible(False)
        self._hooks_table.verticalHeader().setDefaultSectionSize(20)
        ll.addWidget(self._hooks_table)

        ll.addWidget(section_label("Quick Event  ≡ CAPL environment.write"))
        eq = QHBoxLayout()
        self._event_type = QComboBox()
        self._event_type.addItems(["on_message","on_timer","on_signal","on_start","on_stop","on_key","on_envVar"])
        self._event_trigger = QLineEdit(); self._event_trigger.setPlaceholderText("0x100 / 50ms / RPM")
        self._event_trigger.setFixedWidth(90)
        b_add_hook = QPushButton("+"); b_add_hook.setFixedWidth(28)
        b_add_hook.clicked.connect(self._add_hook)
        b_clear_hooks = QPushButton("Clear"); b_clear_hooks.setFixedWidth(50)
        b_clear_hooks.clicked.connect(self._hooks_table.setRowCount)
        eq.addWidget(self._event_type); eq.addWidget(self._event_trigger); eq.addWidget(b_add_hook); eq.addWidget(b_clear_hooks)
        ll.addLayout(eq); ll.addStretch(); lay.addWidget(left)

        right = QWidget(); rl = QVBoxLayout(right)
        rl.addWidget(section_label("Script Editor  ≡ CANoe CAPL Editor"))
        ed_hdr = QHBoxLayout()
        b_ed_new  = colored_btn("New",  C["accent"]);  b_ed_new.setFixedWidth(44);  b_ed_new.clicked.connect(self._editor_new)
        b_ed_open = colored_btn("Open", C["purple"]); b_ed_open.setFixedWidth(48); b_ed_open.clicked.connect(self._editor_open)
        b_ed_save = colored_btn("Save", C["green"]);  b_ed_save.setFixedWidth(44);  b_ed_save.clicked.connect(self._editor_save)
        self._ed_path_lbl = mk_label("(no file)", muted=True); self._ed_path_lbl.setWordWrap(True)
        ed_hdr.addWidget(b_ed_new); ed_hdr.addWidget(b_ed_open); ed_hdr.addWidget(b_ed_save); ed_hdr.addWidget(self._ed_path_lbl, 1)
        rl.addLayout(ed_hdr)
        self._editor = _CodeEditor(); self._editor.setMaximumHeight(160)
        self._editor.setPlaceholderText("# Select a script from the list, or New to start fresh")
        rl.addWidget(self._editor)
        self._ed_current_path: str = ""

        rl.addWidget(section_label("Console  ≡ CAPL Write Window"))
        self.console = QTextEdit(); self.console.setReadOnly(True); rl.addWidget(self.console)

        # API reference panel
        rl.addWidget(section_label("opensdv.scripting.api  ≡ CAPL decorator reference"))
        api_text = QPlainTextEdit(); api_text.setReadOnly(True); api_text.setMaximumHeight(130)
        api_text.setPlainText(
            "from opensdv.scripting.api import on_message, on_signal, on_timer, on_start, on_stop\n"
            "from opensdv.scripting.api import output, output_signal, sysvar_get, sysvar_set\n\n"
            "@on_message(0x100)          # fires on CAN frame with ID 0x100\n"
            "def cc_status(frame): ...\n\n"
            "@on_signal('RPM', lambda v: v > 6000)   # fires when RPM exceeds 6000\n"
            "def overrev(value): ...\n\n"
            "@on_timer(100)              # fires every 100 ms\n"
            "def heartbeat(): ...\n\n"
            "@on_start\n"
            "def init(): ...\n"
        )
        rl.addWidget(api_text)

        rl.addWidget(section_label("System Variables  ≡ CAPL sysGetVariable / sysSetVariable"))
        sv_row = QHBoxLayout()
        self._sv_name = QLineEdit(); self._sv_name.setPlaceholderText("namespace::variable"); self._sv_name.setFixedWidth(160)
        self._sv_val  = QLineEdit(); self._sv_val.setPlaceholderText("value")
        b_sv_get = colored_btn("Get", C["accent"]); b_sv_get.clicked.connect(self._sysvar_get)
        b_sv_set = colored_btn("Set", C["purple"]); b_sv_set.clicked.connect(self._sysvar_set)
        sv_row.addWidget(QLabel("Name:")); sv_row.addWidget(self._sv_name)
        sv_row.addWidget(QLabel("Value:")); sv_row.addWidget(self._sv_val, 1)
        sv_row.addWidget(b_sv_get); sv_row.addWidget(b_sv_set)
        rl.addLayout(sv_row)
        self._sv_log = QPlainTextEdit(); self._sv_log.setReadOnly(True); self._sv_log.setMaximumHeight(70)
        rl.addWidget(self._sv_log)

        lay.addWidget(right,1)
        self._qp = QProcess(self)
        self._qp.readyReadStandardOutput.connect(lambda: self.console.insertPlainText(self._qp.readAllStandardOutput().data().decode(errors="replace")))
        self._qp.readyReadStandardError.connect(lambda: self.console.insertPlainText(self._qp.readAllStandardError().data().decode(errors="replace")))
        self._qp.finished.connect(lambda _,__: (self.br_run.setEnabled(True),self.br_stop.setEnabled(False)))
        # 100ms QTimer drives @on_timer hooks in EventBus
        self._bus_tick_timer = QTimer(self)
        self._bus_tick_timer.setInterval(100)
        self._bus_tick_timer.timeout.connect(self._bus_tick)
        self._bus_tick_timer.start()

    def _scan_hooks(self, path: str):
        """Scan selected script for opensdv.scripting.api decorator usage."""
        self._hooks_table.setRowCount(0)
        if not path or not Path(path).exists(): return
        try:
            src = Path(path).read_text(errors="replace")
        except OSError:
            return
        # Match @on_message(0x100), @on_timer(50), @on_signal("RPM", ...), @on_start, @on_stop
        for m in re.finditer(r'@(on_message|on_timer|on_signal|on_start|on_stop)\s*(?:\(([^)]*)\))?\s*\ndef\s+(\w+)', src):
            hook_type, trigger, handler = m.group(1), (m.group(2) or "").strip(), m.group(3)
            row = self._hooks_table.rowCount(); self._hooks_table.insertRow(row)
            ti = QTableWidgetItem(hook_type)
            color = {"on_message":C["accent"],"on_timer":C["yellow"],"on_signal":C["green"],
                     "on_start":C["purple"],"on_stop":C["red"]}.get(hook_type, C["muted"])
            ti.setForeground(QColor(color)); self._hooks_table.setItem(row, 0, ti)
            self._hooks_table.setItem(row, 1, QTableWidgetItem(trigger))
            hi = QTableWidgetItem(handler); hi.setForeground(QColor(C["fg"])); self._hooks_table.setItem(row, 2, hi)

    def _add_hook(self):
        htype = self._event_type.currentText()
        trigger = self._event_trigger.text().strip() or "?"
        row = self._hooks_table.rowCount(); self._hooks_table.insertRow(row)
        color = {"on_message":C["accent"],"on_timer":C["yellow"],"on_signal":C["green"],
                 "on_start":C["purple"],"on_stop":C["red"]}.get(htype, C["muted"])
        ti = QTableWidgetItem(htype); ti.setForeground(QColor(color)); self._hooks_table.setItem(row,0,ti)
        self._hooks_table.setItem(row,1,QTableWidgetItem(trigger))
        hi = QTableWidgetItem("(pending)"); hi.setForeground(QColor(C["muted"])); self._hooks_table.setItem(row,2,hi)

    def _sysvar_get(self):
        name = self._sv_name.text().strip()
        if not name: return
        def _t():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.settimeout(1.5)
                s.connect(("127.0.0.1", 9000))
                s.sendall(f"GET /api/v1/sysvars/{name} HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n".encode())
                resp = b""
                while True:
                    chunk = s.recv(1024)
                    if not chunk: break
                    resp += chunk
                s.close()
                body = resp.split(b"\r\n\r\n", 1)[-1]
                try: val = json.loads(body).get("value", body.decode(errors="replace"))
                except Exception: val = body.decode(errors="replace")
                self._sv_val.setText(str(val))
                self._sv_log.appendPlainText(f"GET {name} = {val}")
            except Exception as e:
                self._sv_log.appendPlainText(f"GET {name}: {e}")
        threading.Thread(target=_t, daemon=True).start()

    def _sysvar_set(self):
        name = self._sv_name.text().strip(); val_str = self._sv_val.text().strip()
        if not name: return
        try:
            try: val = float(val_str) if '.' in val_str else int(val_str)
            except ValueError: val = val_str
        except Exception: val = val_str
        def _t():
            try:
                body = json.dumps({"value": val}).encode()
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.settimeout(1.5)
                s.connect(("127.0.0.1", 9000))
                req = (f"PUT /api/v1/sysvars/{name} HTTP/1.0\r\nHost: 127.0.0.1\r\n"
                       f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n").encode() + body
                s.sendall(req); s.recv(256); s.close()
                self._sv_log.appendPlainText(f"SET {name} = {val}")
            except Exception as e:
                self._sv_log.appendPlainText(f"SET {name}: {e}")
        threading.Thread(target=_t, daemon=True).start()

    def _editor_new(self):
        self._ed_current_path = ""
        self._ed_path_lbl.setText("(unsaved)")
        self._editor.setPlainText(
            "from opensdv.scripting.api import on_start, on_message, on_timer, output\n\n"
            "@on_start\ndef init():\n    output('script started')\n"
        )

    def _editor_open(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open Script", str(_SIM), "Python Scripts (*.py);;All Files (*)")
        if path:
            try:
                self._editor.setPlainText(Path(path).read_text(errors="replace"))
                self._ed_current_path = path
                self._ed_path_lbl.setText(Path(path).name)
            except OSError as e:
                self._ed_path_lbl.setText(f"Error: {e}")

    def _editor_save(self):
        if not self._ed_current_path:
            path, _ = QFileDialog.getSaveFileName(self, "Save Script", str(_SIM), "Python Scripts (*.py)")
            if not path: return
            self._ed_current_path = path
        try:
            Path(self._ed_current_path).write_text(self._editor.toPlainText())
            self._ed_path_lbl.setText(Path(self._ed_current_path).name)
        except OSError as e:
            self._ed_path_lbl.setText(f"Save error: {e}")

    def _editor_load_selected(self):
        sel = self.st.currentItem()
        if not sel: return
        path = sel.data(0, Qt.UserRole) or ""
        if path and Path(path).exists():
            try:
                self._editor.setPlainText(Path(path).read_text(errors="replace"))
                self._ed_current_path = path
                self._ed_path_lbl.setText(Path(path).name)
            except OSError:
                pass

    def _run(self):
        sel = self.st.currentItem()
        if not sel: return
        path = sel.data(0,Qt.UserRole)
        if not path or not Path(path).exists(): return
        self.console.clear()
        self._scan_hooks(path)
        self._qp.setWorkingDirectory(str(Path(path).parent)); self._qp.start("python3",[path])
        self.br_run.setEnabled(False); self.br_stop.setEnabled(True)

    def _stop(self): self._qp.terminate()

    def _sr_start(self):
        """Run selected script via opensdv.scripting.runner.Runner (in-process, background thread)."""
        sel = self.st.currentItem()
        if not sel: return
        path = sel.data(0, Qt.UserRole)
        if not path or not Path(path).exists(): return
        self.console.clear()
        self._scan_hooks(path)
        try:
            sys.path.insert(0, str(_PROJ))
            from opensdv.scripting.runner import Runner, load_script
            from opensdv.scripting import api as _sr_api
            dbc_text = _DBC.read_text() if _DBC.exists() else None
            runner = Runner(channel="vcan0", platform="http://127.0.0.1:9000",
                            database_text=dbc_text, budget_ms=10.0)
            # Redirect runner.log() to workbench console instead of stdout
            console_ref = self.console
            def _log_to_console(msg, level="INFO"):
                color = {"INFO": C["fg"], "WARNING": C["yellow"], "ERROR": C["red"]}.get(level, C["muted"])
                console_ref.append(f'<span style="color:{color}">[{level}] {msg}</span>')
            runner.log = _log_to_console
            _sr_api._bind(runner)
            load_script(path)
            self._sr_runner = runner
            self.br_sr.setEnabled(False); self.br_sr_stop.setEnabled(True)
            self.console.append(f'<span style="color:{C["green"]}">ScriptRunner started: {Path(path).name}</span>')
            def _serve():
                try:
                    runner.serve()
                except Exception as e:
                    console_ref.append(f'<span style="color:{C["red"]}">ScriptRunner error: {e}</span>')
            threading.Thread(target=_serve, daemon=True).start()
        except ImportError as e:
            self.console.append(f'<span style="color:{C["red"]}">ScriptRunner import error: {e}</span>')
        except Exception as e:
            self.console.append(f'<span style="color:{C["red"]}">ScriptRunner failed to start: {e}</span>')

    def _sr_stop(self):
        if self._sr_runner:
            self._sr_runner.stop()
            self._sr_runner = None
        self.br_sr.setEnabled(True); self.br_sr_stop.setEnabled(False)
        self.console.append(f'<span style="color:{C["muted"]}">ScriptRunner stopped.</span>')

    def _bus_load(self):
        """Load selected script into EventBus (registers @on_message/@on_timer/@on_key handlers)."""
        sel = self.st.currentItem()
        if not sel: return
        path = sel.data(0, Qt.UserRole) or ""
        if not path or not Path(path).exists():
            self.console.append(f'<span style="color:{C["red"]}">Bus: no script selected or file missing</span>'); return
        try:
            sys.path.insert(0, str(_PROJ))
            from opensdv.core.event_bus import EventBus
            err = EventBus.load_script(path)
            n = EventBus.handler_count()
            sc = len(EventBus.loaded_scripts())
            if err:
                self.console.append(f'<span style="color:{C["red"]}">Bus load error: {err}</span>')
            else:
                self.console.append(f'<span style="color:{C["yellow"]}">Bus: loaded {Path(path).name} — {n} handler(s)</span>')
                self._loaded_scripts_list.addItem(Path(path).name)
            self._bus_status.setText(f"Bus: {sc} scripts · {n} handlers")
        except Exception as e:
            self.console.append(f'<span style="color:{C["red"]}">Bus: {e}</span>')

    def _bus_clear(self):
        """Clear all EventBus handler registrations."""
        try:
            sys.path.insert(0, str(_PROJ))
            from opensdv.core.event_bus import EventBus
            EventBus.clear()
            self._loaded_scripts_list.clear()
            self._bus_status.setText("Bus: 0 scripts · 0 handlers")
            self.console.append(f'<span style="color:{C["muted"]}">Bus cleared.</span>')
        except Exception as e:
            self.console.append(f'<span style="color:{C["red"]}">Bus clear: {e}</span>')

    def _bus_tick(self):
        """Called every 100ms by QTimer to drive @on_timer hooks."""
        try:
            from opensdv.core.event_bus import EventBus
            EventBus.tick_timers(100)
            n = EventBus.handler_count()
            sc = len(EventBus.loaded_scripts())
            if n > 0:
                self._bus_status.setText(f"Bus: {sc} scripts · {n} handlers")
        except Exception:
            pass


# ══════════════════════════════════════════════════════════════════
# NM State Diagram  ≡ AUTOSAR NM state machine (QPainter)
# States: NORMAL → REPEAT MESSAGE → PREPARE SLEEP → BUS SLEEP
# ══════════════════════════════════════════════════════════════════
class NmStateDiagram(QWidget):
    _STATES = ["NETWORK\nREQUESTED", "NORMAL\nOPERATION", "REPEAT\nMESSAGE", "PREPARE\nSLEEP", "BUS\nSLEEP"]
    _TRANSITIONS = [
        (0, 2, "NM_ComControlInd"),
        (2, 1, "RepeatMsgTime"),
        (1, 3, "NM_NetworkRelease"),
        (2, 3, "NM_NetworkRelease"),
        (3, 4, "WaitBusSleepTime"),
        (4, 2, "NM_NetworkRequest"),
        (1, 2, "NM_SyncPoint"),
    ]
    def paintEvent(self, _ev):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor(C["surface"]))
        n = len(self._STATES)
        cx, cy = w // 2, h // 2
        rx, ry = int(w * 0.38), int(h * 0.32)
        import math
        def centre(i):
            ang = math.radians(-90 + 360 * i / n)
            return (int(cx + rx * math.cos(ang)), int(cy + ry * math.sin(ang)))
        centres = [centre(i) for i in range(n)]
        node_r = min(rx, ry) // 3
        # Transitions
        p.setPen(QPen(QColor(C["muted"]), 1))
        f_sm = QFont(); f_sm.setPointSize(7); p.setFont(f_sm)
        for src, dst, label in self._TRANSITIONS:
            x0, y0 = centres[src]; x1, y1 = centres[dst]
            p.drawLine(x0, y0, x1, y1)
            mx, my = (x0+x1)//2, (y0+y1)//2
            p.setPen(QColor(C["muted"])); p.drawText(mx-30, my-8, 60, 14, Qt.AlignCenter, label)
            p.setPen(QPen(QColor(C["muted"]), 1))
        # State nodes
        for i, (sx, sy) in enumerate(centres):
            is_active = i in (1, 2)   # highlight active states
            fill = QColor(C["accent"] + "55") if is_active else QColor(C["surface2"])
            p.setBrush(QBrush(fill)); p.setPen(QPen(QColor(C["accent"] if is_active else C["border"]), 1 if not is_active else 2))
            p.drawEllipse(sx - node_r, sy - node_r, node_r*2, node_r*2)
            f = QFont(); f.setPointSize(8); f.setBold(is_active); p.setFont(f)
            p.setPen(QColor(C["fg"] if is_active else C["muted"]))
            p.drawText(sx - node_r, sy - node_r, node_r*2, node_r*2,
                       Qt.AlignCenter | Qt.TextWordWrap, self._STATES[i])
        p.end()


# ══════════════════════════════════════════════════════════════════
# Tab 10: Gateway  ≡ CANoe Gateway routing
# ══════════════════════════════════════════════════════════════════
class GatewayWidget(QWidget):
    """
    Visual surface for opensdv.core.gateway routing rules.
    Rules are shown/edited here; actual forwarding runs in-process
    via gateway.py when Start All is active.
    """
    def __init__(self):
        super().__init__(); lay = QHBoxLayout(self)
        left = QWidget(); ll = QVBoxLayout(left); left.setFixedWidth(400)
        ll.addWidget(section_label("Routing Rules  ≡ CANoe Gateway"))
        self.rules_table = QTableWidget(0,5)
        self.rules_table.setHorizontalHeaderLabels(["Src Channel","Dst Channel","CAN ID(s)","ID Remap","Transform"])
        self.rules_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.rules_table.verticalHeader().setVisible(False)
        self.rules_table.verticalHeader().setDefaultSectionSize(24)
        for src,dst,ids,remap,xform in [
            ("vcan0","vcan1","0x100,0x201","—","—"),
            ("vcan0","vcan1","0x1792","0x1793","—"),
            ("vcan1","vcan0","0x512","—","byte0: mask=0xF0 val=0x00"),
        ]:
            row = self.rules_table.rowCount(); self.rules_table.insertRow(row)
            self.rules_table.setItem(row,0,QTableWidgetItem(src))
            si = QTableWidgetItem(dst); si.setForeground(QColor(C["accent"])); self.rules_table.setItem(row,1,si)
            self.rules_table.setItem(row,2,QTableWidgetItem(ids))
            self.rules_table.setItem(row,3,QTableWidgetItem(remap))
            self.rules_table.setItem(row,4,QTableWidgetItem(xform))
        ll.addWidget(self.rules_table)

        er = QHBoxLayout()
        b_add = colored_btn("+ Add Rule",C["green"]); b_add.clicked.connect(self._add_rule)
        b_del = colored_btn("− Remove",C["red"]); b_del.clicked.connect(self._del_rule)
        b_apply = colored_btn("Apply (reload gateway)",C["accent"]); b_apply.clicked.connect(self._apply)
        # Bidirectional routing type ≡ CANoe Gateway channel type selector (CAN↔LIN bridge)
        self._gw_type = QComboBox(); self._gw_type.addItems(["CAN→CAN","CAN→LIN","LIN→CAN","LIN→LIN"]); self._gw_type.setFixedWidth(90)
        er.addWidget(b_add); er.addWidget(b_del); er.addWidget(b_apply); er.addWidget(QLabel("Type:")); er.addWidget(self._gw_type); ll.addLayout(er)

        ll.addWidget(section_label("NM Coordinator  ≡ AUTOSAR NetworkManagement"))
        self.nm_table = QTableWidget(0,3)
        self.nm_table.setHorizontalHeaderLabels(["Node","NM CAN ID","State"])
        self.nm_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.nm_table.verticalHeader().setVisible(False)
        self.nm_table.verticalHeader().setDefaultSectionSize(22)
        self._nm_nodes = [
            ("CruiseControl",   0x4EF, "NORMAL"),
            ("InstrumentCluster",0x4F0,"NORMAL"),
            ("BodyControl",     0x4F1, "NORMAL"),
            ("HeadUnit",        0x4F2, "NORMAL"),
            ("SteeringCtrl",    0x4F3, "NORMAL"),
        ]
        for node,cid,st in self._nm_nodes:
            row = self.nm_table.rowCount(); self.nm_table.insertRow(row)
            self.nm_table.setItem(row,0,QTableWidgetItem(node))
            self.nm_table.setItem(row,1,QTableWidgetItem(f"0x{cid:03X}"))
            si2 = QTableWidgetItem(st); si2.setForeground(QColor(C["green"])); self.nm_table.setItem(row,2,si2)
        ll.addWidget(self.nm_table)
        nm_br = QHBoxLayout()
        b_nm_start = colored_btn("▶ Start NM", C["green"]); b_nm_start.clicked.connect(self._nm_start)
        b_nm_stop  = colored_btn("■ Stop NM",  C["red"]);   b_nm_stop.clicked.connect(self._nm_stop)
        b_nm_wake  = colored_btn("⚡ Simulate NM Wake", C["yellow"]); b_nm_wake.clicked.connect(self._nm_wake)
        nm_br.addWidget(b_nm_start); nm_br.addWidget(b_nm_stop); nm_br.addWidget(b_nm_wake); ll.addLayout(nm_br)

        ll.addWidget(section_label("SIL Kit  ≡ Vector SIL Kit bus backbone"))
        self._silkit_lbl = mk_label("SIL Kit: not configured", muted=True)
        ll.addWidget(self._silkit_lbl)
        sk_br = QHBoxLayout()
        self._sk_network = QLineEdit("CruiseControlNet"); self._sk_network.setPlaceholderText("SIL Kit network name")
        b_sk_start = QPushButton("Start Bridge"); b_sk_start.clicked.connect(self._silkit_start)
        b_sk_stop  = QPushButton("Stop Bridge");  b_sk_stop.clicked.connect(self._silkit_stop)
        sk_br.addWidget(QLabel("Net:")); sk_br.addWidget(self._sk_network,1); sk_br.addWidget(b_sk_start); sk_br.addWidget(b_sk_stop)
        ll.addLayout(sk_br)
        # SIL-Kit participant connection table ≡ SIL-Kit Registry / Monitor
        ll.addWidget(section_label("SIL-Kit Participants  ≡ SIL-Kit Registry Connection Monitor"))
        self._sk_part_table = QTableWidget(0, 3)
        self._sk_part_table.setHorizontalHeaderLabels(["Participant","Bus","Status"])
        self._sk_part_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._sk_part_table.verticalHeader().setVisible(False)
        self._sk_part_table.verticalHeader().setDefaultSectionSize(20)
        self._sk_part_table.setMaximumHeight(100)
        for name, bus, status in [
            ("CC_vECU",   "CruiseControlNet", "pending"),
            ("IC_vECU",   "CruiseControlNet", "pending"),
            ("SIL_Bridge","CruiseControlNet", "pending"),
        ]:
            row = self._sk_part_table.rowCount(); self._sk_part_table.insertRow(row)
            self._sk_part_table.setItem(row,0,QTableWidgetItem(name))
            self._sk_part_table.setItem(row,1,QTableWidgetItem(bus))
            si = QTableWidgetItem(status); si.setForeground(QColor(C["muted"])); self._sk_part_table.setItem(row,2,si)
        ll.addWidget(self._sk_part_table)
        ll.addStretch(); lay.addWidget(left)

        right = QWidget(); rl = QVBoxLayout(right)
        rl.addWidget(section_label("Gateway Log"))
        self.gw_log = QPlainTextEdit(); self.gw_log.setReadOnly(True); rl.addWidget(self.gw_log)
        rl.addWidget(section_label("opensdv.core.gateway — rule JSON"))
        self.rule_json = QPlainTextEdit()
        self.rule_json.setPlainText(json.dumps([
            {"src":"vcan0","dst":"vcan1","ids":[0x100,0x201],"map":{},"transform":[]},
            {"src":"vcan0","dst":"vcan1","ids":[0x1792],"map":{"0x1792":"0x1793"},"transform":[]},
            {"src":"vcan1","dst":"vcan0","ids":[0x512],"map":{},"transform":[{"offset":0,"mask":240,"value":0}]},
        ], indent=2))
        self.rule_json.setMaximumHeight(200); rl.addWidget(self.rule_json)
        rl.addWidget(section_label("NM State Machine  ≡ AUTOSAR NM (ISO 11898-5 / AUTOSAR 4.4)"))
        nm_diag = NmStateDiagram(); nm_diag.setMinimumHeight(130); rl.addWidget(nm_diag)
        lay.addWidget(right,1)
        self._gw_timer = QTimer(); self._gw_timer.timeout.connect(self._tick); self._gw_timer.start(5000)
        self._nm_instance = None; self._nm_thread = None
        self._sk_bridge = None
        self._nm_poll_timer = QTimer(); self._nm_poll_timer.setInterval(500)
        self._nm_poll_timer.timeout.connect(self._refresh_nm); self._nm_poll_timer.start()

    def _add_rule(self):
        row = self.rules_table.rowCount(); self.rules_table.insertRow(row)
        for c,t in enumerate(["vcan0","vcan1","*","—","—"]): self.rules_table.setItem(row,c,QTableWidgetItem(t))

    def _del_rule(self):
        row = self.rules_table.currentRow()
        if row >= 0: self.rules_table.removeRow(row)

    def _apply(self):
        try:
            rules_text = self.rule_json.toPlainText().strip()
            rules = json.loads(rules_text) if rules_text else []
        except json.JSONDecodeError as e:
            self.gw_log.appendPlainText(f"{datetime.now().strftime('%H:%M:%S')}  JSON error: {e}"); return
        try:
            sys.path.insert(0, str(_PROJ))
            from opensdv.core.gateway import Gateway
            if hasattr(self, '_gw_instance') and self._gw_instance:
                try: self._gw_instance.stop()
                except Exception: pass
            self._gw_instance = Gateway(rules)
            self._gw_thread = threading.Thread(target=self._gw_instance.start, daemon=True)
            self._gw_thread.start()
            self.gw_log.appendPlainText(f"{datetime.now().strftime('%H:%M:%S')}  Gateway engine started — {len(rules)} rules  (opensdv.core.gateway)")
        except (ImportError, AttributeError):
            self.gw_log.appendPlainText(f"{datetime.now().strftime('%H:%M:%S')}  Rules updated (visual) — {self.rules_table.rowCount()} routing rules active  [gateway.start() unavailable]")
        except Exception as e:
            self.gw_log.appendPlainText(f"{datetime.now().strftime('%H:%M:%S')}  Gateway error: {e}")

    def _refresh_nm(self):
        """Live-poll NM states from _nm_instance (500ms timer)."""
        _STATE_COLORS = {"NORMAL": C["green"], "REPEAT-MESSAGE": C["yellow"],
                         "READY-SLEEP": "#f5b942", "PREPARE-BUS-SLEEP": "#f5b942",
                         "BUS-SLEEP": C["muted"], "PRESLEEP": C["red"]}
        if self._nm_instance is None:
            return
        try:
            # Try to get per-node states dict from NM instance
            nm_states = {}
            if hasattr(self._nm_instance, "get_node_states"):
                nm_states = self._nm_instance.get_node_states()
            elif hasattr(self._nm_instance, "node_states"):
                nm_states = self._nm_instance.node_states or {}
        except Exception:
            nm_states = {}
        for row in range(self.nm_table.rowCount()):
            name_item = self.nm_table.item(row, 0)
            if name_item is None:
                continue
            node_name = name_item.text()
            state = nm_states.get(node_name, "NORMAL")
            color = _STATE_COLORS.get(state.upper(), C["muted"])
            si = QTableWidgetItem(state)
            si.setForeground(QColor(color))
            self.nm_table.setItem(row, 2, si)

    def _nm_start(self):
        try:
            sys.path.insert(0, str(_PROJ))
            from opensdv.protocols.nm import NetworkManagement
            if self._nm_instance:
                try: self._nm_instance.stop()
                except Exception: pass
            nodes = [{"id": n, "nm_id": cid & 0xFF} for n, cid, _ in self._nm_nodes]
            self._nm_instance = NetworkManagement(channel="vcan0", nodes=nodes)
            self._nm_thread = threading.Thread(target=self._nm_instance.run, daemon=True)
            self._nm_thread.start()
            self.gw_log.appendPlainText(f"{datetime.now().strftime('%H:%M:%S')}  NM coordinator started — {len(nodes)} nodes  (opensdv.protocols.nm)")
            # Update table states to NORMAL
            for row in range(self.nm_table.rowCount()):
                si = QTableWidgetItem("NORMAL"); si.setForeground(QColor(C["green"])); self.nm_table.setItem(row,2,si)
        except ImportError as e:
            self.gw_log.appendPlainText(f"{datetime.now().strftime('%H:%M:%S')}  NM: {e}")
        except Exception as e:
            self.gw_log.appendPlainText(f"{datetime.now().strftime('%H:%M:%S')}  NM start error: {e}")

    def _nm_stop(self):
        if self._nm_instance:
            try: self._nm_instance.stop()
            except Exception: pass
            self._nm_instance = None
        self.gw_log.appendPlainText(f"{datetime.now().strftime('%H:%M:%S')}  NM coordinator stopped")
        for row in range(self.nm_table.rowCount()):
            si = QTableWidgetItem("BUS-SLEEP"); si.setForeground(QColor(C["muted"])); self.nm_table.setItem(row,2,si)

    def _nm_wake(self):
        """Send a NM wake-up PDU on vcan0 (NM PDU: NID=0x01, CBV=0x01, PNI=0x00)."""
        def _t():
            try:
                import can
                bus = can.interface.Bus(channel="vcan0", interface="socketcan")
                nm_pdu = bytes([0x01, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])
                msg = can.Message(arbitration_id=0x401, data=nm_pdu, is_extended_id=False)
                bus.send(msg); bus.shutdown()
                self.gw_log.appendPlainText(f"{datetime.now().strftime('%H:%M:%S')}  NM Wake PDU sent on vcan0 (ID=0x401 NID=0x01 CBV=0x01)")
                for row in range(self.nm_table.rowCount()):
                    si = QTableWidgetItem("NORMAL"); si.setForeground(QColor(C["green"])); self.nm_table.setItem(row,2,si)
            except Exception as e:
                self.gw_log.appendPlainText(f"{datetime.now().strftime('%H:%M:%S')}  NM Wake error: {e}")
        threading.Thread(target=_t, daemon=True).start()

    def _silkit_start(self):
        try:
            sys.path.insert(0, str(_PROJ))
            from opensdv.protocols.silkit import SilKitBridge
            net = self._sk_network.text().strip() or "CruiseControlNet"
            if self._sk_bridge:
                try: self._sk_bridge.stop()
                except Exception: pass
            self._sk_bridge = SilKitBridge(can_channel="vcan0", network_name=net)
            self._sk_bridge.start()
            self._silkit_lbl.setText(f"SIL Kit: bridge active — {net}  (vcan0 ↔ SIL Kit)")
            self._silkit_lbl.setStyleSheet(f"color:{C['green']}")
            self.gw_log.appendPlainText(f"{datetime.now().strftime('%H:%M:%S')}  SIL Kit bridge started — network={net}")
            for row in range(self._sk_part_table.rowCount()):
                si = QTableWidgetItem("connected"); si.setForeground(QColor(C["green"])); self._sk_part_table.setItem(row,2,si)
        except ImportError as e:
            self._silkit_lbl.setText(f"SIL Kit: library not found ({e})")
            self._silkit_lbl.setStyleSheet(f"color:{C['yellow']}")
            self.gw_log.appendPlainText(f"{datetime.now().strftime('%H:%M:%S')}  SIL Kit unavailable: {e}")
        except Exception as e:
            self._silkit_lbl.setText(f"SIL Kit: {e}")
            self._silkit_lbl.setStyleSheet(f"color:{C['red']}")
            self.gw_log.appendPlainText(f"{datetime.now().strftime('%H:%M:%S')}  SIL Kit error: {e}")

    def _silkit_stop(self):
        if self._sk_bridge:
            try: self._sk_bridge.stop()
            except Exception: pass
            self._sk_bridge = None
        self._silkit_lbl.setText("SIL Kit: stopped"); self._silkit_lbl.setStyleSheet(f"color:{C['muted']}")
        self.gw_log.appendPlainText(f"{datetime.now().strftime('%H:%M:%S')}  SIL Kit bridge stopped")
        for row in range(self._sk_part_table.rowCount()):
            si = QTableWidgetItem("disconnected"); si.setForeground(QColor(C["muted"])); self._sk_part_table.setItem(row,2,si)

    def _tick(self):
        # Poll gateway stats if running
        if hasattr(self, '_gw_instance') and self._gw_instance:
            try:
                stats = self._gw_instance.stats() if hasattr(self._gw_instance, 'stats') else {}
                if stats:
                    self.gw_log.appendPlainText(f"{datetime.now().strftime('%H:%M:%S')}  gw: {stats}")
            except Exception:
                pass
        # Poll NM state if coordinator is running
        if self._nm_instance:
            try:
                state = getattr(self._nm_instance, 'state', None)
                if state:
                    for row in range(self.nm_table.rowCount()):
                        si = QTableWidgetItem(str(state).upper())
                        color = C["green"] if "awake" in str(state) else C["yellow"] if "sleep" in str(state) else C["muted"]
                        si.setForeground(QColor(color)); self.nm_table.setItem(row,2,si)
            except Exception:
                pass


# ══════════════════════════════════════════════════════════════════
# Tab 12: REST API Status  ≡ cc_diag_server.py :8766 dashboard
# ══════════════════════════════════════════════════════════════════
class RestApiWidget(QWidget):
    """Live dashboard for the cc_diag_server.py JSON status API (port 8766).
    Shows /ecu state, /dtcs list, and /calib parameters, polling every 2 s."""

    def __init__(self):
        super().__init__(); lay = QVBoxLayout(self)
        hdr = QHBoxLayout()
        self._status_lbl = mk_label("Status API  TCP :8766", bold=True)
        self._online_lbl = mk_label("● offline", muted=True)
        b_refresh = QPushButton("Refresh Now"); b_refresh.setFixedWidth(100)
        b_refresh.clicked.connect(self._poll)
        hdr.addWidget(self._status_lbl); hdr.addWidget(self._online_lbl,1)
        hdr.addWidget(QLabel("Poll:"))
        self._interval_spin = QSpinBox(); self._interval_spin.setRange(1,30); self._interval_spin.setValue(2)
        self._interval_spin.setSuffix(" s"); self._interval_spin.setFixedWidth(70)
        self._interval_spin.valueChanged.connect(lambda v: self._timer.setInterval(v*1000))
        hdr.addWidget(self._interval_spin); hdr.addWidget(b_refresh)
        lay.addLayout(hdr)

        split = QSplitter(Qt.Horizontal)

        # /ecu panel
        eg = QGroupBox("GET /ecu  — ECU snapshot")
        egl = QVBoxLayout(eg)
        egl.addWidget(mk_label("speed, RPM, state, brake, PID output, set_speed, dtc_count",muted=True))
        self._ecu_table = QTableWidget(0,2)
        self._ecu_table.setHorizontalHeaderLabels(["Signal","Value"])
        self._ecu_table.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch)
        self._ecu_table.verticalHeader().setVisible(False)
        self._ecu_table.verticalHeader().setDefaultSectionSize(22)
        self._ecu_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        egl.addWidget(self._ecu_table); split.addWidget(eg)

        # /dtcs panel
        dg = QGroupBox("GET /dtcs  — Active DTC list")
        dgl = QVBoxLayout(dg)
        self._dtc_table = QTableWidget(0,3)
        self._dtc_table.setHorizontalHeaderLabels(["DTC","Description","Status"])
        self._dtc_table.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch)
        self._dtc_table.verticalHeader().setVisible(False)
        self._dtc_table.verticalHeader().setDefaultSectionSize(22)
        self._dtc_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        dgl.addWidget(self._dtc_table); split.addWidget(dg)

        # /calib panel
        cg = QGroupBox("GET /calib  — Calibration parameters  (double-click to edit, then Write Back)")
        cgl = QVBoxLayout(cg)
        cgl.addWidget(mk_label("Live PID gains and limits from cc_diag_server _calib dict",muted=True))
        self._calib_table = QTableWidget(0,2)
        self._calib_table.setHorizontalHeaderLabels(["Parameter","Value"])
        self._calib_table.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch)
        self._calib_table.verticalHeader().setVisible(False)
        self._calib_table.verticalHeader().setDefaultSectionSize(22)
        self._calib_table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.SelectedClicked)
        cgl.addWidget(self._calib_table)
        wb_row = QHBoxLayout()
        b_wb = colored_btn("PUT /calib (Write Back)", C["purple"]); b_wb.clicked.connect(self._write_calib)
        self._wb_lbl = mk_label("", muted=True)
        wb_row.addWidget(b_wb); wb_row.addWidget(self._wb_lbl,1); cgl.addLayout(wb_row)
        split.addWidget(cg)

        lay.addWidget(split,1)

        self._timer = QTimer(); self._timer.timeout.connect(self._poll); self._timer.start(2000)
        QTimer.singleShot(500, self._poll)

    def _write_calib(self):
        row = self._calib_table.currentRow()
        if row < 0: self._wb_lbl.setText("Select a row first"); return
        key = (self._calib_table.item(row,0) or QTableWidgetItem()).text()
        val_txt = (self._calib_table.item(row,1) or QTableWidgetItem()).text()
        try:
            val = float(val_txt)
        except ValueError:
            self._wb_lbl.setText(f"Invalid value: {val_txt!r}"); return
        payload = json.dumps({key: val}).encode()
        def _t():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(1.5); s.connect(("127.0.0.1", 8766))
                req = (f"PUT /calib HTTP/1.0\r\nContent-Type: application/json\r\n"
                       f"Content-Length: {len(payload)}\r\n\r\n").encode() + payload
                s.sendall(req); resp = s.recv(256); s.close()
                ok = b"200" in resp or b"204" in resp
                self._wb_lbl.setText(f"{'✓' if ok else '✗'} {key} ← {val:.4g}")
                self._wb_lbl.setStyleSheet(f"color:{C['green'] if ok else C['red']}")
            except Exception as e:
                self._wb_lbl.setText(f"Write error: {e}"); self._wb_lbl.setStyleSheet(f"color:{C['red']}")
        threading.Thread(target=_t, daemon=True).start()

    @staticmethod
    def _fetch(endpoint: str):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.8); s.connect(("127.0.0.1", 8766))
        s.sendall(f"GET {endpoint} HTTP/1.0\r\n\r\n".encode())
        resp = b""
        while True:
            c = s.recv(4096)
            if not c: break
            resp += c
        s.close()
        return json.loads(resp.split(b"\r\n\r\n",1)[-1])

    def _poll(self):
        def _t():
            try:
                ecu   = self._fetch("/ecu")
                dtcs  = self._fetch("/dtcs")
                calib = self._fetch("/calib")
                self._online_lbl.setText("● online"); self._online_lbl.setStyleSheet(f"color:{C['green']}")
                # /ecu
                self._ecu_table.setRowCount(0)
                for k, v in ecu.items():
                    row = self._ecu_table.rowCount(); self._ecu_table.insertRow(row)
                    self._ecu_table.setItem(row, 0, QTableWidgetItem(str(k)))
                    vi = QTableWidgetItem(str(v)); vi.setForeground(QColor(C["accent"]))
                    self._ecu_table.setItem(row, 1, vi)
                # /dtcs
                self._dtc_table.setRowCount(0)
                for dtc in (dtcs if isinstance(dtcs, list) else []):
                    row = self._dtc_table.rowCount(); self._dtc_table.insertRow(row)
                    self._dtc_table.setItem(row, 0, QTableWidgetItem(str(dtc.get("code","?"))))
                    self._dtc_table.setItem(row, 1, QTableWidgetItem(str(dtc.get("description","?"))))
                    si = QTableWidgetItem(str(dtc.get("status","active"))); si.setForeground(QColor(C["yellow"]))
                    self._dtc_table.setItem(row, 2, si)
                if not dtcs:
                    row = self._dtc_table.rowCount(); self._dtc_table.insertRow(row)
                    self._dtc_table.setItem(row, 0, QTableWidgetItem("(no active DTCs)"))
                # /calib
                self._calib_table.setRowCount(0)
                for k, v in calib.items():
                    row = self._calib_table.rowCount(); self._calib_table.insertRow(row)
                    self._calib_table.setItem(row, 0, QTableWidgetItem(str(k)))
                    vi = QTableWidgetItem(f"{v:.4g}" if isinstance(v,(int,float)) else str(v))
                    vi.setForeground(QColor(C["purple"])); self._calib_table.setItem(row, 1, vi)
            except Exception:
                self._online_lbl.setText("● offline"); self._online_lbl.setStyleSheet(f"color:{C['muted']}")
        threading.Thread(target=_t, daemon=True).start()


# ══════════════════════════════════════════════════════════════════
# SDV Live — SOME/IP subscription panel + EV/SecOC controls
# ══════════════════════════════════════════════════════════════════
_SOMEIP_SERVICES = [
    (0x0101, "VehicleDynamics",   "10 ms"),
    (0x0102, "PowertrainStatus",  "100 ms"),
    (0x0103, "SafetyWarnings",    "20 ms"),
    (0x0104, "BodyStatus",        "50 ms"),
    (0x0105, "TPMS_Status",       "500 ms"),
    (0x0106, "ADAS_Status",       "20 ms"),
    (0x0107, "PowerMode",         "10 ms"),
    (0x0108, "IVI_HMI",           "500 ms"),
    (0x0109, "Telematics",        "5000 ms"),
    (0x010A, "Diagnostics_DoIP",  "on-demand"),
    (0x010B, "ChargeManagement",  "200 ms"),
    (0x010C, "V2X_Service",       "on-event"),
]

IC_PANEL_URL_LIVE = "http://127.0.0.1:8767"  # sdv_state_server.py (8765 = ic_panel)


class SomeIPLiveWidget(QWidget):
    """Tab 12: SOME/IP live event monitor + EV/SecOC simulation controls."""

    _sig_pdu = pyqtSignal(bytes)

    def __init__(self):
        super().__init__()
        self._counters = {svc: 0 for svc, _, _ in _SOMEIP_SERVICES}
        self._last_ts  = {svc: "—" for svc, _, _ in _SOMEIP_SERVICES}
        self._last_pl  = {svc: "" for svc, _, _ in _SOMEIP_SERVICES}
        self._sock     = None
        self._running  = False
        self._sig_pdu.connect(self._on_pdu)
        self._build_ui()

    # ── UI ────────────────────────────────────────────────────────
    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setSpacing(6); root.setContentsMargins(8, 8, 8, 8)

        # ── header ──
        hdr = QHBoxLayout()
        title = QLabel("SDV Live Monitor"); title.setStyleSheet(
            f"font-size:13px;font-weight:700;color:{C['accent']}")
        hdr.addWidget(title)
        hdr.addStretch()
        self._btn_sub = colored_btn("▶ Subscribe", C["green"]); self._btn_sub.setFixedWidth(110)
        self._btn_sub.clicked.connect(self._toggle_subscribe)
        hdr.addWidget(self._btn_sub)
        root.addLayout(hdr)

        # ── SOME/IP service table ──
        self._tbl = QTableWidget(len(_SOMEIP_SERVICES), 5)
        self._tbl.setHorizontalHeaderLabels(["Service ID","Service","Cycle","Events","Last payload"])
        self._tbl.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self._tbl.verticalHeader().setVisible(False)
        self._tbl.verticalHeader().setDefaultSectionSize(22)
        for row, (svc_id, name, cycle) in enumerate(_SOMEIP_SERVICES):
            self._tbl.setItem(row, 0, QTableWidgetItem(f"0x{svc_id:04X}"))
            ni = QTableWidgetItem(name); ni.setForeground(QColor(C["accent"]))
            self._tbl.setItem(row, 1, ni)
            self._tbl.setItem(row, 2, QTableWidgetItem(cycle))
            cnt = QTableWidgetItem("0"); cnt.setTextAlignment(0x0082)  # AlignRight|AlignVCenter
            self._tbl.setItem(row, 3, cnt)
            self._tbl.setItem(row, 4, QTableWidgetItem("—"))
        root.addWidget(QLabel("SOME/IP Services (multicast 239.0.0.1:30490)"))
        root.addWidget(self._tbl)

        # ── log ──
        self._log = QPlainTextEdit(); self._log.setReadOnly(True)
        self._log.setMaximumHeight(80)
        self._log.setStyleSheet(f"font-family:monospace;font-size:11px;background:{C['surface']}")
        root.addWidget(self._log)

        # ── EV simulation controls ──
        ev_grp = QGroupBox("EV Simulation Controls"); ev_grp.setMaximumHeight(130)
        eg = QGridLayout(ev_grp); eg.setSpacing(6)

        eg.addWidget(QLabel("SoC %"), 0, 0)
        self._soc_sl = QSlider(Qt.Horizontal); self._soc_sl.setRange(0, 100)
        self._soc_sl.setValue(80); self._soc_sl.setTickInterval(10)
        self._soc_lbl = QLabel("80 %"); self._soc_lbl.setFixedWidth(40)
        self._soc_sl.valueChanged.connect(lambda v: self._soc_lbl.setText(f"{v} %"))
        eg.addWidget(self._soc_sl, 0, 1); eg.addWidget(self._soc_lbl, 0, 2)

        b_set_soc = colored_btn("Set SoC", C["cyan"]); b_set_soc.setFixedWidth(70)
        b_set_soc.clicked.connect(self._inject_soc)
        eg.addWidget(b_set_soc, 0, 3)

        eg.addWidget(QLabel("Charge"), 1, 0)
        self._charge_cb = QComboBox()
        self._charge_cb.addItems(["Idle","AC (3.3 kW)","AC-L2 (11 kW)","DC (50 kW)","V2G","Fault"])
        eg.addWidget(self._charge_cb, 1, 1)
        b_plug = colored_btn("Plug In", C["green"]); b_plug.setFixedWidth(70)
        b_plug.clicked.connect(self._inject_charge)
        eg.addWidget(b_plug, 1, 3)

        b_thermal = colored_btn("Inject 98°C", C["red"]); b_thermal.setFixedWidth(90)
        b_thermal.clicked.connect(self._inject_thermal)
        b_thermal_clr = colored_btn("Clear Thermal", C["muted"]); b_thermal_clr.setFixedWidth(90)
        b_thermal_clr.clicked.connect(lambda: self._send_state({"hv_temp_c": 35.0}))
        eg.addWidget(b_thermal, 1, 4); eg.addWidget(b_thermal_clr, 1, 5)
        root.addWidget(ev_grp)

        # ── SecOC controls ──
        sec_grp = QGroupBox("SecOC Fault Injection (VF-110 ASIL-B)"); sec_grp.setMaximumHeight(70)
        sg = QHBoxLayout(sec_grp); sg.setSpacing(6)
        self._secoc_pdu_cb = QComboBox()
        self._secoc_pdu_cb.addItems(["VehicleDynamics (0x0A01)","SafetyWarnings (0x0A03)","PowerMode (0x0A07)"])
        sg.addWidget(QLabel("PDU:"))
        sg.addWidget(self._secoc_pdu_cb)
        b_secoc_fail = colored_btn("Inject 3× Auth Fail → Alert", C["red"]); b_secoc_fail.setFixedWidth(200)
        b_secoc_fail.clicked.connect(self._inject_secoc_fail)
        b_secoc_clr = colored_btn("Clear Alert", C["muted"]); b_secoc_clr.setFixedWidth(90)
        b_secoc_clr.clicked.connect(self._inject_secoc_recover)
        sg.addWidget(b_secoc_fail); sg.addWidget(b_secoc_clr); sg.addStretch()
        root.addWidget(sec_grp)

    # ── SOME/IP subscription ──────────────────────────────────────
    def _toggle_subscribe(self):
        if not self._running:
            self._running = True
            self._btn_sub.setText("■ Stop")
            self._btn_sub.setStyleSheet(f"background:{C['red']};color:#fff;border-radius:4px;padding:3px 8px")
            threading.Thread(target=self._rx_loop, daemon=True).start()
            self._log_line("[SDV] Subscribed to 239.0.0.1:30490")
        else:
            self._running = False
            self._btn_sub.setText("▶ Subscribe")
            self._btn_sub.setStyleSheet(f"background:{C['green']};color:#fff;border-radius:4px;padding:3px 8px")
            if self._sock:
                try: self._sock.close()
                except Exception: pass

    def _rx_loop(self):
        import struct as _struct
        try:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._sock.bind(("", 30490))
            mreq = _struct.pack("4sL", socket.inet_aton("239.0.0.1"), socket.INADDR_ANY)
            self._sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
            self._sock.settimeout(0.5)
            while self._running:
                try:
                    data, _ = self._sock.recvfrom(4096)
                    if len(data) >= 8:
                        self._sig_pdu.emit(data)
                except socket.timeout:
                    pass
        except Exception as e:
            self._log_line(f"[SDV] RX error: {e}")

    def _on_pdu(self, data: bytes):
        if len(data) < 8:
            return
        svc_id = (data[0] << 8) | data[1]
        payload_hex = data[16:32].hex().upper() if len(data) > 16 else ""
        ts = time.strftime("%H:%M:%S")

        # Update row for this service
        for row, (sid, _name, _) in enumerate(_SOMEIP_SERVICES):
            if sid == svc_id:
                self._counters[svc_id] = self._counters.get(svc_id, 0) + 1
                cnt_item = self._tbl.item(row, 3)
                pl_item  = self._tbl.item(row, 4)
                if cnt_item: cnt_item.setText(str(self._counters[svc_id]))
                if pl_item:  pl_item.setText(f"{ts}  {payload_hex}")
                # Colour-flash on update
                ni = self._tbl.item(row, 1)
                if ni: ni.setForeground(QColor(C["green"]))
                break

    def _log_line(self, msg: str):
        self._log.appendPlainText(msg)
        if self._log.document().blockCount() > 100:
            cur = self._log.textCursor()
            cur.movePosition(1)  # MoveAnchor to start
            self._log.setTextCursor(cur)

    # ── EV injection helpers ──────────────────────────────────────
    def _send_state(self, patch: dict):
        try:
            import urllib.request, json as _json
            body = _json.dumps(patch).encode()
            req = urllib.request.Request(
                f"{IC_PANEL_URL_LIVE}/state",
                data=body, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=0.5) as r:
                result = r.read().decode()
            self._log_line(f"[EV] state patch {patch} → {result}")
        except Exception as e:
            self._log_line(f"[EV] state inject failed (panel not running?): {e}")

    def _inject_soc(self):
        self._send_state({"soc_pct": float(self._soc_sl.value())})

    def _inject_charge(self):
        idx = self._charge_cb.currentIndex()
        pwr = [0, 3300, 11000, 50000, 7700, 0][idx]
        self._send_state({"charge_state": idx, "charge_power_w": pwr,
                          "charge_eta_s": 3600 if idx > 0 else 0})

    def _inject_thermal(self):
        self._send_state({"hv_temp_c": 98.0, "charge_state": 5})

    def _inject_secoc_fail(self):
        pdu_map = {"VehicleDynamics (0x0A01)": "veh_dyn",
                   "SafetyWarnings (0x0A03)": "safety",
                   "PowerMode (0x0A07)": "power"}
        pdu = pdu_map.get(self._secoc_pdu_cb.currentText(), "veh_dyn")
        self._send_state({"secoc_inject_fail": pdu, "secoc_fail_count": 3})
        self._log_line(f"[SecOC] Injected 3× auth failure on {pdu} → alert expected within 100 ms")

    def _inject_secoc_recover(self):
        pdu_map = {"VehicleDynamics (0x0A01)": "veh_dyn",
                   "SafetyWarnings (0x0A03)": "safety",
                   "PowerMode (0x0A07)": "power"}
        pdu = pdu_map.get(self._secoc_pdu_cb.currentText(), "veh_dyn")
        self._send_state({"secoc_inject_pass": pdu, "secoc_pass_count": 10})
        self._log_line(f"[SecOC] Injected 10× valid frames on {pdu} → alert should clear")


# ══════════════════════════════════════════════════════════════════
# Calibration Maps  ≡ CANape MAP/CURVE viewer
# ══════════════════════════════════════════════════════════════════
class CalibrationWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        hdr = QHBoxLayout()
        hdr.addWidget(QLabel("Characteristic:"))
        self._char_combo = QComboBox()
        self._char_combo.currentIndexChanged.connect(self._show_characteristic)
        hdr.addWidget(self._char_combo, 1)
        b_reload = QPushButton("Reload A2L"); b_reload.clicked.connect(self._reload)
        hdr.addWidget(b_reload)
        layout.addLayout(hdr)
        self._desc_lbl = QLabel(""); layout.addWidget(self._desc_lbl)
        self._table = QTableWidget(); self._table.setAlternatingRowColors(True)
        self._table.itemChanged.connect(self._on_cell_changed)
        layout.addWidget(self._table)
        hb = QHBoxLayout()
        self._heatmap_cb = QCheckBox("Heatmap colouring"); self._heatmap_cb.setChecked(True)
        self._heatmap_cb.stateChanged.connect(lambda _: self._show_characteristic())
        hb.addWidget(self._heatmap_cb); hb.addStretch()
        layout.addLayout(hb)
        self._write_lbl = QLabel(""); layout.addWidget(self._write_lbl)
        self._maps: dict = {}
        self._updating_table: bool = False
        self._reload()

    def _reload(self) -> None:
        self._maps = _load_a2l_maps()
        self._char_combo.clear()
        for name in sorted(self._maps):
            self._char_combo.addItem(name)
        self._show_characteristic()

    def _show_characteristic(self) -> None:
        name = self._char_combo.currentText()
        if name not in self._maps:
            self._table.clear(); return
        ch = self._maps[name]
        self._desc_lbl.setText(f"Type: {ch['type']}   Unit: {ch.get('unit','')}")
        if ch["type"] == "CURVE":
            self._show_curve(ch)
        else:
            self._show_map(ch)

    def _show_curve(self, ch: dict) -> None:
        self._updating_table = True
        xs = ch.get("x_axis", []); vs = ch.get("values", [])
        self._table.setRowCount(2); self._table.setColumnCount(len(xs))
        self._table.setVerticalHeaderLabels(["X axis", "Value"])
        for col, (x, v) in enumerate(zip(xs, vs)):
            self._table.setItem(0, col, QTableWidgetItem(str(x)))
            item = QTableWidgetItem(f"{v:.3f}")
            if self._heatmap_cb.isChecked() and vs:
                mn, mx = min(vs), max(vs)
                frac = (v - mn) / (mx - mn + 1e-9)
                r = int(255 * frac); b = int(255 * (1 - frac))
                item.setBackground(QBrush(QColor(r, 50, b, 120)))
            self._table.setItem(1, col, item)
        self._table.resizeColumnsToContents()
        self._updating_table = False

    def _show_map(self, ch: dict) -> None:
        self._updating_table = True
        xs = ch.get("x_axis", []); ys = ch.get("y_axis", []); vs = ch.get("values", [])
        self._table.setRowCount(len(ys)); self._table.setColumnCount(len(xs))
        self._table.setHorizontalHeaderLabels([str(x) for x in xs])
        self._table.setVerticalHeaderLabels([str(y) for y in ys])
        all_vals = [v for row in vs for v in row] if vs else []
        mn, mx = (min(all_vals), max(all_vals)) if all_vals else (0.0, 1.0)
        for row_i, row_vals in enumerate(vs):
            for col_i, v in enumerate(row_vals):
                item = QTableWidgetItem(f"{v:.3f}")
                if self._heatmap_cb.isChecked() and mx > mn:
                    frac = (v - mn) / (mx - mn + 1e-9)
                    r = int(255 * frac); b = int(255 * (1 - frac))
                    item.setBackground(QBrush(QColor(r, 50, b, 120)))
                self._table.setItem(row_i, col_i, item)
        self._table.resizeColumnsToContents()
        self._updating_table = False

    _CAL_BASE = 0x80

    def _curve_addr(self, name: str, idx: int) -> int:
        names = sorted(k for k, v in self._maps.items() if v["type"] == "CURVE")
        base = self._CAL_BASE + (names.index(name) * 32 if name in names else 0)
        return base + idx * 4

    def _map_addr(self, name: str, row: int, col: int) -> int:
        names = sorted(k for k, v in self._maps.items() if v["type"] == "MAP")
        base = self._CAL_BASE + 64 + (names.index(name) * 64 if name in names else 0)
        ncols = len(self._maps[name].get("x_axis", []))  or 3
        return base + (row * ncols + col) * 4

    def _xcp_write(self, addr: int, value: float) -> None:
        import socket as _sock, struct as _st
        try:
            val_bytes = _st.pack("<f", value)
            s = _sock.socket(_sock.AF_INET, _sock.SOCK_DGRAM)
            s.settimeout(0.5)
            cmd = bytes([0xED, 4, 0x00, 0x00]) + _st.pack("<I", addr) + val_bytes
            s.sendto(cmd, ("127.0.0.1", 17000))
            try: s.recv(16)
            except _sock.timeout: pass
            s.close()
        except Exception:
            pass
        try:
            sys.path.insert(0, str(_PROJ))
            from opensdv.core.xcp_slave import _MEM, _MEM_LOCK
            import struct as _st2
            val_bytes2 = _st2.pack("<f", value)
            with _MEM_LOCK:
                _MEM[addr:addr + 4] = val_bytes2
        except Exception:
            pass

    def _on_cell_changed(self, item) -> None:
        if self._updating_table:
            return
        name = self._char_combo.currentText()
        ch = self._maps.get(name)
        if not ch:
            return
        try:
            new_val = float(item.text())
        except ValueError:
            return
        row, col = item.row(), item.column()
        addr = 0
        if ch["type"] == "CURVE":
            if row == 1 and col < len(ch.get("values", [])):
                ch["values"][col] = new_val
                addr = self._curve_addr(name, col)
            else:
                return
        else:
            if row < len(ch.get("values", [])) and col < len(ch["values"][row]):
                ch["values"][row][col] = new_val
                addr = self._map_addr(name, row, col)
            else:
                return
        self._xcp_write(addr, new_val)
        self._write_lbl.setText(f"[XCP] Wrote {new_val:.3f} → addr 0x{addr:02X}")
        self._show_characteristic()


# ══════════════════════════════════════════════════════════════════
# Panel Designer  ≡ CANoe Panel Designer (custom instrument panels)
# ══════════════════════════════════════════════════════════════════
class _PanelControl:
    KIND_GAUGE = "gauge"; KIND_LED = "led"; KIND_LABEL = "label"; KIND_VALUE = "value"
    def __init__(self, kind: str, x: int, y: int, w: int = 120, h: int = 80):
        self.kind = kind; self.x = x; self.y = y; self.w = w; self.h = h
        self.signal = ""; self.label = kind; self.value = 0.0


class _DesignCanvas(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._controls: list = []
        self._selected = None
        self._drag_offset = QPoint(0, 0)
        self._design_mode = True
        self._bg_pixmap: Optional[QPixmap] = None
        self._bg_path: str = ""
        self.setMinimumSize(600, 400)
        self.setMouseTracking(True)

    def load_background(self, path: str) -> bool:
        px = QPixmap(path)
        if px.isNull():
            return False
        self._bg_pixmap = px.scaled(self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        self._bg_path = path
        self.update()
        return True

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._bg_path:
            self.load_background(self._bg_path)

    def add_control(self, kind: str) -> None:
        c = _PanelControl(kind, 20 + len(self._controls) * 10, 20 + len(self._controls) * 10)
        self._controls.append(c); self.update()

    def set_live_value(self, signal_name: str, value: float) -> None:
        for c in self._controls:
            if c.signal == signal_name:
                c.value = value
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        if self._bg_pixmap and not self._bg_pixmap.isNull():
            p.drawPixmap(self.rect(), self._bg_pixmap)
        else:
            p.fillRect(self.rect(), QColor("#1a1a2e"))
        for c in self._controls:
            self._paint_control(p, c)
        if self._selected and self._design_mode:
            r = QRect(self._selected.x, self._selected.y, self._selected.w, self._selected.h)
            p.setPen(QPen(QColor("#4d9fff"), 2, Qt.DashLine)); p.setBrush(Qt.NoBrush); p.drawRect(r)

    def _paint_control(self, p: QPainter, c) -> None:
        r = QRect(c.x, c.y, c.w, c.h)
        if c.kind == _PanelControl.KIND_LABEL:
            p.setPen(QColor("#ffffff")); p.drawText(r, Qt.AlignCenter, c.label)
        elif c.kind == _PanelControl.KIND_VALUE:
            p.setPen(QColor("#4d9fff")); p.drawText(r, Qt.AlignCenter, f"{c.label}\n{c.value:.2f}")
        elif c.kind == _PanelControl.KIND_LED:
            color = QColor("#3ecf6e") if c.value > 0.5 else QColor("#e05252")
            p.setBrush(QBrush(color)); p.setPen(Qt.NoPen)
            cx, cy = c.x + c.w // 2, c.y + c.h // 2; rad = min(c.w, c.h) // 3
            p.drawEllipse(cx - rad, cy - rad, rad * 2, rad * 2)
            p.setPen(QColor("#888")); p.drawText(r.adjusted(0, rad + 4, 0, 0), Qt.AlignHCenter | Qt.AlignTop, c.label)
        elif c.kind == _PanelControl.KIND_GAUGE:
            self._paint_gauge(p, c, r)

    def _paint_gauge(self, p: QPainter, c, r: QRect) -> None:
        cx, cy = r.center().x(), r.center().y(); rad = min(r.width(), r.height()) // 2 - 4
        p.setPen(QPen(QColor("#333"), 6)); p.setBrush(Qt.NoBrush)
        p.drawArc(cx - rad, cy - rad, rad * 2, rad * 2, 210 * 16, -240 * 16)
        frac = max(0.0, min(1.0, c.value / 100.0)); span = int(-240 * 16 * frac)
        p.setPen(QPen(QColor("#4d9fff"), 6))
        p.drawArc(cx - rad, cy - rad, rad * 2, rad * 2, 210 * 16, span)
        p.setPen(QColor("#ffffff")); p.drawText(r, Qt.AlignCenter, f"{c.label}\n{c.value:.1f}")

    def mousePressEvent(self, ev) -> None:
        if not self._design_mode: return
        for c in reversed(self._controls):
            if QRect(c.x, c.y, c.w, c.h).contains(ev.pos()):
                self._selected = c; self._drag_offset = ev.pos() - QPoint(c.x, c.y)
                self.update(); return
        self._selected = None; self.update()

    def mouseMoveEvent(self, ev) -> None:
        if self._design_mode and self._selected and ev.buttons() & Qt.LeftButton:
            new_pos = ev.pos() - self._drag_offset
            self._selected.x = max(0, new_pos.x()); self._selected.y = max(0, new_pos.y())
            self.update()


class PanelDesignerWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        tb = QHBoxLayout()
        b_bg = QPushButton("Load Background"); b_bg.clicked.connect(self._load_bg); tb.addWidget(b_bg)
        b_clr = QPushButton("Clear Background"); b_clr.clicked.connect(self._clear_bg); tb.addWidget(b_clr)
        tb.addWidget(_sep := QFrame()); _sep.setFrameShape(QFrame.VLine); _sep.setMaximumWidth(2)
        for kind, lbl in [("gauge","+ Gauge"),("led","+ LED"),("label","+ Label"),("value","+ Value")]:
            b = QPushButton(lbl); b.clicked.connect(lambda _, k=kind: self._canvas.add_control(k))
            tb.addWidget(b)
        tb.addStretch()
        self._mode_btn = QPushButton("▶ Run"); self._mode_btn.setCheckable(True)
        self._mode_btn.clicked.connect(self._toggle_mode); tb.addWidget(self._mode_btn)
        layout.addLayout(tb)
        splitter = QSplitter(Qt.Horizontal)
        self._canvas = _DesignCanvas(); splitter.addWidget(self._canvas)
        props = QWidget(); pl = QFormLayout(props)
        self._prop_label = QLineEdit(); self._prop_signal = QLineEdit()
        self._prop_label.textChanged.connect(self._apply_props)
        self._prop_signal.textChanged.connect(self._apply_props)
        pl.addRow("Label:", self._prop_label); pl.addRow("Signal:", self._prop_signal)
        props.setMaximumWidth(180); splitter.addWidget(props)
        layout.addWidget(splitter)
        self._run_timer = QTimer(); self._run_timer.setInterval(100)
        self._run_timer.timeout.connect(self._refresh_live)

    def _toggle_mode(self, checked: bool) -> None:
        self._canvas._design_mode = not checked
        self._mode_btn.setText("■ Design" if checked else "▶ Run")
        if checked: self._run_timer.start()
        else: self._run_timer.stop()

    def _apply_props(self) -> None:
        c = self._canvas._selected
        if c:
            c.label = self._prop_label.text() or c.kind
            c.signal = self._prop_signal.text(); self._canvas.update()

    def _load_bg(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Load Background Image", "",
            "Images (*.png *.jpg *.jpeg *.bmp *.svg)"
        )
        if path:
            if not self._canvas.load_background(path):
                QMessageBox.warning(self, "Error", f"Could not load image: {path}")

    def _clear_bg(self) -> None:
        self._canvas._bg_pixmap = None
        self._canvas._bg_path = ""
        self._canvas.update()

    def _refresh_live(self) -> None:
        try:
            sys.path.insert(0, str(_PROJ))
            from opensdv.core.xcp_slave import _MEM, SIGNAL_MAP
            for c in self._canvas._controls:
                if c.signal and c.signal in SIGNAL_MAP:
                    off, fmt = SIGNAL_MAP[c.signal]
                    raw = struct.unpack_from(fmt, _MEM, off)[0]
                    self._canvas.set_live_value(c.signal, float(raw))
        except Exception:
            pass


# ══════════════════════════════════════════════════════════════════
# Main Window
# ══════════════════════════════════════════════════════════════════
class MainWindow(QMainWindow):
    def __init__(self, broker, uart_path):
        super().__init__()
        self.setWindowTitle("openSDV Workbench  v2.8  (15 tabs)  ≡  CANoe / vVirtualTarget / vTestStudio / CANape / DaVinci / SIL-Kit")
        self.resize(1500, 900)
        tb = QToolBar("Main"); tb.setMovable(False); tb.setIconSize(QSize(16,16)); self.addToolBar(tb)
        a_start = QAction("▶  Start Measurement",self); tb.addAction(a_start)
        a_stop  = QAction("■  Stop",self);              tb.addAction(a_stop)
        tb.addSeparator()
        a_panel = QAction("🖥 HMI Panel",self)
        # Navigate to embedded IC Test Panel tab instead of spawning a competing subprocess
        a_panel.triggered.connect(lambda: self.tabs.setCurrentIndex(
            next((i for i in range(self.tabs.count()) if self.tabs.tabText(i) == "IC Test Panel"), 0)))
        tb.addAction(a_panel)
        a_diag  = QAction("🔬 Diag Server",self); a_diag.triggered.connect(lambda: subprocess.Popen(["python3",str(_DIAG)],cwd=str(_SIM))); tb.addAction(a_diag)
        a_lin   = QAction("⚡ LIN Sim",self); a_lin.triggered.connect(lambda: subprocess.Popen(["python3",str(_LIN)],cwd=str(_SIM))); tb.addAction(a_lin)
        tb.addSeparator()
        for proto in ["CAN","UDS","DoIP","OBD","SOME/IP","LIN","XCP","VSS","UART"]: tb.addWidget(proto_badge(f" {proto} ",proto))
        tb.addSeparator(); tb.addWidget(mk_label(f"  {broker}  |  {uart_path}  ",muted=True))

        self.tabs = QTabWidget(); self.setCentralWidget(self.tabs)
        self._vecu_w = vECUWidget()
        # Embed IcTestPanel as Tab 11 (Panel Designer)
        try:
            sys.path.insert(0, str(_HERE))
            from ic_test_panel import IcTestPanel as _IcTestPanel
            _panel_w = _IcTestPanel(_BUS_CFG.get("can_channel", "vcan0"))
        except Exception as _e:
            _panel_w = _make_error_widget(f"Panel Designer unavailable: {_e}")

        _sig_mon_w = SignalMonitorWidget(uart_path)
        _net_setup_w = NetworkSetupWidget()
        # Wire bus config changes: Network Setup → Signal Monitor reconnect
        _net_setup_w.bus_config_changed.connect(_sig_mon_w.on_bus_config_changed)
        specs = [
            ("Network Setup",    _net_setup_w,                   "≡ CANoe Network Config + CANdb++"),
            ("Trace",            TraceWidget(uart_path),         "≡ CANoe Trace Window"),
            ("Signal Monitor",   _sig_mon_w,                     "≡ CANoe Measurement + Panel"),
            ("Diagnostics",      DiagnosticsWidget(),            "≡ CANoe Diagnostics + DiagRA"),
            ("Protocol Monitor", ProtocolMonitorWidget(),        "≡ SOME/IP + XCP + OBD-II + DoIP"),
            ("vECU Control",     self._vecu_w,                   "≡ Vector vVirtualTarget"),
            ("Test Studio",      TestStudioWidget(),             "≡ Vector vTestStudio"),
            ("Logger",           LoggerWidget(uart_path),        "≡ CANoe Data Logger"),
            ("Scripts / CAPL",   ScriptsWidget(),                "≡ CANoe CAPL Environment"),
            ("Gateway / NM",     GatewayWidget(),                "≡ CANoe Gateway + AUTOSAR NM"),
            ("IC Test Panel",    _panel_w,                       "≡ ic_test_panel.py — HMI signals + telltale bitmask"),
            ("Status API",       RestApiWidget(),                 "≡ cc_diag_server.py :8766  GET /ecu /dtcs /calib"),
            ("SDV Live",         SomeIPLiveWidget(),              "≡ SOME/IP live monitor + EV/SecOC controls (12 services)"),
            ("Panel Designer",   PanelDesignerWidget(),           "≡ CANoe Panel Designer (gauge/LED/label/value, design+run)"),
            ("Calibration Maps", CalibrationWidget(),             "≡ CANape MAP/CURVE viewer (heatmap, A2L CHARACTERISTIC)"),
        ]
        for label, widget, tip in specs:
            self.tabs.addTab(widget, label); self.tabs.setTabToolTip(self.tabs.count()-1, tip)

        sb = QStatusBar(); self.setStatusBar(sb)
        def _sl(text): l=QLabel(text); l.setStyleSheet(f"color:{C['muted']};padding:0 8px"); return l
        self._ul = _sl("UART: —"); self._dl = _sl("UDS: —"); self._ll = _sl("LIN: —")
        self._ml = _sl("SOME/IP: —"); self._xl = _sl("XCP: —"); self._ol = _sl("OBD: —")
        self._al = _sl("API: —"); self._dp = _sl("DoIP: —")
        sb.addWidget(QLabel("  ⬛ Stopped  "))
        for w in [self._ul,self._dl,self._ll,self._ml,self._xl,self._ol,self._al,self._dp]:
            sb.addPermanentWidget(w)

        a_start.triggered.connect(lambda: (self.tabs.setCurrentIndex(5), self._vecu_w._start_all()))
        a_stop.triggered.connect(self._vecu_w._stop_all)

        self._uart_path = uart_path

        # Status-bar service probing runs in a background thread (StatusPollThread) so the
        # 8 × 0.15 s socket timeouts never block the Qt event loop.
        self._poll_thread = StatusPollThread(uart_path, parent=self)
        self._poll_thread.endpoint_result.connect(self._on_poll_result)
        self._poll_thread.start()

        # Keyboard shortcuts
        from PyQt5.QtWidgets import QShortcut
        from PyQt5.QtGui import QKeySequence
        for key,idx in [("Ctrl+1",0),("Ctrl+2",1),("Ctrl+3",2),("Ctrl+4",3),("Ctrl+5",4),
                        ("Ctrl+6",5),("Ctrl+7",6),("Ctrl+8",7),("Ctrl+9",8)]:
            QShortcut(QKeySequence(key), self, lambda i=idx: self.tabs.setCurrentIndex(i))
        # Space = start/stop trace
        def _trace_toggle():
            tw = self.tabs.widget(1)
            if hasattr(tw,'btn_start') and tw.btn_start.isEnabled(): tw.btn_start.click()
            elif hasattr(tw,'btn_stop') and tw.btn_stop.isEnabled(): tw.btn_stop.click()
        QShortcut(QKeySequence("Space"), self, _trace_toggle)
        QShortcut(QKeySequence("Ctrl+L"), self, lambda: (hasattr(self.tabs.widget(7),'btn_start') and self.tabs.widget(7).btn_start.click()))
        QShortcut(QKeySequence("F5"), self, lambda: self.tabs.widget(6)._run_all() if hasattr(self.tabs.widget(6),'_run_all') else None)
        # F7 = run selected test; Ctrl+0 = switch to Status API tab (tab 11, index 11)
        QShortcut(QKeySequence("F7"), self, lambda: self.tabs.widget(6)._run() if hasattr(self.tabs.widget(6),'_run') else None)
        QShortcut(QKeySequence("Ctrl+0"), self, lambda: self.tabs.setCurrentIndex(11))
        self.setToolTip("openSDV Workbench — Ctrl+1-9: switch tabs | Ctrl+0: Status API | Space: trace | F5: run all | F7: run selected")

    def _on_poll_result(self, name: str, text: str, color: str):
        """Update status-bar label; called on the main thread via signal from StatusPollThread."""
        _lbl_map = {
            "UART": self._ul, "UDS": self._dl, "LIN": self._ll,
            "SOME/IP": self._ml, "XCP": self._xl, "OBD": self._ol,
            "API": self._al, "DoIP": self._dp,
        }
        lbl = _lbl_map.get(name)
        if lbl:
            lbl.setText(text)
            lbl.setStyleSheet(f"color:{color};padding:0 8px")

    def closeEvent(self, event):
        self._poll_thread.stop()
        super().closeEvent(event)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--broker", default="127.0.0.1:55555")
    ap.add_argument("--uart",   default="/tmp/cc_ic_uart.sock")
    args = ap.parse_args()
    app = QApplication(sys.argv); app.setStyleSheet(STYLESHEET)
    win = MainWindow(args.broker, args.uart); win.show()
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
