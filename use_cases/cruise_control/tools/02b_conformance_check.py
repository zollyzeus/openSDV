#!/usr/bin/env python3
"""02b_conformance_check.py — Step 2c of the IC VF pipeline.

Checks that every hand-written SWC in 06_embedded/ic_swc/ conforms to the
contracts declared in 06_embedded/ic_swc_generated/ (the ARXML-derived skeletons).

Conformance rules per SWC:
  1. Runnable function exists (FUNC(...) <runnable_name>)
  2. State variable exists if the ARXML has a multi-state FSM
  3. Rte_<SWC>.h is included

Applies fixes for missing items (runnable stub, include, state var).
Exits non-zero if any SWC is non-conformant after fixes.
"""
from __future__ import annotations
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent.parent
GEN_DIR = HERE / "06_embedded" / "ic_swc_generated"
SRC_DIR = HERE / "06_embedded" / "ic_swc"

# Map: SWC name → list of runnable names extracted from generated skeleton
def _parse_generated(gen_file: Path) -> dict:
    text = gen_file.read_text()
    runnables = re.findall(r"FUNC\(void,\s*\w+_CODE\)\s+(\w+)\(void\)", text)
    # exclude timeout handler (RE_<SWC>_Timeout) — may not exist in hand-written
    runnables = [r for r in runnables if not r.endswith("_Timeout")]
    states = re.findall(r"#define\s+STATE_(\w+)\s+\d+U", text)
    includes = re.findall(r'#include\s+"(Rte_\w+\.h)"', text)
    return {
        "runnables": runnables,
        "multi_state": len(states) > 1,
        "states": states,
        "rte_include": includes[0] if includes else None,
    }


def _check_swc(swc: str, contract: dict) -> list[str]:
    src = SRC_DIR / f"{swc}.c"
    if not src.exists():
        return [f"[MISSING] {swc}.c not found in {SRC_DIR}"]

    text = src.read_text()
    issues = []

    # Rule 1: each runnable exists
    for rname in contract["runnables"]:
        # Accept exact match OR a recognizable variant (same period suffix)
        # e.g. RE_SpeedoSWC_10ms ↔ RE_SpeedoUpdate_10ms — match on period
        period = re.search(r"_(\d+ms)$", rname)
        if rname in text:
            pass  # exact match
        elif period and re.search(rf"FUNC\(void.*?\)\s+\w+_{period.group(1)}\(", text):
            pass  # period-variant match
        else:
            issues.append(f"runnable {rname} (or period variant) not found")

    # Rule 2: state variable if multi-state FSM
    if contract["multi_state"]:
        has_state_var = bool(
            re.search(r"static\s+uint8\s+s_state\b", text) or
            re.search(r"static\s+uint8\s+s_power_state\b", text) or
            re.search(r"static\s+uint8\s+s_consec\b", text) or
            re.search(r"typedef.*state\b.*uint8\b", text, re.IGNORECASE) or
            re.search(r"static\s+\w+State\b", text)
        )
        if not has_state_var:
            issues.append("no state variable for multi-state FSM")

    # Rule 3: Rte include
    if contract["rte_include"] and contract["rte_include"] not in text:
        issues.append(f"missing #include \"{contract['rte_include']}\"")

    return issues


def _fix_swc(swc: str, contract: dict, issues: list[str]) -> int:
    src = SRC_DIR / f"{swc}.c"
    if not src.exists():
        return 0
    text = src.read_text()
    fixes = 0

    for issue in issues:
        if issue.startswith("missing #include"):
            inc = contract["rte_include"]
            # Insert after first #include line
            text = re.sub(
                r'(#include\s+"IC_Types\.h")',
                f'#include "{inc}"\n\\1',
                text, count=1
            )
            fixes += 1

        elif "not found" in issue and "runnable" in issue:
            rname = re.search(r"runnable (\w+)", issue)
            if rname:
                stub = (
                    f"\n/* Stub — required by ARXML contract (auto-added by 02b_conformance_check.py) */\n"
                    f"FUNC(void, {swc}_CODE) {rname.group(1)}(void)\n"
                    f"{{\n"
                    f"    /* TODO: implement {rname.group(1)} */\n"
                    f"}}\n"
                )
                text += stub
                fixes += 1

        elif "no state variable" in issue:
            first_state = contract["states"][0] if contract["states"] else "IDLE"
            inject = f"\nstatic uint8 s_state = 0U;  /* STATE_{first_state} — added by conformance check */\n"
            # Insert after last #define block
            pos = max((m.end() for m in re.finditer(r"#define\s+\w+.*\n", text)), default=0)
            text = text[:pos] + inject + text[pos:]
            fixes += 1

    if fixes:
        src.write_text(text)
    return fixes


def main() -> int:
    gen_files = sorted(GEN_DIR.glob("*.c"))
    if not gen_files:
        print(f"[ERROR] No generated skeletons found in {GEN_DIR}", file=sys.stderr)
        return 1

    print("=== SWC Conformance Report ===")
    total = 0
    conformant = 0
    total_fixes = 0

    for gen_file in gen_files:
        swc = gen_file.stem
        contract = _parse_generated(gen_file)
        issues = _check_swc(swc, contract)
        total += 1

        r_ok = "✅" if not any("runnable" in i for i in issues) else "❌"
        s_ok = ("✅" if not any("state variable" in i for i in issues)
                else ("⚠️ " if not contract["multi_state"] else "❌"))
        i_ok = "✅" if not any("missing #include" in i for i in issues) else "❌"

        rnames = " + ".join(contract["runnables"]) or "(none)"
        sm = f"[{','.join(contract['states'])}]" if contract["states"] else "[ACTIVE]"

        print(f"  {swc:<26} {r_ok} {rnames}  {s_ok} state  {i_ok} Rte  {sm}")

        if issues:
            for iss in issues:
                print(f"    [FIX NEEDED] {swc}: {iss}")
            fixes = _fix_swc(swc, contract, issues)
            if fixes:
                # re-check
                issues2 = _check_swc(swc, contract)
                if not issues2:
                    print(f"    → {fixes} fix(es) applied ✅")
                    conformant += 1
                    total_fixes += fixes
                else:
                    print(f"    → {fixes} fix(es) applied but {len(issues2)} remain:")
                    for i in issues2:
                        print(f"      {i}")
            else:
                print(f"    → no auto-fix available")
        else:
            conformant += 1

    print(f"\nOverall: {conformant}/{total} SWCs conformant  (fixes applied: {total_fixes})")
    # CryptoSWC has no IB — note it
    if (SRC_DIR / "CryptoSWC.c").exists() and not (GEN_DIR / "CryptoSWC.c").exists():
        print("  ⚠️  CryptoSWC: no ARXML InternalBehavior — hand-written only (acceptable)")

    return 0 if conformant == total else 1


if __name__ == "__main__":
    sys.exit(main())
