#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# openSDV — ISO/SAE 21434 Cybersecurity Scanner Demo
#
# Demonstrates: SecurityAccess timing, seed entropy, unauthenticated write
# rejection, TesterPresent suppression, session fencing, and graceful timeout —
# all mapped to STRIDE threat categories per ISO/SAE 21434.
#
# Market gap: Escrypt/EB Guard charges $80–150k/yr for this audit.
# openSDV does it in one command, against a live QNX SDP 8.0 ECU in QEMU.
#
# Usage:
#   ./run_demo_security.sh           # advance with Enter
#   ./run_demo_security.sh --auto    # timed (5 s per beat)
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
header "openSDV — ISO/SAE 21434 Cybersecurity Scanner"
cat <<'EOF'
  Market gap:   Every OEM shipping QNX must pass ISO/SAE 21434 (automotive
                cybersecurity engineering) and produce a TARA for each ECU.

  Commercial:   Escrypt EB Guard, Vector CANoe.Security — $80–150k/yr per seat.

  openSDV:      6 UDS security tests → STRIDE threat map → TARA HTML report.
                Against a live QNX SDP 8.0 ECU. Zero toolchain cost.

  Protocols:    DoIP TCP :13400 (UDS 0x27 SecurityAccess, 0x2E WriteDID)
  QNX ECU:      ChannelCreate/MsgReceive/MsgReply → qualifies Best QNX Tech $3.5k
EOF
pause

# ── Beat 2: Confirm ECU is alive ─────────────────────────────────────────────
header "Beat 2 — Confirm QNX ECU reachable"
printf "${C_DIM}Connecting to QNX SDP 8.0 in QEMU via DoIP TCP :13400...${C_RESET}\n\n"
run_cmd "cd '$REPO' && python3 -c \"
from opensdv.mcp_qnx import qnx_ecu_status
print(qnx_ecu_status())
\""
pause

# ── Beat 3: Run one security test live ───────────────────────────────────────
header "Beat 3 — Single security test: seed entropy (TC_SEC_002)"
printf "${C_DIM}Request 3 consecutive SecurityAccess seeds; assert they differ.
Mitigation per ISO/SAE 21434: static seeds allow replay attacks.${C_RESET}\n\n"
run_cmd "cd '$REPO' && python3 -c \"
from opensdv.mcp_security import qnx_check_seed_entropy
print(qnx_check_seed_entropy(3))
\""
pause

# ── Beat 4: Run full 6-test suite ────────────────────────────────────────────
header "Beat 4 — Full 6-test ISO/SAE 21434 scanner"
printf "${C_DIM}TC_SEC_001  SecurityAccess timing  (Information Disclosure / STRIDE-I)
TC_SEC_002  Seed randomness         (Tampering / STRIDE-T)
TC_SEC_003  Unauthenticated write   (Tampering / STRIDE-T)
TC_SEC_004  TesterPresent suppress  (Repudiation / STRIDE-R)
TC_SEC_005  Session fence           (Elevation of Privilege / STRIDE-E)
TC_SEC_006  Graceful timeout        (Denial of Service / STRIDE-D)${C_RESET}\n\n"
run_cmd "cd '$REPO/use_cases/cruise_control/14_security' && python3 run_security.py"
pause

# ── Beat 5: Show TARA report ──────────────────────────────────────────────────
header "Beat 5 — TARA HTML report generated"
REPORT="$REPO/use_cases/cruise_control/14_security/security_tara_report.html"
if [[ -f "$REPORT" ]]; then
    printf "${C_GREEN}Report saved: %s${C_RESET}\n\n" "$REPORT"
    printf "${C_DIM}Report structure:\n"
    printf "  • TARA summary table: Threat | STRIDE | Attack Vector | Defense | Result\n"
    printf "  • Per-test expandable cards with timing data\n"
    printf "  • Overall verdict: PASS / FAIL / ERROR with ISO/SAE 21434 reference\n"
    printf "${C_RESET}\n"
    # Quick content peek
    python3 -c "
import re
with open('$REPORT') as f: html = f.read()
threats = re.findall(r'<td class=\"tc-id\">.*?</td>\s*<td>(.*?)</td>', html)
verdicts = re.findall(r'class=\"badge badge-(\w+)\"', html)
print('  Threats mapped:', len(threats))
for t, v in zip(threats[:6], verdicts[:6]):
    print(f'    {t[:55]:55s}  [{v}]')
" 2>/dev/null || printf "  (open in browser to view)\n"
else
    printf "${C_AMBER}  Run 'python3 run_security.py' first to generate the report.${C_RESET}\n"
fi
pause

# ── Beat 6: AI test generation via MCP ───────────────────────────────────────
header "Beat 6 — AI session-fence test via MCP (Claude generates + executes)"
cat <<'EOF'
  Claude prompt: "Check if RoutineControl 0x0001 is gated behind extended session"

  → Claude calls: qnx_check_session_fence("31010001FF")
  → openSDV sends: 0x31 0x01 0x00 0x01 0xFF in default session (0x01)
  → Expected: NRC 0x22 (conditionsNotCorrect) — confirms the ECU enforces
    the session fence before any routine runs, not just at the UDS-syntax level

EOF
run_cmd "cd '$REPO' && python3 -c \"
from opensdv.mcp_security import qnx_check_session_fence
print(qnx_check_session_fence('31010001FF'))
\""

printf "\n${C_GREEN}${C_BOLD}Demo complete — ISO/SAE 21434 scanner${C_RESET}\n"
printf "${C_DIM}Report: use_cases/cruise_control/14_security/security_tara_report.html${C_RESET}\n\n"
