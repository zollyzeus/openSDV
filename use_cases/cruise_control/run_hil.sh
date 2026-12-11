#!/usr/bin/env bash
# run_hil.sh — build, deploy, and launch ic_hil_openhmi on the Embest Sabre Lite
#
# Usage: bash run_hil.sh [BOARD_IP]   (default 192.168.1.9)
#
# Requires:
#   - vcan0 / can0 up on host for demo loop
#   - Board reachable via SSH (run setup_hil_ssh.sh once to push authorized key)
#   - Or serial console at /dev/ttyUSB0 (fallback deploy path)
set -euo pipefail

BOARD_IP="${1:-192.168.1.9}"
BOARD_USER="root"
IC_DIR="$(cd "$(dirname "$0")/09_vecu/ic_display" && pwd)"
BIN="$IC_DIR/ic_hil_openhmi"
SERIAL_DEV="/dev/ttyUSB0"
DEPLOY_PORT=9876
HOST_IP=$(ip route get "$BOARD_IP" 2>/dev/null | grep -oP 'src \K\S+' || echo "192.168.1.11")

BOLD='\033[1m'; CYAN='\033[36m'; GREEN='\033[32m'; YELLOW='\033[33m'; RED='\033[31m'; RESET='\033[0m'
banner() { echo -e "\n${BOLD}${CYAN}══════════════════════════════════════════════════${RESET}"; \
           echo -e "${BOLD}${CYAN}  $1${RESET}"; \
           echo -e "${BOLD}${CYAN}══════════════════════════════════════════════════${RESET}"; }
ok()   { echo -e "  ${GREEN}✔  $1${RESET}"; }
warn() { echo -e "  ${YELLOW}⚠  $1${RESET}"; }
err()  { echo -e "  ${RED}✖  $1${RESET}"; }

SSH_OPTS=(-o KexAlgorithms=diffie-hellman-group14-sha1
          -o HostKeyAlgorithms=+ssh-rsa
          -o StrictHostKeyChecking=no
          -o ConnectTimeout=5
          -o BatchMode=yes)

ssh_ok() {
    ssh "${SSH_OPTS[@]}" "${BOARD_USER}@${BOARD_IP}" "echo ok" 2>/dev/null | grep -q ok
}

serial_cmd() {
    # Send a command via /dev/ttyUSB0 and collect output for 2s
    python3 -c "
import serial, time, sys
s = serial.Serial('$SERIAL_DEV', 115200, timeout=2)
time.sleep(0.3); s.read(s.in_waiting or 1)
s.write((sys.argv[1] + '\r\n').encode())
time.sleep(2); print(s.read(2048).decode(errors='replace')); s.close()
" "$1"
}

# ── 1. Build ──────────────────────────────────────────────────────────────────
banner "Step 1 — Build HIL binary (ARM Cortex-A9 / Sabre Lite)"
"$IC_DIR/build_ic_hil.sh"
ok "Built: $BIN ($(du -sh "$BIN" | cut -f1))"

# ── 2. Kill previous HIL instance ─────────────────────────────────────────────
banner "Step 2 — Kill previous ic_hil_openhmi on board"
if ssh_ok; then
    ssh "${SSH_OPTS[@]}" "${BOARD_USER}@${BOARD_IP}" \
        "pkill -f ic_hil_openhmi 2>/dev/null; sleep 0.5; echo killed" 2>/dev/null && \
        ok "Killed previous HIL instance via SSH" || warn "Nothing to kill"
elif [ -c "$SERIAL_DEV" ]; then
    serial_cmd "pkill -f ic_hil_openhmi 2>/dev/null; echo killed" | grep -q killed && \
        ok "Killed previous HIL instance via serial" || warn "Nothing to kill (serial)"
else
    warn "No SSH or serial — cannot kill previous instance; continuing anyway"
fi

# ── 3. Deploy binary ──────────────────────────────────────────────────────────
banner "Step 3 — Deploy binary to board ($BOARD_IP)"

if ssh_ok; then
    # SSH path (fastest)
    scp "${SSH_OPTS[@]}" "$BIN" "${BOARD_USER}@${BOARD_IP}:/root/ic_hil_openhmi"
    ok "Deployed via SCP"
elif [ -c "$SERIAL_DEV" ]; then
    # HTTP + serial wget fallback
    warn "No SSH — using HTTP server + board wget"
    python3 -c "
import http.server, os, sys, threading
BIN=sys.argv[1]; PORT=int(sys.argv[2])
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        with open(BIN,'rb') as f: d=f.read()
        self.send_response(200)
        self.send_header('Content-Length',str(len(d)))
        self.end_headers(); self.wfile.write(d)
        print(f'Served {len(d)//1024}KB',flush=True)
    def log_message(self,*a): pass
srv=http.server.HTTPServer(('0.0.0.0',PORT),H)
print(f'Serving on {PORT}',flush=True)
srv.handle_request()
" "$BIN" "$DEPLOY_PORT" &
    SRV_PID=$!
    sleep 1
    serial_cmd "wget http://${HOST_IP}:${DEPLOY_PORT}/ -O /root/ic_hil_openhmi && chmod +x /root/ic_hil_openhmi && echo DEPLOY_OK" | \
        grep -q DEPLOY_OK && ok "Deployed via wget" || { err "wget deploy failed"; kill $SRV_PID 2>/dev/null; exit 1; }
    kill $SRV_PID 2>/dev/null || true
else
    err "No deployment path available (no SSH, no serial /dev/ttyUSB0)"
    exit 1
fi

# ── 4. Launch HIL binary ──────────────────────────────────────────────────────
banner "Step 4 — Launch ic_hil_openhmi on board"
if ssh_ok; then
    ssh "${SSH_OPTS[@]}" "${BOARD_USER}@${BOARD_IP}" \
        "cd /root && nohup ./ic_hil_openhmi > /tmp/ic_hil.log 2>&1 &
         sleep 1; pgrep -f ic_hil_openhmi && echo RUNNING || echo FAILED"
elif [ -c "$SERIAL_DEV" ]; then
    serial_cmd "cd /root && ./ic_hil_openhmi > /tmp/ic_hil.log 2>&1 &" | head -5
    sleep 2
    serial_cmd "ps | grep ic_hil" | grep -v grep
fi
ok "HIL binary launched"

banner "Done — board IC cluster is live"
echo "  Run demo loop:  python3 use_cases/cruise_control/18_vf_features/demo_loops/run_feature_loop.py --channel can0"
