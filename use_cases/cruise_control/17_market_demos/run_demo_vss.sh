#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# openSDV — COVESA VSS Signal Gateway Demo
#
# Demonstrates: query a QNX SDP 8.0 ECU by COVESA VSS paths instead of raw
# hex UDS DID addresses — bridging the emerging OEM signal catalog standard
# to real ECU diagnostics.
#
# Market gap: COVESA VSS is the OEM-neutral signal catalog adopted by BMW,
# Toyota, Rivian, GM. No open-source tool bridges VSS paths to SOME/IP or
# UDS DIDs. COVESA commercial tools cost $40k/yr.
#
# Usage:
#   ./run_demo_vss.sh           # advance with Enter
#   ./run_demo_vss.sh --auto    # timed (5 s per beat)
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
header "openSDV — COVESA VSS Signal Gateway"
cat <<'EOF'
  Market gap:   Every SDV team at BMW, Toyota, Rivian uses COVESA VSS paths like
                "Vehicle.Speed" and "Vehicle.ADAS.CruiseControl.IsActive".
                No OSS tool bridges VSS paths to SOME/IP or UDS DID addresses.

  Commercial:   COVESA tool ecosystem, proprietary OEM SEIS databases — $40k/yr.

  openSDV:      5-signal VSS catalog → bidirectional bridge → query any QNX ECU
                by signal name, not hex address.

  Impact:       AI agents, cloud services, and vehicle apps can query the ECU
                using the same VSS vocabulary as the architecture spec.
EOF
pause

# ── Beat 2: Show VSS catalog ──────────────────────────────────────────────────
header "Beat 2 — COVESA VSS signal catalog"
printf "${C_DIM}Built-in catalog: 5 CC signals with UDS DID mappings${C_RESET}\n\n"
run_cmd "cd '$REPO' && python3 -c \"
from opensdv.mcp_vss import vss_catalog
print(vss_catalog())
\""
pause

# ── Beat 3: Live snapshot from QNX ECU ───────────────────────────────────────
header "Beat 3 — Live VSS signal snapshot from QNX ECU"
printf "${C_DIM}Reading DID 0x0101 (speed) and 0x0102 (CC state) via DoIP,
mapping to COVESA VSS paths...${C_RESET}\n\n"
run_cmd "cd '$REPO' && python3 -c \"
from opensdv.mcp_vss import vss_snapshot
print(vss_snapshot())
\""
pause

# ── Beat 4: Query single signal by VSS path ──────────────────────────────────
header "Beat 4 — Query individual signal by VSS path"
printf "${C_DIM}Natural-language readable: 'What is Vehicle.Speed?' instead of
'Send UDS ReadDataByIdentifier DID 0x0101 over DoIP TCP :13400'${C_RESET}\n\n"
run_cmd "cd '$REPO' && python3 -c \"
from opensdv.mcp_vss import vss_read
print('Vehicle.Speed:')
print(vss_read('Vehicle.Speed'))
print()
print('Vehicle.ADAS.CruiseControl.IsActive:')
print(vss_read('Vehicle.ADAS.CruiseControl.IsActive'))
\""
pause

# ── Beat 5: AI queries signal by name via MCP ────────────────────────────────
header "Beat 5 — Claude queries vehicle state using VSS paths (MCP)"
cat <<'EOF'
  Claude prompt: "Is cruise control active? What is the current vehicle speed?"

  → Claude calls: vss_read("Vehicle.ADAS.CruiseControl.IsActive")
  → Claude calls: vss_read("Vehicle.Speed")
  → openSDV resolves to DID 0x0101 / 0x0102 via DoIP
  → Returns: "CC is inactive. Speed: 80 km/h"

  No hardcoded DIDs. No hex. The LLM reasons about the vehicle the same way
  the architecture spec describes it.

EOF
run_cmd "cd '$REPO' && python3 use_cases/cruise_control/15_vss/vss_demo.py --catalog-only 2>/dev/null || python3 use_cases/cruise_control/15_vss/vss_demo.py"
pause

# ── Beat 6: VSS extension point ──────────────────────────────────────────────
header "Beat 6 — Extending to any ECU or VSS tree"
cat <<'EOF'
  The gateway loads any COVESA VSS JSON catalog:

    gw = VssGateway()
    gw.load_catalog("my_oem_vss.json")   # 2000-signal OEM tree
    gw.read("Vehicle.Powertrain.ElectricMotor.Torque")

  A plug-in DID map resolves OEM-specific DIDs without changing the VSS paths.
  The same MCP tools work unchanged — the LLM never needs to know DID addresses.

EOF
printf "${C_GREEN}${C_BOLD}Demo complete — COVESA VSS Signal Gateway${C_RESET}\n"
printf "${C_DIM}Files: opensdv/vss_gateway.py, opensdv/mcp_vss.py\n"
printf "Catalog: use_cases/cruise_control/15_vss/vss_catalog.json${C_RESET}\n\n"
