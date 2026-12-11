#!/usr/bin/env bash
# run_cc_vecu_tricore.sh — Phase 5: build and boot the CruiseControl vECU for QEMU's
# KIT_AURIX_TC277_TRB (AURIX TriCore TC277) and run a scenario over GDB-RSP (this board has no
# UART, so there is no text protocol to bridge the way the ARM926 cc_vecu uses one).
set -euo pipefail

UC="$(cd "$(dirname "$0")" && pwd)"
TC_DIR="$UC/09_vecu/cc_vecu_tricore"
TC_ELF="$TC_DIR/cc_vecu_tricore.elf"
GDB_PORT="${1:-1235}"

BOLD='\033[1m'; CYAN='\033[36m'; GREEN='\033[32m'; RESET='\033[0m'
banner() { echo -e "\n${BOLD}${CYAN}══════════════════════════════════════════════════${RESET}"; \
           echo -e "${BOLD}${CYAN}  $1${RESET}"; \
           echo -e "${BOLD}${CYAN}══════════════════════════════════════════════════${RESET}"; }
ok() { echo -e "  ${GREEN}✔  $1${RESET}"; }

command -v qemu-system-tricore >/dev/null 2>&1 || { echo "qemu-system-tricore not found"; exit 1; }

banner "Step 1 — Build CruiseControl vECU (AURIX TriCore TC277)"
"$TC_DIR/build_cc_vecu_tricore.sh"
ok "Built: $TC_ELF"

banner "Step 2 — Boot in QEMU (KIT_AURIX_TC277_TRB, GDB stub on :$GDB_PORT)"
qemu-system-tricore -M KIT_AURIX_TC277_TRB -nographic -kernel "$TC_ELF" \
    -gdb "tcp::$GDB_PORT" -S -monitor none &
QEMU_PID=$!
ok "QEMU started (pid $QEMU_PID), halted waiting for the GDB-RSP bridge"

cleanup() { kill "$QEMU_PID" 2>/dev/null || true; }
trap cleanup EXIT INT TERM
sleep 1

banner "Step 3 — Run the host-side GDB-RSP bridge scenario"
python3 "$TC_DIR/run_cc_vecu_tricore.py" --elf "$TC_ELF" --gdb-port "$GDB_PORT"

banner "Run complete"
