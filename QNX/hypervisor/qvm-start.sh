#!/bin/sh
# qvm-start.sh — Start openSDV SDV architecture domains (6 QNX safety partitions)
# Runs inside the QNX host OS after system boot.
#
# SDV domain layout (architecture-accurate, star topology via ADAS hub):
#
#   Domain          Guest                  IP              Safety  Service
#   ─────────────── ───────────────────── ───────────────  ──────  ─────────────────────────
#   ADAS (hub)      opensdv-adas          192.168.10–14.1 ASIL C  DoIP :13400, SOME/IP :30500
#   Digital Cockpit opensdv-cockpit       192.168.10.2    ASIL B  IC cluster + IVI :30503
#   Body (BCM)      opensdv-body          192.168.11.2    ASIL A  Door/telltale :30504
#   Connectivity    opensdv-connectivity  192.168.12.2    QM      Telematics :9090 / :9091
#   Powertrain/BMS  opensdv-powertrain    192.168.13.2    ASIL C  BMS+motor :30505
#   CAN Gateway     opensdv-gateway       192.168.14.2    QM      CAN↔SOME/IP :30506/:30507
#
# All 6 domains broadcast SOME/IP-SD OfferService on :30490 every 3s.

QVMCONF_DIR=/proc/boot
LOG_DIR=/tmp

echo "---> openSDV: qvm version:"
qvm --version 2>/dev/null || true

# Verify all 6 SDV domain IFS images are present
for guest in adas cockpit body connectivity powertrain gateway; do
    if [ ! -f "$QVMCONF_DIR/guest-$guest.ifs" ]; then
        echo "ERROR: $QVMCONF_DIR/guest-$guest.ifs not found — rebuild ifs-hyp.bin"
        exit 1
    fi
done
echo "---> All 6 SDV domain IFS images present"

# [1/6] ADAS first — hub, creates /dev/qvm/opensdv-adas/* peer nodes
echo "---> [1/6] Starting ADAS Domain Controller (hub)"
qvm "@$QVMCONF_DIR/opensdv-guest-adas.qvmconf" > "$LOG_DIR/domain-adas.log" 2>&1 &
echo "---> ADAS PID: $!"
sleep 3

# [2/6] Digital Cockpit (IC cluster + IVI media/HVAC in one partition)
echo "---> [2/6] Starting Digital Cockpit Domain"
# Route cockpit guest virtio-console output through PTY → domain-cockpit.log.
# The qvmconf has: vdev virtio-console / hostdev >/dev/ttyp5 (PTY slave write).
# We open the PTY MASTER first so qvm's slave-open succeeds, then read from master.
cat /dev/ptyp5 >> "$LOG_DIR/domain-cockpit.log" 2>/dev/null &
qvm "@$QVMCONF_DIR/opensdv-guest-cockpit.qvmconf" >> "$LOG_DIR/domain-cockpit.log" 2>&1 &
echo "---> Cockpit PID: $!"
sleep 1

# [3/6] Body Domain Controller
echo "---> [3/6] Starting Body Domain Controller"
qvm "@$QVMCONF_DIR/opensdv-guest-body.qvmconf" > "$LOG_DIR/domain-body.log" 2>&1 &
echo "---> Body PID: $!"
sleep 1

# [4/6] Connectivity Domain
echo "---> [4/6] Starting Connectivity Domain"
qvm "@$QVMCONF_DIR/opensdv-guest-connectivity.qvmconf" > "$LOG_DIR/domain-connectivity.log" 2>&1 &
echo "---> Connectivity PID: $!"
sleep 1

# [5/6] Powertrain Domain
echo "---> [5/6] Starting Powertrain Domain (BMS+motor)"
qvm "@$QVMCONF_DIR/opensdv-guest-powertrain.qvmconf" > "$LOG_DIR/domain-powertrain.log" 2>&1 &
echo "---> Powertrain PID: $!"
sleep 1

# [6/6] CAN Gateway Domain
echo "---> [6/6] Starting CAN Gateway Domain"
qvm "@$QVMCONF_DIR/opensdv-guest-gateway.qvmconf" > "$LOG_DIR/domain-gateway.log" 2>&1 &
echo "---> Gateway PID: $!"

echo ""
echo "---> All 6 openSDV SDV domains launched"
echo "---> Domain logs: $LOG_DIR/domain-{adas,cockpit,body,connectivity,powertrain,gateway}.log"
echo "---> ADAS:         DoIP :13400, SOME/IP :30500, SD :30490"
echo "---> Cockpit:      IC 800x480 + IVI SOME/IP :30503"
echo "---> Body:         Door/telltale SOME/IP :30504"
echo "---> Connectivity: JSON :9090, DoIP proxy :9091, UDP :9092"
echo "---> Powertrain:   BMS+motor SOME/IP :30505"
echo "---> Gateway:      CAN-over-UDP :30506 (out) :30507 (in)"
