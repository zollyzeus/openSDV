#!/bin/bash
# Run QNX Hypervisor SIL demo in QEMU (x86_64)
#
# Architecture (6-domain SDV — star topology):
#   QEMU (q35+KVM) → QNX Host OS (hypervisor type-1)
#     ├─ ADAS Domain Controller  (hub, 5 NICs, DoIP :13400, SOME/IP :30500, ASIL C/D)
#     ├─ Digital Cockpit          (IC cluster + IVI, :30503, ASIL B)
#     ├─ Body Domain (BCM)        (door/telltale, :30504, ASIL A/B)
#     ├─ Connectivity (TCU)       (telematics, :9090/:9091/:9092, QM)
#     ├─ Powertrain/BMS           (BMS+motor, :30505, ASIL C/D)
#     └─ CAN Gateway              (SOME/IP↔CAN-UDP, :30506/:30507, QM)
#   All domains communicate via virtio-net P2P through ADAS hub
#   All 6 broadcast SOME/IP-SD OfferService on :30490 every 3 s
#
# Prerequisites:
#   1. Build guest IFS images (see QNX/hypervisor/README.md):
#        cd QNX/hypervisor && make all
#   2. Build host IFS:
#        cd QNX/images/qemu-x86 && make hyp
#
# Usage:
#   ./run_qnx_hypervisor.sh           # interactive serial console
#   ./run_qnx_hypervisor.sh --bg      # background (logs to hyp_qemu.log)
#   ./run_qnx_hypervisor.sh --monitor # adds QEMU monitor on port 4445

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DISK="$SCRIPT_DIR/output/disk-qemu.vmdk"
KERNEL="$SCRIPT_DIR/output/ifs-hyp.bin"

if [ ! -f "$KERNEL" ]; then
    echo "ERROR: ifs-hyp.bin not found. Build it first:"
    echo "  cd '$SCRIPT_DIR' && make hyp"
    exit 1
fi

if [ ! -f "$DISK" ] || [ ! -f "$SCRIPT_DIR/output/disk-qemu" ]; then
    echo "ERROR: disk image not found. The existing disk-qemu.vmdk is shared with the standard boot."
    echo "  Run standard QEMU first to create it, or rebuild with mkqnximage."
    exit 1
fi

if [ ! -e /dev/kvm ]; then
    echo "WARNING: /dev/kvm not found — falling back to TCG (slow)"
    KVM_ARGS="--cpu max"
else
    KVM_ARGS="-enable-kvm -cpu host"
    echo "[hyp-qemu] KVM acceleration enabled"
fi

BG=0
MONITOR_ARGS=""
CONSOLE_SOCK=""
CONSOLE_WAIT=0
while [[ $# -gt 0 ]]; do
    case "$1" in
        --bg)       BG=1 ;;
        --monitor)  MONITOR_ARGS="-monitor tcp:127.0.0.1:4445,server,nowait" ;;
        # --console: socket-based serial console (wait=on ensures QNX output is captured)
        # Connect with: socat - UNIX-CONNECT:/tmp/qnx-hyp-console.sock
        --console)  CONSOLE_WAIT=1 ;;
    esac
    shift
done

QEMU_CMD=(
    qemu-system-x86_64
    # q35 is required: ICH9 AHCI controller — QNX devb-ahci works; devb-eide fails under KVM
    -machine q35
    -smp 8 $KVM_ARGS
    -m 8G
    # Hypervisor IFS (host OS with qvm + vdev DLLs)
    -kernel "$KERNEL"
    # AHCI disk — q35 provides ICH9 AHCI at 00:1f.2, exposed as /dev/hd0 by devb-ahci
    -drive "file=$DISK,if=none,id=drv0"
    -device ich9-ahci,id=ahci
    -device ide-hd,drive=drv0,bus=ahci.0
    # Network: user-mode NAT — same port forwards as standard boot
    # ECU guest is forwarded through QNX host networking once guest IP is set
    -netdev "user,id=net0,\
hostfwd=tcp::2223-:22,\
hostfwd=tcp::13401-:13400,\
hostfwd=udp::30502-:30500,\
hostfwd=udp::30503-:30503,\
hostfwd=udp::30504-:30504,\
hostfwd=tcp::19090-:9090,\
hostfwd=tcp::19091-:9091,\
hostfwd=udp::19092-:9092,\
hostfwd=udp::30505-:30505,\
hostfwd=udp::30506-:30506,\
hostfwd=udp::30507-:30507"
    -device "virtio-net-pci,netdev=net0,mac=52:54:00:d3:3f:37"
    # RNG
    -object rng-random,filename=/dev/urandom,id=rng0
    -device virtio-rng-pci,rng=rng0
    # Console mode is set below based on --console flag
    -nographic
    $MONITOR_ARGS
    -pidfile "$SCRIPT_DIR/output/hyp-qemu.pid"
)

# isa-serial + explicit chardev is required for QNX startup-x86 on q35:
#   -serial on q35 does not expose ISA COM1 at 0x3F8; isa-serial device does.
# --console: socket with wait=on so QNX output is captured from byte 0.
#   Connect: socat - UNIX-CONNECT:/tmp/qnx-hyp-console.sock
# default:  stdio in mux mode (serial + monitor share stdin/stdout, Ctrl-A c to switch)
if [ "$CONSOLE_WAIT" = "1" ]; then
    rm -f /tmp/qnx-hyp-console.sock /tmp/qnx-hyp-monitor.sock
    QEMU_CMD+=(
        -chardev "socket,path=/tmp/qnx-hyp-console.sock,server=on,wait=on,id=serial0"
        -device isa-serial,chardev=serial0
        -monitor "unix:/tmp/qnx-hyp-monitor.sock,server=on,nowait"
    )
else
    QEMU_CMD+=(
        -chardev "stdio,mux=on,id=serial0,signal=off"
        -device isa-serial,chardev=serial0
        -mon "chardev=serial0"
    )
fi

echo "[hyp-qemu] Starting QNX Hypervisor SIL demo"
echo "[hyp-qemu] Host OS: QNX SDP 8.0 with qvm type-1 hypervisor"
echo "[hyp-qemu] 6-domain SDV: ADAS + Cockpit(HMI+IVI) + Body + Connectivity + Powertrain + Gateway"
echo "[hyp-qemu] ADAS:        DoIP TCP :13400, SOME/IP :30500"
echo "[hyp-qemu] BCM/Body:    SOME/IP :30504 | TCU/Connect: JSON :9090"
echo "[hyp-qemu] Powertrain:  SOME/IP :30505 | Gateway CAN-UDP: :30506/:30507"
echo "[hyp-qemu] SSH (host):   localhost:2223 → QNX host :22"
echo "[hyp-qemu] DoIP (guest): localhost:13401 → ADAS guest :13400 (via host NAT)"
echo "[hyp-qemu] Stop: kill \$(cat $SCRIPT_DIR/output/hyp-qemu.pid)"
echo ""

if [ "$BG" = "1" ]; then
    "${QEMU_CMD[@]}" > "$SCRIPT_DIR/hyp_qemu.log" 2>&1 &
    echo "[hyp-qemu] Running in background (PID $!), log: $SCRIPT_DIR/hyp_qemu.log"
else
    "${QEMU_CMD[@]}"
fi
