#!/usr/bin/env bash
# run_sdv_stack.sh — Start the full IC SDV test stack needed by ic_vf_tests.
#
# Services launched (all in background):
#   1. CC vECU  (versatilepb/ARM926EJ-S) — QEMU with kvaser_pci direct CAN (Phase B-CC) + UART fallback
#   2. IC vECU  (virt/cortex-a15)        — QEMU with kvaser_pci CAN + rtl8139 SOME-IP (Phase B+C) + QMP
#   3. run_multi_node_e2e.py             — simulation nodes (BodyControl/SC) inject vcan0 signals +
#                                          SignalOverrideServer IPC for workbench overrides
#   4. someip_swc_stub.py                — SOME/IP services 0x010A/0x010B/0x010C on 239.0.0.1:30490
#
# Usage:
#   ./run_sdv_stack.sh           # start stack, print PIDs, block until Ctrl-C
#   ./run_sdv_stack.sh --stop    # kill previously started stack (reads .sdv_stack_pids)
#
# Tests then run with:
#   PYTHONPATH="<repo_root>" python3 -m pytest 09_tests/ic_vf_tests/ --timeout=10 -q

set -euo pipefail
UC="$(cd "$(dirname "$0")" && pwd)"

CC_ELF="$UC/09_vecu/cc_vecu/cc_vecu.elf"
IC_ELF="$UC/09_vecu/ic_display/ic_display.elf"
CC_SOCK="/tmp/cc_vecu_uart.sock"
IC_SOCK="/tmp/cc_ic_uart.sock"
IC_QMP_SOCK="/tmp/cc_ic_qmp.sock"
PID_FILE="$UC/.sdv_stack_pids"
REPO_ROOT="$(cd "$UC/../.." && pwd)"

GREEN='\033[32m'; YELLOW='\033[33m'; RED='\033[31m'; BOLD='\033[1m'; RESET='\033[0m'
ok()   { echo -e "  ${GREEN}✔${RESET}  $1"; }
warn() { echo -e "  ${YELLOW}⚠${RESET}  $1"; }
err()  { echo -e "  ${RED}✖${RESET}  $1"; }

# ── --stop mode ──────────────────────────────────────────────────────────────
if [[ "${1:-}" == "--stop" ]]; then
    if [[ ! -f "$PID_FILE" ]]; then
        warn "No PID file found ($PID_FILE) — nothing to stop"
        exit 0
    fi
    while IFS= read -r pid; do
        kill "$pid" 2>/dev/null && ok "Killed PID $pid" || warn "PID $pid already gone"
    done < "$PID_FILE"
    # cc_diag_server.py connects to IC UART and must be stopped alongside the stack
    pkill -f cc_diag_server.py 2>/dev/null && ok "Killed cc_diag_server.py" || true
    rm -f "$PID_FILE" "$CC_SOCK" "$IC_SOCK" "$IC_QMP_SOCK"
    ok "Stack stopped"
    exit 0
fi

# ── Preflight ─────────────────────────────────────────────────────────────────
command -v qemu-system-arm >/dev/null 2>&1 || { err "qemu-system-arm not found"; exit 1; }
ip link show vcan0 >/dev/null 2>&1 || {
    err "vcan0 not found — run: sudo ip link add vcan0 type vcan && sudo ip link set vcan0 up"
    exit 1
}
[[ -f "$CC_ELF" ]] || { err "CC vECU ELF not found: $CC_ELF — build with 09_vecu/cc_vecu/build_cc_vecu.sh"; exit 1; }
[[ -f "$IC_ELF" ]] || { err "IC display ELF not found: $IC_ELF — build with run_ic_display.sh"; exit 1; }

# ── Kill stale processes from previous runs ───────────────────────────────────
pkill -f "qemu-system-arm.*cc_vecu.elf"    2>/dev/null && warn "killed stale CC vECU" || true
pkill -f "qemu-system-arm.*ic_display.elf" 2>/dev/null && warn "killed stale IC vECU" || true
pkill -f "run_multi_node_e2e.py"           2>/dev/null && warn "killed stale simulation node" || true
pkill -f "someip_swc_stub.py"              2>/dev/null && warn "killed stale SOME/IP stub" || true
sleep 0.5

# ── Clean previous sockets ────────────────────────────────────────────────────
rm -f "$CC_SOCK" "$IC_SOCK" "$IC_QMP_SOCK"

PIDS=()

# ── 1. CC vECU (versatilepb + kvaser_pci) ────────────────────────────────────
# Phase B-CC: kvaser_pci bridges host vcan0 → CC firmware SJA1000 (versatilepb VPB PCI).
# UART socket kept for fallback (firmware falls back if Can_Init fails).
qemu-system-arm -M versatilepb -cpu arm926 -m 128 -kernel "$CC_ELF" -nographic \
    -serial "chardev:uart0" -chardev "socket,id=uart0,path=$CC_SOCK,server=on,wait=off" \
    -object can-bus,id=cc_canbus \
    -object can-host-socketcan,id=cc_canhost,if=vcan0,canbus=cc_canbus \
    -device kvaser_pci,addr=1,canbus=cc_canbus \
    -monitor none 2>/dev/null &
PIDS+=($!)
ok "CC vECU QEMU started (PID ${PIDS[-1]}) — CAN=vcan0 (kvaser_pci addr=1, versatilepb VPB)"

# ── 2. IC display vECU (virt/cortex-a15 + QMP + CAN + Ethernet) ─────────────
# Phase B: kvaser_pci bridges vcan0 → IC firmware SJA1000 (Can_Mcal.c).
# Phase C: rtl8139 + socket-mcast bridges SOME-IP multicast → IC firmware (Eth_Mcal.c).
# UART socket kept for fallback.
qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 128 -kernel "$IC_ELF" \
    -device ramfb -display sdl,gl=off \
    -serial "chardev:uart0" -chardev "socket,id=uart0,path=$IC_SOCK,server=on,wait=off" \
    -object can-bus,id=ic_canbus \
    -object can-host-socketcan,id=ic_canhost,if=vcan0,canbus=ic_canbus \
    -device kvaser_pci,canbus=ic_canbus \
    -device rtl8139,netdev=ic_eth \
    -netdev "socket,id=ic_eth,mcast=239.0.0.1:30490" \
    -qmp "unix:$IC_QMP_SOCK,server,nowait" 2>/dev/null &
PIDS+=($!)
ok "IC display vECU QEMU started (PID ${PIDS[-1]}) — CAN=vcan0 + ETH=mcast 239.0.0.1:30490"

# ── Wait for UART/QMP sockets ────────────────────────────────────────────────
for sock in "$CC_SOCK" "$IC_SOCK" "$IC_QMP_SOCK"; do
    for _ in $(seq 1 100); do [[ -S "$sock" ]] && break; sleep 0.1; done
    [[ -S "$sock" ]] || { err "Timed out waiting for socket $sock"; exit 1; }
done
ok "UART + QMP sockets ready"

# ── 3. Simulation node bridge (run_multi_node_e2e.py) ────────────────────────
# --no-cc: CC vECU now uses direct CAN (Phase B-CC), UART bridge disabled.
# --no-ic: IC vECU now uses direct CAN (Phase B), UART bridge disabled.
# Bridge still runs BodyControlDriver + SteeringControllerDriver simulation nodes
# (inject VehicleSpeed/ActualSpeed/BrakePedal onto vcan0) and SignalOverrideServer
# (IPC socket for ic_test_panel.py and opensdv_workbench.py overrides).
PYTHONPATH="$REPO_ROOT" python3 "$UC/10_simulation/run_multi_node_e2e.py" \
    --channel vcan0 --steps 999999 --no-headunit --no-ic --no-cc \
    --cc-socket "$CC_SOCK" --ic-socket "$IC_SOCK" 2>/dev/null &
PIDS+=($!)
ok "run_multi_node_e2e.py simulation nodes started (PID ${PIDS[-1]})"

# ── 4. SOME/IP stubs (0x010A + 0x010C) ───────────────────────────────────────
PYTHONPATH="$REPO_ROOT" python3 "$UC/10_simulation/someip_swc_stub.py" \
    --period 0.2 2>/dev/null &
PIDS+=($!)
ok "someip_swc_stub.py started (PID ${PIDS[-1]})"

# ── Save PIDs ─────────────────────────────────────────────────────────────────
printf '%s\n' "${PIDS[@]}" > "$PID_FILE"

# ── Wait for IC_Display CAN frames to appear ─────────────────────────────────
echo ""
echo -e "  ${BOLD}Waiting for IC_Display (0x200) frames on vcan0...${RESET}"
READY=0
for _ in $(seq 1 50); do
    if timeout 0.5 python3 -c "
import can, sys
b = can.Bus(interface='socketcan', channel='vcan0', receive_own_messages=False)
b.recv(timeout=0.5)
sys.exit(0)
" 2>/dev/null; then
        READY=1
        break
    fi
    sleep 0.2
done
if [[ $READY -eq 1 ]]; then
    ok "CAN traffic detected on vcan0 — stack is ready"
else
    warn "No CAN traffic detected yet — bridge may still be initialising"
fi

echo ""
echo -e "  ${BOLD}${GREEN}SDV stack running. PIDs: ${PIDS[*]}${RESET}"
echo -e "  Run tests: PYTHONPATH='$REPO_ROOT' python3 -m pytest 09_tests/ic_vf_tests/ --timeout=10 -q"
echo -e "  Stop stack: ./run_sdv_stack.sh --stop"
echo ""

# ── Cleanup on exit ───────────────────────────────────────────────────────────
cleanup() {
    echo ""
    warn "Stopping SDV stack..."
    for pid in "${PIDS[@]}"; do kill "$pid" 2>/dev/null || true; done
    pkill -f cc_diag_server.py 2>/dev/null || true
    rm -f "$PID_FILE" "$CC_SOCK" "$IC_SOCK" "$IC_QMP_SOCK"
    ok "Stack stopped"
}
trap cleanup EXIT INT TERM

# ── Block until Ctrl-C (or --bg exits immediately) ───────────────────────────
if [[ "${1:-}" == "--bg" ]]; then
    echo "  (--bg mode: stack running in background, PID file: $PID_FILE)"
    trap - EXIT  # don't kill on exit in --bg mode
else
    wait
fi
