#!/usr/bin/env bash
# run_multi_node_e2e.sh — Phase 2 end-to-end run: boots the real CruiseControl vECU (headless)
# and the real Instrument Cluster vECU (display) in QEMU, starts the real multi-node
# BodyControl/SteeringController/HeadUnit Python nodes on vcan0, bridges both vECUs onto that
# same bus, and prints live bus state as the HeadUnit's scripted SET/ACCEL/DECEL/CANCEL commands
# flow through the real CruiseControl embedded logic and back out onto the bus.
set -euo pipefail

UC="$(cd "$(dirname "$0")" && pwd)"
CC_DIR="$UC/09_vecu/cc_vecu"
IC_DIR="$UC/09_vecu/ic_display"
CC_ELF="$CC_DIR/cc_vecu.elf"
IC_ELF="$IC_DIR/ic_display.elf"
CC_SOCK="/tmp/cc_vecu_uart.sock"
IC_SOCK="/tmp/cc_ic_uart.sock"
IC_QMP_SOCK="/tmp/cc_ic_qmp.sock"

BOLD='\033[1m'; CYAN='\033[36m'; GREEN='\033[32m'; YELLOW='\033[33m'; RESET='\033[0m'
banner() { echo -e "\n${BOLD}${CYAN}══════════════════════════════════════════════════${RESET}"; \
           echo -e "${BOLD}${CYAN}  $1${RESET}"; \
           echo -e "${BOLD}${CYAN}══════════════════════════════════════════════════${RESET}"; }
ok()   { echo -e "  ${GREEN}✔  $1${RESET}"; }
warn() { echo -e "  ${YELLOW}⚠  $1${RESET}"; }

command -v arm-none-eabi-gcc >/dev/null 2>&1 || { echo "arm-none-eabi-gcc not found"; exit 1; }
command -v qemu-system-arm   >/dev/null 2>&1 || { echo "qemu-system-arm not found"; exit 1; }
ip link show vcan0 >/dev/null 2>&1 || { echo "vcan0 not found — run: sudo ip link add vcan0 type vcan && sudo ip link set vcan0 up"; exit 1; }

banner "Step 1 — Build vECU binaries"
"$CC_DIR/build_cc_vecu.sh"
ok "CruiseControl vECU: $CC_ELF"
if [[ ! -f "$IC_ELF" ]]; then
    warn "$IC_ELF not found — build it with use_cases/cruise_control/run_ic_display.sh first"
    exit 1
fi
ok "InstrumentCluster vECU: $IC_ELF (reused, already built)"

rm -f "$CC_SOCK" "$IC_SOCK" "$IC_QMP_SOCK"

banner "Step 2 — Launch both vECUs in QEMU"
qemu-system-arm -M versatilepb -cpu arm926 -m 128 -kernel "$CC_ELF" -nographic \
    -serial "chardev:uart0" -chardev "socket,id=uart0,path=$CC_SOCK,server=on,wait=off" \
    -monitor none &
CC_PID=$!
ok "CruiseControl vECU QEMU started (pid $CC_PID, headless)"

# IC ECU runs on arm virt + ramfb — headless here; QMP socket for framebuffer reads.
qemu-system-arm -M virt -cpu cortex-a15 -m 128 -kernel "$IC_ELF" \
    -device ramfb -display none \
    -serial "chardev:uart0" -chardev "socket,id=uart0,path=$IC_SOCK,server=on,wait=off" \
    -qmp "unix:$IC_QMP_SOCK,server,nowait" &
IC_PID=$!
ok "InstrumentCluster vECU QEMU started (pid $IC_PID, headless, QMP on $IC_QMP_SOCK)"

cleanup() {
    kill "$CC_PID" "$IC_PID" 2>/dev/null || true
    rm -f "$CC_SOCK" "$IC_SOCK" "$IC_QMP_SOCK"
}
trap cleanup EXIT INT TERM

for sock in "$CC_SOCK" "$IC_SOCK" "$IC_QMP_SOCK"; do
    for _ in $(seq 1 100); do [[ -S "$sock" ]] && break; sleep 0.1; done
    [[ -S "$sock" ]] || { echo "Timed out waiting for $sock"; exit 1; }
done
ok "All UART and QMP sockets ready"

banner "Step 3 — Run the real multi-node bus + both vECU bridges"
echo "  BodyControl/SteeringController/HeadUnit are real Nodes on vcan0."
echo "  CruiseControl and InstrumentCluster are the real QEMU binaries above, bridged onto vcan0."
echo

python3 "$UC/10_simulation/run_multi_node_e2e.py" \
    --channel vcan0 --steps 2000 --cc-socket "$CC_SOCK" --ic-socket "$IC_SOCK"

banner "Run complete"
