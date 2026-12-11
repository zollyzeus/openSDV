#!/usr/bin/env python3
"""Step 2: Add SWC-INTERNAL-BEHAVIOR sections to IC_SWC_Composition.arxml.

Input:  02_requirements/ic_vf_requirements_extended.csv
        05_model/swc/IC_SWC_Composition.arxml  (existing, modified in-place)
Output: 05_model/swc/IC_SWC_Composition.arxml  (updated with INTERNAL-BEHAVIORs)

Deterministic: same CSV → same ARXML additions.
"""
import csv
import pathlib
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict

ROOT   = pathlib.Path(__file__).parent.parent
SRC    = ROOT / "02_requirements" / "ic_vf_requirements_extended.csv"
ARXML  = ROOT / "05_model" / "swc" / "IC_SWC_Composition.arxml"

NS = "http://autosar.org/schema/r4.0"
ET.register_namespace("", NS)
ET.register_namespace("xsi", "http://www.w3.org/2001/XMLSchema-instance")

KNOWN_SWCS = [
    "SpeedoSWC", "TelltalesSWC", "GaugeSWC", "ChimeSWC",
    "DisplayManagerSWC", "WarningManagerSWC", "ADAS_SWC",
    "NVM_SWC", "DiagSWC", "PowerStateSWC", "SecOC_SWC",
    "EV_PowerSWC", "V2X_SWC", "CryptoSWC",
]

# SWCs with multiple runnables: maps SWC name → list of (runnable_name, cycle_ms, is_event)
MULTI_RUNNABLE_SWCS: dict = {
    "EV_PowerSWC": [
        ("RE_EV_Fast_20ms",   20,  False),
        ("RE_EV_Slow_200ms", 200,  False),
    ],
    "V2X_SWC": [
        ("RE_V2X_Fast_20ms",    20,  False),
        ("RE_V2X_ECall_Handler", 0,  True),   # event-driven, no fixed period
    ],
    "CryptoSWC": [
        ("RE_Crypto_10ms",       10, False),   # MAC verification per PDU
        ("RE_Crypto_KeyRotate",   0, True),    # event-driven: IGN cycle counter
    ],
}

# ── State machine complexity scorer ──────────────────────────────────────────
def _fsm_complexity(fsm: str) -> int:
    return fsm.count("|")


def _fsm_states(fsm: str) -> list:
    """Extract unique state names from FSM string like 'A->B:cond|B->C:cond'."""
    states = set()
    for trans in fsm.split("|"):
        parts = trans.split("->")
        if len(parts) == 2:
            states.add(parts[0].strip())
            rhs = parts[1].split(":")[0].strip()
            states.add(rhs)
    return sorted(states)


def _fsm_transitions(fsm: str) -> list:
    """Return list of (from_state, to_state, trigger) tuples."""
    result = []
    for trans in fsm.split("|"):
        parts = trans.split("->")
        if len(parts) == 2:
            from_s = parts[0].strip()
            rhs    = parts[1]
            if ":" in rhs:
                to_s, trigger = rhs.split(":", 1)
            else:
                to_s, trigger = rhs, "event"
            result.append((from_s.strip(), to_s.strip(), trigger.strip()))
    return result


# ── ARXML element builder helpers ────────────────────────────────────────────
def _tag(name: str) -> str:
    return f"{{{NS}}}{name}"

def _sub(parent, tag: str, text: str = None) -> ET.Element:
    el = ET.SubElement(parent, _tag(tag))
    if text is not None:
        el.text = text
    return el


def _build_internal_behavior(swc: str, cycle_ms: int, fsm: str) -> ET.Element:
    """Build a SWC-INTERNAL-BEHAVIOR XML element."""
    ib = ET.Element(_tag("SWC-INTERNAL-BEHAVIOR"))
    _sub(ib, "SHORT-NAME", f"{swc}_IB")

    # Data type mapping
    dtm = _sub(ib, "DATA-TYPE-MAPPING-REFS")
    dtmr = _sub(dtm, "DATA-TYPE-MAPPING-REF")
    dtmr.text  = f"/IC_Types/{swc}_DataTypeMapping"
    dtmr.set("DEST", "DATA-TYPE-MAPPING-SET")

    # Runnables — multi-runnable SWCs use their defined list; others use single RE pattern
    runnables = _sub(ib, "RUNNABLES")
    runnable_specs = MULTI_RUNNABLE_SWCS.get(swc)
    if runnable_specs:
        primary_re_name = runnable_specs[0][0]
        for re_name, re_cycle, is_event in runnable_specs:
            re_el = _sub(runnables, "RUNNABLE-ENTITY")
            _sub(re_el, "SHORT-NAME", re_name)
            if not is_event:
                _sub(re_el, "MINIMUM-START-INTERVAL", f"{re_cycle / 1000:.3f}")
            _sub(re_el, "CAN-BE-INVOKED-CONCURRENTLY", "false")
            sym = _sub(re_el, "SYMBOL")
            sym.text = re_name
    else:
        primary_re_name = f"RE_{swc}_{cycle_ms}ms"
        re_el = _sub(runnables, "RUNNABLE-ENTITY")
        _sub(re_el, "SHORT-NAME", primary_re_name)
        _sub(re_el, "MINIMUM-START-INTERVAL", f"{cycle_ms / 1000:.3f}")
        _sub(re_el, "CAN-BE-INVOKED-CONCURRENTLY", "false")
        sym = _sub(re_el, "SYMBOL")
        sym.text = primary_re_name

    # Events — reference primary (fastest) runnable
    primary_cycle = MULTI_RUNNABLE_SWCS[swc][0][1] if swc in MULTI_RUNNABLE_SWCS else cycle_ms
    events = _sub(ib, "EVENTS")
    # Timing event
    te = _sub(events, "TIMING-EVENT")
    _sub(te, "SHORT-NAME", f"TE_{primary_cycle}ms")
    start_ref = _sub(te, "START-ON-EVENT-REF")
    start_ref.text = f"/IC_SWC/{swc}/{swc}_IB/{primary_re_name}"
    start_ref.set("DEST", "RUNNABLE-ENTITY")
    _sub(te, "PERIOD", f"{primary_cycle / 1000:.3f}")
    # Data receive error event (for timeout handling)
    dree = _sub(events, "DATA-RECEIVE-ERROR-EVENT")
    _sub(dree, "SHORT-NAME", f"DREE_{swc}_Timeout")
    dr_start = _sub(dree, "START-ON-EVENT-REF")
    dr_start.text = f"/IC_SWC/{swc}/{swc}_IB/{primary_re_name}"
    dr_start.set("DEST", "RUNNABLE-ENTITY")

    # State machine
    states_list = _fsm_states(fsm)
    transitions  = _fsm_transitions(fsm)
    if states_list:
        sm = _sub(ib, "STATE-MACHINE")
        _sub(sm, "SHORT-NAME", f"SM_{swc}")
        init_state = states_list[0]
        _sub(sm, "INITIAL-MODE-REF").text = init_state
        modes = _sub(sm, "MODES")
        for s in states_list:
            mode = _sub(modes, "MODE-DECLARATION")
            _sub(mode, "SHORT-NAME", s)
        trans_el = _sub(sm, "TRANSITIONS")
        for idx, (frm, to, trig) in enumerate(transitions):
            tr = _sub(trans_el, "MODE-TRANSITION")
            _sub(tr, "SHORT-NAME", f"TR_{idx}")
            _sub(tr, "SOURCE-MODE-REF").text = frm
            _sub(tr, "TARGET-MODE-REF").text = to
            cond = _sub(tr, "CONDITION")
            _sub(cond, "SHORT-NAME", trig)

    # Generation comment as processing instruction cannot go in element;
    # store in a child ADMIN-DATA
    admin = _sub(ib, "ADMIN-DATA")
    sdg = _sub(admin, "SDGS")
    sdg_el = _sub(sdg, "SDG")
    sdg_el.set("GID", "tool.generation")
    sd = _sub(sdg_el, "SD")
    sd.set("GID", "source")
    sd.text = "Generated by tools/02_generate_mbd.py from ic_vf_requirements_extended.csv"

    return ib


def main():
    # Load requirements
    swc_vfs: dict[str, list] = defaultdict(list)
    with open(SRC, newline="", encoding="utf-8") as f:
        for line in f:
            if line.startswith("#"):
                continue
            break
        f.seek(0)
        lines = [l for l in f if not l.startswith("#")]
    import io
    reader = csv.DictReader(io.StringIO("".join(lines)))
    for row in reader:
        swc = row["SWC"].strip()
        if swc in KNOWN_SWCS:
            swc_vfs[swc].append(row)

    # Map unrecognized SWC names (EV_PowerSWC, V2X_SWC) to known equivalents
    # EV_PowerSWC → treat separately; we'll add it if present
    extra_swcs = set(swc_vfs.keys()) - set(KNOWN_SWCS)

    # Load ARXML
    tree = ET.parse(ARXML)
    root_el = tree.getroot()

    # Find AR-PACKAGES root
    ar_packages = root_el.find(_tag("AR-PACKAGES"))
    if ar_packages is None:
        print("[02] ERROR: no AR-PACKAGES element found", file=sys.stderr)
        sys.exit(1)

    # Collect all APPLICATION-SW-COMPONENT-TYPE elements by SHORT-NAME
    comp_map: dict[str, ET.Element] = {}
    for pkg in ar_packages.iter(_tag("AR-PACKAGE")):
        for comp in pkg.iter(_tag("APPLICATION-SW-COMPONENT-TYPE")):
            sn = comp.find(_tag("SHORT-NAME"))
            if sn is not None:
                comp_map[sn.text] = comp

    # Also handle EV_PowerSWC and V2X_SWC if they appear in the data
    all_swcs_to_process = list(KNOWN_SWCS)
    for extra in sorted(extra_swcs):
        if extra not in all_swcs_to_process:
            all_swcs_to_process.append(extra)

    added = 0
    skipped = 0
    for swc in all_swcs_to_process:
        vfs = swc_vfs.get(swc, [])
        if not vfs:
            skipped += 1
            continue

        # Minimum cycle (treat 0 as 1000 for event-based SWCs)
        cycles = [int(v["Cycle_ms"]) if v["Cycle_ms"].isdigit() and int(v["Cycle_ms"]) > 0 else 1000
                  for v in vfs]
        cycle_ms = min(cycles)

        # Most complex FSM
        fsms = [v.get("State_Machine", "ACTIVE") for v in vfs]
        best_fsm = max(fsms, key=_fsm_complexity)

        # Find the component element
        comp = comp_map.get(swc)
        if comp is None:
            # Create a minimal package + component if not present
            pkg_el = ET.SubElement(ar_packages, _tag("AR-PACKAGE"))
            _sub(pkg_el, "SHORT-NAME", f"IC_SWC_{swc}")
            elems = _sub(pkg_el, "ELEMENTS")
            comp = _sub(elems, "APPLICATION-SW-COMPONENT-TYPE")
            _sub(comp, "SHORT-NAME", swc)
            comp_map[swc] = comp

        # Remove any existing INTERNAL-BEHAVIORS block (idempotent)
        existing = comp.find(_tag("INTERNAL-BEHAVIORS"))
        if existing is not None:
            comp.remove(existing)

        # Build and attach
        ib_el = _build_internal_behavior(swc, cycle_ms, best_fsm)
        ibs = ET.SubElement(comp, _tag("INTERNAL-BEHAVIORS"))
        ibs.append(ib_el)
        added += 1

    # Write back
    ET.indent(tree, space="  ")
    tree.write(ARXML, encoding="UTF-8", xml_declaration=True)

    # Verify
    with open(ARXML, encoding="utf-8") as f:
        content = f.read()
    count = content.count("SWC-INTERNAL-BEHAVIOR")
    print(f"[02] Added {added} SWC-INTERNAL-BEHAVIOR blocks (skipped {skipped} with no VFs)")
    print(f"[02] ARXML now contains {count} SWC-INTERNAL-BEHAVIOR occurrences → {ARXML.relative_to(ROOT.parent.parent)}")


if __name__ == "__main__":
    main()
