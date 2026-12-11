"""J1939 29-bit CAN ID decoding and PGN/SPN lookup.

J1939 encodes a 29-bit CAN ID as:
  bits 28-26  priority (3 bits)
  bit  25     reserved
  bit  24     data page
  bits 23-16  PGN high byte: for PDU2 (PS >= 240) = PGN[23:8]; for PDU1 (PS < 240) PGN[23:8] = PF<<8
  bits 15-8   PF (PDU format byte)
  bits 7-0    PS (PDU specific): destination address for PDU1, group extension for PDU2
"""

# ---- 29-bit ID helpers -------------------------------------------------------

def is_29bit(can_id: int) -> bool:
    """True when the EFF (extended-frame-format) bit is set — meaning this is a J1939-style frame."""
    return bool(can_id & 0x80000000)


def parse_29bit_id(can_id: int) -> dict:
    """Split a 29-bit CAN ID into J1939 fields.

    Returns {"pgn": int, "sa": int, "da": int|None, "priority": int}.
    da is the destination address for PDU1 frames (PS < 240); None for PDU2 (broadcast) frames.
    """
    raw = can_id & 0x1FFFFFFF         # strip EFF flag and any kernel flags
    sa = raw & 0xFF                    # source address
    ps = (raw >> 8) & 0xFF            # PDU specific
    pf = (raw >> 16) & 0xFF           # PDU format
    dp = (raw >> 24) & 0x03           # data page + reserved
    priority = (raw >> 26) & 0x07

    if pf < 240:
        # PDU1: peer-to-peer; PS is destination address; PGN has PS=0
        pgn = (dp << 16) | (pf << 8)
        da = ps
    else:
        # PDU2: broadcast; PS is group extension; full PGN includes PS
        pgn = (dp << 16) | (pf << 8) | ps
        da = None

    return {"pgn": pgn, "sa": sa, "da": da, "priority": priority}


# ---- PGN table (common J1939 PGNs) ------------------------------------------
# Each entry: pgn -> {"name": str, "spns": [{"spn": int, "name": str, "start_bit": int,
#                      "length": int, "big_endian": bool, "factor": float, "offset": float, "unit": str}]}
# start_bit is LSbit position in Intel (little-endian) layout, counting from byte 0 bit 0.

PGN_TABLE: dict = {
    0xF004: {  # 61444 — Electronic Engine Controller 1
        "name": "EEC1",
        "spns": [
            {"spn": 190, "name": "EngineSpeed",           "start_bit": 24, "length": 16,
             "big_endian": False, "factor": 0.125,  "offset": 0.0, "unit": "rpm"},
            {"spn": 91,  "name": "AcceleratorPedalPos",   "start_bit": 8,  "length": 8,
             "big_endian": False, "factor": 0.4,    "offset": 0.0, "unit": "%"},
            {"spn": 92,  "name": "EnginePercentLoadAtCurSpd", "start_bit": 16, "length": 8,
             "big_endian": False, "factor": 1.0,    "offset": -125.0, "unit": "%"},
        ],
    },
    0xFEEF: {  # 65263 — Engine Fluid Level/Pressure 1
        "name": "EFL_P1",
        "spns": [
            {"spn": 100, "name": "EngineOilPressure",     "start_bit": 24, "length": 8,
             "big_endian": False, "factor": 4.0,    "offset": 0.0, "unit": "kPa"},
            {"spn": 175, "name": "EngineOilTemp",         "start_bit": 32, "length": 16,
             "big_endian": False, "factor": 0.03125, "offset": -273.0, "unit": "°C"},
        ],
    },
    0xFEE5: {  # 65253 — Engine Hours, Revolutions
        "name": "HOURS",
        "spns": [
            {"spn": 247, "name": "TotalEngineHours",      "start_bit": 0,  "length": 32,
             "big_endian": False, "factor": 0.05,   "offset": 0.0, "unit": "h"},
        ],
    },
    0xFEEC: {  # 65260 — Vehicle Identification
        "name": "VI",
        "spns": [],
    },
    0xFEF1: {  # 65265 — Cruise Control / Vehicle Speed
        "name": "CCVS",
        "spns": [
            {"spn": 84,  "name": "WheelBasedVehicleSpeed","start_bit": 8,  "length": 16,
             "big_endian": False, "factor": 0.00390625, "offset": 0.0, "unit": "km/h"},
            {"spn": 595, "name": "CruiseControlActive",   "start_bit": 0,  "length": 2,
             "big_endian": False, "factor": 1.0,    "offset": 0.0, "unit": ""},
        ],
    },
    0xFEE9: {  # 65257 — Fuel Consumption (Liquid)
        "name": "LFC",
        "spns": [
            {"spn": 250, "name": "TotalFuelUsed",         "start_bit": 32, "length": 32,
             "big_endian": False, "factor": 0.5,    "offset": 0.0, "unit": "L"},
            {"spn": 183, "name": "FuelRate",              "start_bit": 0,  "length": 16,
             "big_endian": False, "factor": 0.05,   "offset": 0.0, "unit": "L/h"},
        ],
    },
    0xFEEE: {  # 65262 — Engine Temperature 1
        "name": "ET1",
        "spns": [
            {"spn": 110, "name": "EngineCoolantTemp",     "start_bit": 0,  "length": 8,
             "big_endian": False, "factor": 1.0,    "offset": -40.0, "unit": "°C"},
            {"spn": 174, "name": "EngineFuelTemp",        "start_bit": 8,  "length": 8,
             "big_endian": False, "factor": 1.0,    "offset": -40.0, "unit": "°C"},
        ],
    },
    0xFEF0: {  # 65264 — Power Takeoff Information
        "name": "PTO",
        "spns": [
            {"spn": 982, "name": "PTOSpeed",              "start_bit": 16, "length": 16,
             "big_endian": False, "factor": 0.125,  "offset": 0.0, "unit": "rpm"},
        ],
    },
    0xFECA: {  # 65226 — DM1 Active Diagnostic Trouble Codes
        "name": "DM1",
        "spns": [],
    },
    0xFEC1: {  # 65217 — High Resolution Vehicle Distance
        "name": "VDHR",
        "spns": [
            {"spn": 917, "name": "TotalVehicleDistance",  "start_bit": 0,  "length": 32,
             "big_endian": False, "factor": 5.0,    "offset": 0.0, "unit": "m"},
        ],
    },
    0xFEF7: {  # 65271 — Vehicle Electrical Power 1
        "name": "VEP1",
        "spns": [
            {"spn": 168, "name": "BatteryPotential",      "start_bit": 16, "length": 16,
             "big_endian": False, "factor": 0.05,   "offset": 0.0, "unit": "V"},
        ],
    },
    0xFEEB: {  # 65259 — Component Identification
        "name": "CI",
        "spns": [],
    },
    0xF003: {  # 61443 — Electronic Engine Controller 2
        "name": "EEC2",
        "spns": [
            {"spn": 558, "name": "AccelPedalLowIdleSwitch","start_bit": 0, "length": 2,
             "big_endian": False, "factor": 1.0,    "offset": 0.0, "unit": ""},
            {"spn": 91,  "name": "AcceleratorPedalPos1",   "start_bit": 8, "length": 8,
             "big_endian": False, "factor": 0.4,    "offset": 0.0, "unit": "%"},
        ],
    },
    0xFEF6: {  # 65270 — Inlet/Exhaust Conditions 1
        "name": "IC1",
        "spns": [
            {"spn": 102, "name": "BoostPressure",         "start_bit": 8,  "length": 8,
             "big_endian": False, "factor": 2.0,    "offset": 0.0, "unit": "kPa"},
            {"spn": 105, "name": "IntakeManifoldTemp",    "start_bit": 16, "length": 8,
             "big_endian": False, "factor": 1.0,    "offset": -40.0, "unit": "°C"},
        ],
    },
    0xFEFC: {  # 65276 — Dash Display
        "name": "DD",
        "spns": [
            {"spn": 96,  "name": "FuelLevel",             "start_bit": 8,  "length": 8,
             "big_endian": False, "factor": 0.4,    "offset": 0.0, "unit": "%"},
            {"spn": 38,  "name": "WasherFluidLevel",      "start_bit": 0,  "length": 8,
             "big_endian": False, "factor": 0.4,    "offset": 0.0, "unit": "%"},
        ],
    },
    0xFED9: {  # 65241 — Retarder Configuration
        "name": "RC",
        "spns": [],
    },
    0xFEDA: {  # 65242 — Software Identification
        "name": "SOFT",
        "spns": [],
    },
    0xFEDB: {  # 65243 — Engine Configuration
        "name": "EC",
        "spns": [],
    },
    0xFEE0: {  # 65248 — Vehicle Distance
        "name": "VD",
        "spns": [
            {"spn": 244, "name": "TripDistance",          "start_bit": 0,  "length": 32,
             "big_endian": False, "factor": 0.125,  "offset": 0.0, "unit": "km"},
        ],
    },
    0xFEF2: {  # 65266 — Fuel Economy (Liquid)
        "name": "LFE",
        "spns": [
            {"spn": 183, "name": "FuelRate",              "start_bit": 0,  "length": 16,
             "big_endian": False, "factor": 0.05,   "offset": 0.0, "unit": "L/h"},
            {"spn": 184, "name": "InstFuelEconomy",       "start_bit": 16, "length": 16,
             "big_endian": False, "factor": 1.0/512, "offset": 0.0, "unit": "km/L"},
        ],
    },
    0xFD09: {  # 64777 — Engine Exhaust Gas Recirculation 1
        "name": "EGR1",
        "spns": [],
    },
    0xFEE3: {  # 65251 — Engine Torque/Speed Control 1
        "name": "TSC1",
        "spns": [],
    },
    0xFEED: {  # 65261 — Fuel Supply Pump Control
        "name": "FSPC",
        "spns": [],
    },
    0xFEF5: {  # 65269 — Ambient Conditions
        "name": "AMB",
        "spns": [
            {"spn": 171, "name": "AmbientAirTemp",        "start_bit": 24, "length": 16,
             "big_endian": False, "factor": 0.03125, "offset": -273.0, "unit": "°C"},
            {"spn": 108, "name": "BarometricPressure",    "start_bit": 16, "length": 8,
             "big_endian": False, "factor": 0.5,    "offset": 0.0, "unit": "kPa"},
        ],
    },
    0xFEF4: {  # 65268 — Fan Drive
        "name": "FD",
        "spns": [
            {"spn": 975, "name": "EstimatedFanSpeed",     "start_bit": 8,  "length": 8,
             "big_endian": False, "factor": 0.4,    "offset": 0.0, "unit": "%"},
        ],
    },
    0xFEE6: {  # 65254 — Time/Date
        "name": "TD",
        "spns": [
            {"spn": 959, "name": "Seconds",               "start_bit": 0,  "length": 8,
             "big_endian": False, "factor": 0.25,   "offset": 0.0, "unit": "s"},
            {"spn": 960, "name": "Minutes",               "start_bit": 8,  "length": 8,
             "big_endian": False, "factor": 1.0,    "offset": 0.0, "unit": "min"},
            {"spn": 961, "name": "Hours",                 "start_bit": 16, "length": 8,
             "big_endian": False, "factor": 1.0,    "offset": 0.0, "unit": "h"},
        ],
    },
    0xFEA1: {  # 65185 — Torque/Speed Demand
        "name": "TSD",
        "spns": [],
    },
    0xFEF8: {  # 65272 — Transmission Fluids 1
        "name": "TF",
        "spns": [
            {"spn": 177, "name": "TransOilTemp",          "start_bit": 0,  "length": 16,
             "big_endian": False, "factor": 0.03125, "offset": -273.0, "unit": "°C"},
        ],
    },
    0xFEF9: {  # 65273 — Axle Information 1
        "name": "AI",
        "spns": [],
    },
    0xFEFA: {  # 65274 — Brakes
        "name": "B",
        "spns": [],
    },
}


# ---- SPN decode --------------------------------------------------------------

def _extract_spn_raw(data: bytes, start_bit: int, length: int) -> int:
    """Extract an unsigned integer from `data` using Intel (little-endian) bit numbering."""
    raw = 0
    for i in range(length - 1, -1, -1):
        pos = start_bit + i
        byte, bit = pos // 8, pos % 8
        b = (data[byte] >> bit) & 1 if byte < len(data) else 0
        raw = (raw << 1) | b
    return raw


def decode_pgn(pgn: int, data: bytes) -> dict:
    """Decode the SPNs in `data` for the given PGN. Returns {spn_name: phys_value}.
    SPNs whose start_bit + length exceeds the data length are silently skipped."""
    entry = PGN_TABLE.get(pgn)
    if not entry:
        return {}
    out = {}
    for spn in entry["spns"]:
        sb, ln = spn["start_bit"], spn["length"]
        if (sb + ln + 7) // 8 > len(data):
            continue
        raw = _extract_spn_raw(data, sb, ln)
        out[spn["name"]] = raw * spn["factor"] + spn["offset"]
    return out


def pgn_table_list() -> list:
    """Serialisable list of the PGN table — used by the REST endpoint."""
    return [
        {"pgn": pgn, "pgn_hex": f"0x{pgn:04X}", "name": entry["name"],
         "spns": [{"spn": s["spn"], "name": s["name"], "unit": s["unit"],
                   "factor": s["factor"], "offset": s["offset"]}
                  for s in entry["spns"]]}
        for pgn, entry in sorted(PGN_TABLE.items())
    ]
