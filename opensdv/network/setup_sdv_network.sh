#!/usr/bin/env bash
# setup_sdv_network.sh — Create the openSDV virtual network fabric.
#
# Topology:
#   br-sdv          Linux bridge (VLAN-aware)
#   ├── VLAN10      Powertrain   192.168.10.0/24   vcan0
#   ├── VLAN20      Chassis      192.168.20.0/24   vcan1
#   ├── VLAN30      Comfort      192.168.30.0/24   vcan2
#   ├── VLAN40      Diagnostic   192.168.40.0/24   vcan3
#   └── VLAN50      HPC SOME-IP  192.168.50.0/24
#
#   TAP interfaces attach QEMU virt guests to the bridge.
#   vcan interfaces provide the legacy CAN bus for each domain.
#
# Requires: iproute2, iproute2-extra (bridge), can-utils (vcan module)
# Must be run as root (or via sudo).
set -euo pipefail

BRIDGE=br-sdv
VLANS=(10 20 30 40 50)
VLAN_NETS=(192.168.10 192.168.20 192.168.30 192.168.40 192.168.50)
# TAP names: tap-pt0 (powertrain), tap-ch0 (chassis), tap-co0 (comfort),
#            tap-dg0 (diagnostic), tap-hpc0 (HPC SOME-IP)
TAP_NAMES=(tap-pt0 tap-ch0 tap-co0 tap-dg0 tap-hpc0)
VCAN_IFACES=(vcan0 vcan1 vcan2 vcan3)   # one per domain except HPC

echo "[N1] Setting up openSDV SDV network fabric..."

# ---- Bridge ----
if ! ip link show "$BRIDGE" &>/dev/null; then
    ip link add name "$BRIDGE" type bridge vlan_filtering 1
    ip link set "$BRIDGE" up
    echo "  created $BRIDGE"
else
    echo "  $BRIDGE already exists"
fi

# ---- TAP interfaces and bridge membership ----
for i in "${!TAP_NAMES[@]}"; do
    TAP="${TAP_NAMES[$i]}"
    VID="${VLANS[$i]}"
    NET="${VLAN_NETS[$i]}"

    if ! ip link show "$TAP" &>/dev/null; then
        ip tuntap add dev "$TAP" mode tap
        ip link set "$TAP" up
        echo "  created TAP $TAP"
    fi

    ip link set "$TAP" master "$BRIDGE" 2>/dev/null || true
    bridge vlan add vid "$VID" dev "$TAP" pvid untagged 2>/dev/null || true

    # Host-side IP on each VLAN sub-interface (for KUKSA / vsomeip on the host)
    VLAN_IF="${BRIDGE}.${VID}"
    if ! ip link show "$VLAN_IF" &>/dev/null; then
        ip link add link "$BRIDGE" name "$VLAN_IF" type vlan id "$VID"
        ip link set "$VLAN_IF" up
        ip addr add "${NET}.100/24" dev "$VLAN_IF"
        echo "  created $VLAN_IF @ ${NET}.100/24"
    fi
done

# ---- vcan interfaces (Domains 1-4) ----
modprobe vcan 2>/dev/null || true
for VCAN in "${VCAN_IFACES[@]}"; do
    if ! ip link show "$VCAN" &>/dev/null; then
        ip link add dev "$VCAN" type vcan
        ip link set up "$VCAN"
        echo "  created $VCAN"
    else
        echo "  $VCAN already exists"
    fi
done

# ---- Enable IP forwarding ----
sysctl -qw net.ipv4.ip_forward=1

echo ""
echo "[N1] openSDV network fabric ready."
echo "     Bridge : $BRIDGE (VLAN-aware)"
printf "     VLANs  : %s\n" "${VLANS[*]}"
printf "     TAPs   : %s\n" "${TAP_NAMES[*]}"
printf "     vCANs  : %s\n" "${VCAN_IFACES[*]}"
echo ""
echo "     Next: start KUKSA Databroker and vsomeip RM:"
echo "       cd $(dirname "$0") && docker compose up -d"
