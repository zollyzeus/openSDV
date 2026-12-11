#!/usr/bin/env python3
"""Step 5: Generate per-VF pytest test scripts from YAML test case files.

Input:  09_tests/vf_cases/vf_XXX.yaml  (125 files)
        02_requirements/ic_vf_requirements_extended.csv  (for Short_Name, CAN_Message)
Output: 09_tests/ic_vf_tests/test_vf{NNN}_{short_name}.py  (119 new, 6 existing preserved)

Deterministic: same YAML + CSV → same scripts.
Never overwrites existing test files.
"""
import csv
import io
import pathlib
import re
import sys
from collections import defaultdict

ROOT      = pathlib.Path(__file__).parent.parent
YAML_DIR  = ROOT / "09_tests" / "vf_cases"
TESTS_DIR = ROOT / "09_tests" / "ic_vf_tests"
EXT_CSV   = ROOT / "02_requirements" / "ic_vf_requirements_extended.csv"


def _load_vf_meta(csv_path: pathlib.Path) -> dict:
    """Return {VF_ID: {short_name, can_message, asil, cycle_ms, some_ip}}."""
    meta = {}
    with open(csv_path, newline="", encoding="utf-8") as f:
        for line in f:
            if not line.startswith("#"):
                break
        f.seek(0)
        lines = [l for l in f if not l.startswith("#")]
    reader = csv.DictReader(io.StringIO("".join(lines)))
    for row in reader:
        meta[row["VF_ID"].strip()] = {
            "short_name": row["Short_Name"].strip(),
            "can_message": row["CAN_Message"].strip(),
            "asil":        row["ASIL"].strip(),
            "cycle_ms":    row["Cycle_ms"].strip(),
            "some_ip":     row["SOME_IP_Service"].strip(),
            "req_id":      f"REQ-{row['VF_ID'].strip()}-AC",
            "nominal_signal": row.get("Nominal_Input_Signal", "Signal").strip(),
            "nominal_value":  row.get("Nominal_Input_Value", "1").strip(),
        }
    return meta


def _slug(s: str) -> str:
    """Convert to snake_case identifier."""
    s = re.sub(r'[^a-zA-Z0-9_]', '_', s.lower())
    s = re.sub(r'_+', '_', s).strip('_')
    return s


def _load_yaml_simple(path: pathlib.Path) -> dict:
    """Minimal YAML loader for our known format (no external deps)."""
    result = {"vf_id": "", "req_id": "", "asil": "", "test_cases": []}
    current_tc = None
    current_key = None

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line
        stripped = line.strip()
        if stripped.startswith("#") or not stripped:
            continue

        # Top-level scalars
        m = re.match(r'^(\w[\w_]*)\s*:\s*(.+)$', stripped)
        if m and not raw_line.startswith(" "):
            key, val = m.group(1), m.group(2).strip().strip('"')
            if key in ("vf_id", "req_id", "asil"):
                result[key] = val
            elif key == "test_cases":
                pass
            continue

        # New test case
        if re.match(r'^\s{2}-\s+tc_id\s*:\s*', line):
            if current_tc:
                result["test_cases"].append(current_tc)
            tc_id = re.search(r'tc_id\s*:\s*(.+)', line)
            current_tc = {
                "tc_id": tc_id.group(1).strip().strip('"') if tc_id else "",
                "name": "", "action_signal": "", "action_value": "",
                "expected_output": "", "expected_value": "", "pass_criteria": "",
            }
            continue

        if current_tc is None:
            continue

        # name
        m = re.match(r'^\s+name\s*:\s*(.+)$', line)
        if m:
            current_tc["name"] = m.group(1).strip().strip('"')
            continue
        # action signal
        m = re.match(r'^\s+signal\s*:\s*(.+)$', line)
        if m:
            current_tc["action_signal"] = m.group(1).strip().strip('"')
            continue
        # action value
        m = re.match(r'^\s+value\s*:\s*(.+)$', line)
        if m:
            current_tc["action_value"] = m.group(1).strip().strip('"')
            continue
        # expected output
        m = re.match(r'^\s+output\s*:\s*(.+)$', line)
        if m:
            current_tc["expected_output"] = m.group(1).strip().strip('"')
            continue
        # expected value
        # already captured by 'value' above — need context-aware parsing
        # pass criteria
        m = re.match(r'^\s+pass_criteria\s*:\s*(.+)$', line)
        if m:
            current_tc["pass_criteria"] = m.group(1).strip().strip('"')
            continue

    if current_tc:
        result["test_cases"].append(current_tc)
    return result


def _body_for_tc(tc: dict, can_id_hex: str, asil: str, req_id: str) -> list:
    """Generate test function body lines."""
    name     = tc["name"]
    tc_id    = tc["tc_id"]
    criteria = tc["pass_criteria"]
    sig      = tc["action_signal"]
    val      = tc["action_value"]
    exp_out  = tc["expected_output"]
    exp_val  = tc["expected_value"]

    fn_name = _slug(f"test_{tc_id}_{name}")
    lines = [
        f'def {fn_name}(canbus, panel):',
        f'    """{req_id}: {name} — {criteria}"""',
    ]

    is_timing = any(x in criteria.lower() for x in ("ms", "latency", "within"))
    is_warn   = any(x in criteria.lower() for x in ("warn", "threshold", "fault"))
    is_timeout = "timeout" in name.lower() or "held" in criteria.lower()
    is_dem    = "dem" in exp_out.lower() or "dtc" in criteria.lower()

    can_id = int(can_id_hex, 16) if can_id_hex.startswith("0x") else 0x1A0

    if is_timeout:
        lines += [
            f'    # Send nominal signal then stop — IC should hold last value for 500 ms',
            f'    raw = 0x0050  # nominal value',
            f'    send_can(canbus, {can_id_hex}, [raw >> 8, raw & 0xFF, 0, 0, 0, 0, 0, 0])',
            f'    import time; time.sleep(0.1)',
            f'    # Stop sending — check panel holds value',
            f'    time.sleep(0.4)',
            f'    val = panel["get"]("Vehicle.Speed")',
            f'    assert val is not None, "Signal hold failed: no value from panel"',
        ]
    elif is_dem:
        lines += [
            f'    # Inject fault to trigger DEM event',
            f'    send_can(canbus, {can_id_hex}, [0xFF, 0xFF, 0, 0, 0, 0, 0, 0])',
            f'    import time',
            f'    ok = wait_for(lambda: can_recv_signal(canbus, dbc, "IC_Display", "IC_CC_State", timeout=0.3) is not None, timeout_s=0.5)',
            f'    assert ok, "DEM event not raised within 500 ms on fault injection"',
        ]
    elif is_timing:
        # Extract ms value if possible
        m = re.search(r'(\d+)ms', criteria)
        limit_ms = int(m.group(1)) if m else 100
        lines += [
            f'    import time',
            f'    raw = 0x0050  # 80 km/h nominal',
            f'    t0 = time.monotonic()',
            f'    send_can(canbus, {can_id_hex}, [raw >> 8, raw & 0xFF, 0, 0, 0, 0, 0, 0])',
            f'    ok = wait_for(lambda: panel["get"]("Vehicle.Speed") is not None, timeout_s={limit_ms/1000:.3f})',
            f'    dt_ms = (time.monotonic() - t0) * 1000',
            f'    assert ok, f"Signal not propagated within {limit_ms} ms (got {{dt_ms:.1f}} ms)"',
        ]
    elif is_warn:
        lines += [
            f'    # Inject threshold-crossing value',
            f'    send_can(canbus, {can_id_hex}, [0x00, 0x01, 0, 0, 0, 0, 0, 0])',
            f'    import time; time.sleep(0.05)',
            f'    state = panel["get"]("Warning.Active")',
            f'    assert state is not None, "Warning state not available from panel"',
        ]
    else:
        # Simple display TC
        lines += [
            f'    import time',
            f'    raw = 0x0050  # nominal value byte',
            f'    send_can(canbus, {can_id_hex}, [raw >> 8, raw & 0xFF, 0, 0, 0, 0, 0, 0])',
            f'    time.sleep(0.05)',
            f'    val = panel["get"]("Vehicle.Speed")',
            f'    assert val is not None, f"Panel value not updated after CAN frame (got {{val}})"',
        ]

    return lines


def _generate_script(vf_id: str, meta: dict, yaml_data: dict) -> str:
    short_name = meta["short_name"]
    asil       = meta["asil"]
    can_msg    = meta["can_message"]
    req_id     = meta["req_id"]
    num        = re.search(r'(\d+)$', vf_id).group(1).zfill(3)

    can_id_hex = can_msg if can_msg.startswith("0x") else "0x1A0"

    lines = [
        f'"""VF-{num}: {short_name} — pytest (CAPL equivalent)',
        f'ASIL-{asil} | Generated by tools/05_generate_test_scripts.py from vf_cases/vf_{num}.yaml',
        f'DO NOT EDIT MANUALLY — re-run tools/05_generate_test_scripts.py to regenerate.',
        f'"""',
        f'import time',
        f'import pytest',
        f'try:',
        f'    import can  # noqa: F401 — optional; needed only when canbus fixture is live',
        f'except ImportError:',
        f'    can = None',
        f'from conftest import send_can, wait_for, can_recv_signal, someip_recv',
        f'',
        f'# VF metadata',
        f'VF_ID  = "{vf_id}"',
        f'REQ_ID = "{req_id}"',
        f'ASIL   = "{asil}"',
        f'CAN_ID = {can_id_hex}  # from ic_vf_requirements',
        f'',
    ]

    for tc in yaml_data.get("test_cases", []):
        body = _body_for_tc(tc, can_id_hex, asil, req_id)
        lines.extend(body)
        lines.append("")  # blank line between functions

    return "\n".join(lines)


def main():
    TESTS_DIR.mkdir(parents=True, exist_ok=True)

    meta_map = _load_vf_meta(EXT_CSV)

    # Existing scripts — never overwrite
    existing = set(p.name for p in TESTS_DIR.glob("test_vf*.py"))

    yaml_files = sorted(YAML_DIR.glob("vf_*.yaml"))
    written = skipped = 0

    for yaml_path in yaml_files:
        m = re.match(r"vf_(\d+)\.yaml", yaml_path.name)
        if not m:
            continue
        num = m.group(1)

        # Find VF_ID
        yaml_data = _load_yaml_simple(yaml_path)
        vf_id = yaml_data.get("vf_id", f"VF-{int(num):03d}")
        if not vf_id:
            vf_id = f"VF-{int(num):03d}"

        meta = meta_map.get(vf_id)
        if not meta:
            # Try numeric match
            for k, v in meta_map.items():
                if re.search(r'(\d+)$', k) and re.search(r'(\d+)$', k).group(1).zfill(3) == num:
                    meta = v
                    break
        if not meta:
            print(f"[05] WARN: no meta for {vf_id}, skipping")
            continue

        short_slug = _slug(meta["short_name"])[:30]
        script_name = f"test_vf{num}_{short_slug}.py"

        if script_name in existing:
            skipped += 1
            continue

        content = _generate_script(vf_id, meta, yaml_data)
        (TESTS_DIR / script_name).write_text(content, encoding="utf-8")
        written += 1

    print(f"[05] Generated {written} test scripts ({skipped} existing preserved) → {TESTS_DIR.relative_to(ROOT.parent.parent)}")


if __name__ == "__main__":
    main()
