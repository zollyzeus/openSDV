#!/usr/bin/env bash
# start_stack.sh <1|2|3|4|stop> — bring up the openSDV environments (idempotent).
#   1  SIL  : QEMU cluster + virtual Android head unit + node simulation, all on vcan1
#   2  HIL  : Sabre Lite cluster (via Kvaser can0 / vcan0) + UDOO head unit + panel server
#   3  both : SIL and HIL together, on separate buses (see network_config.json)
#   4  full : like 3, plus the QNX head unit on the Raspberry Pi (PI_IP defaults to 192.168.1.11; the Pi starts its HU at boot)
#   stop    : stop everything this script starts
# Needs the boot units from deploy/ (opensdv-vcan.service, opensdv-canbridge.service); checks them.
# Env overrides: BOARD_IP, PI_IP (QNX head unit on the Raspberry Pi, adds a hub sink), UDOO_SERIAL, SDK, SIL_DISPLAY (default sdl,gl=off), DISPLAY.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UC="$ROOT/use_cases/cruise_control"
LOG=/tmp/opensdv_stack; mkdir -p "$LOG"
export BOARD_IP="${BOARD_IP:-192.168.1.7}"       # Sabre Lite (DHCP: pass BOARD_IP if it moved)
UDOO_SERIAL="${UDOO_SERIAL:-081e21d4e31731b3}"
UDOO_IP="${UDOO_IP:-192.168.1.12}"
SDK="${SDK:-$HOME/android_sdk}"
SIL_DISPLAY="${SIL_DISPLAY:-sdl,gl=off}"
EMU_SERIAL=emulator-5560
mode="${1:-}"

say() { printf '  %s\n' "$*"; }
die() { echo "ERROR: $*" >&2; exit 1; }
# bg LOGFILE CMD...: start detached; every fd is redirected so a caller's pipe is never held open
bg() { local log="$1"; shift; setsid nohup "$@" > "$log" 2>&1 < /dev/null & disown; }
running() { pgrep -f "$1" >/dev/null 2>&1; }          # callers pass ^-anchored patterns
# A UDOO app left running keeps multicasting its stale HVAC state, which the hub takes as a head-unit change.
udoo_stop() { adb -s "$UDOO_SERIAL" shell am force-stop com.opensdv.climatehu >/dev/null 2>&1; }

stop_all() {
  for p in "^python3 tools/hil_can_server" "^python3 run_multi_node_e2e" "^python3 tools/hil_fb_server" "^qemu-system-arm.*ic_display"; do
    pkill -f "$p" 2>/dev/null
  done
  adb -s "$EMU_SERIAL" emu kill >/dev/null 2>&1
  udoo_stop
  rm -f /tmp/cc_ic_uart.sock /tmp/cc_ic_qmp.sock /tmp/opensdv_bus_vcan*.json
  echo "stopped"
}

case "$mode" in 1|2|3|4) ;; stop) stop_all; exit 0 ;; *) sed -n 2,9p "$0" | sed 's/^# \{0,1\}//'; exit 2 ;; esac
SIL=0; HIL=0
[[ $mode == 1 || $mode == 3 || $mode == 4 ]] && SIL=1
[[ $mode == 2 || $mode == 3 || $mode == 4 ]] && HIL=1
[[ $mode == 4 ]] && PI_IP="${PI_IP:-192.168.1.11}"

echo "== prerequisites"
systemctl is-active --quiet opensdv-vcan.service || die "opensdv-vcan.service not active (sudo systemctl enable --now opensdv-vcan.service)"
ip link show vcan1 >/dev/null 2>&1 || die "vcan1 missing"
if (( HIL )); then
  systemctl is-active --quiet opensdv-canbridge.service || die "opensdv-canbridge.service not active (Kvaser plugged in? see deploy/opensdv-canbridge.service)"
  ping -c1 -W2 "$BOARD_IP" >/dev/null 2>&1 || say "warning: Sabre Lite $BOARD_IP not answering ping"
  [[ -n "${PI_IP:-}" ]] && { ping -c1 -W2 "$PI_IP" >/dev/null 2>&1 || say "warning: Raspberry Pi $PI_IP not answering ping"; }
fi
say "ok"

# ---- HVAC hub / panel server (one per host; profile + sinks depend on the mode) ----
echo "== hub (panel server :9201)"
if running "^python3 tools/hil_can_server"; then say "already running"
else
  args=()
  if (( HIL )); then args+=(--profile hil --sink "$BOARD_IP:30504" --sink "$UDOO_IP:30504")
  else args+=(--profile sil); fi
  (( HIL )) && [[ -n "${PI_IP:-}" ]] && args+=(--sink "$PI_IP:30504")   # optional: QNX head unit on the Raspberry Pi
  (( SIL )) && args+=(--sink 127.0.0.1:30505)
  (( SIL && HIL )) && args+=(--gateway-bus vcan1)
  cd "$ROOT" && PYTHONPATH=. bg "$LOG/hub.log" python3 tools/hil_can_server.py "${args[@]}"
  sleep 2; running "^python3 tools/hil_can_server" && say "started (${args[*]})" || die "hub failed, see $LOG/hub.log"
fi

if (( HIL )); then
  echo "== HIL"
  if running "^python3 tools/hil_fb_server"; then say "framebuffer server already running"
  else (cd "$ROOT" && bg "$LOG/fb.log" python3 tools/hil_fb_server.py); say "framebuffer server :9202 started"; fi
  if adb -s "$UDOO_SERIAL" get-state >/dev/null 2>&1; then
    adb -s "$UDOO_SERIAL" shell am start -n com.opensdv.climatehu/.MainActivity >/dev/null 2>&1 && say "UDOO head unit launched"
  else say "warning: UDOO $UDOO_SERIAL not visible to adb"; fi
else
  udoo_stop    # SIL only: the hub has no sink for the UDOO, so its app must not run
fi

if (( SIL )); then
  echo "== SIL"
  if running "^qemu-system-arm.*ic_display"; then say "QEMU cluster already running"
  else
    rm -f /tmp/cc_ic_uart.sock /tmp/cc_ic_qmp.sock
    DISPLAY="${DISPLAY:-:0}" bg "$LOG/qemu.log" qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 128 \
        -kernel "$UC/09_vecu/ic_display/ic_display.elf" -device ramfb -display "$SIL_DISPLAY" \
        -object can-bus,id=ic_canbus -object can-host-socketcan,id=ic_canhost,if=vcan1,canbus=ic_canbus \
        -serial chardev:uart0 -chardev socket,id=uart0,path=/tmp/cc_ic_uart.sock,server=on,wait=off \
        -qmp unix:/tmp/cc_ic_qmp.sock,server,nowait
    for _ in $(seq 1 50); do [[ -S /tmp/cc_ic_uart.sock ]] && break; sleep 0.2; done
    [[ -S /tmp/cc_ic_uart.sock ]] && say "QEMU cluster started (display $SIL_DISPLAY)" || die "QEMU failed, see $LOG/qemu.log"
  fi
  if running "^python3 run_multi_node_e2e"; then say "node simulation already running"
  else
    cd "$UC/10_simulation" && PYTHONPATH="$ROOT" bg "$LOG/e2e.log" python3 run_multi_node_e2e.py --steps 3000000 --no-cc --no-headunit; cd "$ROOT"
    say "node simulation started (profile sil, vcan1)"
  fi
  export ANDROID_SDK_ROOT="$SDK" ANDROID_AVD_HOME="$SDK/avd"
  if ! adb -s "$EMU_SERIAL" get-state >/dev/null 2>&1; then
    say "booting emulator (about a minute)..."
    bg "$LOG/emulator.log" "$SDK/emulator/emulator" -avd opensdv_hu -no-window -no-audio -no-boot-anim -no-metrics \
        -gpu swiftshader_indirect -accel on -no-snapshot -port 5560
    for _ in $(seq 1 60); do
      [[ "$(adb -s "$EMU_SERIAL" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" == 1 ]] && break; sleep 3
    done
  fi
  [[ "$(adb -s "$EMU_SERIAL" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" == 1 ]] || die "emulator did not boot, see $LOG/emulator.log"
  APK="$UC/09_vecu/android_hu/ClimateHU.apk"
  # A different signing key makes "install -r" fail; remove the old app (its saved sink is re-passed below).
  adb -s "$EMU_SERIAL" install -r "$APK" >/dev/null 2>&1 || {
    adb -s "$EMU_SERIAL" uninstall com.opensdv.climatehu >/dev/null 2>&1
    adb -s "$EMU_SERIAL" install "$APK" >/dev/null 2>&1; }
  adb -s "$EMU_SERIAL" emu redir add udp:30505:30504 >/dev/null 2>&1
  adb -s "$EMU_SERIAL" shell am start -n com.opensdv.climatehu/.MainActivity --es sink 10.0.2.2:30504 >/dev/null 2>&1
  say "emulator head unit up"
fi

echo "== status"
curl -s -m 3 localhost:9201 | sed 's/^/  hub: /'; echo
echo "logs: $LOG/"
