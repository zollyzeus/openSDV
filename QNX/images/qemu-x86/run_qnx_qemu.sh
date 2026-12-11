#!/bin/bash
# Run QNX SDP 8.0 in QEMU (x86_64)
# Port forwards for openSDV ↔ QNX ECU integration:
#   SSH    host:2222  → QNX:22
#   DoIP   host:13400 → QNX:13400  (UDS diagnostics)
#   SOME/IP host:30501 → QNX:30501 (service discovery UDP)
#   SOME/IP host:30500 → QNX:30500 (service data UDP)
#
# Usage:
#   ./run_qnx_qemu.sh            # headless, serial on stdin/stdout
#   ./run_qnx_qemu.sh --bg       # background (logs to qemu.log)
#   ./run_qnx_qemu.sh --monitor  # adds QEMU monitor on port 4444

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# mkqnximage produces a split VMDK: disk-qemu.vmdk (descriptor) + disk-qemu (raw flat)
DISK="$SCRIPT_DIR/output/disk-qemu.vmdk"
KERNEL="$SCRIPT_DIR/output/ifs.bin"

if [ ! -f "$DISK" ] || [ ! -f "$SCRIPT_DIR/output/disk-qemu" ]; then
    echo "ERROR: disk image not found. Rebuild with:"
    echo "  source \$QNX_SDP_DIR/qnxsdp-env.sh   # e.g. ~/qnx800/qnxsdp-env.sh"
    echo "  export PATH=\$QNX_HOST/usr/bin:\$QNX_SDP_DIR/host/common/bin:\$PATH"
    echo "  cd '$SCRIPT_DIR' && mkqnximage --type=qemu --arch=x86_64 --boot-mode=qemu --ip=dhcp --cpu=2 --ram=2G --noprompt --force --build"
    exit 1
fi

# NOTE: KVM causes a hardware entry failure in QNX's devb disk driver on this setup.
# Using TCG (software emulation). QNX boots fully in TCG; performance is sufficient
# for the demo (DoIP/SOME/IP are network-bound, not CPU-bound).
# To re-enable KVM in future: replace --cpu max with --enable-kvm --cpu host
# and test with: mkqnximage --run --type=qemu
KVM_ARGS="--cpu max"
echo "[qemu] Using TCG emulation (KVM disabled — QNX devb/KVM incompatibility)"

BG=0
CONSOLE_SOCK=""
MONITOR_ARGS=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --bg)       BG=1 ;;
        --monitor)  MONITOR_ARGS="-monitor tcp:127.0.0.1:4444,server,nowait" ;;
        --console)  CONSOLE_SOCK="-serial unix:/tmp/qnx-console.sock,server,nowait -monitor unix:/tmp/qnx-monitor.sock,server,nowait" ;;
    esac
    shift
done

QEMU_CMD=(
    qemu-system-x86_64
    -M pc                       # i440fx/PIIX — same as mkqnximage default for x86_64
    -smp 2 $KVM_ARGS
    -m 2G
    # Boot: QNX IFS binary loaded as kernel
    -kernel "$KERNEL"
    # Disk: IDE (matches QNX devb-ahci driver expectation from mkqnximage)
    -drive "file=$DISK,if=ide,id=drv0"
    # Network: user-mode NAT with port forwarding
    -netdev "user,id=net0,\
hostfwd=tcp::2222-:22,\
hostfwd=tcp::13400-:13400,\
hostfwd=tcp::13401-:13401,\
hostfwd=udp::30500-:30500,\
hostfwd=udp::30501-:30501"
    -device "virtio-net-pci,netdev=net0,mac=52:54:00:d3:3f:36"
    # RNG
    -object rng-random,filename=/dev/urandom,id=rng0
    -device virtio-rng-pci,rng=rng0
    # Console: default=interactive serial on stdio; --console=unix sockets for scripted access
    -nographic
    ${CONSOLE_SOCK:--serial mon:stdio}
    $MONITOR_ARGS
    # PID file
    -pidfile "$SCRIPT_DIR/output/qemu.pid"
)

echo "[qemu] Starting QNX SDP 8.0 (x86_64) — openSDV hackathon demo"
echo "[qemu] ECU (auto-start): /proc/boot/qnx_cruise_ecu (DoIP :13400, SOME/IP :30500)"
echo "[qemu] DoIP:   localhost:13400 (TCP) — UDS diagnostic sessions"
echo "[qemu] SOME/IP: localhost:30500 (UDP) — vehicle signal publication @ 10 Hz"
echo "[qemu] Console: use --console flag then: python3 console.py"
echo "[qemu] Stop:   kill \$(cat $SCRIPT_DIR/output/qemu.pid)"
echo ""

if [ "$BG" = "1" ]; then
    "${QEMU_CMD[@]}" > "$SCRIPT_DIR/qemu.log" 2>&1 &
    echo "[qemu] Running in background (PID $!), log: $SCRIPT_DIR/qemu.log"
    echo "[qemu] Tail log: tail -f $SCRIPT_DIR/qemu.log"
else
    "${QEMU_CMD[@]}"
fi
