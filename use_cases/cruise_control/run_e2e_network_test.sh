#!/usr/bin/env bash
# run_e2e_network_test.sh — integrated end-to-end test over the SDV network stack.
#
# Full signal chain:
#   kuksa_publisher.py → KUKSA Databroker (docker)
#                      → kuksa-ic-bridge  (docker, subscribed)
#                      → /tmp/cc_ic_uart.sock
#                      → QEMU arm virt (IC ECU bare-metal binary)
#                      → ramfb SDL window (1920×720 instrument cluster)
#
# Prerequisites (must be running before this script):
#   sudo bash opensdv/network/setup_sdv_network.sh
#   docker compose -f opensdv/network/docker-compose.yml up -d
#
# Usage:
#   bash run_e2e_network_test.sh [sdl|gtk|vnc|none]
set -euo pipefail

UC="$(cd "$(dirname "$0")" && pwd)"
IC_DIR="$UC/09_vecu/ic_display"
IC_ELF="$IC_DIR/ic_display.elf"
UART_SOCK="/tmp/cc_ic_uart.sock"
QMP_SOCK="/tmp/cc_ic_qmp.sock"
DISPLAY_BACKEND="${1:-sdl}"

BOLD='\033[1m'; CYAN='\033[36m'; GREEN='\033[32m'; YELLOW='\033[33m'; RESET='\033[0m'
banner() { echo -e "\n${BOLD}${CYAN}══════════════════════════════════════════════════${RESET}"
           echo -e "${BOLD}${CYAN}  $1${RESET}"
           echo -e "${BOLD}${CYAN}══════════════════════════════════════════════════${RESET}"; }
ok()   { echo -e "  ${GREEN}✔  $1${RESET}"; }
warn() { echo -e "  ${YELLOW}⚠  $1${RESET}"; }

command -v arm-none-eabi-gcc >/dev/null 2>&1 || { echo "arm-none-eabi-gcc not found"; exit 1; }
command -v qemu-system-arm   >/dev/null 2>&1 || { echo "qemu-system-arm not found"; exit 1; }

# ── 1. Verify docker stack is up ──────────────────────────────────────────────
banner "Step 0 — Check SDV network stack"
if ! docker inspect opensdv-kuksa >/dev/null 2>&1; then
    echo "  KUKSA Databroker not running."
    echo "  Run:  docker compose -f opensdv/network/docker-compose.yml up -d"
    exit 1
fi
ok "KUKSA Databroker running"
if docker inspect opensdv-kuksa-ic-bridge >/dev/null 2>&1; then
    ok "kuksa-ic-bridge running (will auto-connect to UART socket)"
else
    warn "kuksa-ic-bridge not found — signals will not flow to IC ECU"
fi

# ── 2. Build ──────────────────────────────────────────────────────────────────
banner "Step 1 — Build IC ECU binary"
"$IC_DIR/build_ic_display.sh"
ok "Built: $IC_ELF"

# ── 3. Clean up stale sockets ─────────────────────────────────────────────────
rm -f "$UART_SOCK" "$QMP_SOCK"

# ── 4. Launch QEMU ────────────────────────────────────────────────────────────
banner "Step 2 — Launch QEMU (arm virt, ramfb, display=$DISPLAY_BACKEND)"
echo "  Framebuffer : 1920×720 XRGB8888 @ 0x47100000"
echo "  UART socket : $UART_SOCK  (kuksa-ic-bridge will connect here)"
echo

case "$DISPLAY_BACKEND" in
  sdl|gtk)
    QEMU_DISPLAY_ARGS=(-display "$DISPLAY_BACKEND,gl=off")
    ;;
  vnc)
    QEMU_DISPLAY_ARGS=(-display vnc=:5)
    warn "VNC: connect a viewer to localhost:5905"
    ;;
  none)
    QEMU_DISPLAY_ARGS=(-display none)
    warn "Headless mode — no visual window"
    ;;
  *)
    echo "Unknown display backend: $DISPLAY_BACKEND"; exit 1 ;;
esac

qemu-system-arm \
    -M virt \
    -cpu cortex-a15 \
    -m 128 \
    -kernel "$IC_ELF" \
    -device ramfb \
    "${QEMU_DISPLAY_ARGS[@]}" \
    -serial "chardev:uart0" \
    -chardev "socket,id=uart0,path=$UART_SOCK,server=on,wait=off" \
    -qmp "unix:$QMP_SOCK,server,nowait" &
QEMU_PID=$!
ok "QEMU started (pid $QEMU_PID)"
[[ "$DISPLAY_BACKEND" != "none" ]] && ok "IC cluster window will appear once ramfb initialises"

cleanup() {
    kill "$QEMU_PID" 2>/dev/null || true
    rm -f "$UART_SOCK" "$QMP_SOCK"
}
trap cleanup EXIT INT TERM

# Wait for UART socket
for _ in $(seq 1 100); do [[ -S "$UART_SOCK" ]] && break; sleep 0.1; done
[[ -S "$UART_SOCK" ]] || { echo "Timed out waiting for UART socket"; exit 1; }
ok "UART socket ready — kuksa-ic-bridge will connect from docker"

# ── 5. Publish drive cycle to KUKSA Databroker ───────────────────────────────
banner "Step 3 — Run drive cycle publisher → KUKSA Databroker"
echo "  Scenario: 0→80 kph, cruise control engage (80→100 kph), brake, coast to stop"
echo "  Duration: ~130 s   Signals: speed, RPM, CC state, turn signals, beam, door, fuel"
echo

python3 "$UC/10_simulation/kuksa_publisher.py" --broker 127.0.0.1:55555

banner "Drive cycle complete — QEMU still running. Ctrl-C to exit."
wait "$QEMU_PID" || true
