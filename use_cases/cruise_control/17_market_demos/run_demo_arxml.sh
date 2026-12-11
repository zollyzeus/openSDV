#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# openSDV — ARXML Zero-Hardware SDV Loop Demo
#
# Demonstrates: load a real AUTOSAR R4.x ARXML architecture spec, derive a
# SOME/IP simulation config, publish live ECU signals under the ARXML-defined
# service IDs, and visualize the full signal flow — without dSPACE, without
# Elektrobit, without any AUTOSAR tool license.
#
# Market gap: dSPACE VEOS + SystemDesk costs $80–120k/yr to do this workflow.
# openSDV parses the same ARXML for free, runs against a QNX SDP 8.0 ECU in
# QEMU, and produces a browsable signal-flow HTML visualization.
#
# Usage:
#   ./run_demo_arxml.sh           # advance with Enter
#   ./run_demo_arxml.sh --auto    # timed (5 s per beat)
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../../.." && pwd)"
AUTO=false; [[ "${1:-}" == "--auto" ]] && AUTO=true
DELAY=5

C_RESET='\033[0m'; C_BOLD='\033[1m'; C_TEAL='\033[36m'
C_AMBER='\033[33m'; C_RED='\033[31m'; C_GREEN='\033[32m'; C_DIM='\033[2m'

pause() {
    if [[ -n "${ADVANCE_PIPE:-}" ]]; then
        read -r < "$ADVANCE_PIPE"
    elif $AUTO; then
        sleep "$DELAY"
    else
        printf "\n${C_DIM}── press Enter ──${C_RESET}"; read -r
    fi
}
header() { clear; printf "${C_TEAL}${C_BOLD}%s${C_RESET}\n\n" "$1"; }
run_cmd() { printf "${C_AMBER}\$ %s${C_RESET}\n" "$*"; eval "$*"; }

# ── Beat 1: Market framing ────────────────────────────────────────────────────
header "openSDV — ARXML Zero-Hardware SDV Loop"
cat <<'EOF'
  Market gap:   The standard SDV dev loop is: define signals in ARXML →
                configure AUTOSAR RTE → simulate in dSPACE VEOS →
                flash to ECU. Steps 2–3 require dSPACE at $80–120k/yr.

  openSDV:      ARXML → auto-derive SOME/IP config → publish live ECU signals
                under ARXML-defined service IDs. No AUTOSAR license needed.

  What's real:  CruiseControl_System.arxml — 6 SWCs, real signal interfaces.
                QNX SDP 8.0 ECU in QEMU publishes signals via SOME/IP.

  Prize angle:  "Full spec-to-running-system loop, free and open-source" —
                exactly what QNX wants to prove is now accessible.
EOF
pause

# ── Beat 2: Parse ARXML ───────────────────────────────────────────────────────
header "Beat 2 — Parse ARXML architecture spec"
printf "${C_DIM}Loading: use_cases/cruise_control/03_arxml/CruiseControl_System.arxml${C_RESET}\n\n"
run_cmd "cd '$REPO' && python3 -c \"
from opensdv.arxml_extractor import ArxmlExtractor
e = ArxmlExtractor()
e.load('use_cases/cruise_control/03_arxml/CruiseControl_System.arxml')
print(e.summary())
\""
pause

# ── Beat 3: Show signal flow ──────────────────────────────────────────────────
header "Beat 3 — Signal flow: which SWC sends which signal to whom"
printf "${C_DIM}Extracted from ARXML port definitions (no dSPACE needed)${C_RESET}\n\n"
run_cmd "cd '$REPO' && python3 -c \"
from opensdv.mcp_arxml import arxml_signal_flow
print(arxml_signal_flow())
\""
pause

# ── Beat 4: Auto-derived SOME/IP config ───────────────────────────────────────
header "Beat 4 — Auto-derive SOME/IP service IDs from ARXML"
printf "${C_DIM}Each SWC → unique SOME/IP service ID; each signal → method ID.
No manual AUTOSAR BSW configuration. openSDV reads ARXML, infers SOME/IP.${C_RESET}\n\n"
run_cmd "cd '$REPO' && python3 -c \"
from opensdv.arxml_extractor import ArxmlExtractor
e = ArxmlExtractor()
e.load('use_cases/cruise_control/03_arxml/CruiseControl_System.arxml')
cfg = e.to_someip_config()
print('{:20s} {:12s} {:12s} {:10s}'.format('Signal','Service ID','Method ID','Type'))
print('-' * 56)
for c in cfg:
    print('{:20s} 0x{:04X}       0x{:04X}       {}'.format(
        c['signal'][:20], c['service_id'], c['method_id'], c['data_type']))
\""
pause

# ── Beat 5: Live SOME/IP publisher ────────────────────────────────────────────
header "Beat 5 — Publish live ECU signals under ARXML-defined service IDs (10 s)"
printf "${C_DIM}Reading DID values from QNX ECU → publishing on ARXML SOME/IP IDs.
Any SOME/IP subscriber can consume these by service:method ID, not by DID.${C_RESET}\n\n"
run_cmd "cd '$REPO' && timeout 12 python3 use_cases/cruise_control/16_arxml_loop/arxml_demo.py 2>/dev/null || true"
pause

# ── Beat 6: Signal flow visualization ────────────────────────────────────────
header "Beat 6 — Interactive ARXML signal-flow visualization"
HTML="$REPO/use_cases/cruise_control/16_arxml_loop/arxml_signal_flow.html"
if [[ -f "$HTML" ]]; then
    printf "${C_GREEN}Visualization: %s${C_RESET}\n\n" "$HTML"
    printf "  Open in browser to see:\n"
    printf "  • 3-column layout: Provider SWCs → Signals → Consumer SWCs\n"
    printf "  • Each signal shows: data type, SOME/IP service:method ID\n"
    printf "  • 'What this means' section: the zero-hardware SDV loop explained\n"
    printf "  • Dark-themed, responsive, no server needed\n"
else
    printf "${C_AMBER}  arxml_signal_flow.html not found${C_RESET}\n"
fi

printf "\n${C_GREEN}${C_BOLD}Demo complete — ARXML Zero-Hardware SDV Loop${C_RESET}\n"
printf "${C_DIM}Files: opensdv/arxml_extractor.py, opensdv/mcp_arxml.py\n"
printf "ARXML: use_cases/cruise_control/03_arxml/CruiseControl_System.arxml${C_RESET}\n\n"
