#!/bin/bash
# build_hyp_ifs.sh — Build the QNX Hypervisor host IFS (ifs-hyp.bin)
#
# Prerequisites:
#   1. source ~/qnx800/qnxsdp-env.sh
#   2. QNX/ecu binaries built + deployed to /tmp:
#        cd QNX/ecu && make && cp qnx_cruise_ecu /tmp/qnx_cruise_ecu_build
#        make deploy-screen   (builds ic_qnx_screen → /tmp/ic_qnx_screen_build)
#   3. Guest IFS images built:
#        cd QNX/hypervisor && make all
#
# Output: QNX/images/qemu-x86/output/ifs-hyp.bin

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJ_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
QNX_BASE="${QNX_BASE:-$HOME/qnx800}"
MKIFS="$QNX_BASE/host/linux/x86_64/usr/bin/mkifs"
IFS_DIR="$PROJ_ROOT/QNX/images/qemu-x86"
OUT="$IFS_DIR/output/ifs-hyp.bin"
BUILD_FILE="$SCRIPT_DIR/host/ifs-hyp.build"

echo "[hyp-build] Building QNX Hypervisor host IFS"
echo "[hyp-build] Build file: $BUILD_FILE"
echo "[hyp-build] Output:     $OUT"

# Verify prerequisites
check_file() {
    if [ ! -f "$1" ]; then
        echo "ERROR: $1 not found — $2"
        exit 1
    fi
}

# ECU binaries (deployed to /tmp by: cd QNX/ecu && make deploy-hyp-guests)
check_file /tmp/qnx_cruise_ecu_build "run: cd QNX/ecu && make deploy-hyp-guests"
check_file /tmp/ic_qnx_screen_build  "run: cd QNX/ecu && make deploy-hyp-guests"
check_file /tmp/qnx_ivi_build        "run: cd QNX/ecu && make deploy-hyp-guests"
check_file /tmp/qnx_bcm_build        "run: cd QNX/ecu && make deploy-hyp-guests"
check_file /tmp/qnx_tcu_build        "run: cd QNX/ecu && make deploy-hyp-guests"
check_file /tmp/qnx_powertrain_build "run: cd QNX/ecu && make deploy-hyp-guests"
check_file /tmp/qnx_gateway_build    "run: cd QNX/ecu && make deploy-hyp-guests"

# 6 SDV domain IFS images (built by: cd QNX/hypervisor && make all)
check_file "$SCRIPT_DIR/guest-adas/guest-adas.ifs"               "run: cd QNX/hypervisor && make all"
check_file "$SCRIPT_DIR/guest-cockpit/guest-cockpit.ifs"         "run: cd QNX/hypervisor && make all"
check_file "$SCRIPT_DIR/guest-body/guest-body.ifs"               "run: cd QNX/hypervisor && make all"
check_file "$SCRIPT_DIR/guest-connectivity/guest-connectivity.ifs" "run: cd QNX/hypervisor && make all"
check_file "$SCRIPT_DIR/guest-powertrain/guest-powertrain.ifs"   "run: cd QNX/hypervisor && make all"
check_file "$SCRIPT_DIR/guest-gateway/guest-gateway.ifs"         "run: cd QNX/hypervisor && make all"
check_file "$IFS_DIR/local/screen.conf" "screen.conf missing from QNX/images/qemu-x86/local/"

# screen.conf needs to be at /tmp/qnx_screen.conf for the build
cp "$IFS_DIR/local/screen.conf" /tmp/qnx_screen.conf
echo "[hyp-build] screen.conf → /tmp/qnx_screen.conf"

# mkifs -r does not handle paths with spaces. Stage the search-path files in /tmp
# so the -r flags use clean paths. The build file itself uses PROJ_ROOT-relative paths
# for QNX/hypervisor/... entries, which mkifs resolves from the cwd.
HYP_STAGE=/tmp/qnx_hyp_build_stage
rm -rf "$HYP_STAGE"
mkdir -p "$HYP_STAGE/local" "$HYP_STAGE/output/inc" "$HYP_STAGE/output/build"
cp "$IFS_DIR/local/options"       "$HYP_STAGE/local/options"
cp "$IFS_DIR/output/inc/options.inc" "$HYP_STAGE/output/inc/options.inc"
# build.date — optional, may not exist on first build
[ -f "$IFS_DIR/output/build/build.date" ] && cp "$IFS_DIR/output/build/build.date" "$HYP_STAGE/output/build/build.date"
# Boot scripts referenced as output/build/<name> in ifs-hyp.build
cp "$IFS_DIR/output/build/mount_fs.sh"    "$HYP_STAGE/output/build/mount_fs.sh"
echo "[hyp-build] Staged search-path files at $HYP_STAGE"

# Output also goes to /tmp first to avoid mkifsf_elf failing on spaces in the path
TMP_OUT="/tmp/qnx_hyp_ifs_tmp.bin"

# Run from PROJ_ROOT so QNX/hypervisor/... paths in the build file resolve correctly.
cd "$PROJ_ROOT"
echo "[hyp-build] Running mkifs from: $(pwd)"

"$MKIFS" -v -r "$HYP_STAGE" -r "$HYP_STAGE/output" "$BUILD_FILE" "$TMP_OUT"

cp "$TMP_OUT" "$OUT"
rm -f "$TMP_OUT"
echo "[hyp-build] Done: $OUT ($(du -h "$OUT" | cut -f1))"
echo ""
echo "Boot the hypervisor with:"
echo "  cd QNX/images/qemu-x86 && bash run_qnx_hypervisor.sh"
