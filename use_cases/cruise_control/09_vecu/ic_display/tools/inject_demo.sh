#!/usr/bin/env bash
# inject_demo.sh — continuous CAN signal injector for the HIL demo.
# Sends cruise-control scenario (V:85 N:2500 all-telltales) via vcan0
# which bridges through Kvaser can0 → Sabre Lite board.
#
# DBC IDs are DECIMAL; cansend takes HEX → convert:
#   200dec=0xC8  201dec=0xC9  500dec=0x1F4
#   560dec=0x230  561dec=0x231  562dec=0x232
#
# Usage: inject_demo.sh [interval_ms]  (default 100ms = 10Hz)
IFACE="${1:-vcan0}"
INTERVAL="${2:-0.1}"

echo "Injecting demo CAN signals on $IFACE at $(echo "1/$INTERVAL" | bc) Hz"
echo "Ctrl+C to stop"

while true; do
  # VehicleSpeed  = 85.0 → raw 850 = 0x0352 (LE bytes: 52 03)
  cansend "$IFACE" 0C8#5203000000000000
  # ActualSpeed   = 85.0
  cansend "$IFACE" 0C9#5203000000000000
  # IC_Extended: RPM=2500(0x09C4→C409), GearPos=5(D)→byte2[0:3]=0x05
  cansend "$IFACE" 231#C409050000000000
  # IC_HMI_Status: MusicOn[5]+EcoOn[6]=0x60, NavMode[8:11]=1(left-turn)→byte1=0x01
  cansend "$IFACE" 230#6001000000000000
  # TelltalesMask2: all 6 Figma telltales (ABS+ESC+TPMS+HSA+RearFog+FrontFog)
  cansend "$IFACE" 232#3F00000000000000
  # CC_HMI: SetSpeed=80=0x50 at bits 4..11 → byte0=0x00, byte1=0x05
  cansend "$IFACE" 1F4#0005000000000000
  sleep "$INTERVAL"
done
