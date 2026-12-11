#!/usr/bin/env bash
# run_hil_demo.sh — single-command HIL demo launcher
#
# Flow:
#   1. Verify Sabre Lite is reachable via SSH
#   2. Deploy ic_hil_openhmi to the board (if binary is newer)
#   3. Start ic_hil_openhmi on the board (kills any existing instance)
#   4. Set up vcan0 → can0 CAN gateway (Kvaser bridge)
#   5. Start openSDV server in background (panel.html at :5000)
#   6. Load the panel preset (injects localStorage via URL param)
#   7. Run the CAPL demo scenario (cc_hil_demo.capl)
#
# Usage:
#   bash run_hil_demo.sh               # full HIL+SIL
#   bash run_hil_demo.sh --sil-only    # skip board, run on vcan0 only
#   bash run_hil_demo.sh --no-browser  # don't auto-open panel
#
# Prerequisites (run once):
#   sudo modprobe can vcan can_gw
#   sudo ip link add vcan0 type vcan && sudo ip link set vcan0 up
#   # For Kvaser HIL bridge:
#   sudo cangw -A -s vcan0 -d can0 --filter 000:000
#   sudo cangw -A -s can0 -d vcan0 --filter 000:000

set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJ_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"

BOARD_HOST="192.168.1.50"
BOARD_USER="root"
BOARD_SSH_KEY="${HOME}/.ssh/sabre_lite_id_rsa"
BOARD_BINARY_PATH="/tmp/ic_hil_openhmi"
LOCAL_BINARY="${PROJ_ROOT}/use_cases/cruise_control/09_vecu/ic_display/ic_hil_openhmi"

DBC="${PROJ_ROOT}/use_cases/cruise_control/02_network_db/cruise_control.dbc"
CAPL_SCRIPT="${SCRIPT_DIR}/cc_hil_demo.capl"
PANEL_PRESET="${SCRIPT_DIR}/panel_cc_hil_preset.json"

CAN_IFACE="vcan0"
PLATFORM_URL="http://localhost:5000"

SIL_ONLY=0
NO_BROWSER=0
for arg in "$@"; do
  case "$arg" in
    --sil-only)   SIL_ONLY=1 ;;
    --no-browser) NO_BROWSER=1 ;;
  esac
done

echo "============================================================"
echo " openSDV HIL Demo — Cruise Control Scenario"
echo " DBC:    $DBC"
echo " CAPL:   $CAPL_SCRIPT"
echo " Panel:  $PLATFORM_URL/ui/panel.html"
echo "============================================================"
echo ""

# ── 1. Sabre Lite board setup ─────────────────────────────────────────────
if [ $SIL_ONLY -eq 0 ]; then
  echo "[1/5] Checking Sabre Lite board at $BOARD_HOST..."
  if ! ssh -i "$BOARD_SSH_KEY" -o ConnectTimeout=5 -o StrictHostKeyChecking=no \
       "${BOARD_USER}@${BOARD_HOST}" "echo ok" >/dev/null 2>&1; then
    echo "WARNING: Board not reachable at $BOARD_HOST — falling back to SIL-only mode"
    SIL_ONLY=1
  else
    echo "         Board reachable."
  fi
fi

if [ $SIL_ONLY -eq 0 ]; then
  echo "[2/5] Deploying ic_hil_openhmi to board..."
  scp -i "$BOARD_SSH_KEY" -o StrictHostKeyChecking=no \
      "$LOCAL_BINARY" "${BOARD_USER}@${BOARD_HOST}:${BOARD_BINARY_PATH}"
  echo "         Deployed $LOCAL_BINARY → ${BOARD_HOST}:${BOARD_BINARY_PATH}"

  echo "[3/5] Starting ic_hil_openhmi on board..."
  ssh -i "$BOARD_SSH_KEY" -o StrictHostKeyChecking=no \
      "${BOARD_USER}@${BOARD_HOST}" \
      "pkill -f ic_hil_openhmi 2>/dev/null; sleep 0.3; nohup ${BOARD_BINARY_PATH} >/tmp/ic_hil.log 2>&1 &"
  echo "         IC cluster running on board (log: /tmp/ic_hil.log)"
else
  echo "[1-3/5] SIL-only mode — skipping board setup"
fi

# ── 4. CAN vcan0 gateway ─────────────────────────────────────────────────
echo "[4/5] Verifying vcan0..."
if ! ip link show vcan0 >/dev/null 2>&1; then
  echo "         vcan0 not found — creating..."
  sudo modprobe can vcan can_gw 2>/dev/null || true
  sudo ip link add vcan0 type vcan
  sudo ip link set vcan0 up
  echo "         vcan0 created and up."
else
  echo "         vcan0 OK."
fi

if [ $SIL_ONLY -eq 0 ]; then
  if ip link show can0 >/dev/null 2>&1; then
    # Kvaser bridge: bidirectional vcan0 ↔ can0
    sudo cangw -A -s vcan0 -d can0 --filter 000:000 2>/dev/null || true
    sudo cangw -A -s can0 -d vcan0 --filter 000:000 2>/dev/null || true
    echo "         CAN gateway: vcan0 ↔ can0 (Kvaser → Sabre Lite)"
  else
    echo "         can0 not found — signals will be vcan0-only (SIL panel only)"
  fi
fi

# ── 5. openSDV server ─────────────────────────────────────────────────────
echo "[5/5] Starting openSDV server..."
# Kill any existing instance on port 5000
fuser -k 5000/tcp 2>/dev/null || true
sleep 0.5

cd "$PROJ_ROOT"
python3 -m opensdv.web.app --port 5000 \
  --dbc "$DBC" \
  --channel "$CAN_IFACE" \
  >"${SCRIPT_DIR}/opensdv_server.log" 2>&1 &
SERVER_PID=$!
echo "         openSDV server PID=$SERVER_PID (log: ${SCRIPT_DIR}/opensdv_server.log)"

# Wait for server ready
for i in $(seq 1 10); do
  sleep 0.5
  if curl -s "${PLATFORM_URL}/health" >/dev/null 2>&1; then
    echo "         Server ready."
    break
  fi
  if [ $i -eq 10 ]; then
    echo "WARNING: Server may not be ready yet — continuing anyway"
  fi
done

# ── Browser with preset ───────────────────────────────────────────────────
if [ $NO_BROWSER -eq 0 ]; then
  PANEL_URL="${PLATFORM_URL}/ui/panel.html"
  echo ""
  echo "Opening panel: $PANEL_URL"
  echo "Load preset:   File → Open layout → paste ${PANEL_PRESET}"
  echo "(Or open the URL and use 'Open saved layout' in the panel)"
  xdg-open "$PANEL_URL" 2>/dev/null || open "$PANEL_URL" 2>/dev/null || true
fi

# ── Run CAPL demo ─────────────────────────────────────────────────────────
echo ""
echo "============================================================"
echo " Running CAPL demo scenario (45 s)..."
echo " Keys: 'r' restart  'q' quit"
echo "============================================================"
echo ""

python3 -m opensdv.scripting.runner \
  --script "$CAPL_SCRIPT" \
  --channel "$CAN_IFACE" \
  --platform "$PLATFORM_URL" \
  --dbc-id "$(basename "$DBC" .dbc)"

echo ""
echo "Demo finished. openSDV server still running (PID=$SERVER_PID)"
echo "Panel: $PLATFORM_URL/ui/panel.html"
echo "Kill server: kill $SERVER_PID"
