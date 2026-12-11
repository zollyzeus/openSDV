#!/usr/bin/env bash
# run_sil_hu.sh — SIL head unit: boot a headless Android emulator, install and launch ClimateHU,
# and feed its SOME/IP climate events into the SIL instrument cluster via ic_bridge.py.
#
# One-time setup (SDK lives outside the repo; keep the path free of spaces — sdkmanager breaks on
# them, so e.g. symlink $HOME/android_sdk -> a directory on a large disk):
#   sdkmanager --sdk_root=$ANDROID_SDK_ROOT emulator platform-tools "system-images;android-30;default;x86_64"
#   avdmanager create avd -n opensdv_hu -k "system-images;android-30;default;x86_64" -d automotive_1024p_landscape
# Requires: /dev/kvm access, the SIL cluster already running (run_ic_display.sh / QEMU with
# /tmp/cc_ic_uart.sock), and a ClimateHU.apk (build.sh) — the optional `sink` extra is in this source.
#
# Usage: bash run_sil_hu.sh [APK] [STEPS]      (STEPS = 10 ms bridge steps, default 12000 = 2 min)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SDK="${ANDROID_SDK_ROOT:-$HOME/android_sdk}"
APK="${1:-$HERE/ClimateHU.apk}"
STEPS="${2:-12000}"
PORT=5560                       # emulator console port; adb serial = emulator-$PORT
SERIAL="emulator-$PORT"
export ANDROID_SDK_ROOT="$SDK" ANDROID_AVD_HOME="${ANDROID_AVD_HOME:-$SDK/avd}"

[[ -S /tmp/cc_ic_uart.sock ]] || { echo "SIL cluster not running (no /tmp/cc_ic_uart.sock)"; exit 1; }
[[ -f "$APK" ]] || { echo "APK not found: $APK"; exit 1; }

if ! adb devices | grep -q "^$SERIAL"; then
    echo "Booting emulator opensdv_hu (headless) ..."
    setsid nohup "$SDK/emulator/emulator" -avd opensdv_hu -no-window -no-audio -no-boot-anim -no-metrics \
        -gpu swiftshader_indirect -accel on -no-snapshot -port "$PORT" \
        > /tmp/opensdv_hu_emulator.log 2>&1 < /dev/null &
    for _ in $(seq 1 60); do
        [[ "$(adb -s "$SERIAL" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" == 1 ]] && break
        sleep 3
    done
fi
echo "Emulator up: $(adb -s "$SERIAL" shell getprop ro.build.version.release | tr -d '\r') (Android)"

python3 "$HERE/../../10_simulation/ic_bridge.py" --socket /tmp/cc_ic_uart.sock --steps "$STEPS" --hu-udp 30504 &
BRIDGE=$!
trap 'kill $BRIDGE 2>/dev/null || true' EXIT
sleep 1
adb -s "$SERIAL" uninstall com.opensdv.climatehu >/dev/null 2>&1 || true   # signature may differ
adb -s "$SERIAL" install -r "$APK" | tail -1
adb -s "$SERIAL" shell am start -n com.opensdv.climatehu/.MainActivity --es sink 10.0.2.2 >/dev/null
echo "ClimateHU running on $SERIAL; events go to the SIL cluster. Drive it with:"
echo "  adb -s $SERIAL shell input tap 652 323   # temp +"
echo "  adb -s $SERIAL exec-out screencap -p > hu.png"
wait "$BRIDGE"
