#!/usr/bin/env bash
# teardown_sdv_network.sh — Remove the openSDV virtual network fabric.
set -euo pipefail

BRIDGE=br-sdv
VLANS=(10 20 30 40 50)
TAP_NAMES=(tap-pt0 tap-ch0 tap-co0 tap-dg0 tap-hpc0)
VCAN_IFACES=(vcan0 vcan1 vcan2 vcan3)

echo "[N1] Tearing down openSDV SDV network fabric..."

for VID in "${VLANS[@]}"; do
    VLAN_IF="${BRIDGE}.${VID}"
    if ip link show "$VLAN_IF" &>/dev/null; then
        ip link del "$VLAN_IF"
        echo "  removed $VLAN_IF"
    fi
done

for TAP in "${TAP_NAMES[@]}"; do
    if ip link show "$TAP" &>/dev/null; then
        ip link del "$TAP"
        echo "  removed $TAP"
    fi
done

if ip link show "$BRIDGE" &>/dev/null; then
    ip link del "$BRIDGE"
    echo "  removed $BRIDGE"
fi

for VCAN in "${VCAN_IFACES[@]}"; do
    if ip link show "$VCAN" &>/dev/null; then
        ip link del "$VCAN"
        echo "  removed $VCAN"
    fi
done

echo "[N1] Network fabric removed."
