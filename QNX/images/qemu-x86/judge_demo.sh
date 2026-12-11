#!/bin/bash
# judge_demo.sh — One-command openSDV QNX ECU demo for hackathon judges
#
# What it does (single-ECU SIL):
#   1. Checks prerequisites (ifs.bin present, QEMU available)
#   2. Starts QNX in QEMU (background, socket console)
#   3. Waits for DoIP :13400 to become ready (polls up to 90s)
#   4. Runs the full pytest integration test suite (20 tests)
#   5. Runs the 5-case DiagLib formal test suite
#   6. Prints a summary and kills QEMU on exit
#
# Usage:
#   cd QNX/images/qemu-x86 && bash judge_demo.sh
#   -or- make judge-demo  (from project root or QNX/images/qemu-x86/)

set +e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJ_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
export PYTHONPATH="$PROJ_ROOT${PYTHONPATH:+:$PYTHONPATH}"
IFS_BIN="$SCRIPT_DIR/output/ifs.bin"
HYP_BIN="$SCRIPT_DIR/output/ifs-hyp.bin"
QEMU_PID_FILE="$SCRIPT_DIR/output/judge-qemu.pid"
CONSOLE_SOCK="/tmp/qnx-judge-console.sock"

GREEN="\033[0;32m"; AMBER="\033[0;33m"; RED="\033[0;31m"; RESET="\033[0m"
ok()   { printf "${GREEN}  ✓ %s${RESET}\n" "$*"; }
warn() { printf "${AMBER}  ⚠ %s${RESET}\n" "$*"; }
fail() { printf "${RED}  ✗ %s${RESET}\n" "$*"; exit 1; }

# ---- cleanup on exit ----
cleanup() {
    if [ -f "$QEMU_PID_FILE" ]; then
        PID=$(cat "$QEMU_PID_FILE" 2>/dev/null)
        [ -n "$PID" ] && kill "$PID" 2>/dev/null && ok "QEMU stopped (PID $PID)"
        rm -f "$QEMU_PID_FILE"
    fi
    rm -f "$CONSOLE_SOCK"
}
trap cleanup EXIT

echo ""
echo "========================================================"
echo "  openSDV QNX Judge Demo — Single-ECU SIL"
echo "  QNX SDP 8.0 · DoIP · SOME/IP · AI test generation"
echo "========================================================"
echo ""

# ---- step 1: prerequisites ----
MODE="standard"
if [ -f "$IFS_BIN" ]; then
    ok "IFS image: $IFS_BIN"
elif [ -f "$HYP_BIN" ]; then
    MODE="hypervisor"
    ok "Hypervisor IFS: $HYP_BIN (6-domain SDV mode)"
else
    fail "No IFS image found. Build first:
  Standard:    cd $PROJ_ROOT/QNX/images/qemu-x86 && make
  Hypervisor:  cd $PROJ_ROOT/QNX/hypervisor && bash build_hyp_ifs.sh"
fi

command -v qemu-system-x86_64 >/dev/null 2>&1 || fail "qemu-system-x86_64 not found"
command -v python3            >/dev/null 2>&1 || fail "python3 not found"

# ---- step 2: start QEMU ----
rm -f "$CONSOLE_SOCK" "$QEMU_PID_FILE"

if [ "$MODE" = "hypervisor" ]; then
    KERNEL="$HYP_BIN"
    printf "  Starting QNX Hypervisor SIL (6-domain SDV)...\n"
else
    KERNEL="$IFS_BIN"
    printf "  Starting QNX standard SIL (single ECU)...\n"
fi

# Boot through run_qnx_qemu.sh: it uses TCG (KVM breaks QNX's devb disk driver) and the
# machine/disk layout mkqnximage expects. It writes output/qemu.pid.
QEMU_PID_FILE="$SCRIPT_DIR/output/qemu.pid"
rm -f "$QEMU_PID_FILE"
bash "$SCRIPT_DIR/run_qnx_qemu.sh" --bg > "$SCRIPT_DIR/output/judge-qemu.log" 2>&1

sleep 1
[ -f "$QEMU_PID_FILE" ] || fail "QEMU failed to start — check output/judge-qemu.log"
ok "QEMU started (PID $(cat "$QEMU_PID_FILE"))"

# ---- step 3: wait for DoIP :13400 ----
printf "  Waiting for QNX ECU to boot"
READY=0
for i in $(seq 1 90); do
    printf "."
    if python3 -c "
import socket, sys
try:
    s = socket.create_connection(('127.0.0.1', 13400), timeout=1)
    s.close()
except Exception:
    sys.exit(1)
" 2>/dev/null; then
        READY=1
        break
    fi
    sleep 1
done
echo ""
[ "$READY" = "1" ] || fail "DoIP :13400 not ready after 90s — check output/judge-qemu.log"
# QEMU's port forward accepts connections before the guest has booted, so wait for a real
# DoIP routing-activation response from the ECU (up to 120 s).
printf "  Port open; waiting for the ECU to answer DoIP"
READY=0
for _ in $(seq 1 60); do
    printf "."
    if python3 - <<'PY' 2>/dev/null
import socket, struct, sys
try:
    s = socket.create_connection(("127.0.0.1", 13400), timeout=2)
    s.sendall(struct.pack(">BBHI", 2, 0xFD, 5, 7) + struct.pack(">HBxxxx", 0x0E80, 0))
    s.settimeout(2)
    d = s.recv(64)
    s.close()
    sys.exit(0 if len(d) >= 8 and struct.unpack(">H", d[2:4])[0] == 6 else 1)
except Exception:
    sys.exit(1)
PY
    then READY=1; break; fi
    sleep 2
done
echo ""
[ "$READY" = "1" ] || fail "ECU did not answer DoIP routing activation within 120 s"
ok "QNX ECU ready on DoIP :13400"

# ---- step 4: pytest integration tests ----
echo ""
echo "  Running QNX ECU integration tests..."
cd "$PROJ_ROOT"
python3 -m pytest "use_cases/cruise_control/08_integration_tests/test_qnx_ecu.py" -q --tb=short > /tmp/judge_pytest.log 2>&1
PYTEST_RC=$?
tail -3 /tmp/judge_pytest.log
if [ "$PYTEST_RC" = "0" ]; then
    ok "pytest: $(head -1 /tmp/judge_pytest.log | tr -cd '.' | wc -c) tests passed against QNX SDP 8.0"
else
    warn "Some pytest tests failed — see /tmp/judge_pytest.log"
fi

# ---- step 5: diaglib formal suite ----
echo ""
echo "  Running DiagLib formal test suite..."
if python3 use_cases/cruise_control/11_diaglib_tests/run_diaglib.py --out /tmp/judge_diaglib_report.html \
    > /tmp/judge_diaglib.log 2>&1; then
    tail -8 /tmp/judge_diaglib.log
    ok "DiagLib formal suite passed (report: /tmp/judge_diaglib_report.html)"
else
    tail -8 /tmp/judge_diaglib.log
    warn "DiagLib suite had failures — see /tmp/judge_diaglib.log"
fi

# ---- step 6: summary ----
echo ""
echo "========================================================"
echo "  SUMMARY"
echo "========================================================"
ok "QNX ECU: DoIP + SOME/IP running in SIL"
ok "Integration tests: see /tmp/judge_pytest.log"
ok "Formal test report: /tmp/judge_diaglib_report.html"
echo ""
echo "  Console output: tail -f $SCRIPT_DIR/output/judge-qemu.log"
echo "  Press Ctrl-C to stop QEMU"
echo ""

# ---- keep running until Ctrl-C ----
wait
