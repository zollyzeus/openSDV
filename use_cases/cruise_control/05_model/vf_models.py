"""
vf_models.py — Python reference models for the 4 new vehicle features
(expanded tell-tale pack, turn-by-turn nav upgrade, EV/battery status,
HVAC/climate), mirroring cc_model.py's style: small IntEnum/dataclass
reference models that the C implementation (QNX ECU DIDs + openHMI render)
is checked against, not full Simulink models.

Run standalone to see a simulation trace:
    python3 vf_models.py
"""
from __future__ import annotations
from dataclasses import dataclass
from enum import IntEnum


# ── VF-016/017/024/026/041/042: expanded tell-tale pack (CAN 0x232) ──────────

@dataclass
class TelltalePack2:
    """Word-2 tell-tale bitmask — mirrors TelltaleMask2 (CAN 0x232)."""
    abs_fault: bool = False
    esc_active: bool = False
    tpms_fault: bool = False
    hsa_active: bool = False
    rear_fog: bool = False
    front_fog: bool = False

    def to_byte(self) -> int:
        return (int(self.abs_fault) << 0 | int(self.esc_active) << 1 |
                int(self.tpms_fault) << 2 | int(self.hsa_active) << 3 |
                int(self.rear_fog) << 4 | int(self.front_fog) << 5)

    @classmethod
    def from_byte(cls, b: int) -> "TelltalePack2":
        return cls(bool(b & 1), bool(b & 2), bool(b & 4), bool(b & 8),
                    bool(b & 16), bool(b & 32))


# ── VF-064/065/067: turn-by-turn nav upgrade (CAN 0x23A) ─────────────────────

class NavMode2(IntEnum):
    STRAIGHT   = 0
    LEFT       = 1
    RIGHT      = 2
    ROUNDABOUT = 3
    UTURN      = 4
    MERGE      = 5


@dataclass
class NavStatus:
    mode: NavMode2 = NavMode2.STRAIGHT
    speed_limit_kph: int = 0
    eta_s: int = 0
    distance_m: int = 0    # VF-068: metres to next manoeuvre; 0=not provided (DLC>=5)


# ── VF-103/104/105: EV / battery status (CAN 0x244) ──────────────────────────

@dataclass
class EvStatus:
    range_km: int = 0
    ready: bool = False
    regen_kw: int = 0   # signed, -50..+50

    def plausible(self, dead_reckoning_km: float) -> bool:
        """REQ VF-103-AC: eRange plausibility vs DTE +/-20%."""
        if dead_reckoning_km <= 0:
            return True
        return abs(self.range_km - dead_reckoning_km) <= 0.2 * dead_reckoning_km


# ── VF-130/131/132: HVAC / climate control (CAN 0x24E) ───────────────────────

@dataclass
class HvacStatus:
    setpoint_c: int = 22    # 16..30
    fan_speed: int = 0      # 0..7
    ac_on: bool = False
    ambient_c: int = 26     # VF-133: outside ambient temperature °C (DLC>=3; default 26)

    def clamp(self) -> "HvacStatus":
        self.setpoint_c = max(16, min(30, self.setpoint_c))
        self.fan_speed = max(0, min(7, self.fan_speed))
        self.ambient_c = max(-40, min(85, self.ambient_c))
        return self


# ── VF-200/201/202: PRNDL gear indicator ─────────────────────────────────────

class GearPos(IntEnum):
    P = 0
    D = 1
    N = 2
    R = 3
    AUTO = -1   # firmware auto-selects based on speed/CC state


@dataclass
class PRNDLState:
    gear: GearPos = GearPos.AUTO
    v_speed_kph: float = 0.0
    cc_active: bool = False

    def active_gear(self) -> GearPos:
        """VF-202: auto-select P when <0.5 km/h and CC inactive; else D."""
        if self.gear != GearPos.AUTO:
            return self.gear
        return GearPos.P if (self.v_speed_kph < 0.5 and not self.cc_active) else GearPos.D


# ── VF-300..303: ADAS Lane Departure (CAN 0x2BC / 700) ───────────────────────

class LaneDepWarning(IntEnum):
    NONE  = 0
    LEFT  = 1
    RIGHT = 2
    BOTH  = 3


@dataclass
class LaneStatus:
    ldw_left: bool = False
    ldw_right: bool = False
    lka_active: bool = False
    lka_override: bool = False
    offset_cm: int = 0      # -127..127, signed; raw encoding: raw = offset + 127
    conf_pct: int = 100     # 0..100

    def warning(self) -> LaneDepWarning:
        if self.ldw_left and self.ldw_right:
            return LaneDepWarning.BOTH
        if self.ldw_left:
            return LaneDepWarning.LEFT
        if self.ldw_right:
            return LaneDepWarning.RIGHT
        return LaneDepWarning.NONE


# ── VF-310..313: Media Player (CAN 0x2C6 / 710) ──────────────────────────────

class MediaSource(IntEnum):
    BT     = 0
    USB    = 1
    RADIO  = 2
    AUX    = 3
    STREAM = 4


class PlayState(IntEnum):
    STOPPED = 0
    PLAYING = 1
    PAUSED  = 2
    FF      = 3


@dataclass
class MediaStatus:
    source: MediaSource = MediaSource.BT
    play_state: PlayState = PlayState.STOPPED
    volume: int = 20        # 0..63
    track_id: int = 0       # 0..8191


# ── VF-320..323: Warning Pack / round-robin (CAN 0x2D0 / 720) ────────────────

class WarnPriority(IntEnum):
    INFO     = 0
    LOW      = 1
    HIGH     = 2
    CRITICAL = 3


class WarnCategory(IntEnum):
    ADAS    = 0
    SAFETY  = 1
    POWER   = 2
    DOOR    = 3
    SERVICE = 4
    NAV     = 5
    DRIVER  = 6
    DIAG    = 7


@dataclass
class Warning:
    code: int
    priority: WarnPriority
    category: WarnCategory
    ack_req: bool = False
    blink: bool = False


@dataclass
class WarningPack:
    warnings: list = None   # list[Warning]
    index: int = 0          # current display index (round-robin)

    def __post_init__(self):
        if self.warnings is None:
            self.warnings = []

    def active(self):
        if not self.warnings:
            return None
        return self.warnings[self.index % len(self.warnings)]

    def advance(self) -> None:
        """Advance to next warning in round-robin."""
        if self.warnings:
            self.index = (self.index + 1) % len(self.warnings)


# ── VF-330..333: Trip Computer (CAN 0x2DA / 730) ─────────────────────────────

@dataclass
class TripData:
    dist_m: int = 0               # 0..1048575 m (20-bit)
    avg_speed_kph: int = 0        # 0..255
    fuel_econ_dL100: float = 0.0  # 0..25.5 L/100km, factor 0.1
    trip_time_s: int = 0          # 0..1048575 s (20-bit)

    def dist_km(self) -> float:
        return self.dist_m / 1000.0

    def trip_time_hm(self) -> str:
        h, m = divmod(self.trip_time_s // 60, 60)
        return f"{h:02d}:{m:02d}"


# ── VF-340..342: Maintenance Status (CAN 0x2E4 / 740) ────────────────────────

class NextSvcType(IntEnum):
    OIL_FILTER  = 0
    TIRE_ROT    = 1
    BRAKE_FLUID = 2
    AIR_FILTER  = 3
    INSPECTION  = 4
    BRAKE_DISC  = 5
    COOLANT     = 6
    FULL        = 7


@dataclass
class MaintenanceStatus:
    service_due_km: int = 15000       # km until next service
    oil_life_pct: int = 100           # 0..100
    next_svc_type: NextSvcType = NextSvcType.OIL_FILTER

    def overdue(self) -> bool:
        return self.service_due_km <= 0

    def urgent(self) -> bool:
        return self.service_due_km < 1000 or self.oil_life_pct < 15


# ── VF-350..353: Safety Pack — seatbelt, doors, airbag (CAN 0x2EE / 750) ─────

@dataclass
class SafetyPack:
    seatbelt_driver: bool = True
    seatbelt_pass: bool = True
    door_fl: bool = False
    door_fr: bool = False
    door_rl: bool = False
    door_rr: bool = False
    trunk_open: bool = False
    airbag_fault: bool = False

    def any_door_open(self) -> bool:
        return self.door_fl or self.door_fr or self.door_rl or self.door_rr or self.trunk_open

    def any_seatbelt_warn(self) -> bool:
        return not self.seatbelt_driver or not self.seatbelt_pass

    def to_word(self) -> int:
        return (int(not self.seatbelt_driver) | int(not self.seatbelt_pass) << 1 |
                int(self.door_fl) << 2 | int(self.door_fr) << 3 |
                int(self.door_rl) << 4 | int(self.door_rr) << 5 |
                int(self.trunk_open) << 6 | int(self.airbag_fault) << 7)


# ── VF-360/361: Odometer + Compass heading (CAN 0x2F8 / 760) ─────────────────

_COMPASS_POINTS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]


@dataclass
class VehicleInfo:
    odometer_km: int = 0    # 0..8388607 km (23-bit)
    heading_deg: int = 0    # 0..359 degrees

    def compass_point(self) -> str:
        return _COMPASS_POINTS[int((self.heading_deg + 22.5) % 360 / 45)]


if __name__ == "__main__":
    tp = TelltalePack2(abs_fault=True, rear_fog=True)
    print("TelltalePack2:", tp, "-> byte", hex(tp.to_byte()))
    nav = NavStatus(mode=NavMode2.ROUNDABOUT, speed_limit_kph=50, eta_s=180)
    print("NavStatus:", nav)
    ev = EvStatus(range_km=212, ready=True, regen_kw=15)
    print("EvStatus:", ev, "plausible vs 200km DTE:", ev.plausible(200))
    hvac = HvacStatus(setpoint_c=22, fan_speed=3, ac_on=True)
    print("HvacStatus:", hvac)
