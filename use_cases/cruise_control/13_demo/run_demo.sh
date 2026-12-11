#!/usr/bin/env bash
# openSDV QNX Hackathon — 3-minute demo recording script
#
# This script drives every live terminal moment in the demo.
# Run it in a clean 120-column × 36-line terminal with a dark theme.
# The pauses are timed to match the narration script in DEMO_SCRIPT.md.
#
# Usage:
#   ./run_demo.sh            # interactive (press Enter to advance each beat)
#   ./run_demo.sh --auto     # automatic pacing (uses sleep timings)
#
# Prerequisites:
#   - QNX QEMU is already running in background (./run_qnx_qemu.sh --console --bg)
#   - openSDV venv is active  (source venv/bin/activate)
#   - Working dir is openSDV repo root

set -euo pipefail

REPO="$(cd "$(dirname "$0")/../../.." && pwd)"
AUTO=0
[[ "${1:-}" == "--auto" ]] && AUTO=1

# ── helpers ──────────────────────────────────────────────────────────────────

BOLD='\033[1m'; DIM='\033[2m'; CYAN='\033[36m'; GREEN='\033[32m'
GOLD='\033[33m'; RESET='\033[0m'

beat() {
    # $1 = pause seconds (auto mode), $2 = label (shown in interactive mode)
    # ADVANCE_PIPE: if set, block reading from that FIFO instead of sleeping
    if [[ -n "${ADVANCE_PIPE:-}" ]]; then
        read -r < "$ADVANCE_PIPE"
    elif [[ $AUTO -eq 1 ]]; then
        sleep "$1"
    else
        echo -e "${DIM}  ── [${2:-next beat}] — press Enter ──${RESET}"
        read -r
    fi
}

type_cmd() {
    # Simulate typing a command, then run it
    local cmd="$1"
    echo -ne "${CYAN}\$ ${RESET}"
    for (( i=0; i<${#cmd}; i++ )); do
        echo -n "${cmd:$i:1}"
        [[ $AUTO -eq 1 ]] && sleep 0.03
    done
    echo
    eval "$cmd"
}

banner() {
    echo
    echo -e "${GOLD}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${RESET}"
    echo -e "${BOLD}  $1${RESET}"
    echo -e "${GOLD}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${RESET}"
    echo
}

# ── BEAT 0 — title card (0:00–0:20) ─────────────────────────────────────────
clear
echo
echo -e "${BOLD}${GOLD}"
cat << 'ART'
  ╔═══════════════════════════════════════════════════════════════╗
  ║                                                               ║
  ║   openSDV  ×  QNX SDP 8.0  ×  AI-Powered ECU Testing        ║
  ║                                                               ║
  ║   "What if you could test a QNX ECU in plain English?"        ║
  ║                                                               ║
  ╚═══════════════════════════════════════════════════════════════╝
ART
echo -e "${RESET}"
beat 5 "title card"

# ── BEAT 1 — QNX ECU auto-start (0:20–0:50) ─────────────────────────────────
banner "BEAT 1 — QNX SDP 8.0 booting in QEMU"

echo -e "${DIM}# QEMU is already running. Let's check that the ECU auto-started.${RESET}"
echo

type_cmd "python3 -c \"
import socket, time
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.connect('/tmp/qnx-console.sock')
s.settimeout(2)
s.sendall(b'pidin | grep qnx_cruise\n')
time.sleep(0.8)
print(s.recv(4096).decode())
s.close()
\""

beat 4 "ECU process visible"

# ── BEAT 2 — DoIP connection (0:50–1:20) ────────────────────────────────────
banner "BEAT 2 — openSDV connects via DoIP"

cd "$REPO"
type_cmd "python3 -c \"from opensdv.mcp_qnx import qnx_ecu_status; print(qnx_ecu_status())\""

beat 4 "ECU status shown"

echo
type_cmd "python3 -c \"from opensdv.mcp_qnx import qnx_send_uds; print(qnx_send_uds('220101'))\""

beat 3 "speed DID read"

# ── BEAT 3 — DiagLib test suite (1:20–1:50) ──────────────────────────────────
banner "BEAT 3 — DiagLib formal test suite"

DIAGLIB_DIR="$REPO/use_cases/cruise_control/11_diaglib_tests"
type_cmd "cd \"$DIAGLIB_DIR\" && python3 run_diaglib.py"

beat 5 "5/5 PASS shown"

# ── BEAT 4 — MCP + Claude (1:50–2:20) ───────────────────────────────────────
banner "BEAT 4 — AI-assisted test generation (MCP)"

cd "$REPO"
echo -e "${DIM}# Simulating what Claude does when you ask it:${RESET}"
echo -e "${CYAN}  \"Run the CC activation test, then set target to 100 km/h and watch SOME/IP\"${RESET}"
echo

type_cmd "python3 -c \"
from opensdv.mcp_qnx import qnx_run_scenario, qnx_set_cc_target, qnx_someip_snapshot
print(qnx_run_scenario('cc_activation_test'))
\""

beat 3 "scenario PASS"

type_cmd "python3 -c \"
from opensdv.mcp_qnx import qnx_set_cc_target, qnx_someip_snapshot
print(qnx_set_cc_target(100))
print()
print(qnx_someip_snapshot(count=6, timeout_s=1.5))
\""

beat 4 "SOME/IP trend shown"

# ── BEAT 4b — QNX SOME/IP → IC HMI live bridge (2:10–2:20) ─────────────────
banner "BEAT 4b — IC cluster live-driven by QNX SOME/IP"

echo -e "${DIM}# Launch SOME/IP→UART bridge so the IC HMI reflects live QNX ECU state.${RESET}"
echo -e "${DIM}# Full chain: QNX ECU (SDP 8.0) → SOME/IP UDP :30500 → bridge → IC UART${RESET}"
echo

type_cmd "python3 \"$REPO/use_cases/cruise_control/10_simulation/someip_ic_uart_bridge.py\" --uart /tmp/cc_ic_uart_sil.sock &"

sleep 2

echo
echo -e "${DIM}# Set CC target to 100 km/h — watch the IC speed ramp in real time.${RESET}"
type_cmd "python3 -c \"
from opensdv.mcp_qnx import qnx_set_cc_target, qnx_someip_snapshot
print(qnx_set_cc_target(100))
print()
print(qnx_someip_snapshot(count=5, timeout_s=1.5))
\""

beat 4 "IC speed updating from QNX ECU"

# ── BEAT 5 — TC_CC_006 speed-ramp test (2:20–2:50) ──────────────────────────
banner "BEAT 5 — Claude generates TC_CC_006 (speed-ramp)"

echo -e "${DIM}# Adding the AI-generated speed-ramp test to the suite and running it.${RESET}"
echo

type_cmd "cd \"$DIAGLIB_DIR\" && python3 -c \"
import sys; sys.path.insert(0,'$REPO')
import socket, struct, time
from opensdv.diaglib import DiagTestCase, DiagSession, DiagReport

class TC_CC_006(DiagTestCase):
    id = 'TC_CC_006'
    name = 'Speed Ramp Verification (AI-generated)'
    description = 'Speed must increase ≥5 km/h within 2 s of raising the CC target above current speed.'
    def run_steps(self, s):
        v0 = self.assert_did_uint16(s, 0x0101, (0, 250), 'Read initial speed')
        target = min(v0 + 20, 250)
        self.assert_positive(s, '10 03', 'Enter extended session')
        if not s.security_unlock(): self._failed = True
        self.assert_positive(s, f'2E 01 02 {target >> 8:02X} {target & 0xFF:02X}', f'Set CC target {target} km/h')
        self.assert_positive(s, '31 01 00 01', 'Enable CC')
        sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sk.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sk.settimeout(0.15); sk.bind(('0.0.0.0', 30500))
        speeds, dl = [], time.time() + 2.0
        while time.time() < dl:
            try:
                d, _ = sk.recvfrom(256)
                if len(d) >= 18: speeds.append(struct.unpack('>H', d[16:18])[0])
            except: pass
        sk.close()
        v1 = max(speeds) if speeds else v0; delta = v1 - v0
        self.step_info('Speed ramp', f'{v0} → {v1} km/h  Δ={delta} km/h')
        if delta < 5: self._failed = True
        self.assert_positive(s, '31 02 00 01', 'Disable CC (cleanup)')

r = DiagReport('AI-generated test', {})
r.run(TC_CC_006)
res = r.results[0]
print(f'  {res.tc_id}: {res.verdict}  ({res.duration_ms:.0f} ms)')
for s in res.steps: print(f'  [{s.verdict}] {s.name}: {s.message}')
\""

beat 5 "TC_CC_006 PASS"

# ── BEAT 6 — outro (2:50–3:00) ───────────────────────────────────────────────
clear
echo
echo -e "${BOLD}${GREEN}"
cat << 'ART'
  ┌─────────────────────────────────────────────────────────────┐
  │                                                             │
  │   openSDV — QNX ECU testing with AI                        │
  │                                                             │
  │   ✓  QNX SDP 8.0 native ECU  (DoIP · SOME/IP · name_attach)│
  │   ✓  37 tests  (20 pytest + 5 DiagLib + 6 security + 6 VF) │
  │   ✓  HTML test report  (diaglib_report.html)               │
  │   ✓  MCP server  (27 platform + 8 QNX-ECU tools)           │
  │   ✓  SOME/IP → IC cluster live bridge                      │
  │   ✓  AI-generated test case in < 60 seconds                │
  │                                                             │
  │   github.com/opensdv/opensdv                               │
  │   QNX Global Hackathon 2026                                │
  │                                                             │
  └─────────────────────────────────────────────────────────────┘
ART
echo -e "${RESET}"

echo -e "${DIM}Demo complete.${RESET}"
