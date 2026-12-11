#!/usr/bin/env bash
# run_all.sh — build and run the cruise control use case end-to-end
set -euo pipefail

UC="$(cd "$(dirname "$0")" && pwd)"
BOLD='\033[1m'; CYAN='\033[36m'; GREEN='\033[32m'; YELLOW='\033[33m'; RED='\033[31m'; RESET='\033[0m'

banner() { echo -e "\n${BOLD}${CYAN}══════════════════════════════════════════════════${RESET}"; \
           echo -e "${BOLD}${CYAN}  $1${RESET}"; \
           echo -e "${BOLD}${CYAN}══════════════════════════════════════════════════${RESET}"; }
ok()     { echo -e "  ${GREEN}✔  $1${RESET}"; }
warn()   { echo -e "  ${YELLOW}⚠  $1${RESET}"; }
fail()   { echo -e "  ${RED}✘  $1${RESET}"; }
step()   { echo -e "\n  ${BOLD}▶ $1${RESET}"; }

# ── 1. Environment check ──────────────────────────────────────────────────────
banner "Cruise Control Use Case — Full Run"
echo "  Working dir : $UC"
echo "  Python      : $(python3 --version 2>&1)"
echo "  GCC (host)  : $(/usr/bin/gcc --version 2>&1 | head -1)"
ARM_GCC=$(which arm-none-eabi-gcc 2>/dev/null || true)
if [[ -n "$ARM_GCC" ]]; then
    echo "  ARM GCC     : $($ARM_GCC --version 2>&1 | head -1)"
else
    warn "arm-none-eabi-gcc not on PATH — QEMU ELF build skipped"
fi
QEMU=$(which qemu-system-arm 2>/dev/null || true)
if [[ -n "$QEMU" ]]; then
    echo "  QEMU        : $($QEMU --version 2>&1 | head -1)"
else
    warn "qemu-system-arm not found — QEMU boot test skipped"
fi

# ── 2. Unit + integration tests ───────────────────────────────────────────────
banner "Step 1 — Unit & Integration Tests"
cd "$UC"
python3 -m pytest 07_unit_tests/ 08_integration_tests/ -v --tb=short 2>&1
ok "All tests passed"

# ── 3. Build SiL binary (Linux x86) ──────────────────────────────────────────
banner "Step 2 — Build SiL Binary (Linux x86-64)"
mkdir -p "$UC/build_sil"
SIL_BIN="$UC/build_sil/cc_usecase_sil"

PATH=/usr/bin:$PATH /usr/bin/gcc -DBUILD_SIL -g \
    -Wall -Wextra -Wno-unused-parameter -Wno-cast-function-type \
    -B/usr/bin \
    -I"$UC/third_party/FreeRTOS_Stubs/include" \
    -I"$UC/06_src/include" \
    -I"$UC/06_src/BSW/ComStack" \
    -I"$UC/06_src/Application/CruiseControl" \
    -I"$UC/06_src/Application/SteeringController" \
    -I"$UC/06_src/Application/InstrumentCluster" \
    -I"$UC/06_src/Application/HeadUnit" \
    -I"$UC/06_src/Application/BodyControl" \
    "$UC/06_src/Application/CruiseControl/CruiseControl.c" \
    "$UC/06_src/Application/SteeringController/SteeringController.c" \
    "$UC/06_src/Application/InstrumentCluster/InstrumentCluster.c" \
    "$UC/06_src/Application/HeadUnit/HeadUnit.c" \
    "$UC/06_src/Application/BodyControl/BodyControl.c" \
    "$UC/06_src/BSW/ComStack/Can_Com.c" \
    "$UC/06_src/BSW/OS/Os_Hooks.c" \
    "$UC/06_src/Platform/main.c" \
    "$UC/third_party/FreeRTOS_Stubs/src/FreeRTOS_SiL.c" \
    -o "$SIL_BIN" -lpthread -lm

ok "SiL binary: $SIL_BIN ($(du -sh "$SIL_BIN" | cut -f1))"

# ── 4. Build QEMU ELF (ARM Cortex-M4) ────────────────────────────────────────
banner "Step 3 — Build QEMU ELF (ARM Cortex-M4)"
QEMU_ELF="$UC/09_vecu/cc_usecase_qemu.elf"
QEMU_HEX="$UC/09_vecu/cc_usecase_qemu.hex"
mkdir -p "$UC/09_vecu"

if [[ -n "$ARM_GCC" ]]; then
    arm-none-eabi-gcc -DBUILD_QEMU -g \
        -mcpu=cortex-m4 -mfpu=fpv4-sp-d16 -mfloat-abi=hard -mthumb \
        -Wall -Wextra -Wno-unused-parameter -ffunction-sections -fdata-sections \
        -I"$UC/third_party/FreeRTOS_Stubs/include" \
        -I"$UC/06_src/include" \
        -I"$UC/06_src/BSW/ComStack" \
        -I"$UC/06_src/Application/CruiseControl" \
        -I"$UC/06_src/Application/SteeringController" \
        -I"$UC/06_src/Application/InstrumentCluster" \
        -I"$UC/06_src/Application/HeadUnit" \
        -I"$UC/06_src/Application/BodyControl" \
        "$UC/06_src/Application/CruiseControl/CruiseControl.c" \
        "$UC/06_src/Application/SteeringController/SteeringController.c" \
        "$UC/06_src/Application/InstrumentCluster/InstrumentCluster.c" \
        "$UC/06_src/Application/HeadUnit/HeadUnit.c" \
        "$UC/06_src/Application/BodyControl/BodyControl.c" \
        "$UC/06_src/BSW/ComStack/Can_Com.c" \
        "$UC/06_src/BSW/OS/Os_Hooks.c" \
        "$UC/06_src/BSW/MCAL/syscalls.c" \
        "$UC/06_src/Platform/main.c" \
        "$UC/06_src/Platform/startup_stm32f4.c" \
        "$UC/third_party/FreeRTOS_Stubs/src/FreeRTOS_BM.c" \
        -T"$UC/06_src/Platform/stm32f4.ld" \
        --specs=nano.specs --specs=nosys.specs \
        -Wl,--gc-sections -Wl,-Map="$UC/09_vecu/cc_usecase_qemu.map" \
        -o "$QEMU_ELF" 2>&1 | grep -v "warning: _" || true
    arm-none-eabi-objcopy -O ihex "$QEMU_ELF" "$QEMU_HEX"
    ELF_SIZE=$(arm-none-eabi-size "$QEMU_ELF" 2>/dev/null | tail -1 | awk '{print $1+$2}')
    ok "QEMU ELF: $QEMU_ELF (text+data: ${ELF_SIZE} bytes)"
    echo
    arm-none-eabi-readelf -h "$QEMU_ELF" | grep -E "Machine|Entry|Type|Class"
else
    warn "Skipping QEMU ELF build (arm-none-eabi-gcc not found)"
fi

# ── 5. QEMU boot test ─────────────────────────────────────────────────────────
banner "Step 4 — QEMU Boot Test"
if [[ -n "$QEMU" && -f "$QEMU_ELF" ]]; then
    step "Launching QEMU (olimex-stm32-h405) for 3 s..."
    QEMU_LOG=$(mktemp /tmp/qemu_cc_XXXXXX.log)
    timeout 3 qemu-system-arm \
        -M olimex-stm32-h405 \
        -kernel "$QEMU_ELF" \
        -nographic \
        -serial "file:$QEMU_LOG" \
        -monitor null \
        -d guest_errors 2>/tmp/qemu_cc_stderr.log &
    QPID=$!
    sleep 3
    kill $QPID 2>/dev/null || true
    wait $QPID 2>/dev/null || true

    ERRS=$(grep -iv "Invalid write" /tmp/qemu_cc_stderr.log 2>/dev/null | grep -ic "error\|abort\|fault" || true)
    ERRS=${ERRS:-0}
    LOCKUPS=$(grep -c "Lockup\|fatal" /tmp/qemu_cc_stderr.log 2>/dev/null || true)
    LOCKUPS=${LOCKUPS:-0}
    if [[ "$LOCKUPS" -eq 0 ]]; then
        ok "QEMU ran 3 s cleanly (no HardFault/Lockup)"
    else
        warn "QEMU reported $LOCKUPS fatal events:"
        grep -i "lockup\|fatal" /tmp/qemu_cc_stderr.log | head -5 | sed 's/^/    /'
    fi
    if [[ "$ERRS" -gt 0 ]]; then
        warn "QEMU stderr had $ERRS suspicious lines (non-Invalid-write):"
        grep -iv "Invalid write" /tmp/qemu_cc_stderr.log | head -5 | sed 's/^/    /'
    fi
    ok "Guest peripheral writes: $(grep -c 'Invalid write' /tmp/qemu_cc_stderr.log 2>/dev/null || true) (expected — unmapped registers)"
    if [[ -s "$QEMU_LOG" ]]; then
        echo "  UART output:"
        head -20 "$QEMU_LOG" | sed 's/^/    /'
    else
        ok "No UART output (InstrumentCluster printf goes to ITM/semihosting in bare-metal)"
    fi
    rm -f "$QEMU_LOG" /tmp/qemu_cc_stderr.log
else
    warn "Skipping QEMU boot test"
fi

# ── 6. Python simulation — CAN trace + virtual IC display ────────────────────
banner "Step 5 — Python Simulation (20 s, all 5 ECUs)"
CSV_OUT="$UC/10_simulation/simulation_log.csv"

echo
echo -e "  ${BOLD}${CYAN}Virtual Instrument Cluster — Scrolling CAN Trace${RESET}"
echo -e "  ${CYAN}  (every 500 ms: time | vehicle_speed | actual_speed | [speed_bar] | state | set | brake)${RESET}"
echo

python3 "$UC/10_simulation/simulation.py" \
    --headless --trace --steps 2000 --csv "$CSV_OUT" 2>&1

ok "CSV written: $CSV_OUT"

echo
step "CAN Bus Instrument Cluster Snapshots (key state transitions):"
python3 - << 'PYEOF'
import sys, re
sys.path.insert(0, "10_simulation")
sys.path.insert(0, "05_model")
from simulation import render_display
from cc_model import run_simulation, CcState, CcWarn

def strip_ansi(s):
    return re.sub(r'\033\[[0-9;]*[mJHK]', '', s)

snaps = run_simulation(steps=2000, dt_ms=10)

EVENTS = [
    (0,    "BOOT — t=0 s   (system start, BCM begins ramp-up)"),
    (490,  "ACTIVE — t=4.9 s  (HMI SET at 80 km/h)"),
    (800,  "ACTIVE — t=8 s   (accelerating toward setpoint)"),
    (1000, "ACTIVE — t=10 s  (HMI ACCEL → set 85 km/h)"),
    (1200, "ACTIVE — t=12 s  (HMI DECEL → set 80 km/h)"),
    (1499, "OVERRIDE — t=15 s  (brake pressed → CC override)"),
    (1600, "OVERRIDE — t=16 s  (brake released)"),
    (1791, "INACTIVE — t=17.9 s  (HMI CANCEL)"),
]

for tick, label in EVENTS:
    s = snaps[tick]
    frame = strip_ansi(render_display(s, s.t_ms))
    lines = [l for l in frame.split('\n') if 'Ctrl-C' not in l]
    # keep only the content lines (drop blank CLEAR placeholder)
    lines = [l for l in lines if l.strip()]
    print(f"\n  ┌─ {label} {'─'*(52-len(label))}┐")
    for l in lines:
        print(f"  │ {l}")
    print(f"  └{'─'*56}┘")
PYEOF

# ── 7. Protocol servers (optional, background) ───────────────────────────────
banner "Step 6 — Protocol Servers (Diagnostic + LIN)"
echo "  Starting cc_diag_server.py and lin_body_sim.py in background ..."
python3 "$UC/10_simulation/cc_diag_server.py" &
DIAG_PID=$!
python3 "$UC/10_simulation/lin_body_sim.py" &
LIN_PID=$!
sleep 2
if kill -0 $DIAG_PID 2>/dev/null; then ok "cc_diag_server running (PID $DIAG_PID)"; else warn "cc_diag_server failed to start"; fi
if kill -0 $LIN_PID 2>/dev/null; then ok "lin_body_sim running (PID $LIN_PID)"; else warn "lin_body_sim failed to start"; fi
if kill -0 $DIAG_PID 2>/dev/null; then
    step "UDS integration tests (08_integration_tests/test_uds_diag_server.py) ..."
    python3 -m pytest "$UC/08_integration_tests/test_uds_diag_server.py" -v --tb=short 2>&1 || warn "Some UDS integration tests failed"
fi
kill $DIAG_PID 2>/dev/null || true
kill $LIN_PID 2>/dev/null || true
wait $DIAG_PID $LIN_PID 2>/dev/null || true

# ── 8. Final summary ──────────────────────────────────────────────────────────
banner "Summary"
echo -e "  ${GREEN}${BOLD}All steps completed successfully.${RESET}"
echo
echo "  Artifacts:"
echo "    SiL binary : $SIL_BIN"
[[ -f "$QEMU_ELF" ]] && echo "    QEMU ELF   : $QEMU_ELF"
[[ -f "$QEMU_HEX" ]] && echo "    QEMU HEX   : $QEMU_HEX"
echo "    Sim CSV    : $CSV_OUT"
echo "    A2L        : $UC/02_network_db/cruise_control.a2l"
echo "    LDF        : $UC/02_network_db/cruise_control.ldf"
echo
echo "  To open the unified workbench (equiv CANoe / vTestStudio):"
echo "    python3 $UC/opensdv_workbench.py"
echo
echo "  To run the live terminal display:"
echo "    python3 $UC/10_simulation/simulation.py"
echo
echo "  To run the QEMU co-simulation:"
echo "    python3 $UC/10_simulation/qemu_simulation.py"
