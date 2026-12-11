#!/usr/bin/env bash
# run_sdv_stack.sh — Launch the full SDV simulation stack
#
# Start order:
#   1. vcan0 virtual CAN interface
#   2. ic_signal_sim.py  (legacy ECU CAN signal generator)
#   3. zonal_controller_a.py (Front zone: CAN → SOME/IP)
#   4. zonal_controller_b.py (Rear zone:  CAN → SOME/IP)
#   5. zonal_controller_c.py (Cabin zone: CAN → SOME/IP PowerMode)
#   6. ivi_simulator.py      (Infotainment HPC SOME/IP publisher)
#   7. telematics_simulator.py (Telematics HPC SOME/IP publisher)
#   8. sdv_state_server.py   (HTTP :8765/state — wires Tab 12 injection buttons)
#
# All processes write to log files under /tmp/opensdv-logs/
# Stop with: ./run_sdv_stack.sh stop

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_DIR="/tmp/opensdv-logs"
PID_FILE="/tmp/opensdv-stack.pids"

mkdir -p "$LOG_DIR"

start_stack() {
    echo "[SDV] Starting openSDV simulation stack..."

    # vcan0
    if ! ip link show vcan0 &>/dev/null; then
        sudo modprobe vcan
        sudo ip link add dev vcan0 type vcan
        sudo ip link set up vcan0
        echo "[SDV] vcan0 created"
    else
        echo "[SDV] vcan0 already exists"
    fi

    local PIDS=()

    # Legacy ECU CAN simulator (drives vcan0)
    python3 "$SCRIPT_DIR/ic_signal_sim.py" --scenario cruise_120 \
        > "$LOG_DIR/ic_signal_sim.log" 2>&1 &
    PIDS+=($!)
    echo "[SDV] ic_signal_sim.py PID=$!"

    sleep 0.2  # let CAN sim warm up

    # Zone A (Front/Powertrain/Chassis)
    python3 "$SCRIPT_DIR/zonal/zonal_controller_a.py" \
        > "$LOG_DIR/zonal_a.log" 2>&1 &
    PIDS+=($!)
    echo "[SDV] zonal_controller_a.py PID=$!"

    # Zone B (Rear/Body/TPMS)
    python3 "$SCRIPT_DIR/zonal/zonal_controller_b.py" \
        > "$LOG_DIR/zonal_b.log" 2>&1 &
    PIDS+=($!)
    echo "[SDV] zonal_controller_b.py PID=$!"

    # Zone C (Cabin/PowerMode)
    python3 "$SCRIPT_DIR/zonal/zonal_controller_c.py" \
        > "$LOG_DIR/zonal_c.log" 2>&1 &
    PIDS+=($!)
    echo "[SDV] zonal_controller_c.py PID=$!"

    # IVI HPC
    python3 "$SCRIPT_DIR/ivi_simulator.py" --scenario combined \
        > "$LOG_DIR/ivi_sim.log" 2>&1 &
    PIDS+=($!)
    echo "[SDV] ivi_simulator.py PID=$!"

    # Telematics HPC
    python3 "$SCRIPT_DIR/telematics_simulator.py" --scenario ota_download \
        > "$LOG_DIR/telematics_sim.log" 2>&1 &
    PIDS+=($!)
    echo "[SDV] telematics_simulator.py PID=$!"

    # State injection server (wires workbench Tab 12 EV/SecOC buttons)
    python3 "$SCRIPT_DIR/sdv_state_server.py" \
        > "$LOG_DIR/state_server.log" 2>&1 &
    PIDS+=($!)
    echo "[SDV] sdv_state_server.py PID=$! (http://127.0.0.1:8765/state)"

    # Save PIDs
    printf '%s\n' "${PIDS[@]}" > "$PID_FILE"
    echo "[SDV] Stack started. PIDs in $PID_FILE"
    echo "[SDV] Logs in $LOG_DIR/"
    echo ""
    echo "[SDV] To stop: $0 stop"
    echo "[SDV] To view logs: tail -f $LOG_DIR/*.log"
}

stop_stack() {
    if [[ ! -f "$PID_FILE" ]]; then
        echo "[SDV] No PID file found at $PID_FILE"
        return
    fi
    echo "[SDV] Stopping SDV stack..."
    while read -r pid; do
        if kill -0 "$pid" 2>/dev/null; then
            kill "$pid"
            echo "[SDV] Killed PID $pid"
        fi
    done < "$PID_FILE"
    rm -f "$PID_FILE"
    echo "[SDV] Stack stopped."
}

case "${1:-start}" in
    start)  start_stack ;;
    stop)   stop_stack  ;;
    restart) stop_stack; sleep 1; start_stack ;;
    status)
        if [[ -f "$PID_FILE" ]]; then
            echo "[SDV] Running processes:"
            while read -r pid; do
                if kill -0 "$pid" 2>/dev/null; then
                    ps -p "$pid" -o pid,cmd --no-headers 2>/dev/null || echo "  PID $pid (no info)"
                else
                    echo "  PID $pid (dead)"
                fi
            done < "$PID_FILE"
        else
            echo "[SDV] No PID file; stack not running."
        fi
        ;;
    *)
        echo "Usage: $0 {start|stop|restart|status}"
        exit 1
        ;;
esac
