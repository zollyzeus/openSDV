#!/bin/sh
# Checks that the CAN plumbing came up: vcan0, vcan1, can0 @500k, one vcan0->can0 gateway rule.
ok=0
chk() { if eval "$2" >/dev/null 2>&1; then echo "PASS $1"; else echo "FAIL $1"; ok=1; fi; }
chk "opensdv-vcan.service active"      "systemctl is-active --quiet opensdv-vcan.service"
chk "vcan0 up"                          "ip link show vcan0 | grep -q 'UP'"
chk "vcan1 up"                          "ip link show vcan1 | grep -q 'UP'"
chk "opensdv-canbridge.service active"  "systemctl is-active --quiet opensdv-canbridge.service"
chk "can0 up at 500000"                 "ip -d link show can0 | grep -q 'state ERROR-ACTIVE' && ip -d link show can0 | grep -q 'bitrate 500000'"
chk "exactly one vcan0->can0 rule"      "[ \$(cangw -L | grep -c -- '-s vcan0 -d can0') -eq 1 ]"
chk "vcan1 not bridged"                 "! cangw -L | grep -q -- '-s vcan1'"
exit $ok
