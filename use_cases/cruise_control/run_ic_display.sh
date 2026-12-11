#!/usr/bin/env bash
# run_ic_display.sh — build the bare-metal Instrument Cluster ECU binary,
# boot it in QEMU (arm virt + ramfb), and drive it live from the Python
# rest-of-bus simulation over a virtual UART.
#
# Display: 1920×720 XRGB8888 framebuffer via QEMU ramfb device.
# The SDL/GTK window shows the full native resolution — no CRTC, no PL110,
# no Python viewer.  openHMI renders directly into RAM; ramfb maps it to
# the host window.
#
# This is the openSDV equivalent of Vector CANoe + vVirtualTarget:
#   - QEMU   = vVirtualTarget  (runs the real ARM binary; ramfb → SDL window)
#   - bridge = CANoe           (runs the bus simulation, sends CAN signal updates)
set -euo pipefail

UC="$(cd "$(dirname "$0")" && pwd)"
IC_DIR="$UC/09_vecu/ic_display"
IC_ELF="$IC_DIR/ic_display.elf"
UART_SOCK="/tmp/cc_ic_uart.sock"
QMP_SOCK="/tmp/cc_ic_qmp.sock"
DISPLAY_BACKEND="${1:-sdl}"   # sdl | gtk | vnc | none

BOLD='\033[1m'; CYAN='\033[36m'; GREEN='\033[32m'; YELLOW='\033[33m'; RESET='\033[0m'
banner() { echo -e "\n${BOLD}${CYAN}══════════════════════════════════════════════════${RESET}"; \
           echo -e "${BOLD}${CYAN}  $1${RESET}"; \
           echo -e "${BOLD}${CYAN}══════════════════════════════════════════════════${RESET}"; }
ok()   { echo -e "  ${GREEN}✔  $1${RESET}"; }
warn() { echo -e "  ${YELLOW}⚠  $1${RESET}"; }

command -v arm-none-eabi-gcc >/dev/null 2>&1 || { echo "arm-none-eabi-gcc not found"; exit 1; }
command -v qemu-system-arm   >/dev/null 2>&1 || { echo "qemu-system-arm not found"; exit 1; }

# ── 1. Build ─────────────────────────────────────────────────────────────────
banner "Step 1 — Build IC ECU binary (Cortex-A15 / arm virt)"
"$IC_DIR/build_ic_display.sh"
ok "Built: $IC_ELF"

# ── 2. Kill any previous SIL instance + clean up stale sockets ───────────────
if pids=$(pgrep -f "qemu-system-arm.*ic_display" 2>/dev/null); then
    warn "Killing previous SIL instance(s): $pids"
    kill $pids 2>/dev/null
    sleep 0.8
fi
rm -f "$UART_SOCK" "$QMP_SOCK"

# ── 3. Launch QEMU with ramfb display ────────────────────────────────────────
banner "Step 2 — Launch QEMU (arm virt, ramfb, display=$DISPLAY_BACKEND)"
echo "  Framebuffer : 1920×720 XRGB8888 @ 0x47100000 (native resolution)"
echo "  Display     : QEMU $DISPLAY_BACKEND window via -device ramfb"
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
    echo "Unknown display backend: $DISPLAY_BACKEND (use sdl|gtk|vnc|none)"; exit 1 ;;
esac

CAN_IFACE="${VCAN_IF:-vcan0}"
CAN_ARGS=()
if ip link show "$CAN_IFACE" >/dev/null 2>&1; then
    CAN_ARGS=(
        -object "can-bus,id=ic_canbus"
        -object "can-host-socketcan,id=ic_canhost,if=${CAN_IFACE},canbus=ic_canbus"
    )
    ok "CAN bridge: ${CAN_IFACE} → ic_canbus"
else
    warn "No ${CAN_IFACE} found — demo loop CAN signals will not reach IC ECU"
fi

qemu-system-arm \
    -M virt,highmem=off \
    -cpu cortex-a15 \
    -m 128 \
    -kernel "$IC_ELF" \
    -device ramfb \
    "${QEMU_DISPLAY_ARGS[@]}" \
    "${CAN_ARGS[@]}" \
    -serial "chardev:uart0" \
    -chardev "socket,id=uart0,path=$UART_SOCK,server=on,wait=off" \
    -qmp "unix:$QMP_SOCK,server,nowait" &
QEMU_PID=$!
ok "QEMU started (pid $QEMU_PID)"
[[ "$DISPLAY_BACKEND" != "none" ]] && ok "A 1920×720 display window will open once ramfb initialises"

BRIDGE_PID=""
cleanup() {
    kill "$QEMU_PID" 2>/dev/null || true
    [[ -n "$BRIDGE_PID" ]] && kill "$BRIDGE_PID" 2>/dev/null || true
    rm -f "$UART_SOCK" "$QMP_SOCK"
}
trap cleanup EXIT INT TERM

# Wait for sockets
for sock in "$UART_SOCK" "$QMP_SOCK"; do
    for _ in $(seq 1 100); do [[ -S "$sock" ]] && break; sleep 0.1; done
    [[ -S "$sock" ]] || { echo "Timed out waiting for $sock"; exit 1; }
done
ok "UART and QMP sockets ready"

# ── 4. Run the bus simulation bridge ─────────────────────────────────────────
banner "Step 3 — Run bus simulation (BCM + CruiseControl + SteeringController + HeadUnit)"
echo "  Streaming CAN signal updates into the IC ECU over its virtual UART."
echo "  Watch the QEMU window for the live 1920×720 instrument cluster."
echo

python3 "$UC/10_simulation/ic_bridge.py" --socket "$UART_SOCK" --steps 2000 &
BRIDGE_PID=$!

wait "$BRIDGE_PID"
banner "Simulation complete — QEMU still running. Ctrl-C to exit."
wait "$QEMU_PID" || true
