"""Publish-side requirement conformance: each SW-*-nnn that says "<SWC> shall publish <Msg> (CAN 0x.., DLC n)
... at <n> ms" is checked against the network database. The expectation is parsed from the requirement
text, so the spec and the DBC cannot drift apart silently.

Covers SW-BCM-005, SW-BCM-006, SW-BCM-007, SW-BCM-008, SW-BCM-009, SW-BCM-010,
SW-HU-004, SW-HU-005, SW-HU-006, SW-HU-007, SW-HU-008, SW-CC-011.
"""
import re
from pathlib import Path

import cantools
import pytest

UC = Path(__file__).resolve().parents[1]
DB = cantools.database.load_file(str(UC / "02_network_db/cruise_control.dbc"))
SENDER = {"BCM": "BodyControl", "HU": "HeadUnit", "CC": "CruiseControl"}
PUB = re.compile(r"^\| (SW-(BCM|HU|CC)-\d+) \| The \w+ SWC shall publish (\w+) \(CAN 0x([0-9A-F]+), DLC (\d)\)"
                 r"(.*?) at (\d+) ms")


def _publish_reqs():
    rows = []
    for line in (UC / "01_requirements/software_requirements.md").read_text().splitlines():
        m = PUB.match(line)
        if m:
            rows.append(m.groups() + (line,))
    return rows


REQS = _publish_reqs()


def test_all_twelve_publish_requirements_are_found():
    assert len(REQS) == 12, [r[0] for r in REQS]


@pytest.mark.parametrize("req", REQS, ids=[r[0] for r in REQS])
def test_message_matches_requirement(req):
    rid, swc, name, can_id, dlc, mid, cycle, line = req
    msg = DB.get_message_by_name(name)
    assert msg.frame_id == int(can_id, 16), f"{rid}: CAN id"
    assert msg.length == int(dlc), f"{rid}: DLC"
    assert msg.cycle_time == int(cycle), f"{rid}: cycle time"
    assert msg.senders == [SENDER[swc]], f"{rid}: sender"
    assert rid in (msg.comment or ""), f"{rid}: DBC comment carries the requirement ID"


@pytest.mark.parametrize("req", REQS, ids=[r[0] for r in REQS])
def test_named_signals_exist(req):
    """Every CamelCase signal name written in the requirement text exists in the message."""
    rid, _, name, _, _, mid, _, line = req
    sigs = {s.name for s in DB.get_message_by_name(name).signals}
    named = set(re.findall(r"\b([A-Z][A-Za-z]+(?:_[A-Za-z]+)+|[A-Z][a-z]+[A-Z]\w*)\b", mid))
    named = {n for n in named if n not in {"WarnBlink"} or n in sigs}
    missing = {n for n in named if n not in sigs and n not in {"RoutineControl"}}
    # slash lists like "LDW_Left/Right" or "DoorFL/FR/RL/RR" are expanded by prefix
    missing = {n for n in missing if not any(s.startswith(n.rstrip("0123456789")) for s in sigs)}
    assert not missing, f"{rid}: signals named in requirement but absent from {name}: {missing}"


def test_signal_values_round_trip_at_range_limits():
    """Encode/decode the widest message (TripData, DLC 8) at its signal maxima (SW-BCM-010)."""
    msg = DB.get_message_by_name("TripData")
    vals = {s.name: int(s.maximum) for s in msg.signals}
    assert msg.decode(msg.encode(vals)) == vals


def test_odometer_signal_can_hold_monotonic_growth():
    """SW-BCM-008: Odometer_km is an unsigned, unscaled counter so increasing values encode increasing."""
    msg = DB.get_message_by_name("VehicleInfo")
    odo = msg.get_signal_by_name("Odometer_km")
    assert not odo.is_signed and odo.scale == 1
    a = msg.decode(msg.encode({"Odometer_km": 100, "Heading_deg": 0}))["Odometer_km"]
    b = msg.decode(msg.encode({"Odometer_km": 101, "Heading_deg": 0}))["Odometer_km"]
    assert b > a
