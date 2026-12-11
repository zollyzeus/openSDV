#!/usr/bin/env bash
# start_demo.sh — full openSDV Cruise Control cluster demo, one command.
#
# Startup sequence (order matters for stable bring-up):
#   1  Kill any stale processes / sockets from a previous run
#   2  Build IC ECU bare-metal ELF (skipped if already up-to-date)
#   3  Start Docker stack  (KUKSA Databroker → vsomeip RM → kuksa-ic-bridge)
#   4  Wait for KUKSA Databroker gRPC to be ready
#   5  Launch QEMU (arm virt, ramfb SDL window, UART + QMP sockets)
#   6  Wait for UART socket to appear (IC ECU boot complete)
#   7  Wait for bridge to connect to the UART socket
#   8  Start IC Panel server  (http://localhost:8765 → KUKSA publisher)
#   9  Print live URLs and running services
#
# Usage:
#   ./start_demo.sh               # SDL display window
#   ./start_demo.sh --no-display  # headless (no SDL window)
#   ./start_demo.sh --rebuild     # force ELF rebuild even if sources unchanged
#   ./start_demo.sh --stop        # tear everything down
#
# To update this script as the demo grows:
#   - Add new Docker services to the compose file, then bump WAIT_BRIDGE_SLEEP
#     if the bridge needs longer to connect.
#   - Add new panel signals to ic_panel.py (the panel server restarts with --stop+rerun).
#   - To run a drive-cycle scenario after startup, source venv and call kuksa_publisher.py.
# ---------------------------------------------------------------------------
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
UC="$REPO/use_cases/cruise_control"
IC_DIR="$UC/09_vecu/ic_display"
SIM_DIR="$UC/10_simulation"
NET_DIR="$REPO/opensdv/network"
VENV="$REPO/venv"

UART_SOCK="/tmp/cc_ic_uart.sock"
QMP_SOCK="/tmp/cc_ic_qmp.sock"
PANEL_PORT=8765
BROKER="127.0.0.1:55555"

# ── Flags ──────────────────────────────────────────────────────────────────
DISPLAY_MODE="sdl"
FORCE_REBUILD=0
STOP_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --no-display) DISPLAY_MODE="none" ;;
    --rebuild)    FORCE_REBUILD=1 ;;
    --stop)       STOP_ONLY=1 ;;
  esac
done

# ── Helpers ────────────────────────────────────────────────────────────────
BOLD='\033[1m'; CYAN='\033[36m'; GREEN='\033[32m'
YELLOW='\033[33m'; RED='\033[31m'; RESET='\033[0m'

banner() { echo -e "\n${BOLD}${CYAN}▸ $1${RESET}"; }
ok()     { echo -e "  ${GREEN}✔  $1${RESET}"; }
warn()   { echo -e "  ${YELLOW}⚠  $1${RESET}"; }
die()    { echo -e "  ${RED}✘  $1${RESET}"; exit 1; }

wait_for_socket() {
  local sock="$1" label="$2" timeout="${3:-30}"
  for i in $(seq 1 "$timeout"); do
    [[ -S "$sock" ]] && { ok "$label socket ready"; return 0; }
    sleep 1
  done
  die "$label socket not ready after ${timeout}s ($sock)"
}

wait_for_tcp() {
  local host="$1" port="$2" label="$3" timeout="${4:-60}"
  for i in $(seq 1 "$timeout"); do
    python3 -c "import socket,sys; s=socket.socket(); s.settimeout(1); r=s.connect_ex(('$host',$port)); s.close(); sys.exit(r)" 2>/dev/null && {
      ok "$label ready on $host:$port"; return 0; }
    sleep 1
  done
  die "$label not ready after ${timeout}s"
}

# ── State file for PIDs ────────────────────────────────────────────────────
STATE_FILE="/tmp/opensdv_demo_state"

write_state() {
  cat > "$STATE_FILE" <<EOF
QEMU_PID=$QEMU_PID
PANEL_PID=$PANEL_PID
EOF
}

# ── Stop ───────────────────────────────────────────────────────────────────
stop_all() {
  banner "Stopping openSDV demo"

  if [[ -f "$STATE_FILE" ]]; then
    source "$STATE_FILE" 2>/dev/null || true
    if [[ -n "${QEMU_PID:-}" ]] && kill -0 "$QEMU_PID" 2>/dev/null; then
      kill "$QEMU_PID" 2>/dev/null && ok "QEMU stopped (pid $QEMU_PID)"
    fi
    if [[ -n "${PANEL_PID:-}" ]] && kill -0 "$PANEL_PID" 2>/dev/null; then
      kill "$PANEL_PID" 2>/dev/null && ok "Panel server stopped (pid $PANEL_PID)"
    fi
    rm -f "$STATE_FILE"
  fi

  # Belt-and-suspenders: catch any leftover processes
  pkill -f "qemu-system-arm.*ic_display" 2>/dev/null && ok "killed stale QEMU" || true
  pkill -f "ic_panel.py"                 2>/dev/null && ok "killed stale panel" || true

  cd "$NET_DIR" && docker compose down --remove-orphans 2>/dev/null && ok "Docker stack stopped" || true
  rm -f "$UART_SOCK" "$QMP_SOCK"
  ok "Done"
}

if [[ "$STOP_ONLY" -eq 1 ]]; then stop_all; exit 0; fi

# ── 0. Pre-flight checks ───────────────────────────────────────────────────
banner "Pre-flight checks"
command -v arm-none-eabi-gcc >/dev/null 2>&1 || die "arm-none-eabi-gcc not found"
command -v qemu-system-arm   >/dev/null 2>&1 || die "qemu-system-arm not found"
command -v docker             >/dev/null 2>&1 || die "docker not found"
[[ -d "$VENV" ]]                               || die "venv not found at $VENV — run: python3 -m venv venv && pip install kuksa-client"
ok "toolchain, QEMU, docker, venv all present"

# ── 1. Kill stale state ────────────────────────────────────────────────────
banner "Clearing stale state"
pkill -f "qemu-system-arm.*ic_display" 2>/dev/null && warn "killed stale QEMU" || true
pkill -f "ic_panel.py"                 2>/dev/null && warn "killed stale panel" || true
rm -f "$UART_SOCK" "$QMP_SOCK"
ok "Stale sockets and processes cleared"

# ── 2. Build IC ECU ELF ────────────────────────────────────────────────────
banner "IC ECU binary (Cortex-A15 / QEMU arm virt)"

# Source files that, if changed, require a rebuild
IC_SOURCES=(
  "$IC_DIR/main.c"
  "$IC_DIR/tasks.c"
  "$IC_DIR/uart.c"
  "$IC_DIR/ramfb.c"
  "$IC_DIR/ic_layout.c"
  "$REPO/opensdv/openhmi/audio.c"
  "$REPO/opensdv/osek/Os.c"
)
ELF="$IC_DIR/ic_display.elf"
NEEDS_BUILD=$FORCE_REBUILD
if [[ ! -f "$ELF" ]]; then
  NEEDS_BUILD=1
else
  for src in "${IC_SOURCES[@]}"; do
    if [[ "$src" -nt "$ELF" ]]; then
      NEEDS_BUILD=1
      warn "$(basename "$src") is newer than ELF — rebuilding"
      break
    fi
  done
fi

if [[ "$NEEDS_BUILD" -eq 1 ]]; then
  "$IC_DIR/build_ic_display.sh"
  ok "Built $ELF"
else
  ok "ELF up-to-date — skipping rebuild (use --rebuild to force)"
fi

# ── 3. Docker stack ────────────────────────────────────────────────────────
banner "Docker stack (KUKSA Databroker + vsomeip RM + kuksa-ic-bridge)"
cd "$NET_DIR"
docker compose up -d --build 2>&1 | grep -E "✔|Started|Running|Building|Warning|Error" || true
ok "Docker stack up"

# ── 4. KUKSA Databroker ready ──────────────────────────────────────────────
banner "Waiting for KUKSA Databroker (gRPC :55555)"
wait_for_tcp "127.0.0.1" 55555 "KUKSA Databroker" 60

# ── 5. QEMU with ramfb ────────────────────────────────────────────────────
banner "QEMU (arm virt · Cortex-A15 · 128 MB · ramfb 1920×720)"

case "$DISPLAY_MODE" in
  sdl)  QEMU_DISPLAY_ARGS=(-display "sdl,gl=off") ;;
  gtk)  QEMU_DISPLAY_ARGS=(-display "gtk,gl=off") ;;
  none) QEMU_DISPLAY_ARGS=(-display "none") ;;
  *)    die "Unknown display mode: $DISPLAY_MODE" ;;
esac

qemu-system-arm \
  -M virt,highmem=off \
  -cpu cortex-a15 \
  -m 128 \
  -kernel "$ELF" \
  -device ramfb \
  "${QEMU_DISPLAY_ARGS[@]}" \
  -serial  "chardev:uart0" \
  -chardev "socket,id=uart0,path=$UART_SOCK,server=on,wait=off" \
  -object can-bus,id=ic_canbus \
  -object can-host-socketcan,id=ic_canhost,if=vcan0,canbus=ic_canbus \
  -device kvaser_pci,canbus=ic_canbus \
  -device rtl8139,netdev=ic_eth \
  -netdev "socket,id=ic_eth,mcast=239.0.0.1:30490" \
  -qmp     "unix:$QMP_SOCK,server,nowait" \
  -no-reboot \
  &
QEMU_PID=$!
ok "QEMU started (pid $QEMU_PID)"

# ── 6. IC ECU boot — wait for UART socket ─────────────────────────────────
banner "Waiting for IC ECU to boot"
wait_for_socket "$UART_SOCK" "IC ECU UART" 30
wait_for_socket "$QMP_SOCK"  "QMP"         10

# ── 7. Wait for bridge connection (bridge has 10 s sleep in container) ─────
banner "Waiting for kuksa-ic-bridge to connect to IC ECU"
# The container sleeps 10 s before pip install + startup; give it up to 90 s total
echo -n "  Waiting for bridge "
for i in $(seq 1 90); do
  if docker logs opensdv-kuksa-ic-bridge 2>&1 | grep -q "Connected to IC UART socket"; then
    echo ""
    ok "Bridge connected to IC ECU UART socket"
    break
  fi
  echo -n "."
  sleep 1
  if [[ $i -eq 90 ]]; then
    echo ""
    warn "Bridge not connected after 90 s — check: docker logs opensdv-kuksa-ic-bridge"
  fi
done

# ── 8. IC Panel server ─────────────────────────────────────────────────────
banner "IC Signal Panel (http://localhost:$PANEL_PORT)"
source "$VENV/bin/activate"
python3 "$SIM_DIR/ic_panel.py" --broker "$BROKER" --port "$PANEL_PORT" &
PANEL_PID=$!
# Wait briefly to confirm it started
sleep 2
if ! kill -0 "$PANEL_PID" 2>/dev/null; then
  die "Panel server failed to start"
fi
ok "Panel server running (pid $PANEL_PID)"

# ── Save state for --stop ──────────────────────────────────────────────────
write_state

# ── 9. Summary ────────────────────────────────────────────────────────────
echo ""
echo -e "${BOLD}${GREEN}════════════════════════════════════════════${RESET}"
echo -e "${BOLD}${GREEN}  openSDV Cruise Control Demo — RUNNING${RESET}"
echo -e "${BOLD}${GREEN}════════════════════════════════════════════${RESET}"
echo ""
echo -e "  ${BOLD}IC Display${RESET}      QEMU arm virt · ramfb 1920×720 SDL window"
echo -e "  ${BOLD}Signal bus${RESET}      KUKSA Databroker  gRPC  127.0.0.1:55555"
echo -e "  ${BOLD}Signal panel${RESET}    http://localhost:$PANEL_PORT  (open in browser or Claude artifact)"
echo -e "  ${BOLD}UART socket${RESET}     $UART_SOCK"
echo -e "  ${BOLD}QMP socket${RESET}      $QMP_SOCK"
echo ""
echo -e "  To run a drive-cycle scenario:"
echo -e "    source $VENV/bin/activate"
echo -e "    python3 $SIM_DIR/kuksa_publisher.py --broker $BROKER"
echo ""
echo -e "  To stop everything:"
echo -e "    $UC/start_demo.sh --stop"
echo ""

# Keep script alive so Ctrl-C tears down everything cleanly
trap 'echo ""; banner "Shutting down…"; stop_all' INT TERM EXIT
wait "$QEMU_PID" 2>/dev/null || true
